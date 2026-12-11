# POC-01 Master Build Plan: Loan Application Management System

This master build plan is optimized for a **Streamlit-First, React-Later** execution strategy. This allows you to complete 100% of the backend, RAG, tool-calling agent, MCP server, and multi-agent LangGraph pipelines (and score up to **90% on Phase 1** immediately by passing all 18 backend/database tests) before dedicating time to React frontend setup.

My Inputs:
- Create a seperate python virtual environment for the project to manage dependencies
- Maintain a modern UI currently popular in this kind of projects for this project

---

## 🗺️ High-Level Phase Roadmap

| Phase | Core Objective | Key Technologies | Frontend Target | Test Suite & Pass Target |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 0** | Project Foundation & Shared Logging | Python 3.11+, virtualenv, `structlog`, `.env` | None | Setup Verification |
| **Phase 1** | Full-Stack CRUD API & Database | FastAPI, SQLAlchemy 2.0, SQLite | **Streamlit** (Secondary Frontend) | **20 Tests** (`phase1-test-spec.md`) <br> Target: **18/20 (90%)** |
| **Phase 2** | RAG-Based Loan Policy Chatbot | LangChain, ChromaDB, Gemini 2.0 Flash | **Streamlit** Chat UI | **20 Tests** (`phase2-test-spec.pdf`) <br> Target: **20/20 (100%)** |
| **Phase 3** | Context-Engineered Tool Agent | LangChain ReAct, 5 custom tools, API client | **Streamlit** Agent UI | **20 Tests** (`phase3-test-spec.pdf`) <br> Target: **20/20 (100%)** |
| **Phase 4** | MCP Server & Chat Interface | FastMCP (Port 8080), LangChain MCP client | **Streamlit** Conversational Chat UI | **25 Tests** (`phase4-test-spec.pdf`) <br> Target: **25/25 (100%)** |
| **Phase 5** | LangGraph Multi-Agent Evaluation | LangGraph, 4 Agents, StateGraph, Supervisor | **Streamlit** Multi-Agent UI | **25 Tests** (`phase5-test-spec.pdf`) <br> Target: **25/25 (100%)** |
| **Phase 6** | **React Frontend Inclusion** | React, Axios, React Router | **React** (Port 3000) (Primary Frontend) | Phase 1 UI Tests (`TC-01-P1-UI-01`, `02`) <br> Target: **20/20 (100%)** |

---

## Phase 0: Project Foundation & Environment Setup

### 0.1 Directory Layout
Create this exact folder structure so automated imports and pytest paths succeed:
```text
poc-01-loan-app/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entry point (load_dotenv() MUST be line 1)
│   │   ├── database.py              # SQLAlchemy engine, SessionLocal, Base
│   │   ├── models/                  # ORM Models (applicant, application, document, status_history, user)
│   │   ├── schemas/                 # Pydantic v2 input/output validation schemas
│   │   ├── routes/                  # 11 REST API endpoints
│   │   ├── services/                # Business logic, EMI calculator, status transition validator
│   │   └── utils/
│   │       └── logging_config.py    # configure_logging() with structlog JSONRenderer
│   └── streamlit_crud_app.py        # Phase 1 Streamlit Frontend (built first)
├── frontend/                        # Phase 6 React Frontend (added at the end)
├── rag/                             # Phase 2
│   ├── user_manual.md               # Official Loan Policy Manual (exact path required)
│   ├── ingest.py                    # Exposes ingest_manual(file_path="rag/user_manual.md")
│   ├── rag_chain.py                 # Exposes build_rag_chain(), answer_question()
│   └── chatbot.py                   # Streamlit RAG Chatbot UI
├── chroma_db/                       # Auto-created persistent vector store directory
├── agent/                           # Phase 3 (singular 'agent', NOT 'agents')
│   ├── tools.py                     # 5 @tool functions
│   ├── prompts.py                   # Exposes LOAN_AGENT_SYSTEM_PROMPT
│   ├── summarizer.py                # Exposes summarize_text() for outputs > 2000 chars
│   ├── agent.py                     # Exposes build_agent(), run_agent(query, executor)
│   └── agent_app.py                 # Streamlit UI for Phase 3 Agent
├── mcp_server/                      # Phase 4: FastMCP Server & Chat UI
│   ├── mcp_app.py                   # FastMCP server with 6 tools (runs on port 8080)
│   ├── mcp_client.py                # LangChain MCP client wrapper
│   └── chat_interface.py            # Exposes MCP_TOOLS, build_executor(), process_message()
├── multi_agent/                     # Phase 5: LangGraph Multi-Agent System
│   ├── state.py                     # Exposes LoanProcessingState(TypedDict)
│   ├── agents/
│   │   ├── data_collector.py        # Exposes data_collector(state)
│   │   ├── risk_assessor.py         # Exposes risk_assessor(state)
│   │   ├── compliance_checker.py    # Exposes compliance_checker(state)
│   │   └── decision_maker.py        # Exposes decision_maker(state)
│   └── graph.py                     # Exposes build_loan_evaluation_graph(), evaluate_loan_application()
├── tests/                           # Pytest suites
├── results/                         # JUnit XML test outputs (phase1-results.xml, etc.)
├── .env.example                     # Committed environment template
├── .gitignore                       # Excludes .env, venv/, *.db, chroma_db/, etc.
└── requirements.txt
```

