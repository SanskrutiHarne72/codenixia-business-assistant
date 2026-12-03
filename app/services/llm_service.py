"""AI / LLM integration service with RAG context injection and safe fallback."""

import logging
import re
from typing import Any

from app.config import Settings
from app.services.knowledge_base import KnowledgeEntry

logger = logging.getLogger(__name__)

GREETING_PATTERN = re.compile(
    r"^(hi|hello|hey|namaste|greetings|good\s+(morning|afternoon|evening)|hola)\b",
    re.IGNORECASE,
)
HELP_PATTERN = re.compile(
    r"\b(help|what can you do|capabilities|options|menu|how do you work)\b",
    re.IGNORECASE,
)
HIGH_INTENT_PATTERN = re.compile(
    r"\b(price|pricing|cost|fee|fees|enroll|enrol|enrollment|apply|hire|quote|"
    r"consultation|demo|book|schedule|proposal|contact|join|register|start a project)\b",
    re.IGNORECASE,
)
FOLLOWUP_PATTERN = re.compile(
    r"\b(more|details|explain|elaborate|tell me more|how does it work|next step)\b",
    re.IGNORECASE,
)


def classify_intent(message: str, matched_entries: list[KnowledgeEntry]) -> str:
    """Classify the user's message into an operational intent category."""
    cleaned = message.strip()
    if len(cleaned) <= 2 or not re.search(r"[a-zA-Z0-9]", cleaned):
        return "unclear"
    if HIGH_INTENT_PATTERN.search(cleaned):
        return "high_intent"
    if HELP_PATTERN.search(cleaned):
        return "help"
    if matched_entries:
        return "domain_query"
    if GREETING_PATTERN.search(cleaned) and len(cleaned.split()) <= 5:
        return "greeting"
    if FOLLOWUP_PATTERN.search(cleaned):
        return "followup"
    return "general_or_unsupported"


