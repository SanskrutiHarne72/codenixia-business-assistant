# Codenixia AI-Powered Business Automation Assistant

An end-to-end **Streamlit** AI business assistant built for the **Codenixia AI / LLM / Automation Internship Program (Round-1 Practical Assessment)**. It integrates an AI/LLM-powered chatbot, validated lead capture form, SQLite persistence, multi-step workflow automation, an admin dashboard, and 1-click deployment for **Streamlit Community Cloud**.

## Features

- **AI Assistant / Chatbot (`app_pages/chat.py`):** Multi-turn conversational assistant grounded in `data/knowledge_base.json` with Google Gemini (`google-genai`) and OpenAI (`openai`) integration, plus a deterministic Knowledge-Base Fallback mode when no API key is configured or an upstream call fails.
- **Lead Capture System (`app_pages/lead_form.py`):** Validated `st.form` (`full_name`, `email`, `phone`, `company_or_org`, `interest_area`, `message`) with direct chat-to-lead handoff (`chat_handoff`) on high-intent queries.
- **Data Storage (`app/database.py`):** Parameterized SQLite database (`data/assistant.db`) storing `leads`, `chat_messages`, and `automation_runs`, plus RFC-4180 CSV download.
- **Automation Workflows (`app/services/automation.py`):**
  - `lead_intake_pipeline`: Lead scoring (`0–100`) and priority tiering (`High`/`Medium`/`Standard`) → AI qualification brief & acknowledgement email drafting → SQLite persistence → `.json`/`.eml` outbox generation (plus optional SMTP email and outgoing webhook dispatch) → step-by-step audit log.
  - `chat_intent_escalation`: High-intent detection (`pricing`, `enroll`, `demo`, etc.) → automated escalation log + Lead Form handoff CTA.
- **Admin Dashboard (`app_pages/admin_dashboard.py`):** Live KPI `st.metric` cards, searchable and filterable leads table (`st.dataframe`), inline status updates (`new`, `contacted`, `qualified`, `closed`), CSV download (`st.download_button`), expandable automation step logs, recent chat activity, and optional `ADMIN_PASSCODE` lock gate.

## Project Architecture

See [docs/architecture.md](docs/architecture.md) for the full Mermaid component and data-flow diagram.

## Technology Stack

- **Language:** Python 3.12+
- **App & UI Framework:** Streamlit (`streamlit >= 1.57.0`, multipage `st.navigation`)
- **Validation & Data:** Pydantic + `email-validator`, Pandas
- **AI / LLM:** Google Gemini API (`google-genai`), OpenAI API (`openai`), custom KB retriever (`app/services/knowledge_base.py`)
- **Database:** SQLite (`sqlite3`)
- **Testing:** Pytest + `streamlit.testing.v1.AppTest`
- **Hosting:** Streamlit Community Cloud

## Project Structure

```text
codenixia-business-assistant/
├── .streamlit/
│   └── config.toml                # Streamlit light/dark theme & spacing configuration
├── app/
│   ├── __init__.py
│   ├── config.py                  # Loads settings from .env / environment / st.secrets
│   ├── database.py                # SQLite schema, parameterized CRUD, CSV export
│   ├── models.py                  # Pydantic validation models
│   └── services/
│       ├── __init__.py
│       ├── automation.py          # Lead scoring, outbox/SMTP/webhook dispatch, audit logs
│       ├── knowledge_base.py      # Token/phrase retriever over business & course facts
│       ├── llm_service.py         # Gemini / OpenAI / Knowledge-Base fallback + intent classifier
│       └── runtime.py             # Cached Streamlit service container & session defaults
├── app_pages/
│   ├── admin_dashboard.py         # KPIs, lead filters, status updates, CSV export, logs
│   ├── chat.py                    # AI Assistant chat interface & high-intent handoff
│   └── lead_form.py               # Lead Capture form & real-time automation output
├── data/
│   └── knowledge_base.json        # Codenixia company, course, automation, & FAQ knowledge
├── docs/
│   └── architecture.md            # Project Architecture Diagram (Mermaid) & data flow
├── tests/
│   ├── __init__.py
│   └── test_app.py                # Backend logic & Streamlit AppTest suite
├── .env.example                   # Environment / Secrets template
├── .gitignore
├── requirements.txt
├── streamlit_app.py               # Main Streamlit multipage entrypoint
└── README.md
```

