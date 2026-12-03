"""FastAPI entry point for the Codenixia AI Business Automation Assistant."""

import secrets
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Path as ApiPath, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, Settings, get_settings
from app.database import Database
from app.models import (
    ALLOWED_INTEREST_AREAS,
    ChatRequest,
    ChatResponse,
    LeadCreateRequest,
    LeadStatusUpdateRequest,
)
from app.services.automation import AutomationEngine
from app.services.knowledge_base import KnowledgeBase
from app.services.llm_service import LLMService, classify_intent


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = custom_settings or get_settings()
    db = Database(settings.database_path)
    kb = KnowledgeBase(settings.knowledge_base_path)
    llm = LLMService(settings)
    automation = AutomationEngine(db=db, llm=llm, settings=settings)

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="AI-powered business assistant with chatbot, lead capture, SQLite storage, automation workflows, and admin dashboard.",
    )

    static_dir = BASE_DIR / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    def verify_admin(
        x_admin_passcode: Annotated[str | None, Header()] = None,
    ) -> None:
        if not settings.admin_passcode:
            return
        provided = (x_admin_passcode or "").strip()
        if not provided or not secrets.compare_digest(provided, settings.admin_passcode):
            raise HTTPException(status_code=401, detail="Invalid or missing admin passcode.")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/api/health")
    def health_check() -> dict:
        return {
            "status": "ok",
            "app_name": settings.app_name,
            "llm_provider_mode": settings.active_llm_provider,
            "smtp_configured": settings.smtp_configured,
            "webhook_configured": bool(settings.automation_webhook_url),
            "admin_protected": bool(settings.admin_passcode),
            "interest_areas": list(ALLOWED_INTEREST_AREAS),
        }

    @app.post("/api/chat", response_model=ChatResponse)
    def chat_endpoint(payload: ChatRequest) -> ChatResponse:
        history = db.get_chat_history(payload.session_id, limit=12)
        matched_entries = kb.search(payload.message, top_k=3)
        intent = classify_intent(payload.message, matched_entries)
        matched_topics = [entry.title for entry in matched_entries]

        reply, provider_mode = llm.generate_chat_reply(
            message=payload.message,
            history=history,
            kb_entries=matched_entries,
            intent=intent,
        )

        db.add_chat_message(
            session_id=payload.session_id,
            role="user",
            content=payload.message,
            intent=intent,
            matched_topics=matched_topics,
        )
        db.add_chat_message(
            session_id=payload.session_id,
            role="assistant",
            content=reply,
            provider_mode=provider_mode,
            intent=intent,
            matched_topics=matched_topics,
        )

        automation_triggered = False
        if intent == "high_intent":
            automation.execute_chat_intent_escalation(
                session_id=payload.session_id,
                user_message=payload.message,
                intent=intent,
            )
            automation_triggered = True

        return ChatResponse(
            session_id=payload.session_id,
            reply=reply,
            provider_mode=provider_mode,
            intent=intent,
            suggest_lead_capture=(intent == "high_intent"),
            matched_topics=matched_topics,
            automation_triggered=automation_triggered,
        )

    @app.get("/api/chat/history/{session_id}")
    def get_session_history(
        session_id: Annotated[str, ApiPath(pattern=r"^[A-Za-z0-9_-]{4,64}$")],
    ) -> dict:
        messages = db.get_chat_history(session_id, limit=50)
        return {"session_id": session_id, "messages": messages}

    @app.post("/api/leads", status_code=201)
    def create_lead_endpoint(payload: LeadCreateRequest) -> dict:
        lead_record, automation_run = automation.execute_lead_intake_workflow(
            payload.model_dump()
        )
        return {
            "message": "Lead captured and automation workflow executed successfully.",
            "lead": lead_record,
            "automation_run": automation_run,
        }

    @app.get("/api/dashboard", dependencies=[Depends(verify_admin)])
    def dashboard_endpoint(
        status: Literal["new", "contacted", "qualified", "closed"] | None = Query(default=None),
        priority: Literal["High", "Medium", "Standard"] | None = Query(default=None),
        search: str | None = Query(default=None, max_length=120),
    ) -> dict:
        return {
            "metrics": db.get_dashboard_metrics(),
            "leads": db.list_leads(status=status, priority=priority, search=search, limit=100),
            "automation_runs": db.list_automation_runs(limit=40),
            "recent_chats": db.list_recent_chats(limit=25),
        }

    @app.patch("/api/leads/{lead_id}", dependencies=[Depends(verify_admin)])
    def update_lead_status_endpoint(
        lead_id: Annotated[int, ApiPath(ge=1)],
        payload: LeadStatusUpdateRequest,
    ) -> dict:
        updated = db.update_lead_status(lead_id, payload.status)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Lead #{lead_id} not found.")
        return {"message": "Lead status updated.", "lead": updated}

    @app.get("/api/leads/export", dependencies=[Depends(verify_admin)])
    def export_leads_csv_endpoint() -> Response:
        csv_data = db.export_leads_csv()
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="codenixia_leads.csv"'},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred while processing your request."},
        )

    return app


app = create_app()
