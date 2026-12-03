"""Automation workflow engine for lead intake and chatbot intent escalation."""

from email.message import EmailMessage
import json
import logging
from pathlib import Path
import re
import smtplib
from typing import Any

import httpx

from app.config import Settings
from app.database import Database, utc_now_iso
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

URGENCY_KEYWORDS = re.compile(
    r"\b(asap|urgent|budget|project|quote|team|demo|enroll|timeline|automation|chatbot|hire)\b",
    re.IGNORECASE,
)


def compute_lead_score(lead_data: dict[str, Any]) -> tuple[int, str]:
    """Score a lead from 0-100 and assign priority tier (High, Medium, Standard)."""
    score = 40
    interest = lead_data.get("interest_area", "")
    if interest in {
        "Business Process Automation",
        "Custom Chatbot Development",
        "Data & Analytics Consulting",
    }:
        score += 20
    elif interest == "AI & LLM Internship":
        score += 15
    else:
        score += 5

    if lead_data.get("company_or_org"):
        score += 15
    if lead_data.get("phone"):
        score += 10
    if lead_data.get("source") == "chat_handoff":
        score += 5
    if URGENCY_KEYWORDS.search(lead_data.get("message", "")):
        score += 15

    clamped = max(0, min(100, score))
    if clamped >= 75:
        priority = "High"
    elif clamped >= 55:
        priority = "Medium"
    else:
        priority = "Standard"
    return clamped, priority


def _write_local_outbox_artifacts(
    outbox_dir: Path,
    lead_record: dict[str, Any],
    subject: str,
    body: str,
) -> Path:
    """Persist structured JSON and .eml preview artifacts for transparent auditing."""
    outbox_dir.mkdir(parents=True, exist_ok=True)
    lead_id = lead_record["id"]
    json_path = outbox_dir / f"lead_{lead_id}_notification.json"
    eml_path = outbox_dir / f"lead_{lead_id}_acknowledgement.eml"

    artifact = {
        "lead_id": lead_id,
        "recipient_email": lead_record["email"],
        "priority": lead_record["priority"],
        "lead_score": lead_record["lead_score"],
        "subject": subject,
        "body": body,
        "generated_at": utc_now_iso(),
    }
    json_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")

    eml_content = (
        f"To: {lead_record['email']}\n"
        f"Subject: {subject}\n"
        "Content-Type: text/plain; charset=utf-8\n\n"
        f"{body}\n"
    )
    eml_path.write_text(eml_content, encoding="utf-8")
    return json_path


