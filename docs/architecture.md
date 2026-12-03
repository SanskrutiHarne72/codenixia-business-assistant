# Project Architecture Diagram — Codenixia AI Business Automation Assistant

## Component & Data Flow Diagram

```mermaid
flowchart TD
    User(["User / Visitor Browser"]) --> UI["Streamlit Multipage App (streamlit_app.py)<br/>AI Assistant • Lead Form • Admin Dashboard"]

    UI -->|"Pydantic Validation (app/models.py)"| Runtime["Shared Service Runtime<br/>(app/services/runtime.py)"]

    Runtime -->|"1. Retrieve Business & Course Facts"| KB["Knowledge Base Retriever<br/>(data/knowledge_base.json)"]
    Runtime -->|"2. Load / Save Session History"| DB[("SQLite Database<br/>leads • chat_messages • automation_runs")]

    Runtime -->|"3. Generate Grounded Reply"| LLM["AI / LLM Service<br/>Gemini API / OpenAI API / Safe KB Fallback"]
    LLM -->|"Response + Intent Metadata"| UI

    Runtime -->|"4a. High-Intent Chat Escalation"| Auto["Automation Engine<br/>(app/services/automation.py)"]
    Runtime -->|"4b. Lead Intake Pipeline"| Auto

    Auto -->|"Score & Classify Lead"| Auto
    Auto -->|"Draft Brief & Ack Email"| LLM
    Auto -->|"Persist Lead & Run Trace"| DB
    Auto -->|"Write .json & .eml"| Outbox["Local Outbox Artifacts<br/>(data/outbox/)"]
    Auto -.->|"If SMTP Configured"| SMTP["SMTP Email Notification"]
    Auto -.->|"If Webhook Configured"| Hook["External Webhook (Slack/n8n/Make)"]
```

## Data Movement Summary

1. **AI Assistant Flow (`app_pages/chat.py`)**:
   - The user submits a query via `st.chat_input` or starter `st.pills` suggestions.
   - `ChatRequest` validates the message; `KnowledgeBase.search()` retrieves top matching Codenixia articles from `data/knowledge_base.json`; `classify_intent()` determines operational intent (`greeting`, `domain_query`, `high_intent`, `help`, `unclear`, `general_or_unsupported`).
   - `LLMService` calls Google Gemini (or OpenAI) with grounded context + recent SQLite conversation history, or falls back transparently to Knowledge-Base mode when no key is set or an upstream call fails.
   - Both turns are saved in SQLite `chat_messages`. When `high_intent` is detected, `AutomationEngine.execute_chat_intent_escalation()` logs an automated escalation event and renders a **Submit lead details** handoff CTA.

2. **Lead Capture & Automation Flow (`app_pages/lead_form.py`)**:
   - `LeadCreateRequest` validates `full_name`, `email`, `phone`, `company_or_org`, `interest_area`, and `message`.
   - `AutomationEngine.execute_lead_intake_workflow()` executes 4 steps:
     1. **Lead Scoring (`0–100`) & Priority Tiering (`High` / `Medium` / `Standard`)**
     2. **AI Qualification Summary & Personalized Acknowledgement Drafting**
     3. **SQLite Persistence (`leads` table)**
     4. **Notification Dispatch** (always writes `.json` + `.eml` to `data/outbox/`, plus live SMTP email and/or outgoing Webhook when configured) and records the trace in `automation_runs`.

3. **Admin Dashboard Flow (`app_pages/admin_dashboard.py`)**:
   - Protected by optional `ADMIN_PASSCODE` (`st.secrets` or `.env`) using constant-time `secrets.compare_digest`.
   - Displays live KPIs, searchable/filterable leads (`st.dataframe`), inline status updates (`new` -> `contacted` -> `qualified` -> `closed`), CSV download (`st.download_button`), expandable automation step logs, and recent chat activity.