### 0.2 Consolidated `requirements.txt`
```text
fastapi==0.111.0
uvicorn[standard]==0.29.0
sqlalchemy==2.0.30
pydantic[email]==2.7.1
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.9
python-dotenv==1.0.1
structlog==24.1.0
opentelemetry-api==1.24.0
opentelemetry-sdk==1.24.0
opentelemetry-instrumentation-fastapi==0.45b0
httpx==0.27.0
requests==2.31.0
pytest==8.2.0
pytest-asyncio==0.23.6
langchain==0.2.1
langchain-community==0.2.1
langchain-google-genai==1.0.6
chromadb==0.5.0
langsmith==0.1.63
streamlit==1.35.0
fastmcp==0.4.1
langgraph==0.1.17
```

### 0.3 Environment Configuration (`.env.example` / `.env`)
```ini
POC_ID=POC-01
ASSOCIATE_ID=your-id
DATABASE_URL=sqlite:///./loan_app.db
JWT_SECRET_KEY=generate-with-secrets-token-hex-32
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Phase 2-5
GOOGLE_API_KEY=your-gemini-api-key
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=your-langsmith-key
LANGCHAIN_PROJECT=AI-Readiness-POC-01-P2
CHROMA_PERSIST_DIR=./chroma_db
CHUNK_SIZE=512
CHUNK_OVERLAP=50
TOP_K_RESULTS=4

# Phase 3-5 API Config
API_BASE_URL=http://localhost:8000/api/v1
API_JWT_TOKEN=your-jwt-token-after-phase1-login
```

### 0.4 Structured Logging Standard (`backend/app/utils/logging_config.py`)
Configure `structlog` to output raw JSON containing exactly:
`timestamp` (ISO 8601), `level`, `poc_id` ("POC-01"), `phase` (1-5), `associate_id`, `operation`, `duration_ms`, `status` ("success" or "failure"), `error` (null or str), and `request_id`.

---

## Phase 1: Full-Stack CRUD Application (Streamlit Backend Integration)

### 1.1 SQLAlchemy Models (`backend/app/models/`)
Implement models for `Applicant`, `LoanApplication`, `Document`, `StatusHistory`, and `User` (for authentication):
* Ensure `LoanApplication` has a cascade deletion configured for its associated `Document` records: `cascade="all, delete-orphan"`.
* Document type enum must strictly include: `id_proof`, `income_proof`, `bank_statement`, `property_docs`, `employment_letter`.

### 1.2 Validation, Business Rules & Calculations
* **Credit Score Range:** Must reject applications with credit score outside `300`–`900`.
* **Loan Amount Limits:** Minimum `₹10,000`. Personal Loan Max: `₹2.5M`, Auto: `₹5M`, Home: `₹50M`.
* **EMI Calculation:** Implement a pure Python function:
  $$EMI = rac{P 	imes r 	imes (1 + r)^n}{(1 + r)^n - 1}$$
  where $P$ is principal, $r = rac{	ext{annual\_rate}}{12 	imes 100}$, and $n$ is tenure in months.
* **Status Transitions:** Allowed transitions: `submitted` -> `under_review` -> `approved`/`rejected` -> `disbursed`. Reject invalid transitions with an `HTTP 400 Bad Request`. Automatically record every valid transition in `STATUS_HISTORY`.

