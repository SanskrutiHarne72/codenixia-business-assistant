"""AI Assistant Chatbot page."""

from pydantic import ValidationError
import streamlit as st

from app.models import ChatRequest
from app.services.llm_service import classify_intent
from app.services.runtime import ensure_session_defaults, get_services

SUGGESTIONS = {
    ":blue[:material/school:] Internship program": "Tell me about the Codenixia AI / LLM / Automation Internship Program.",
    ":green[:material/account_tree:] Business automation": "What business automation workflows can Codenixia build?",
    ":violet[:material/smart_toy:] Custom AI chatbots": "How do custom RAG chatbots work?",
    ":orange[:material/request_quote:] Pricing & enrollment": "What is the pricing and how do I enroll or book a demo?",
}

ensure_session_defaults()
services = get_services()
session_id = st.session_state.chat_session_id

with st.container(horizontal=True, vertical_alignment="center"):
    st.title("Codenixia AI Assistant", anchor=False)
    if st.button("Request follow-up", icon=":material/assignment:", type="secondary"):
        st.session_state.lead_source = "chat_handoff"
        st.switch_page("app_pages/lead_form.py")

st.caption(
    "Ask about Codenixia's AI / LLM / Automation Internship Program, custom chatbots, "
    "business workflow automation, or consultation requests."
)

history = services.db.get_chat_history(session_id, limit=50)

if not history:
    with st.chat_message("assistant", avatar=":material/smart_toy:"):
        st.markdown(
            "Welcome to **Codenixia**! Ask me about our AI / LLM / Automation Internship Program, "
            "business workflow automation, or custom AI chatbots."
        )
else:
    for msg in history:
        avatar = ":material/person:" if msg["role"] == "user" else ":material/smart_toy:"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                meta_parts = []
                if msg.get("provider_mode"):
                    meta_parts.append(f"Mode: {msg['provider_mode']}")
                topics = msg.get("matched_topics") or []
                if topics:
                    meta_parts.append(f"Topics: {', '.join(topics)}")
                if msg.get("intent") == "high_intent":
                    meta_parts.append("Automation: high-intent logged")
                if meta_parts:
                    st.caption(" | ".join(meta_parts))

prompt = st.chat_input(
    "Ask about Codenixia courses, automation workflows, or services...",
    submit_mode="disable",
    max_chars=2000,
    key="chat_prompt_input",
)

if not history:
    suggestions_slot = st.empty()
    picked = suggestions_slot.pills(
        "Try asking:",
        list(SUGGESTIONS.keys()),
        label_visibility="collapsed",
        key=f"suggestions_{session_id}",
    )
    if picked and not prompt:
        prompt = SUGGESTIONS[picked]
    if prompt:
        suggestions_slot.empty()

if prompt:
    try:
        validated = ChatRequest(session_id=session_id, message=prompt)
    except ValidationError as exc:
        st.warning(exc.errors()[0]["msg"])
        validated = None

    if validated is not None:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(validated.message)

        with st.chat_message("assistant", avatar=":material/smart_toy:"):
            with st.status(":shimmer[Thinking]", type="compact") as status:
                matched_entries = services.kb.search(validated.message, top_k=3)
                intent = classify_intent(validated.message, matched_entries)
                matched_topics = [entry.title for entry in matched_entries]
                reply, provider_mode = services.llm.generate_chat_reply(
                    message=validated.message,
                    history=history,
                    kb_entries=matched_entries,
                    intent=intent,
                )
                status.update(label=f"Responded ({provider_mode})", state="complete")

            st.session_state.last_provider_mode = provider_mode
            st.markdown(reply)

            services.db.add_chat_message(
                session_id=session_id,
                role="user",
                content=validated.message,
                intent=intent,
                matched_topics=matched_topics,
            )
            services.db.add_chat_message(
                session_id=session_id,
                role="assistant",
                content=reply,
                provider_mode=provider_mode,
                intent=intent,
                matched_topics=matched_topics,
            )

            if intent == "high_intent":
                services.automation.execute_chat_intent_escalation(
                    session_id=session_id,
                    user_message=validated.message,
                    intent=intent,
                )
        st.rerun()

# Show lead capture CTA whenever the latest assistant turn detected high intent
latest_is_high_intent = bool(history) and history[-1].get("intent") == "high_intent"
if latest_is_high_intent:
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown("**Ready for pricing, enrollment, or a custom proposal?**")
            if st.button("Submit lead details", type="primary", icon=":material/arrow_forward:"):
                st.session_state.lead_source = "chat_handoff"
                st.switch_page("app_pages/lead_form.py")
