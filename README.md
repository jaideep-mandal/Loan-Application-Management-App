# POC-01 Loan Application Management

A five-phase AI-readiness POC on synthetic loan data: a FastAPI/SQLite CRUD backend, a Gemini RAG chatbot,
a tool-using agent, an MCP server with a chat UI, and a LangGraph multi-agent underwriting pipeline.
The main frontend is React ([frontend/](frontend)); each AI phase also has a Streamlit UI.

| Phase | Package | What it is | UI port |
|-------|---------|------------|---------|
| 1 | [backend/](backend), [frontend/](frontend) | REST API, JWT auth, SQLite, structured logs, OpenTelemetry; React UI (3000) and Streamlit CRUD | 8501 |
| 2 | [rag/](rag) | Gemini + ChromaDB chatbot over the user manual, with an offline mode | 8502 |
| 3 | [agent/](agent) | Tool-calling agent: live API data + policy search + summarizer | 8503 |
| 4 | [mcp_server/](mcp_server) | FastMCP server (6 tools), MCP client, session-based chat UI | 8504 |
| 5 | [multi_agent/](multi_agent) | LangGraph: data collector → risk → compliance → decision | 8505 |

Every AI phase works **without API keys** (offline/rule-based mode) and switches to Gemini when `GOOGLE_API_KEY` is set.

## Quick start

```bash
make install            # venv, dependencies, and .env from .env.example
make seed               # optional: demo officer and applications for a showcase
make dev                # one command: API :8000 + React :3000 + AI chat :8504, prints the app link
make test               # test suite
make lint               # ruff
```

To run services separately: `make backend` (API, docs at `/docs`), `make react` (React UI, needs Node 18+),
`make ui` (Phase 1 Streamlit UI), `make rag | agent | chat | multi` (Phase 2–5 UIs), `make mcp` (standalone MCP server).

Without `make`: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && cp .env.example .env`.
Then set `JWT_SECRET_KEY` in `.env` (`python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`).
If Streamlit asks for an email on first run, press Enter.

Phases 3–5 log in to the API with `AGENT_EMAIL` / `AGENT_PASSWORD` from `.env`, so register that user first
(it needs a `loan_officer`, `manager` or `admin` role to change application status).

## Adding your API keys

1. Edit `.env`:
   ```
   GOOGLE_API_KEY=...            # https://aistudio.google.com/apikey
   LANGCHAIN_API_KEY=...         # https://smith.langchain.com (optional, for traces)
   LANGCHAIN_TRACING_V2=true
   ```
2. Start the backend, then run `make check` (`python scripts/check_setup.py`). It checks the backend login, a real Gemini
   chat call, a real embedding call, the RAG knowledge base, and the LangSmith key. If Google has retired a model,
   change `GEMINI_MODEL` / `EMBEDDING_MODEL` and rerun.
3. Restart the Streamlit apps; the offline banners disappear and Gemini is used. The RAG knowledge base is built
   automatically on first use when `chroma_db/` is empty (after changing `EMBEDDING_MODEL`, delete `chroma_db/`).
4. Run the live tests (they skip without keys): `pytest tests -v -rs`.

LangSmith projects: `AI-Readiness-POC-01-P2` … `-P5` (override with `LANGCHAIN_PROJECT_P3`/`P4`/`P5`).

## Configuration

All settings come from `.env` (see [.env.example](.env.example)):

- `DATABASE_URL` defaults to `{project_root}/loan_app.db` (absolute, so there is one database regardless of working
  directory). Any SQLAlchemy URL works.
- `API_BASE_URL`, `JWT_SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `LOG_LEVEL`.
- `GEMINI_MODEL`, `EMBEDDING_MODEL`: configurable because the spec's models (`gemini-2.0-flash`, `text-embedding-004`) are retired.

## Phase notes

**Phase 1.** Endpoints under `/api/v1` (auth, applicants, applications, status, documents, dashboard). Documents are
metadata only. Status moves forward only: submitted → under_review → approved/rejected → disbursed. Registration creates
`loan_officer` accounts; replace with controlled role provisioning before any real deployment.

