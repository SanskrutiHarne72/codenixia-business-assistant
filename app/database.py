"""SQLite persistence layer for leads, chat history, and automation logs."""

from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp without microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    """Thread-safe SQLite wrapper using parameterized queries."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT NOT NULL DEFAULT '',
                    company_or_org TEXT NOT NULL DEFAULT '',
                    interest_area TEXT NOT NULL,
                    message TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'web_form',
                    lead_score INTEGER NOT NULL DEFAULT 50,
                    priority TEXT NOT NULL DEFAULT 'Medium',
                    status TEXT NOT NULL DEFAULT 'new',
                    ai_summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provider_mode TEXT NOT NULL DEFAULT '',
                    intent TEXT NOT NULL DEFAULT '',
                    matched_topics TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_chat_session
                ON chat_messages (session_id, id);

                CREATE TABLE IF NOT EXISTS automation_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow_name TEXT NOT NULL,
                    trigger_type TEXT NOT NULL,
                    reference_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    delivery_channel TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    error_message TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_lead(self, lead_data: dict[str, Any]) -> dict[str, Any]:
        """Insert a new lead and return the stored record."""
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO leads (
                    full_name, email, phone, company_or_org, interest_area,
                    message, source, lead_score, priority, status, ai_summary,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead_data["full_name"],
                    lead_data["email"],
                    lead_data.get("phone", ""),
                    lead_data.get("company_or_org", ""),
                    lead_data["interest_area"],
                    lead_data["message"],
                    lead_data.get("source", "web_form"),
                    int(lead_data.get("lead_score", 50)),
                    lead_data.get("priority", "Medium"),
                    lead_data.get("status", "new"),
                    lead_data.get("ai_summary", ""),
                    now,
                    now,
                ),
            )
            lead_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict(row)

    def list_leads(
        self,
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query leads with optional filtering and text search."""
        query = "SELECT * FROM leads WHERE 1=1"
        params: list[Any] = []
        if status:
            query += " AND status = ?"
            params.append(status)
        if priority:
            query += " AND priority = ?"
            params.append(priority)
        if search:
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            like_term = f"%{escaped}%"
            query += (
                " AND (full_name LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\'"
                " OR company_or_org LIKE ? ESCAPE '\\' OR message LIKE ? ESCAPE '\\')"
            )
            params.extend([like_term, like_term, like_term, like_term])
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def update_lead_status(self, lead_id: int, status: str) -> dict[str, Any] | None:
        """Update a lead's workflow status and return the updated row."""
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE leads SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, lead_id),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict(row) if row else None

    def export_leads_csv(self) -> str:
        """Export all leads as RFC 4180 CSV text."""
        leads = self.list_leads(limit=1000)
        output = io.StringIO()
        fieldnames = [
            "id",
            "full_name",
            "email",
            "phone",
            "company_or_org",
            "interest_area",
            "priority",
            "lead_score",
            "status",
            "source",
            "message",
            "ai_summary",
            "created_at",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for lead in leads:
            writer.writerow(lead)
        return output.getvalue()

    def add_chat_message(
        self,
        session_id: str,
        role: str,
        content: str,
        provider_mode: str = "",
        intent: str = "",
        matched_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist a chat turn for context continuity and activity logging."""
        now = utc_now_iso()
        topics_json = json.dumps(matched_topics or [])
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO chat_messages (
                    session_id, role, content, provider_mode, intent, matched_topics, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, role, content, provider_mode, intent, topics_json, now),
            )
            msg_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (msg_id,)).fetchone()
        return dict(row)

    def get_chat_history(self, session_id: str, limit: int = 12) -> list[dict[str, Any]]:
        """Retrieve the most recent messages for a session in chronological order."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, provider_mode, intent, matched_topics, created_at
                FROM chat_messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        items = [dict(r) for r in reversed(rows)]
        for item in items:
            item["matched_topics"] = json.loads(item["matched_topics"] or "[]")
        return items

    def list_recent_chats(self, limit: int = 30) -> list[dict[str, Any]]:
        """Return recent assistant and user interactions for the admin activity view."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_messages ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = [dict(r) for r in rows]
        for item in items:
            item["matched_topics"] = json.loads(item["matched_topics"] or "[]")
        return items

    def log_automation_run(
        self,
        workflow_name: str,
        trigger_type: str,
        reference_id: str,
        status: str,
        delivery_channel: str,
        steps: list[dict[str, Any]],
        payload: dict[str, Any],
        error_message: str = "",
    ) -> dict[str, Any]:
        """Persist an automation execution trace."""
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO automation_runs (
                    workflow_name, trigger_type, reference_id, status,
                    delivery_channel, steps_json, payload_json, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workflow_name,
                    trigger_type,
                    reference_id,
                    status,
                    delivery_channel,
                    json.dumps(steps),
                    json.dumps(payload),
                    error_message,
                    now,
                ),
            )
            run_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM automation_runs WHERE id = ?", (run_id,)).fetchone()
        return self._deserialize_automation_row(row)

    def list_automation_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        """List recent automation execution records."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM automation_runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._deserialize_automation_row(r) for r in rows]

    @staticmethod
    def _deserialize_automation_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["steps"] = json.loads(item.pop("steps_json", "[]"))
        item["payload"] = json.loads(item.pop("payload_json", "{}"))
        return item

    def get_dashboard_metrics(self) -> dict[str, Any]:
        """Compute summary KPIs for the Admin Dashboard."""
        with self._connect() as conn:
            total_leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
            high_priority_leads = conn.execute(
                "SELECT COUNT(*) FROM leads WHERE priority = 'High'"
            ).fetchone()[0]
            new_leads = conn.execute(
                "SELECT COUNT(*) FROM leads WHERE status = 'new'"
            ).fetchone()[0]
            total_user_messages = conn.execute(
                "SELECT COUNT(*) FROM chat_messages WHERE role = 'user'"
            ).fetchone()[0]
            total_sessions = conn.execute(
                "SELECT COUNT(DISTINCT session_id) FROM chat_messages"
            ).fetchone()[0]
            total_automations = conn.execute(
                "SELECT COUNT(*) FROM automation_runs"
            ).fetchone()[0]
            completed_automations = conn.execute(
                "SELECT COUNT(*) FROM automation_runs WHERE status = 'completed'"
            ).fetchone()[0]

        success_rate = (
            round((completed_automations / total_automations) * 100, 1)
            if total_automations > 0
            else 100.0
        )
        return {
            "total_leads": total_leads,
            "high_priority_leads": high_priority_leads,
            "new_leads": new_leads,
            "total_user_messages": total_user_messages,
            "total_sessions": total_sessions,
            "total_automations": total_automations,
            "automation_success_rate": success_rate,
        }