class LLMService:
    """Handles chat response generation and lead summary drafting."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def generate_chat_reply(
        self,
        message: str,
        history: list[dict[str, Any]],
        kb_entries: list[KnowledgeEntry],
        intent: str,
    ) -> tuple[str, str]:
        """Generate an assistant reply and return (reply_text, provider_mode)."""
        provider = self.settings.active_llm_provider

        if provider == "gemini":
            try:
                reply = self._call_gemini(message, history, kb_entries)
                return reply, f"gemini ({self.settings.gemini_model})"
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gemini API call failed (%s); falling back safely.", type(exc).__name__)
                return self._fallback_reply(message, history, kb_entries, intent), "fallback (gemini_unavailable)"

        if provider == "openai":
            try:
                reply = self._call_openai(message, history, kb_entries)
                return reply, f"openai ({self.settings.openai_model})"
            except Exception as exc:  # noqa: BLE001
                logger.warning("OpenAI API call failed (%s); falling back safely.", type(exc).__name__)
                return self._fallback_reply(message, history, kb_entries, intent), "fallback (openai_unavailable)"

        return self._fallback_reply(message, history, kb_entries, intent), "knowledge_base_fallback"

    def _build_system_prompt(self, kb_entries: list[KnowledgeEntry]) -> str:
        context_blocks = [
            f"[{entry.category} - {entry.title}]\n{entry.content}"
            for entry in kb_entries
        ]
        context_text = "\n\n".join(context_blocks) if context_blocks else (
            "No specific knowledge-base entry matched; rely strictly on general Codenixia scope: "
            "AI/LLM/Automation internship program, custom AI chatbots, and business workflow automation."
        )
        return (
            "You are the Codenixia AI Business & Automation Assistant.\n"
            "Your role is to answer questions about Codenixia's business automation services, "
            "custom AI chatbots, and the AI / LLM / Automation Internship Program.\n"
            "Rules:\n"
            "1. Be clear, helpful, accurate, and concise (2-5 sentences unless asked for details).\n"
            "2. Ground answers in the Verified Context below. Never invent exact pricing numbers, "
            "guarantees, or unverified claims.\n"
            "3. If a question is outside Codenixia's business/course domain, politely explain what you "
            "can assist with and invite the user to use the Lead Capture Form for specialized requests.\n"
            "4. For enrollment, quotes, or demos, encourage the user to submit the Lead Capture Form.\n\n"
            f"Verified Context:\n{context_text}"
        )

    def _call_gemini(
        self,
        message: str,
        history: list[dict[str, Any]],
        kb_entries: list[KnowledgeEntry],
    ) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self.settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=15000),
        )
        system_prompt = self._build_system_prompt(kb_entries)

        transcript_lines = []
        for turn in history[-8:]:
            speaker = "User" if turn["role"] == "user" else "Assistant"
            transcript_lines.append(f"{speaker}: {turn['content']}")
        transcript_lines.append(f"User: {message}")
        prompt = "\n".join(transcript_lines)

        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.3,
                max_output_tokens=450,
            ),
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Empty response returned by Gemini API.")
        return text

    def _call_openai(
        self,
        message: str,
        history: list[dict[str, Any]],
        kb_entries: list[KnowledgeEntry],
    ) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key, timeout=15.0)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": self._build_system_prompt(kb_entries)}
        ]
        for turn in history[-8:]:
            role = "user" if turn["role"] == "user" else "assistant"
            messages.append({"role": role, "content": turn["content"]})
        messages.append({"role": "user", "content": message})

        response = client.chat.completions.create(
            model=self.settings.openai_model,
            messages=messages,
            temperature=0.3,
            max_tokens=450,
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise RuntimeError("Empty response returned by OpenAI API.")
        return text

    def _fallback_reply(
        self,
        message: str,
        history: list[dict[str, Any]],
        kb_entries: list[KnowledgeEntry],
        intent: str,
    ) -> str:
        if intent == "greeting":
            return (
                "Hello! I am the Codenixia AI Business & Automation Assistant. "
                "I can help you explore our AI / LLM / Automation Internship Program, "
                "custom chatbot development, business workflow automation, or help you submit an inquiry. "
                "What would you like to know today?"
            )

        if intent == "help":
            return (
                "Here is how I can assist you:\n"
                "- **Internship & Courses:** Learn about the Codenixia AI / LLM / Automation Internship Program.\n"
                "- **Business Automation:** Explore lead workflows, email/webhook integrations, and CRM automation.\n"
                "- **Custom AI Chatbots:** Understand how we build RAG-powered assistants.\n"
                "- **Lead & Consultation:** Share your details in the Lead Form tab for a personalized follow-up."
            )

        if intent == "unclear":
            return (
                "I didn't quite catch your question. Could you share a few more words about what "
                "you're looking for—such as our internship program, business automation services, "
                "custom AI chatbots, or booking a consultation?"
            )

        if kb_entries:
            primary = kb_entries[0]
            parts = [f"**{primary.title}**: {primary.content}"]
            if len(kb_entries) > 1:
                secondary = kb_entries[1]
                parts.append(f"Related info — **{secondary.title}**: {secondary.content}")
            if intent == "high_intent":
                parts.append(
                    "If you'd like us to follow up with exact cohort dates, pricing, or a project proposal, "
                    "click **Submit Lead Details** below to open the Lead Form."
                )
            return "\n\n".join(parts)

        if intent == "followup" and history:
            last_assistant = next(
                (item["content"] for item in reversed(history) if item["role"] == "assistant"),
                "",
            )
            if last_assistant:
                return (
                    "To expand on our previous topic: Codenixia combines Python backends, LLM APIs, "
                    "structured data storage, and automated notifications so every user inquiry turns into "
                    "an actionable workflow. Feel free to ask a specific question or submit your details "
                    "via the Lead Form for a tailored walkthrough."
                )

        if intent == "high_intent":
            return (
                "I'd be glad to connect you with the Codenixia team regarding enrollment, pricing, or a custom "
                "automation project. Please use the **Lead Form** (or click **Submit Lead Details** below) "
                "so our automated workflow can log your request and schedule a follow-up."
            )

        return (
            "I specialize in Codenixia's AI / LLM / Automation Internship Program, business workflow automation, "
            "and custom AI chatbot solutions, so I may not have verified information on that outside topic. "
            "You can ask me about our programs, architecture, or services—or submit your question through the "
            "Lead Form for our team to review."
        )

    def draft_lead_brief_and_reply(self, lead_data: dict[str, Any], priority: str, score: int) -> dict[str, str]:
        """Generate an admin qualification summary and personalized lead acknowledgement."""
        fallback_summary = (
            f"{priority} priority ({score}/100) {lead_data['interest_area']} inquiry from "
            f"{lead_data['full_name']}"
            + (f" ({lead_data['company_or_org']})" if lead_data.get("company_or_org") else "")
            + "."
        )
        fallback_subject = f"Thank you for contacting Codenixia — {lead_data['interest_area']}"
        fallback_body = (
            f"Hi {lead_data['full_name']},\n\n"
            f"Thank you for reaching out to Codenixia regarding {lead_data['interest_area']}. "
            "Our automated assistant has logged your request and notified our team.\n\n"
            f"Summary of your inquiry:\n\"{lead_data['message'][:240]}\"\n\n"
            "We will follow up with you shortly.\n\n"
            "Best regards,\nCodenixia AI & Automation Team\nwww.codenixia.com"
        )

        provider = self.settings.active_llm_provider
        if provider == "fallback":
            return {
                "ai_summary": fallback_summary,
                "email_subject": fallback_subject,
                "email_body": fallback_body,
                "draft_mode": "knowledge_base_fallback",
            }

        prompt = (
            "Write two short outputs for a newly captured business/internship lead:\n"
            "1) A 1-sentence internal admin qualification summary.\n"
            "2) A concise, warm 3-sentence acknowledgement email body (no subject line).\n"
            f"Lead Name: {lead_data['full_name']}\n"
            f"Organization: {lead_data.get('company_or_org') or 'Not specified'}\n"
            f"Interest Area: {lead_data['interest_area']}\n"
            f"Priority: {priority} (Score {score}/100)\n"
            f"Message: {lead_data['message']}\n\n"
            "Format strictly as:\nSUMMARY: <text>\nEMAIL:\n<text>"
        )

        try:
            if provider == "gemini":
                from google import genai
                from google.genai import types
                client = genai.Client(
                    api_key=self.settings.gemini_api_key,
                    http_options=types.HttpOptions(timeout=15000),
                )
                resp = client.models.generate_content(
                    model=self.settings.gemini_model,
                    contents=prompt,
                )
                raw = (resp.text or "").strip()
            else:
                from openai import OpenAI
                client = OpenAI(api_key=self.settings.openai_api_key, timeout=15.0)
                resp = client.chat.completions.create(
                    model=self.settings.openai_model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=280,
                )
                raw = (resp.choices[0].message.content or "").strip()

            summary_match = re.search(
                r"\*{0,2}SUMMARY:\*{0,2}\s*(.+?)\n+\*{0,2}EMAIL:\*{0,2}\s*(.+)",
                raw,
                re.DOTALL | re.IGNORECASE,
            )
            if summary_match:
                return {
                    "ai_summary": summary_match.group(1).strip(),
                    "email_subject": fallback_subject,
                    "email_body": summary_match.group(2).strip(),
                    "draft_mode": provider,
                }
            logger.warning("LLM lead draft did not match expected format; using template fallback.")
            draft_mode = f"fallback ({provider}_format_mismatch)"
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM lead drafting failed (%s); using template fallback.", type(exc).__name__)
            draft_mode = f"fallback ({provider}_unavailable)"

        return {
            "ai_summary": fallback_summary,
            "email_subject": fallback_subject,
            "email_body": fallback_body,
            "draft_mode": draft_mode,
        }
