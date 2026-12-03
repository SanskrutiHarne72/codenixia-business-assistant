"""End-to-end backend logic and Streamlit UI tests using pytest and AppTest."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.config import BASE_DIR, Settings
from app.database import Database
from app.models import ChatRequest, LeadCreateRequest
from app.services.automation import AutomationEngine
from app.services.knowledge_base import KnowledgeBase
from app.services.llm_service import LLMService, classify_intent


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
        port=8501,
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


def test_knowledge_base_intent_and_llm_fallback(tmp_path: Path, monkeypatch) -> None:
    settings = build_test_settings(tmp_path, llm_provider="gemini", gemini_api_key="dummy")
    kb = KnowledgeBase(settings.knowledge_base_path)
    llm = LLMService(settings)

    # Multi-word keyword & greeting+domain intent
    entries_kb = kb.search("How do your knowledge base assistants work?")
    assert any(e.id == "custom_chatbots" for e in entries_kb)

    entries_hi = kb.search("Hello, tell me about Codenixia")
    assert classify_intent("Hello, tell me about Codenixia", entries_hi) == "domain_query"
    assert classify_intent("Hi, pricing?", []) == "high_intent"
    assert classify_intent("?", []) == "unclear"

    # Simulated Gemini outage degrades gracefully
    def raise_error(*args, **kwargs):
        raise RuntimeError("Upstream outage")

    monkeypatch.setattr("app.services.llm_service.LLMService._call_gemini", raise_error)
    reply, mode = llm.generate_chat_reply("Tell me about Codenixia", [], entries_hi, "domain_query")
    assert mode == "fallback (gemini_unavailable)"
    assert "Codenixia" in reply

    # Validation checks
    with pytest.raises(Exception):
        ChatRequest(session_id="valid_01", message="   ")
    with pytest.raises(Exception):
        LeadCreateRequest(
            full_name="A",
            email="bad",
            interest_area="AI & LLM Internship",
            message="short",
        )


def test_automation_workflow_sqlite_and_webhook(tmp_path: Path, monkeypatch) -> None:
    captured = []

    class DummyResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

    def fake_post(url: str, json: dict, timeout: float):
        captured.append((url, json))
        return DummyResp()

    monkeypatch.setattr("app.services.automation.httpx.post", fake_post)

    settings = build_test_settings(
        tmp_path,
        automation_webhook_url="https://example.invalid/webhook",
    )
    db = Database(settings.database_path)
    llm = LLMService(settings)
    engine = AutomationEngine(db=db, llm=llm, settings=settings)

    lead, run = engine.execute_lead_intake_workflow(
        {
            "full_name": "Priya Kulkarni",
            "email": "priya@example.com",
            "phone": "+91 98220 11223",
            "company_or_org": "Pune Tech Solutions",
            "interest_area": "Business Process Automation",
            "message": "We need an urgent AI chatbot and CRM workflow demo for our team.",
            "source": "chat_handoff",
        }
    )

    assert lead["priority"] == "High"
    assert lead["lead_score"] >= 75
    assert run["status"] == "completed"
    assert "webhook(200)" in run["delivery_channel"]
    assert len(captured) == 1
    assert (tmp_path / "outbox" / f"lead_{lead['id']}_notification.json").exists()
    assert (tmp_path / "outbox" / f"lead_{lead['id']}_acknowledgement.eml").exists()

    # Wildcard search escaping & status update
    assert len(db.list_leads(search="%")) == 0
    assert len(db.list_leads(search="Priya")) == 1
    updated = db.update_lead_status(lead["id"], "qualified")
    assert updated is not None and updated["status"] == "qualified"
    assert "Priya Kulkarni" in db.export_leads_csv()


def test_streamlit_multipage_end_to_end(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "st_test.db"))
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path / "st_outbox"))
    monkeypatch.setenv("LLM_PROVIDER", "fallback")
    monkeypatch.setenv("ADMIN_PASSCODE", "")

    app_path = str(BASE_DIR / "streamlit_app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Codenixia AI Assistant"

    # 1. Send high-intent chat query
    at.chat_input[0].set_value("What is the pricing and how do I enroll?").run()
    assert not at.exception
    assert len(at.chat_message) >= 2
    # High-intent CTA button appears
    cta_buttons = [b for b in at.button if b.label == "Submit lead details"]
    assert len(cta_buttons) == 1

    # 2. Switch to Lead Form and test invalid submission first
    at.switch_page("app_pages/lead_form.py").run()
    assert not at.exception
    assert at.title[0].value == "Submit your inquiry"

    at.text_input[0].set_value("A")
    at.text_input[1].set_value("invalid-email")
    at.text_area[0].set_value("short")
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert at.error

    # 3. Valid Lead Form submission
    at.text_input[0].set_value("Rohan Deshmukh")
    at.text_input[1].set_value("rohan@example.com")
    at.text_input[2].set_value("+91 9876543210")
    at.text_input[3].set_value("Codenixia Labs")
    at.selectbox[0].select("Business Process Automation")
    at.text_area[0].set_value("We need an urgent custom AI chatbot and workflow automation demo.")
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert at.success

    # 4. Switch to Admin Dashboard and verify KPIs, dataframe, and status update
    at.switch_page("app_pages/admin_dashboard.py").run()
    assert not at.exception
    assert at.title[0].value == "Admin & automation dashboard"
    assert at.metric[0].value == "1"  # Total leads
    assert at.metric[1].value == "1"  # High-priority leads
    assert len(at.dataframe[0].value) == 1

    at.selectbox(key="status_select_1").select("qualified").run()
    save_btn = next(b for b in at.button if b.label == "Save status")
    save_btn.click().run()
    assert not at.exception
    assert at.dataframe[0].value.iloc[0]["status"] == "qualified"


def test_streamlit_admin_passcode_gate(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "st_locked.db"))
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path / "st_outbox"))
    monkeypatch.setenv("LLM_PROVIDER", "fallback")
    monkeypatch.setenv("ADMIN_PASSCODE", "demo123")

    app_path = str(BASE_DIR / "streamlit_app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    at.switch_page("app_pages/admin_dashboard.py").run()
    assert not at.exception
    assert at.warning  # Locked banner shown
    assert not at.metric  # KPIs hidden while locked

    # Wrong passcode
    at.text_input(key="admin_passcode_input").set_value("wrong").run()
    unlock_btn = next(b for b in at.button if b.label == "Unlock")
    unlock_btn.click().run()
    assert at.error

    # Correct passcode unlocks dashboard
    at.text_input(key="admin_passcode_input").set_value("demo123").run()
    unlock_btn = next(b for b in at.button if b.label == "Unlock")
    unlock_btn.click().run()
    assert not at.exception
    assert len(at.metric) == 4