### 1.3 REST API Endpoints (11 routes under `/api/v1`)
1. `POST /auth/register`
2. `POST /auth/login`
3. `POST /applicants`
4. `GET /applicants/{id}`
5. `POST /applications` (returns `201`)
6. `GET /applications` (supports `status` and `loan_type` query filters; uses eager loading `joinedload` to prevent N+1 queries)
7. `GET /applications/{id}` (includes nested applicant, documents, and status history)
8. `PATCH /applications/{id}/status` (JWT-protected; returns `400` on invalid transition)
9. `GET /applications/{id}/history`
10. `POST /applications/{id}/documents` (attaches document metadata)
11. `GET /dashboard/summary` (aggregated stats)

### 1.4 Phase 1 Streamlit CRUD Frontend (`backend/streamlit_crud_app.py`)
Build the Streamlit interface with tabs for:
1. **Login & Register:** Sets `st.session_state.jwt_token` on successful login.
2. **Dashboard Summary:** Fetches summary metrics.
3. **Submit Application:** Flow for creating applicants and submitting loans.
4. **Application Management:** Filter, inspect details, download document metadata, and change statuses (attaching required JWT token).

### 1.5 Phase 1 Observability & Tests
* Configure OpenTelemetry auto-instrumentation for FastAPI and manual db query spans (`db.query`).
* Run `pytest tests/ -v -k "not UI" --junitxml=results/phase1-results.xml`. This will run the 18 backend tests and bypass the 2 React UI tests, giving you an immediate **90% pass rate (18/20)**!

---

## Phase 2: RAG-Based Loan Policy Chatbot

### 2.1 Ingestion Pipeline (`rag/ingest.py`)
* Load policy document `rag/user_manual.md`.
* Split using `RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=50)`.
* Embed chunks using `models/text-embedding-004` (Google AI Studio).
* Store in ChromaDB collection named `poc_01_loan_manual`. Assign deterministic chunk IDs (`chunk_0`, `chunk_1`...) for deduplication.

### 2.2 Retriever & Prompt Chain (`rag/rag_chain.py`)
* Configure retriever with `search_kwargs={"k": 4}`.
* Write a strict system prompt instructing the model to answer based **ONLY** on the context, and return: `"I don't have information about that in the user manual. Please contact our helpdesk."` for out-of-scope queries.
* Expose `build_rag_chain()` and `answer_question(question, chain, retriever)`.

### 2.3 Streamlit UI (`rag/chatbot.py`)
* Build chat layout using `st.chat_message`.
* Display retrieved source text segments under each response using `st.expander`.
* Run Phase 2 test suite to achieve **20/20 (100%)** pass rate.

---

## Phase 3: Context-Engineered Tool-Calling Agent

### 3.1 Five Custom Tools (`agent/tools.py`)
Implement the following tools returning **only** `str` outputs:
1. `get_application_details` (returns detailed string, catches 404/connection errors gracefully)
2. `list_applications` (accepts status/loan_type)
3. `get_dashboard_summary`
4. `search_loan_policy` (routes to Phase 2 ChromaDB)
5. `get_applicant_details`

### 3.2 Summarizer & Prompts (`agent/summarizer.py` & `agent/prompts.py`)
* **Summarization:** If a tool output exceeds **2,000 characters**, automatically call `summarize_text()` via Gemini 2.0 Flash to compress it.
* **System Prompt:** Define `LOAN_AGENT_SYSTEM_PROMPT` containing `"loan"`, `"assistant"`, and `"when"`. Length must be `> 200` characters.

### 3.3 Agent Executor & UI (`agent/agent.py` & `agent/agent_app.py`)
* Build ReAct agent executor using `create_react_agent` with the 5 tools and `max_iterations=8`.
* Create Streamlit chat workspace in `agent/agent_app.py`.

---

## Phase 4: MCP Server & Chat Interface

### 4.1 FastMCP Server (`mcp_server/mcp_app.py`)
* Launch an MCP server on port **8080** exposing 6 exact tools:
  1. `submit_loan_application`
  2. `get_application_details` (returns `dict`)
  3. `update_application_status`
  4. `list_applications_by_filter`
  5. `get_dashboard_summary`
  6. `upload_document_metadata`

### 4.2 Streamlit Client Chat Interface (`mcp_server/chat_interface.py`)
* Establish LangChain MCP client connection to `http://localhost:8080`.
* Export `MCP_TOOLS`, `build_executor()`, and `process_message()`.
* Generate unique 8-character session IDs.
* Display triggered tool names, inputs, and outputs dynamically within `st.expander("Tools Used")`.

