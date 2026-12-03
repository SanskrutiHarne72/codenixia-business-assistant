"""End-to-end API, automation workflow, storage, security, and edge-case tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import BASE_DIR, Settings
from app.main import create_app


def build_test_settings(
    tmp_path: Path,
    admin_passcode: str = "",
    llm_provider: str = "fallback",
    gemini_api_key: str = "",
    automation_webhook_url: str = "",
) -> Settings:
    return Settings(
        app_name="Codenixia Test Assistant",
        app_env="test",
        port=8000,
        database_path=tmp_path / "test_assistant.db",
        outbox_dir=tmp_path / "outbox",
        knowledge_base_path=BASE_DIR / "data" / "knowledge_base.json",
        llm_provider=llm_provider,
        gemini_api_key=gemini_api_key,
        gemini_model="gemini-2.5-flash",
        openai_api_key="",
        openai_model="gpt-4o-mini",
        admin_passcode=admin_passcode,
        smtp_host="",
        smtp_port=587,
        smtp_user="",
        smtp_pass="",
        smtp_use_tls=True,
        notify_email="",
        automation_webhook_url=automation_webhook_url,
    )


def test_health_and_frontend_served(tmp_path: Path) -> None:
    app = create_app(build_test_settings(tmp_path))
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["llm_provider_mode"] == "fallback"

    index = client.get("/")
    assert index.status_code == 200
    assert "Codenixia Assistant" in index.text
    assert "<textarea" in index.text
    assert "leadPriorityFilter" in index.text


def test_chatbot_conversation_flow_and_edge_cases(tmp_path: Path) -> None:
    app = create_app(build_test_settings(tmp_path))
    client = TestClient(app)
    session_id = "test_session_01"

    # 1. Pure greeting
    res_greet = client.post("/api/chat", json={"session_id": session_id, "message": "Hello!"})
    assert res_greet.status_code == 200
    assert res_greet.json()["intent"] == "greeting"

    # 2. Greeting + domain query should answer domain, not generic greeting
    res_greet_domain = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "Hello, tell me about Codenixia"},
    )
    assert res_greet_domain.status_code == 200
    assert res_greet_domain.json()["intent"] == "domain_query"
    assert "Pune" in res_greet_domain.json()["reply"]

    # 3. Multi-word KB keyword ("knowledge base")
    res_kb = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "How do your knowledge base assistants work?"},
    )
    assert res_kb.status_code == 200
    assert "Custom AI Chatbots & Knowledge Assistants" in res_kb.json()["matched_topics"]

    # 4. Greeting + high-intent short query ("Hi, pricing?")
    res_short_intent = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "Hi, pricing?"},
    )
    assert res_short_intent.status_code == 200
    assert res_short_intent.json()["intent"] == "high_intent"
    assert res_short_intent.json()["suggest_lead_capture"] is True
    assert res_short_intent.json()["automation_triggered"] is True

    # 5. Context follow-up
    res_followup = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "tell me more"},
    )
    assert res_followup.status_code == 200
    assert len(res_followup.json()["reply"]) > 20

    # 6. Unclear and off-topic queries
    res_unclear = client.post("/api/chat", json={"session_id": session_id, "message": "?"})
    assert res_unclear.status_code == 200
    assert res_unclear.json()["intent"] == "unclear"

    res_offtopic = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "Who won the football match in 1998?"},
    )
    assert res_offtopic.status_code == 200
    assert res_offtopic.json()["intent"] == "general_or_unsupported"

    # 7. History persisted & session_id path validated
    hist = client.get(f"/api/chat/history/{session_id}")
    assert hist.status_code == 200
    assert len(hist.json()["messages"]) == 14

    bad_hist = client.get("/api/chat/history/bad!")
    assert bad_hist.status_code == 422

    # 8. Validation checks: whitespace message and invalid session_id
    bad_msg = client.post("/api/chat", json={"session_id": session_id, "message": "   "})
    assert bad_msg.status_code == 422

    bad_sess = client.post("/api/chat", json={"session_id": "bad session!", "message": "Hi"})
    assert bad_sess.status_code == 422


def test_lead_capture_automation_dashboard_and_csv(tmp_path: Path) -> None:
    app = create_app(build_test_settings(tmp_path))
    client = TestClient(app)

    # Invalid lead payloads rejected
    invalid = client.post(
        "/api/leads",
        json={
            "full_name": "A",
            "email": "not-an-email",
            "interest_area": "AI & LLM Internship",
            "message": "short",
        },
    )
    assert invalid.status_code == 422

    # Valid high-priority lead
    create_res = client.post(
        "/api/leads",
        json={
            "full_name": "Priya Kulkarni",
            "email": "priya@example.com",
            "phone": "+91 98220 11223",
            "company_or_org": "Pune Tech Solutions",
            "interest_area": "Business Process Automation",
            "message": "We need an urgent AI chatbot and CRM lead automation workflow demo for our team.",
            "source": "chat_handoff",
        },
    )
    assert create_res.status_code == 201
    payload = create_res.json()
    lead = payload["lead"]
    run = payload["automation_run"]

    assert lead["priority"] == "High"
    assert lead["lead_score"] >= 75
    assert run["workflow_name"] == "lead_intake_pipeline"
    assert run["status"] == "completed"
    assert "local_outbox" in run["delivery_channel"]

    # Second standard-priority lead
    create_std = client.post(
        "/api/leads",
        json={
            "full_name": "Meera Nair",
            "email": "meera@example.com",
            "interest_area": "General Inquiry",
            "message": "Just browsing general information about your company.",
        },
    )
    assert create_std.status_code == 201
    assert create_std.json()["lead"]["priority"] == "Standard"

    # Outbox artifacts written
    assert (tmp_path / "outbox" / f"lead_{lead['id']}_notification.json").exists()
    assert (tmp_path / "outbox" / f"lead_{lead['id']}_acknowledgement.eml").exists()

    # Dashboard retrieval, priority filter, wildcard-safe search, and invalid filter rejection
    dash_high = client.get("/api/dashboard?priority=High")
    assert dash_high.status_code == 200
    assert len(dash_high.json()["leads"]) == 1
    assert dash_high.json()["leads"][0]["full_name"] == "Priya Kulkarni"

    dash_wildcard = client.get("/api/dashboard?search=%25")
    assert dash_wildcard.status_code == 200
    assert len(dash_wildcard.json()["leads"]) == 0

    bad_filter = client.get("/api/dashboard?priority=Critical")
    assert bad_filter.status_code == 422

    # Status update & 404 handling
    patch_res = client.patch(f"/api/leads/{lead['id']}", json={"status": "qualified"})
    assert patch_res.status_code == 200
    assert patch_res.json()["lead"]["status"] == "qualified"

    missing = client.patch("/api/leads/9999", json={"status": "closed"})
    assert missing.status_code == 404

    # CSV export
    csv_res = client.get("/api/leads/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Priya Kulkarni" in csv_res.text


def test_admin_passcode_protection_and_webhook_dispatch(tmp_path: Path, monkeypatch) -> None:
    captured_webhooks = []

    class DummyResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

    def fake_post(url: str, json: dict, timeout: float):
        captured_webhooks.append((url, json))
        return DummyResp()

    monkeypatch.setattr("app.services.automation.httpx.post", fake_post)

    app = create_app(
        build_test_settings(
            tmp_path,
            admin_passcode="secret123",
            automation_webhook_url="https://example.invalid/webhook",
        )
    )
    client = TestClient(app)

    # Unauthenticated admin request blocked, including query-param bypass attempt
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard?passcode=secret123").status_code == 401
    assert client.get("/api/leads/export?passcode=secret123").status_code == 401

    # Authenticated via header allowed
    assert client.get("/api/dashboard", headers={"X-Admin-Passcode": "secret123"}).status_code == 200
    assert client.get("/api/leads/export", headers={"X-Admin-Passcode": "secret123"}).status_code == 200

    # Lead triggers mocked webhook cleanly
    res = client.post(
        "/api/leads",
        json={
            "full_name": "Rohan Deshmukh",
            "email": "rohan@example.com",
            "interest_area": "AI & LLM Internship",
            "message": "Interested in joining the upcoming AI & LLM internship cohort.",
        },
    )
    assert res.status_code == 201
    assert len(captured_webhooks) == 1
    assert "webhook(200)" in res.json()["automation_run"]["delivery_channel"]


def test_llm_error_gracefully_degrades_and_reports_fallback_honestly(tmp_path: Path, monkeypatch) -> None:
    app = create_app(
        build_test_settings(tmp_path, llm_provider="gemini", gemini_api_key="dummy-key")
    )

    def raise_api_error(*args, **kwargs):
        raise RuntimeError("Simulated upstream LLM outage")

    monkeypatch.setattr("app.services.llm_service.LLMService._call_gemini", raise_api_error)

    client = TestClient(app)
    res = client.post(
        "/api/chat",
        json={"session_id": "resilience_01", "message": "Tell me about Codenixia"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["provider_mode"] == "fallback (gemini_unavailable)"
    assert "Codenixia" in data["reply"]

    # Also verify lead automation logs honest fallback when Gemini SDK fails
    monkeypatch.setattr(
        "app.services.llm_service.LLMService.draft_lead_brief_and_reply",
        lambda self, lead_data, priority, score: {
            "ai_summary": "Fallback summary",
            "email_subject": "Subject",
            "email_body": "Body",
            "draft_mode": "fallback (gemini_unavailable)",
        },
    )
    lead_res = client.post(
        "/api/leads",
        json={
            "full_name": "Kiran Patil",
            "email": "kiran@example.com",
            "interest_area": "Custom Chatbot Development",
            "message": "Need a custom AI chatbot for customer support.",
        },
    )
    assert lead_res.status_code == 201
    steps = lead_res.json()["automation_run"]["steps"]
    ai_step = next(s for s in steps if s["step"] == "ai_drafting")
    assert "fallback (gemini_unavailable)" in ai_step["detail"]