## Prerequisites

- **Python 3.11+** (tested on Python 3.14.3)
- **pip** and **venv**
- Optional: a Google Gemini API key (`GEMINI_API_KEY`) or OpenAI API key (`OPENAI_API_KEY`) for live LLM generation (runs in Knowledge-Base Fallback mode without one).

## Installation & Setup

### Windows (PowerShell)

```powershell
# 1. Clone and enter the repository
git clone https://github.com/SanskrutiHarne72/codenixia-business-assistant.git
cd codenixia-business-assistant

# 2. Create a virtual environment
python -m venv .venv

# 3. Install dependencies
.\.venv\Scripts\pip.exe install -r requirements.txt

# 4. Configure environment variables (optional for fallback mode)
Copy-Item .env.example .env
# Edit .env as needed (GEMINI_API_KEY, ADMIN_PASSCODE, SMTP_*, etc.)

# 5. Start the Streamlit app
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

### macOS / Linux

```bash
git clone https://github.com/SanskrutiHarne72/codenixia-business-assistant.git
cd codenixia-business-assistant
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/streamlit run streamlit_app.py
```

## Running Automated Tests

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m pytest -v
```

```bash
# macOS / Linux
.venv/bin/python -m pytest -v
```

## Usage Instructions

1. Open **`http://localhost:8501`** in your browser after starting Streamlit.
2. **AI Assistant:** Use starter suggestion pills or type a message in the chat input. High-intent questions (such as pricing, enrollment, or booking a demo) log an escalation event and reveal a **Submit lead details** handoff button. Use **New conversation** in the sidebar to start a fresh session.
3. **Lead Form:** Fill out your details and click **Submit & run automation** to trigger lead scoring, AI summary drafting, SQLite storage, and `.json`/`.eml` notification generation in `data/outbox/` (plus live SMTP/webhook if configured).
4. **Admin Dashboard:** Inspect KPIs, search and filter leads by status or priority, update lead statuses (`new` → `contacted` → `qualified` → `closed`), review expandable automation step logs and recent chats, and download `codenixia_leads.csv`.

## Environment Variables & Streamlit Secrets

These keys can be placed in local `.env` or in **Streamlit Community Cloud → App Settings → Secrets** (TOML format):

| Variable | Required | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | No | `auto` (default), `gemini`, `openai`, or `fallback`. |
| `GEMINI_API_KEY` | Optional | Google Gemini API key for live AI responses. |
| `GEMINI_MODEL` | No | Defaults to `gemini-2.5-flash`. |
| `OPENAI_API_KEY` | Optional | OpenAI API key if using OpenAI. |
| `OPENAI_MODEL` | No | Defaults to `gpt-4o-mini`. |
| `ADMIN_PASSCODE` | Optional | Protects Admin Dashboard with a passcode gate when set. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `NOTIFY_EMAIL` | Optional | Enables live email notifications on lead submission. |
| `AUTOMATION_WEBHOOK_URL` | Optional | Sends JSON lead event payloads to Slack/Discord/n8n/Make. |

## Deploying on Streamlit Community Cloud

1. Push this repository to GitHub (`.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `.venv/`, `data/assistant.db`, and `data/outbox/`).
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app** → select repository **`SanskrutiHarne72/codenixia-business-assistant`**, branch **`main`**, and main file path **`streamlit_app.py`**.
4. Open **Advanced settings → Secrets** and paste your optional keys in TOML format:
   ```toml
   LLM_PROVIDER = "auto"
   GEMINI_API_KEY = "your-valid-gemini-api-key"
   ADMIN_PASSCODE = "your-admin-passcode"
   ```
5. Click **Deploy** to get your live public `https://*.streamlit.app` link.
