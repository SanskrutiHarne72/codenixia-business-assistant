# Project Architecture Diagram — Codenixia AI Business Automation Assistant

## Component & Data Flow Diagram

```mermaid
flowchart TD
    User(["User / Visitor Browser"]) --> UI["Web UI (HTML / CSS / JS)<br/>AI Chat • Lead Form • Admin Dashboard"]

    UI -->|"POST /api/chat"| API["FastAPI Backend (app/main.py)"]
    UI -->|"POST /api/leads"| API
    UI -->|"GET /api/dashboard & PATCH /api/leads/{id}"| API

    API -->|"1. Search Business & Course Facts"| KB["Knowledge Base Retriever<br/>(data/knowledge_base.json)"]
    API -->|"2. Load / Save Session History"| DB[("SQLite Database<br/>leads • chat_messages • automation_runs")]

    API -->|"3. Generate Grounded Reply"| LLM["AI / LLM Service<br/>Gemini API / OpenAI API / Safe KB Fallback"]
    LLM -->|"Response + Intent Metadata"| API

    API -->|"4a. High-Intent Chat Escalation"| Auto["Automation Engine<br/>(app/services/automation.py)"]
    API -->|"4b. Lead Intake Pipeline"| Auto

    Auto -->|"Score & Classify Lead"| Auto
    Auto -->|"Draft Brief & Ack Email"| LLM
    Auto -->|"Persist Lead & Run Trace"| DB
    Auto -->|"Write .json & .eml"| Outbox["Local Outbox Artifacts<br/>(data/outbox/)"]
    Auto -.->|"If SMTP Configured"| SMTP["SMTP Email Notification"]
    Auto -.->|"If Webhook Configured"| Hook["External Webhook (Slack/n8n/Make)"]
```

## Data Movement Summary

1. **Chatbot Flow (`POST /api/chat`)**:
   - The browser sends `session_id` and `message`.
   - FastAPI retrieves conversation history from SQLite (`chat_messages`), searches `KnowledgeBase` for relevant Codenixia topics, and classifies the user's intent (`greeting`, `domain_query`, `high_intent`, `help`, `unclear`, `general_or_unsupported`).
   - `LLMService` invokes Google Gemini (or OpenAI) with grounded context, or gracefully falls back to Knowledge-Base mode if no API key is configured or an upstream call fails.
   - Both user and assistant turns are persisted in SQLite. If `high_intent` is detected (e.g., pricing, enrollment, demo), `AutomationEngine` logs a `chat_intent_escalation` run and activates the Lead Capture CTA in the UI.

2. **Lead Capture & Automation Flow (`POST /api/leads`)**:
   - Pydantic validates `full_name`, `email`, `phone`, `company_or_org`, `interest_area`, and `message`.
   - `AutomationEngine` executes the 4-step `lead_intake_pipeline`:
     1. **Lead Scoring (`0–100`) & Priority Tiering (`High` / `Medium` / `Standard`)**
     2. **AI Qualification Summary & Personalized Acknowledgement Drafting**
     3. **SQLite Persistence (`leads` table)**
     4. **Notification Dispatch** (always writes `.json` + `.eml` to `data/outbox/`, plus live SMTP email and/or outgoing Webhook when configured) and records the complete trace in `automation_runs`.

3. **Admin Dashboard Flow (`GET /api/dashboard`, `PATCH /api/leads/{id}`, `GET /api/leads/export`)**:
   - Protected by optional `X-Admin-Passcode` header when `ADMIN_PASSCODE` is set.
   - Aggregates live KPIs, supports searching/filtering leads, updating lead workflow status (`new` -> `contacted` -> `qualified` -> `closed`), exporting CSV, and inspecting real-time automation execution logs and chat activity.
