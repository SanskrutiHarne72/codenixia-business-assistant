# Codenixia AI-Powered Business Automation Assistant

An end-to-end AI business assistant built for the **Codenixia AI / LLM / Automation Internship Program (Round-1 Practical Assessment)**. It integrates an AI/LLM-powered chatbot, validated lead capture form, SQLite persistence, multi-step workflow automation, an admin dashboard, and deployment-ready container/cloud configurations.

## Features

- **AI Assistant / Chatbot:** Multi-turn conversational assistant grounded in `data/knowledge_base.json` with Google Gemini (`google-genai`) and OpenAI (`openai`) integration, plus a deterministic Knowledge-Base Fallback mode when no API key is configured or an upstream call is unavailable.
- **Lead Capture System:** Validated Lead Form (`full_name`, `email`, `phone`, `company_or_org`, `interest_area`, `message`) with one-click chat-to-lead handoff (`chat_handoff`) on high-intent queries.
- **Data Storage:** Parameterized SQLite database (`data/assistant.db`) storing `leads`, `chat_messages`, and `automation_runs`, plus RFC-4180 CSV export (`GET /api/leads/export`).
- **Automation Workflows:**
  - `lead_intake_pipeline`: Lead scoring (`0–100`) and priority tiering (`High`/`Medium`/`Standard`) → AI qualification brief & acknowledgement email drafting → SQLite persistence → `.json`/`.eml` outbox generation (plus optional SMTP email and outgoing webhook dispatch) → step-by-step audit log.
  - `chat_intent_escalation`: High-intent detection (`pricing`, `enroll`, `demo`, etc.) → automated escalation log + Lead Capture CTA.
- **Admin Dashboard:** Live KPI cards, searchable and filterable leads table (status, priority, keyword search), inline status updates (`new`, `contacted`, `qualified`, `closed`), CSV export, expandable automation step logs, recent chat activity, and optional `X-Admin-Passcode` protection.
- **Deployment Ready:** Includes `Dockerfile`, `render.yaml`, `GET /api/health`, and interactive OpenAPI docs at `/docs`.

## Project Architecture

See [docs/architecture.md](docs/architecture.md) for the full Mermaid component and data-flow diagram.

## Technology Stack

- **Language:** Python 3.12+
- **Backend Framework:** FastAPI + Uvicorn + Pydantic
- **Frontend:** Responsive HTML5, CSS3, Vanilla JavaScript (served by FastAPI)
- **AI / LLM:** Google Gemini API (`google-genai`), OpenAI API (`openai`), custom KB retriever (`app/services/knowledge_base.py`)
- **Database:** SQLite (`sqlite3`)
- **Testing:** Pytest + FastAPI `TestClient` (`httpx`)
- **Deployment:** Docker (`Dockerfile`), Render (`render.yaml`)

## Project Structure

```text
codenixia-business-assistant/
├── app/
│   ├── __init__.py
│   ├── config.py                  # Environment configuration & provider resolution
│   ├── database.py                # SQLite schema, parameterized CRUD, CSV export
│   ├── main.py                    # FastAPI app, routes, security headers, middleware
│   ├── models.py                  # Pydantic validation models
│   └── services/
│       ├── __init__.py
│       ├── automation.py          # Lead scoring, outbox/SMTP/webhook dispatch, audit logs
│       ├── knowledge_base.py      # Token/phrase retriever over business & course facts
│       └── llm_service.py         # Gemini / OpenAI / Knowledge-Base fallback + intent classifier
├── data/
│   └── knowledge_base.json        # Codenixia company, course, automation, & FAQ knowledge
├── docs/
│   └── architecture.md            # Project Architecture Diagram (Mermaid) & data flow
├── static/
│   ├── app.js                     # Chat, Lead Form, and Admin Dashboard client logic
│   ├── index.html                 # Single-page multi-tab web interface
│   └── styles.css                 # Responsive styling
├── tests/
│   ├── __init__.py
│   └── test_app.py                # Automated API, workflow, security, & edge-case tests
├── .env.example                   # Environment variable template
├── .gitignore
├── Dockerfile
├── render.yaml
├── requirements.txt
└── README.md
```

## Prerequisites

- **Python 3.11+** (tested on Python 3.14.3)
- **pip** and **venv**
- Optional: a Google Gemini API key (`GEMINI_API_KEY`) or OpenAI API key (`OPENAI_API_KEY`) for live LLM generation (the app runs in Knowledge-Base Fallback mode without one).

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

# 4. Configure environment variables
Copy-Item .env.example .env
# Edit .env as needed (optional for fallback mode; required for live Gemini/OpenAI or SMTP)

# 5. Start the application
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

### macOS / Linux

```bash
git clone https://github.com/SanskrutiHarne72/codenixia-business-assistant.git
cd codenixia-business-assistant
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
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

1. Open **`http://127.0.0.1:8000`** in your browser (or **`http://127.0.0.1:8000/docs`** for interactive OpenAPI Swagger documentation).
2. **AI Assistant Tab:** Use the quick-prompt chips or type a question (`Enter` to send, `Shift+Enter` for a new line). High-intent questions (such as pricing, enrollment, or booking a demo) trigger an automated escalation log and display a **Submit Lead Details** button.
3. **Lead Form Tab:** Fill out your details and click **Submit & Run Automation** to trigger lead scoring, AI summary drafting, SQLite storage, and `.json`/`.eml` notification generation in `data/outbox/` (plus live SMTP/webhook if configured).
4. **Admin Dashboard Tab:** View live KPIs, search and filter leads by status or priority, update lead workflow status (`new` → `contacted` → `qualified` → `closed`), inspect automation execution step logs, and export leads via **Export CSV**.

## Environment Variables

| Variable | Required | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | No | `auto` (default), `gemini`, `openai`, or `fallback`. |
| `GEMINI_API_KEY` | Optional | Google Gemini API key for live AI responses. |
| `GEMINI_MODEL` | No | Defaults to `gemini-2.5-flash`. |
| `OPENAI_API_KEY` | Optional | OpenAI API key if using OpenAI. |
| `OPENAI_MODEL` | No | Defaults to `gpt-4o-mini`. |
| `ADMIN_PASSCODE` | Optional | Enables `X-Admin-Passcode` authentication on admin routes when set. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `NOTIFY_EMAIL` | Optional | Enables live email notifications on lead submission. |
| `AUTOMATION_WEBHOOK_URL` | Optional | Sends JSON lead event payloads to Slack/Discord/n8n/Make. |

## Cloud Deployment (Render / Docker)

1. Push this repository to GitHub (`.gitignore` excludes `.env`, `.venv/`, `data/assistant.db`, and `data/outbox/`).
2. On **Render**, create a **New Web Service** connected to your GitHub repo (`render.yaml` is already included), set `GEMINI_API_KEY` (and optional `ADMIN_PASSCODE`) in Environment Variables, and deploy.
3. Or build & run anywhere with Docker:
   ```bash
   docker build -t codenixia-assistant .
   docker run -p 8000:8000 --env-file .env codenixia-assistant
   ```
