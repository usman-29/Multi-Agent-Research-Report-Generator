# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

1. Think Before Coding
Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

State your assumptions explicitly. If uncertain, ask.
If multiple interpretations exist, present them - don't pick silently.
If a simpler approach exists, say so. Push back when warranted.
If something is unclear, stop. Name what's confusing. Ask.
2. Simplicity First
Minimum code that solves the problem. Nothing speculative.

No features beyond what was asked.
No abstractions for single-use code.
No "flexibility" or "configurability" that wasn't requested.
No error handling for impossible scenarios.
If you write 200 lines and it could be 50, rewrite it.
Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

3. Surgical Changes
Touch only what you must. Clean up only your own mess.

When editing existing code:

Don't "improve" adjacent code, comments, or formatting.
Don't refactor things that aren't broken.
Match existing style, even if you'd do it differently.
If you notice unrelated dead code, mention it - don't delete it.
When your changes create orphans:

Remove imports/variables/functions that YOUR changes made unused.
Don't remove pre-existing dead code unless asked.
The test: Every changed line should trace directly to the user's request.

4. Goal-Driven Execution
Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

"Add validation" → "Write tests for invalid inputs, then make them pass"
"Fix the bug" → "Write a test that reproduces it, then make it pass"
"Refactor X" → "Ensure tests pass before and after"
For multi-step tasks, state a brief plan:

1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

## Project: NEXUS — Multi-Agent Research & Intelligence Platform

### Commands

```bash
# Setup
cp .env.example .env          # fill in HUGGINGFACE_API_TOKEN
pip install -r requirements.txt

# Run the API server
python main.py                 # uvicorn on http://localhost:8000
# or directly:
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

# Run the MCP tool server (separate process, agents connect via stdio)
python -m backend.tools.mcp_server

# Interactive API docs
open http://localhost:8000/docs
```

No test suite yet. When adding one, use `pytest` with `pytest-asyncio` for async routes.

---

### Architecture

This is a FastAPI backend wired to a LangGraph multi-agent system. The key insight is that **all Python code lives under `backend/`** — `frontend/` sits alongside it when added.

```
main.py              ← root entry point (uvicorn only)
backend/
  main.py            ← FastAPI app, lifespan, middleware, router registration
  core/              ← config (pydantic-settings), structlog setup, exception hierarchy
  db/                ← SQLAlchemy async (SQLite default, swap DATABASE_URL for Postgres)
  api/               ← FastAPI routes, Pydantic schemas, WebSocket manager
  guardrails/        ← two-pass input safety + output schema validation
  agents/            ← LangGraph state definition + BaseAgent; individual agents go here
  tools/             ← MCP tool implementations + runtime ToolRegistry
  memory/            ← ChromaDB singleton (semantic search across gathered knowledge)
  shared/            ← LLM factory (Qwen via HuggingFace Inference API)
  ingestion/         ← (stub) Docling document parser → chunks → ChromaDB
  report/            ← (stub) PDF renderer from structured report sections
```

**Request lifecycle:**
1. `POST /api/v1/tasks/` receives text + optional files/URLs
2. `run_input_guardrail()` runs: regex scan first, then LLM judge only if regex passes
3. Blocked inputs get `status=BLOCKED` and are written to `audit_logs` — never silently dropped
4. Clean inputs create a `Task` (PENDING) and hand off to `_execute_task()` as a FastAPI `BackgroundTask`
5. `_execute_task()` is currently a placeholder — it will invoke the LangGraph agent graph
6. Clients stream progress via `WebSocket /ws/{task_id}`; the `ConnectionManager` in `api/ws_manager.py` broadcasts events
7. Completed tasks expose the PDF at `GET /api/v1/tasks/{id}/report`

**Agent graph (LangGraph):**
- State schema: `backend/agents/state.py` — `NexusState` TypedDict flows through all nodes
- Every agent inherits `BaseAgent` (`backend/agents/base.py`) and calls `self._tick()` each iteration; exceeding `max_iterations` raises `MaxIterationsError`
- Iteration caps are in `Settings` (e.g. `SUPERVISOR_MAX_ITER=10`) and the graph-level cap is `GRAPH_RECURSION_LIMIT=30`
- Planned agents in order: Supervisor → Planner → Researcher / RAG (parallel) → Analyst → Report Writer → Report Evaluator

**Tool system (MCP):**
- `backend/tools/registry.py` — `ToolRegistry` singleton; Supervisor reads `get_registry().list_tools()` at runtime to decide which tools to use
- Tools are plain async functions (`web_search`, `fetch_url`, `vector_search`) — they work both inline (direct call) and via the MCP server (`backend/tools/mcp_server.py`) over stdio
- To add a new tool: implement the async function in `backend/tools/`, register it in `_build_registry()`

**Guardrail pattern:**
- Two-pass: `_regex_scan()` (fast, no LLM) then `_llm_judge()` (Qwen via `get_structured_llm()`) only when regex is clean
- LLM judge failure → fail open (regex verdict stands); guardrail crash → fail closed (block with generic message)
- Output guardrail (`backend/guardrails/output.py`) validates required report sections before PDF is generated

**Database:**
- `init_db()` calls `Base.metadata.create_all` on startup — no migration tool yet; add Alembic when schema stabilises
- `backend/db/models/__init__.py` must import all models before `create_all()` is called (already done via `import backend.db.models` in `session.py`)
- All SQLAlchemy queries use `selectinload()` for relationships — async SQLAlchemy forbids lazy loading

**LLM / memory:**
- Single LLM instance cached in `shared/llm.py`; swap `HF_MODEL_ID` in `.env` to change models
- ChromaDB persisted to `CHROMA_PERSIST_DIR` (default `./chroma_db`); collection scoped per task via `where={"task_id": ...}` metadata filter

---

### Key conventions

- All imports use `from backend.<module>.<file> import ...` — never relative imports, never root-level module names
- `get_logger(__name__)` from `backend.core.logging_config` everywhere — no bare `print()` or `logging.getLogger()`
- Custom exceptions inherit `NexusError`; FastAPI handlers in `backend/core/exceptions.py` convert them to JSON automatically
- `TaskStatus.BLOCKED` is a first-class status — blocked tasks are persisted and audited, not rejected at the HTTP layer
- WebSocket events are dicts `{"event": "<type>", "data": {...}}` — keep this shape consistent when agents emit events
