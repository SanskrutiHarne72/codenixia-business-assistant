"""Application configuration loaded from environment variables or Streamlit secrets."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)


def _read_setting(key: str, default: str = "") -> str:
    """Read a config value from environment variables first, then st.secrets if available."""
    env_val = os.getenv(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()
    try:
        import streamlit as st

        if key in st.secrets:
            secret_val = st.secrets[key]
            return str(secret_val).strip()
    except Exception:  # noqa: BLE001
        pass
    return default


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
    """Build Settings from current environment variables or Streamlit secrets."""
    return Settings(
        app_name=_read_setting("APP_NAME", "Codenixia AI Business Automation Assistant"),
        app_env=_read_setting("APP_ENV", "development"),
        port=int(_read_setting("PORT", "8501")),
        database_path=_resolve_path(_read_setting("DATABASE_PATH", ""), "data/assistant.db"),
        outbox_dir=_resolve_path(_read_setting("OUTBOX_DIR", ""), "data/outbox"),
        knowledge_base_path=BASE_DIR / "data" / "knowledge_base.json",
        llm_provider=_read_setting("LLM_PROVIDER", "auto"),
        gemini_api_key=_read_setting("GEMINI_API_KEY", ""),
        gemini_model=_read_setting("GEMINI_MODEL", "gemini-2.5-flash"),
        openai_api_key=_read_setting("OPENAI_API_KEY", ""),
        openai_model=_read_setting("OPENAI_MODEL", "gpt-4o-mini"),
        admin_passcode=_read_setting("ADMIN_PASSCODE", ""),
        smtp_host=_read_setting("SMTP_HOST", ""),
        smtp_port=int(_read_setting("SMTP_PORT", "587")),
        smtp_user=_read_setting("SMTP_USER", ""),
        smtp_pass=_read_setting("SMTP_PASS", ""),
        smtp_use_tls=_read_setting("SMTP_USE_TLS", "true").lower() == "true",
        notify_email=_read_setting("NOTIFY_EMAIL", ""),
        automation_webhook_url=_read_setting("AUTOMATION_WEBHOOK_URL", ""),
    )
