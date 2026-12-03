"""Streamlit entrypoint for the Codenixia AI-Powered Business Automation Assistant."""

import uuid

import streamlit as st

from app.services.runtime import ensure_session_defaults, get_services

st.set_page_config(page_icon=":material/smart_toy:", layout="wide")

ensure_session_defaults()
services = get_services()

chat_page = st.Page(
    "app_pages/chat.py",
    title="AI Assistant",
    icon=":material/smart_toy:",
    default=True,
)
lead_page = st.Page(
    "app_pages/lead_form.py",
    title="Lead Form",
    icon=":material/assignment:",
)
admin_page = st.Page(
    "app_pages/admin_dashboard.py",
    title="Admin Dashboard",
    icon=":material/dashboard:",
)

pg = st.navigation([chat_page, lead_page, admin_page])

with st.sidebar:
    st.markdown("**Codenixia Assistant**")
    st.caption("AI Chatbot • Lead Capture • Automation")

    last_mode = st.session_state.get("last_provider_mode")
    configured_mode = services.settings.active_llm_provider
    if last_mode and last_mode.startswith("fallback ("):
        st.badge("KB fallback (LLM unavailable)", color="orange", icon=":material/warning:")
    elif configured_mode == "fallback":
        st.badge("KB fallback mode", color="orange", icon=":material/menu_book:")
    else:
        st.badge(f"AI ready: {configured_mode.upper()}", color="green", icon=":material/check_circle:")

    st.caption(f"Session: `{st.session_state.chat_session_id}`")

    if st.button("New conversation", icon=":material/edit_square:", width="stretch"):
        st.session_state.chat_session_id = f"sess_{uuid.uuid4().hex[:10]}"
        st.session_state.last_provider_mode = None
        st.rerun()

pg.run()
