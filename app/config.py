"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Centralized runtime settings with safe defaults."""

    app_name: str
    app_env: str
    port: int
    database_path: Path
    outbox_dir: Path
    knowledge_base_path: Path
    llm_provider: str
    gemini_api_key: str
    gemini_model: str
    openai_api_key: str
    openai_model: str
    admin_passcode: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_pass: str
    smtp_use_tls: bool
    notify_email: str
    automation_webhook_url: str

    @property
    def active_llm_provider(self) -> str:
        """Resolve which AI provider is active based on configuration and keys."""
        requested = self.llm_provider.strip().lower()
        if requested == "fallback":
            return "fallback"
        if requested == "gemini":
            return "gemini" if self.gemini_api_key else "fallback"
        if requested == "openai":
            return "openai" if self.openai_api_key else "fallback"
        # auto mode
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "fallback"

    @property
    def smtp_configured(self) -> bool:
        """Return True when SMTP delivery credentials are present."""
        return bool(self.smtp_host and self.smtp_user and self.smtp_pass and self.notify_email)


def _resolve_path(raw: str, default_rel: str) -> Path:
    candidate = Path(raw.strip()) if raw and raw.strip() else Path(default_rel)
    if candidate.is_absolute():
        return candidate
    return BASE_DIR / candidate


def get_settings() -> Settings:
    """Build Settings from current environment variables."""
    return Settings(
        app_name=os.getenv("APP_NAME", "Codenixia AI Business Automation Assistant"),
        app_env=os.getenv("APP_ENV", "development"),
        port=int(os.getenv("PORT", "8000")),
        database_path=_resolve_path(os.getenv("DATABASE_PATH", ""), "data/assistant.db"),
        outbox_dir=_resolve_path(os.getenv("OUTBOX_DIR", ""), "data/outbox"),
        knowledge_base_path=BASE_DIR / "data" / "knowledge_base.json",
        llm_provider=os.getenv("LLM_PROVIDER", "auto"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        admin_passcode=os.getenv("ADMIN_PASSCODE", "").strip(),
        smtp_host=os.getenv("SMTP_HOST", "").strip(),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_pass=os.getenv("SMTP_PASS", "").strip(),
        smtp_use_tls=os.getenv("SMTP_USE_TLS", "true").strip().lower() == "true",
        notify_email=os.getenv("NOTIFY_EMAIL", "").strip(),
        automation_webhook_url=os.getenv("AUTOMATION_WEBHOOK_URL", "").strip(),
    )