**React frontend ("LoanDesk").** Vite + React Router + Axios, in `frontend/`, with a sidebar shell, light/dark theme (follows the OS, toggle persisted), Inter font and Lucide icons: split-screen login/register (JWT in localStorage, role read from the token), application list with status tabs, search and loan-type filter, submission form with loan-type cards, live EMI estimate and client/server validation, detail page with a progress stepper, documents and status timeline (staff can update status), toast feedback, and a KPI dashboard with a status donut. Responsive down to mobile. `VITE_API_BASE_URL` in `frontend/.env` points at the API. Restarting the API signs everyone out: each start gets a new boot ID that is stamped into tokens, and the app checks its stored token with `GET /api/v1/auth/me` on every load, so any page goes to the login screen after a restart. The AI chat phases remain in Streamlit.

**Phase 2.** `python -m rag.ingest` rebuilds the vector store. Offline mode serves saved FAQ answers plus live figures
from the database; type-ahead suggestions and a closed-prompt chooser work online and offline.

**Phase 3.** Five tools (application details, list, dashboard, applicant, policy search); tool output over 2000 characters
is summarized. Uses `langchain.agents.create_agent` (`AgentExecutor` no longer exists in LangChain 1.x).

**Phase 4.** Tools: `submit_loan_application`, `get_application_details`, `update_application_status`,
`list_applications_by_filter`, `get_dashboard_summary`, `upload_document_metadata`. Run standalone with
`python -m mcp_server.mcp_app` (stdio) or `MCP_TRANSPORT=http` (port `MCP_PORT`); point the chat at it with
`MCP_SERVER_URL`. Offline, submissions and status changes require a yes/no confirmation.
Chats are kept for as long as the chat server runs, so switching to the React UI and back resumes the same
conversation (the URL carries `?s=<id>`). Each chat is named from its first message, like Copilot Chat; the sidebar
lists them, with *New chat*, rename and delete. Stopping the project clears them.
The chat needs a LoanDesk sign-in: opening it signed out redirects to the LoanDesk login, which returns to the chat
afterwards. The token is swapped for a server-side ticket, so the chat URL carries only `?a=<ticket>`. Each user sees
only their own chats. *Back to LoanDesk* opens in the same tab, and *Sign out* in the chat also signs out of LoanDesk.
As you type, the sidebar's *Quick actions* turn into *Suggested prompts*: the closest saved prompts to what you have
typed (a bare number such as `12` offers the actions for application 12). Click one to send it.
These prompts come from a prompt library (`mcp_server/prompt_library.py`). A picked or exactly typed library prompt
is answered **without calling Gemini**: policy questions use saved answers from the user manual, data questions
(counts, totals, approval rate, largest/most recent/longest-waiting applications) use the MCP tools, and data changes
(start review, approve, reject, submit, attach) ask for a yes/no confirmation. Only the AI prompts (risk assessment,
rejection note, comparisons, pipeline concerns) and free-form questions go to Gemini; library answers are kept in the
conversation so Gemini can follow up on them. The log event `chat_library_answer` marks each answer from the library.

**Phase 5.** Calculations (EMI at 12% p.a., DTI, risk score) and decision rules are deterministic; Gemini only writes the
risk summary and reasoning. APPROVE needs compliance, score ≥ 60 and an affordable EMI; REJECT is for score < 40 or an
over-limit amount; otherwise REQUEST_MORE_INFO. The evaluation is read-only. Age is assumed eligible (no date of birth is
stored). CLI: `python -m multi_agent.main 1`.

## Observability

JSON logs (structlog) carry `poc_id`, `phase`, `associate_id`, `request_id` and, for chat, `session_id`. OpenTelemetry
spans are named per phase (`rag.*`, `agent.*`, `mcp.tool_invoke`, `chat.message`, `graph.execute`, `supervisor.route`).
Set `OTEL_CONSOLE_EXPORTER=true` to print spans.

## Testing

```bash
make test                  # everything runnable without keys
pytest tests/phase3 -v     # per phase: tests/phase2 … tests/phase5
```

API-dependent tests skip when the backend is not running; live Gemini/LangSmith tests skip without keys.

## Project layout

```
backend/       Phase 1 FastAPI app (app/) and Streamlit CRUD UI
frontend/      React "LoanDesk" UI
rag/           Phase 2 RAG chatbot and the user manual it answers from
agent/         Phase 3 tool-calling agent
mcp_server/    Phase 4 MCP server, client, prompt library and chat UI
multi_agent/   Phase 5 LangGraph underwriting pipeline
scripts/       dev launcher, demo seeding, setup check
tests/         test_unit, test_api, test_db (Phase 1) and phase2 … phase5; shared fixtures in conftest.py
docs/          plan.md, the original master plan
```
