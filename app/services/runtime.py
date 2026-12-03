"""Shared Streamlit runtime container for database, knowledge base, LLM, and automation."""

from dataclasses import dataclass
import uuid

import streamlit as st

from app.config import Settings, get_settings
from app.database import Database
from app.services.automation import AutomationEngine
from app.services.knowledge_base import KnowledgeBase
from app.services.llm_service import LLMService


@dataclass(frozen=True)
class AppServices:
    """Container holding initialized backend services."""

    settings: Settings
    db: Database
    kb: KnowledgeBase
    llm: LLMService
    automation: AutomationEngine


@st.cache_resource(max_entries=8)
def _build_cached_services(
    db_path_str: str,
    outbox_dir_str: str,
    llm_provider: str,
    has_gemini_key: bool,
    has_openai_key: bool,
    admin_passcode_set: bool,
) -> AppServices:
    # Parameters form the cache key so isolated test configs get fresh instances.
    _ = (db_path_str, outbox_dir_str, llm_provider, has_gemini_key, has_openai_key, admin_passcode_set)
    settings = get_settings()
    db = Database(settings.database_path)
    kb = KnowledgeBase(settings.knowledge_base_path)
    llm = LLMService(settings)
    automation = AutomationEngine(db=db, llm=llm, settings=settings)
    return AppServices(settings=settings, db=db, kb=kb, llm=llm, automation=automation)


def get_services() -> AppServices:
    """Return initialized services bound to current runtime configuration."""
    settings = get_settings()
    return _build_cached_services(
        str(settings.database_path),
        str(settings.outbox_dir),
        settings.llm_provider,
        bool(settings.gemini_api_key),
        bool(settings.openai_api_key),
        bool(settings.admin_passcode),
    )


def ensure_session_defaults() -> None:
    """Initialize shared Streamlit session state keys once per user session."""
    if "chat_session_id" not in st.session_state:
        st.session_state.chat_session_id = f"sess_{uuid.uuid4().hex[:10]}"
    st.session_state.setdefault("lead_source", "web_form")
    st.session_state.setdefault("last_lead_result", None)
    st.session_state.setdefault("admin_unlocked", False)
    st.session_state.setdefault("last_provider_mode", None)
