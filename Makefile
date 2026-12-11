.PHONY: install check lint test dev seed backend react ui rag agent mcp chat multi

PY := .venv/bin
RUN := PYTHONPATH=.
PORT_API := 8000

install:
	python3 -m venv .venv
	$(PY)/pip install -r requirements.txt
	@test -f .env || cp .env.example .env

check:  ## verify keys, backend and RAG after editing .env
	$(PY)/python scripts/check_setup.py

lint:
	$(PY)/ruff check .

test:
	$(PY)/pytest tests -q -k "not UI"

dev:  ## one command: API :8000 + React :3000 + AI chat :8504 (VERBOSE=1 streams logs)
	$(PY)/python scripts/dev.py

seed:  ## load demo applications for a showcase (safe to re-run)
	$(PY)/python scripts/seed_demo.py 2>&1 | grep -E '^(Created|Demo|Skipping|Could|Traceback)'

backend:
	cd backend && ../$(PY)/uvicorn app.main:app --reload --port $(PORT_API)

react:
	cd frontend && npm install && npm run dev

ui:
	$(RUN) $(PY)/streamlit run backend/streamlit_crud_app.py --server.port 8501

rag:
	$(RUN) $(PY)/streamlit run rag/chatbot.py --server.port 8502

agent:
	$(RUN) $(PY)/streamlit run agent/agent_app.py --server.port 8503

chat:
	$(RUN) $(PY)/streamlit run mcp_server/chat_interface.py --server.port 8504

multi:
	$(RUN) $(PY)/streamlit run multi_agent/main.py --server.port 8505

mcp:
	$(PY)/python -m mcp_server.mcp_app
