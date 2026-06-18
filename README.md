# Multi-Agent Research Report Generator

A backend system that takes a research question — along with optional URLs and documents — runs it through a pipeline of specialised AI agents, and produces a structured PDF report. A Next.js web interface lets you submit queries, watch agents work in real time, and download the finished report.

---

## What it does

1. You submit a research question (and optionally paste URLs or upload files).
2. An input safety check runs before anything else. Inputs containing PII or injection attempts are blocked and logged.
3. A planning agent breaks the question into 3–7 concrete subtasks.
4. A research agent searches the web for each subtask and fetches the top results.
5. A RAG agent retrieves the most relevant chunks from all embedded content (web pages + uploaded documents).
6. An analyst agent synthesises everything into a structured analysis.
7. A writer agent produces a five-section report. An evaluator agent scores it; if it falls below the quality threshold it is sent back for revision (up to 2 times).
8. An output check validates the report structure before the PDF is generated.
9. The finished PDF is stored and available for download.

Progress is streamed to the browser via WebSocket so you can watch each agent complete in real time.

---

## Project layout

```
backend/
  main.py              FastAPI app, lifespan, CORS, router registration
  core/                Config (pydantic-settings), logging (structlog), exceptions
  db/                  SQLAlchemy async — SQLite by default, swap DATABASE_URL for Postgres
  api/                 REST routes, Pydantic schemas, WebSocket manager
  guardrails/          Two-pass input safety (regex → LLM judge) + output schema check
  agents/
    state.py           NexusState TypedDict shared by all nodes
    graph.py           LangGraph assembly: ingest→plan→research→rag→analyse→write→evaluate→render
    planner.py         Decomposes goal into subtasks
    researcher.py      Web search + URL fetching (parallel) per subtask
    rag.py             Semantic retrieval from ChromaDB
    analyst.py         Synthesises findings into analysis
    writer.py          Generates report sections; revision-aware
    evaluator.py       Scores report 0–1; routes to revision or render
    ingest.py          Parses uploaded documents and seeds ChromaDB
  tools/               web_search, fetch_url, vector_search + MCP server
  memory/              ChromaDB singleton
  shared/              LLM factory (HuggingFace Inference API)
  report/              ReportLab PDF renderer
  ingestion/           Docling document parser (PDF, DOCX, PPTX, TXT, MD)

frontend/              Next.js 16 + Tailwind CSS 4
  src/app/
    page.tsx           Submit a query
    tasks/page.tsx     Task queue with status filters
    tasks/[id]/page.tsx  Task detail with live agent event stream
  src/lib/
    api.ts             Typed API client
    useTaskStream.ts   WebSocket hook for live updates

main.py                Root entry point (uvicorn)
```

---

## Requirements

- Python 3.11+
- Node.js 20+
- A [HuggingFace account](https://huggingface.co) with an API token (free tier works)

---

## Setup

### 1. Clone and configure

```bash
git clone <repo-url>
cd <repo>
cp .env.example .env
```

Open `.env` and set your HuggingFace token:

```
HUGGINGFACE_API_TOKEN=hf_your_token_here
```

Everything else works out of the box with the defaults.

### 2. Backend

```bash
pip install -r requirements.txt
python main.py
# API available at http://localhost:8000
# Interactive docs at http://localhost:8000/docs
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
# UI available at http://localhost:3000
```

### 4. MCP tool server (optional)

The research tools can also run as a standalone MCP server over stdio, which lets external agents connect to them:

```bash
python -m backend.tools.mcp_server
```

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `HUGGINGFACE_API_TOKEN` | — | **Required.** Your HF token. |
| `HF_MODEL_ID` | `Qwen/Qwen2.5-72B-Instruct` | Model to use for all LLM calls. |
| `HF_MAX_NEW_TOKENS` | `2048` | Max tokens per LLM response. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./nexus.db` | Swap to `postgresql+asyncpg://...` for production. |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | Where ChromaDB stores its data. |
| `UPLOAD_DIR` | `./uploads` | Where uploaded documents are saved. |
| `REPORTS_DIR` | `./reports` | Where generated PDFs are saved. |
| `MAX_FILE_SIZE_MB` | `50` | Upload size limit. |
| `RESEARCHER_MAX_ITER` | `5` | Max number of web-research subtasks. |
| `EVALUATOR_MAX_ITER` | `2` | Max report revision attempts before forcing output. |
| `GRAPH_RECURSION_LIMIT` | `30` | LangGraph edge traversal cap. |
| `DEBUG` | `false` | Enables SQL echo and verbose LLM output. |

---

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/tasks/` | Submit a query. Form fields: `text`, `urls` (JSON array string), `documents` (file uploads). |
| `GET` | `/api/v1/tasks/` | List tasks. Query params: `limit`, `offset`. |
| `GET` | `/api/v1/tasks/{id}` | Get a single task with its event log. |
| `DELETE` | `/api/v1/tasks/{id}` | Delete a task. |
| `GET` | `/api/v1/tasks/{id}/report` | Download the PDF report. |
| `WS` | `/ws/{task_id}` | WebSocket stream for live agent events. |
| `GET` | `/health` | Health check. |

### WebSocket event shape

```json
{ "event": "node_completed", "data": { "node": "researcher" } }
```

Event types: `connected`, `task_started`, `node_completed`, `task_completed`, `task_failed`.

---

## Task lifecycle

```
PENDING → RUNNING → COMPLETED
                  → FAILED
         (blocked at input check) → BLOCKED
```

`BLOCKED` tasks are fully persisted in the database with an audit log entry — they are never silently dropped.

---

## Supported file types

PDF, DOCX, PPTX, TXT, Markdown. Max 50 MB per file (configurable).

---

## Changing the model

Set `HF_MODEL_ID` in `.env` to any chat model available on the HuggingFace Inference API. The system uses LangChain's `ChatHuggingFace` wrapper, so any model that supports the chat completion interface will work.

---

## Database

SQLite is used by default with no setup required. To switch to PostgreSQL:

```
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname
```

The schema is created automatically on startup via `Base.metadata.create_all`. There is no migration tool yet — add Alembic when the schema stabilises.