def _send_smtp_notifications(
    settings: Settings,
    lead_record: dict[str, Any],
    subject: str,
    body: str,
) -> None:
    """Send internal alert and lead acknowledgement via configured SMTP server."""
    msg = EmailMessage()
    msg["From"] = settings.smtp_user
    msg["To"] = settings.notify_email
    msg["Subject"] = f"[{lead_record['priority']} Lead] {lead_record['full_name']} - {lead_record['interest_area']}"
    msg.set_content(
        f"New Lead Captured (#{lead_record['id']})\n"
        f"Name: {lead_record['full_name']}\n"
        f"Email: {lead_record['email']}\n"
        f"Phone: {lead_record.get('phone') or 'N/A'}\n"
        f"Org: {lead_record.get('company_or_org') or 'N/A'}\n"
        f"Interest: {lead_record['interest_area']}\n"
        f"Score/Priority: {lead_record['lead_score']}/100 ({lead_record['priority']})\n"
        f"AI Summary: {lead_record['ai_summary']}\n\n"
        f"Message:\n{lead_record['message']}\n\n"
        f"--- Drafted Lead Reply ---\nSubject: {subject}\n{body}\n"
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        server.login(settings.smtp_user, settings.smtp_pass)
        server.send_message(msg)


def _send_webhook_notification(
    webhook_url: str,
    lead_record: dict[str, Any],
) -> int:
    """POST structured lead event JSON to an external automation webhook."""
    payload = {
        "event": "lead.captured",
        "lead_id": lead_record["id"],
        "full_name": lead_record["full_name"],
        "email": lead_record["email"],
        "interest_area": lead_record["interest_area"],
        "priority": lead_record["priority"],
        "lead_score": lead_record["lead_score"],
        "ai_summary": lead_record["ai_summary"],
        "created_at": lead_record["created_at"],
    }
    response = httpx.post(webhook_url, json=payload, timeout=8.0)
    response.raise_for_status()
    return response.status_code


class AutomationEngine:
    """Orchestrates multi-step automated workflows and logs every execution."""

    def __init__(self, db: Database, llm: LLMService, settings: Settings) -> None:
        self.db = db
        self.llm = llm
        self.settings = settings

    def execute_lead_intake_workflow(self, raw_lead: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Run lead scoring -> AI drafting -> SQLite save -> notification dispatch -> audit log."""
        steps: list[dict[str, Any]] = []

        # Step 1: Score & classify
        score, priority = compute_lead_score(raw_lead)
        steps.append({
            "step": "lead_scoring",
            "status": "completed",
            "detail": f"Scored {score}/100 -> {priority} priority",
            "timestamp": utc_now_iso(),
        })

        # Step 2: Generate qualification summary & acknowledgement email
        draft = self.llm.draft_lead_brief_and_reply(raw_lead, priority, score)
        steps.append({
            "step": "ai_drafting",
            "status": "completed",
            "detail": f"Generated brief via {draft['draft_mode']}",
            "timestamp": utc_now_iso(),
        })

        # Step 3: Persist enriched lead in SQLite
        enriched_lead = {
            **raw_lead,
            "lead_score": score,
            "priority": priority,
            "status": "new",
            "ai_summary": draft["ai_summary"],
        }
        lead_record = self.db.create_lead(enriched_lead)
        steps.append({
            "step": "database_storage",
            "status": "completed",
            "detail": f"Persisted lead #{lead_record['id']} in SQLite",
            "timestamp": utc_now_iso(),
        })

        # Step 4: Dispatch notifications (local outbox + optional SMTP + optional webhook)
        channels: list[str] = ["local_outbox"]
        errors: list[str] = []

        outbox_file = _write_local_outbox_artifacts(
            self.settings.outbox_dir,
            lead_record,
            draft["email_subject"],
            draft["email_body"],
        )

        if self.settings.smtp_configured:
            try:
                _send_smtp_notifications(
                    self.settings,
                    lead_record,
                    draft["email_subject"],
                    draft["email_body"],
                )
                channels.append("smtp_email")
            except Exception as exc:  # noqa: BLE001
                logger.warning("SMTP dispatch failed: %s", exc)
                errors.append(f"SMTP error: {exc}")

        if self.settings.automation_webhook_url:
            try:
                status_code = _send_webhook_notification(
                    self.settings.automation_webhook_url,
                    lead_record,
                )
                channels.append(f"webhook({status_code})")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Webhook dispatch failed: %s", exc)
                errors.append(f"Webhook error: {exc}")

        dispatch_status = "completed" if not errors else "partial"
        steps.append({
            "step": "notification_dispatch",
            "status": dispatch_status,
            "detail": f"Dispatched via {', '.join(channels)} ({outbox_file.name})",
            "timestamp": utc_now_iso(),
        })

        automation_run = self.db.log_automation_run(
            workflow_name="lead_intake_pipeline",
            trigger_type="lead_form_submission",
            reference_id=f"lead:{lead_record['id']}",
            status=dispatch_status,
            delivery_channel=", ".join(channels),
            steps=steps,
            payload={
                "lead_id": lead_record["id"],
                "email": lead_record["email"],
                "priority": priority,
                "lead_score": score,
                "outbox_artifact": str(outbox_file.name),
            },
            error_message="; ".join(errors),
        )
        return lead_record, automation_run

    def execute_chat_intent_escalation(
        self,
        session_id: str,
        user_message: str,
        intent: str,
    ) -> dict[str, Any]:
        """Log automated high-intent escalation when chatbot detects commercial/enrollment intent."""
        steps = [
            {
                "step": "intent_detection",
                "status": "completed",
                "detail": f"Detected '{intent}' in session {session_id}",
                "timestamp": utc_now_iso(),
            },
            {
                "step": "lead_handoff_prompt",
                "status": "completed",
                "detail": "Attached interactive Lead Capture CTA to chat response",
                "timestamp": utc_now_iso(),
            },
        ]
        return self.db.log_automation_run(
            workflow_name="chat_intent_escalation",
            trigger_type="chatbot_high_intent",
            reference_id=f"session:{session_id}",
            status="completed",
            delivery_channel="in_app_cta + audit_log",
            steps=steps,
            payload={
                "session_id": session_id,
                "intent": intent,
                "excerpt": user_message[:140],
            },
        )