---

## Phase 5: LangGraph Multi-Agent Evaluation System

### 5.1 Shared LangGraph State (`multi_agent/state.py`)
```python
from typing import TypedDict, List, Dict, Any

class LoanProcessingState(TypedDict):
    application_id: str
    applicant_data: Dict[str, Any]
    application_data: Dict[str, Any]
    documents: List[Dict[str, Any]]
    risk_assessment: Dict[str, Any]
    compliance_check: Dict[str, Any]
    final_decision: str  # "APPROVE", "REJECT", "REQUEST_MORE_INFO"
    reasoning: str
    messages: List[Dict[str, Any]]
    current_agent: str
    errors: List[str]
```

### 5.2 Four Specialized Agents (`multi_agent/agents/`)
1. **Data Collector:** Fetches applicant, application, and document details from REST API. On 404, appends application ID to errors list.
2. **Risk Assessor:** Calculates debt-to-income ratio (DTI), EMI affordability, and outputs `overall_risk_score` (0-100) and `credit_risk_level` ("low", "medium", "high").
3. **Compliance Checker:** Validates uploaded documents against `REQUIRED_DOCS` list and amount limits. Sets `compliance_passed` to `True` or `False`.
4. **Decision Maker:** Combines risk and compliance states to decide. Approve only if compliance passed, overall risk score $\ge 60$, and EMI is affordable.

### 5.3 Graph Pipeline & Checkpoints (`multi_agent/graph.py`)
* Construct the workflow: `START` -> `data_collector` -> conditional edge (`should_continue_after_data_collection`) -> `risk_assessor` -> `compliance_checker` -> `decision_maker` -> `END`.
* Register `MemorySaver` checkpointer.
* Expose `evaluate_loan_application(application_id: str) -> dict`.

---

## Phase 6: React Frontend Inclusion (Hardening Phase)

Once your AI pipeline is fully built and tested, add the primary React frontend to achieve a perfect score.

### 6.1 Node.js Prerequisites
1. Install Node.js LTS (v18 or v20).
2. Confirm installations:
   ```bash
   node -v
   npm -v
   ```

### 6.2 Scaffolding the React Project
From your project root (`poc-01-loan-app/`), initialize the React application:
```bash
npx create-react-app frontend
cd frontend
npm install axios react-router-dom
npm install --save-dev @testing-library/react @testing-library/jest-dom @testing-library/user-event
```

### 6.3 Environment Configuration (`frontend/.env`)
Create a `.env` file in your React folder:
```ini
REACT_APP_API_BASE_URL=http://localhost:8000/api/v1
```

### 6.4 API client with Axios Interceptor (`frontend/src/api/client.js`)
Create an interceptor to automatically inject bearer tokens into API headers:
```javascript
import axios from "axios";

const apiClient = axios.create({
  baseURL: process.env.REACT_APP_API_BASE_URL || "http://localhost:8000/api/v1",
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("jwt_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export default apiClient;
```

### 6.5 Core React UI Views (`frontend/src/components/`)
Create these 5 required components. They are strictly target-tested by Phase 1 UI automation:

1. **`ApplicationList.jsx`**: Displays loan applications in a clear tabular grid, and features reactive `status` and `loan_type` dropdown filters.
2. **`ApplicationForm.jsx`**: Form to submit a new loan application. Must include the exact placeholder:
   ```html
   <input type="number" placeholder="Minimum ₹10,000" ... />
   ```
   Ensure form submission (`onSubmit` event) is blocked when inputs violate threshold validations.
3. **`ApplicationDetail.jsx`**: Renders comprehensive nested applicant details, uploaded documents, and a chronological history timeline. Features a status update action.
4. **`Dashboard.jsx`**: Pulls metrics from `/api/v1/dashboard/summary` and visualizes status volumes and loan type ratios.
5. **`Login.jsx`**: Standard authentication login. Saves tokens using:
   ```javascript
   localStorage.setItem("jwt_token", token);
   ```

### 6.6 Final Test Suite Run
Boot up your backend API and launch React locally:
```bash
# In backend/
uvicorn app.main:app --port 8000
# In frontend/
npm start
```
Run the full testing command to verify the perfect pass criteria:
```bash
pytest tests/ -v
```
All 110 test cases across Phases 1–5 should now pass successfully!
