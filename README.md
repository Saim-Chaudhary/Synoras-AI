<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/logo-full-dark.svg">
    <img src="frontend/public/logo-full.svg" alt="Synoras AI" width="340">
  </picture>
</p>

<p align="center"><b>An AI assistant that picks the right model for each question, remembers you, and answers from your own documents.</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16">
  <img src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL with pgvector">
  <img src="https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white" alt="Redis">
  <img src="https://img.shields.io/badge/Celery-37814A?style=flat-square&logo=celery&logoColor=white" alt="Celery">
  <img src="https://img.shields.io/badge/Ollama-000000?style=flat-square&logo=ollama&logoColor=white" alt="Ollama">
</p>

---

## Contents

- [What is Synoras AI?](#what-is-synoras-ai)
- [Features](#features)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [Model tiers](#model-tiers)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Testing and quality](#testing-and-quality)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [About](#about)

## What is Synoras AI?

Synoras AI is a web app for chatting with an AI assistant.
It rates every question and sends it to the cheapest model that can answer it: a small model on your own computer, or a bigger one in the cloud.
It keeps long-term memory of facts you tell it, and it asks you before it changes one.
It can also answer from your own documents, and it shows you the sources.

It is a final year university project, built and tested on a student laptop.

## Features

**Smart routing**
- A rule-based classifier rates each message Low, Medium or High.
- Three tiers: Local (Ollama), Small cloud (Groq) and Strong cloud (OpenRouter).
- If a tier fails or is not set up, the message moves to the next one. This never happens after the first word is shown.
- A routing line under each answer shows the tier, the model, the time and the estimated cost.

**Chat**
- Streamed answers with Stop, Regenerate and edit last message.
- Markdown and code blocks, copy buttons, search, rename, delete and pin.
- Attach files straight from the message box.
- Clickable citations that open the source passage.

**Knowledge base (GraphRAG)**
- Upload PDF, TXT and Markdown files (up to 20 MB). Group them into collections.
- Documents are split and embedded locally, then a knowledge graph of entities and relations is built from them.
- Answers use graph retrieval together with the closest text pieces, only inside the scope you choose.
- A graph view you can explore, filters, and a search page.

**Personal memory**
- Facts come only from your own words (checked in code), after each reply, in the background.
- Three types (stable, slow, fast) that fade over time at different speeds. An old memory is checked with you before it is used again.
- A contradiction never overwrites anything: you choose keep old, use new or keep both.
- A Memory page with a summary paragraph, search, edit, archive, history and restore. You can switch memory off.

**Projects**
- A task board (To Do, In Progress, Done), notes, and chats that belong to a project.
- **Project tracking:** chats of a project are read in the background and updates are *suggested* (task done, new task, decision, tool, solution). You accept, edit or reject each one.
- Accepted items and the task board make a short project state, added to the chats of that project only.

**Interface**
- Light and dark themes, a phone layout, keyboard support and reduced-motion support.
- One design system: colours, fonts and shapes are tokens in `frontend/src/app/globals.css`.

## Screenshots

<!--
Add screenshots here (save them in docs/images/), for example:

![Chat with the routing line](docs/images/chat-routing.png)
![Knowledge base graph](docs/images/knowledge-graph.png)
![Memory page with the summary](docs/images/memory.png)
![Project Progress tab](docs/images/project-progress.png)
![Dark theme](docs/images/dark-theme.png)
-->

_Screenshots will be added here._

## How it works

The whole system. Only PostgreSQL and Redis run in Docker.

```mermaid
flowchart LR
    B["Browser"] --> N["Next.js frontend"]
    N -->|"REST and streamed replies"| A["FastAPI backend"]
    A --> R["Classifier and router"]
    R --> L["Local model (Ollama)"]
    R --> G["Small cloud (Groq)"]
    R --> O["Strong cloud (OpenRouter)"]
    A --> P[("PostgreSQL + pgvector")]
    A -->|"queue jobs"| Q[("Redis")]
    Q --> W["Celery worker"]
    W --> P
    W --> E["Ollama embeddings"]
    W --> G
```

The path of one question:

```mermaid
flowchart TD
    M["User sends a message"] --> C["Classify: Low, Medium or High"]
    C --> T["Pick a tier (fall back if it fails)"]
    T --> MEM["Add the top memories"]
    MEM --> PRJ["In a project chat: add the project state"]
    PRJ --> DOC["If a scope is chosen: graph retrieval over your documents"]
    DOC --> ANS["Stream the answer with sources"]
    ANS --> SAVE["Save the reply and the routing line"]
    SAVE --> J1["Background: find new memories"]
    SAVE --> J2["Background: read the project chat and suggest updates"]
```

## Model tiers

| Tier | Default model | Where it runs | Used when | Cost |
|---|---|---|---|---|
| Local | `qwen3.5:0.8b` (development) or `qwen3.5:9b` | your computer, through Ollama | the message is rated Low | free (your hardware) |
| Small cloud | `openai/gpt-oss-20b` | Groq | the message is rated Medium, or as a fallback | free plan, with a daily limit |
| Strong cloud | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter | the message is rated High | free model, with a daily limit |

Model names come from `backend/.env`. An empty name means "not configured", and the router skips that tier. The routing line shows an *estimated* cost: what the same tokens would cost at the model's published price.

## Tech stack

| Part | Used |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Cytoscape.js (graph), react-markdown |
| Backend | Python 3.14, FastAPI, SQLAlchemy, Alembic, Pydantic |
| AI | LangChain, LangGraph, Ollama, Groq, OpenRouter |
| Data | PostgreSQL 18 with pgvector, Redis |
| Background jobs | Celery |
| Tools | Docker (database and Redis only), uv, npm, pytest, ruff |

## Quick start

These steps are for **Windows** (PowerShell). On macOS or Linux the commands are the same, except where noted.

### Prerequisites

| Tool | Why | Get it |
|---|---|---|
| Git | download the project | <https://git-scm.com/downloads> |
| Docker Desktop | runs PostgreSQL and Redis | <https://www.docker.com/products/docker-desktop/> |
| uv | installs Python and the backend libraries | <https://docs.astral.sh/uv/getting-started/installation/> |
| Node.js 20.9 or newer | runs the frontend | <https://nodejs.org> |
| Ollama | runs the embedding model and the local chat model | <https://ollama.com> |

You also need a free [Groq](https://console.groq.com) API key. An [OpenRouter](https://openrouter.ai) key is optional.

### 1. Clone

```bash
git clone https://github.com/Saim-Chaudhary/Synoras-AI.git
cd Synoras-AI
```

### 2. Start the database and Redis

Open Docker Desktop and wait until it runs. Then, from the project folder:

```bash
docker compose -f docker/docker-compose.yml up -d
docker compose -f docker/docker-compose.yml ps
```

Wait until both services show `healthy`. The database is on port **5433** (not 5432).

### 3. Download the Ollama models

```bash
ollama pull nomic-embed-text
ollama pull qwen3.5:0.8b
```

- `nomic-embed-text` is needed for documents and memory. Use the **same embedding model on every computer**.
- `qwen3.5:0.8b` is for development on a weak laptop. On a stronger machine use `ollama pull qwen3.5:9b` and set `OLLAMA_MODEL=qwen3.5:9b`.

### 4. Set up the backend

```bash
cd backend
Copy-Item .env.example .env      # macOS / Linux: cp .env.example .env
uv sync
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the file only once: copying again overwrites your keys.
Open `backend/.env` in a text editor and fill in:

| Setting | What to put |
|---|---|
| `JWT_SECRET` | the secret printed by the last command (at least 32 characters) |
| `GROQ_API_KEY` | `your-groq-key` (placeholder: use your own) |
| `OPENROUTER_API_KEY` | `your-openrouter-key` (optional) |
| `OLLAMA_MODEL` | `qwen3.5:0.8b`, or leave empty to skip the local model |

Save the file as plain UTF-8 **without BOM** (do not write it with PowerShell's `Set-Content -Encoding utf8`). Never commit `.env`.

Then create the database tables:

```bash
uv run alembic upgrade head
```

### 5. Run the app

Open four terminals. The first three are needed.

| Terminal | Folder | Command |
|---|---|---|
| 1. API | `backend` | `uv run fastapi dev app/main.py` |
| 2. Worker | `backend` | `uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info` |
| 3. Frontend | `frontend` | `npm install` (first time), then `npm run dev` |
| 4. Clock (optional) | `backend` | `uv run celery -A app.workers.celery_app beat --loglevel=info` |

Then open:

| What | Address |
|---|---|
| The app | <http://localhost:3000> |
| API documentation | <http://127.0.0.1:8000/docs> |
| Database check | <http://127.0.0.1:8000/health/db> |

Use `localhost`, not `127.0.0.1`, for the app. Create an account on first use.

### Good to know

- **The worker is required for memory and tracking.** It collects memories, writes the memory summary, indexes documents, builds the graph and reads project chats. Without it chat still works, but nothing new is remembered and no suggestions appear.
- **After a `git pull` or any backend code change, restart the API and the worker.** The worker does not reload by itself.
- **Changes to `backend/.env` need a full restart** of the API and the worker.
- **After a pull**, also run `uv sync` and `uv run alembic upgrade head` in `backend`, and `npm install` in `frontend`.
- The optional clock runs the daily memory job. `celery worker --beat` does not work on Windows, so use terminal 4, or run `uv run python -m app.workers.run_daily_memory_sweep` once a day. Nothing breaks if it never runs.
- To stop the containers (your data is kept): `docker compose -f docker/docker-compose.yml down`. **Never add `-v`**: it deletes the data.

## Configuration

All settings are in `backend/.env` (see `backend/.env.example`). Defaults below are the ones in `backend/app/core/config.py`.

| Setting | Default | What it does |
|---|---|---|
| `JWT_SECRET` | empty | signs login tokens; at least 32 characters; login does not work without it |
| `GROQ_API_KEY`, `GROQ_MODEL` | key empty | the small cloud tier |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | key empty | the strong cloud tier (optional) |
| `OLLAMA_MODEL` | empty in code, `qwen3.5:0.8b` in `.env.example` | the local chat model; empty means no local model |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | how long to wait for the local model |
| `OLLAMA_DEBUG_TIMING` | `false` | `true` prints one timing line per local reply (never message text) |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | `nomic-embed-text`, `768` | keep the same on every computer |
| `EXTRACTION_PROVIDER` | `groq` | who builds the knowledge graph: `groq`, `openrouter`, `ollama` or `router` |
| `MEMORY_EXTRACTION_PROVIDER` | `groq` | who finds memories in your messages: `groq`, `ollama`, or empty (nothing is collected) |
| `MEMORY_MIN_RELEVANCE` | `0.55` | a memory is added to an answer only if it is at least this similar to your message |
| `MEMORY_THRESHOLD` | `0.5` | below this confidence a memory needs a check and is not used |
| `MEMORY_TOP_K`, `MEMORY_MAX_PER_USER` | `5`, `200` | memories added to one answer, and the most one user can keep |
| `PROJECT_TRACKING_PROVIDER` | not set | who reads project chats: not set means the same as `MEMORY_EXTRACTION_PROVIDER`; empty switches it off |
| `PROJECT_TRACKING_MAX_RUNS_PER_DAY` | `30` | most readings per user per day |
| `PROJECT_TRACKING_QUIET_MINUTES` | `5` | a chat is read after this long without a message |
| `PROJECT_TRACKING_MIN_NEW_MESSAGES` | `4` | ...and only if it has at least this many new messages |
| `MAX_UPLOAD_MB` | `20` | largest file |
| `MAX_DOCUMENTS_PER_USER` | `200` | documents one user can keep |
| `MAX_DOCUMENTS_PER_COLLECTION` | `50` | documents in one collection |
| `DATABASE_URL`, `REDIS_URL` | `127.0.0.1:5433`, `127.0.0.1:6379` | match the Docker setup |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | the only address allowed to call the API from a browser |

The frontend finds the API at `http://127.0.0.1:8000`. To change it, copy `frontend/.env.example` to `frontend/.env.local` and restart `npm run dev`.

**Privacy.** With `groq` or `openrouter` as a provider, the text involved is sent to that service: document text for the graph, your messages for memory, and project chat text (no code blocks, no secrets) for tracking. A message with a password, key or card number is never sent for memory. Use `ollama` to keep a job on your computer.

## Project structure

```text
Synoras-AI/
├── backend/
│   ├── app/
│   │   ├── api/         endpoints (URLs)
│   │   ├── services/    chat, projects, documents, graph logic
│   │   ├── routing/     classifier, router and model calls
│   │   ├── rag/         indexing, graph building and retrieval
│   │   ├── memory/      memory rules, decay, conflicts, summary
│   │   ├── tracking/    project tracking: analysis, checks, project state
│   │   ├── models/      database tables
│   │   ├── schemas/     request and response shapes
│   │   ├── workers/     Celery app and jobs
│   │   └── core/        settings and the clock
│   ├── alembic/         database migrations
│   └── tests/           backend tests
├── frontend/
│   ├── src/app/         pages
│   ├── src/components/  screen parts
│   ├── src/lib/         calls to the backend and helpers
│   └── scripts/         contrast check
├── docker/              PostgreSQL + pgvector and Redis
├── docs/                specs, decisions, flow, progress, design
├── mockups/             early screen drafts
└── pdf-service/         reserved for PDF reports (not built)
```

## Testing and quality

Backend, from `backend/`:

```bash
uv run pytest
uv run ruff check app/memory app/models/memory.py app/api/memories.py app/schemas/memory.py app/core/clock.py app/workers/run_daily_memory_sweep.py tests/memory_helpers.py tests/test_memory_*.py app/tracking app/models/tracking.py app/api/tracking.py app/schemas/tracking.py tests/tracking_helpers.py tests/test_tracking_*.py
```

- The tests use fake models: no keys and no tokens are used.
- Tests marked `integration` use the real database and skip themselves if the containers are not running. The database is rolled back after each test.
- The last full run passed **714 tests**.
- Ruff is set up for the memory and tracking code only. The older code is not cleaned up.

Frontend, from `frontend/`:

```bash
npm run lint
npx tsc --noEmit
npm run build
node scripts/contrast.mjs
```

The last command checks the text contrast of every colour pair in both themes.

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| Nothing is remembered, or no project suggestions appear | The worker is not running. Start it (terminal 2). Also check that `MEMORY_EXTRACTION_PROVIDER` is not empty and that Ollama is running. |
| Documents stay on **Indexing** | The worker is not running, or Ollama is not running. |
| The local model is slow | Thinking must be off (the app turns it off). Compare `ollama run <model> --verbose hi` with the same command plus `--think=false`. Set `OLLAMA_DEBUG_TIMING=true`, restart the API and read the timing line. A high `load` means the model was being loaded: you can keep it in memory longer with the Ollama setting `OLLAMA_KEEP_ALIVE`. |
| Memory extraction pauses, or the graph or tracking stop | The Groq daily limit is reached. Wait, or use another provider or a local one (`ollama`). Project tracking shows "paused, try later". |
| A change in `.env` has no effect | `.env` is read when the process starts. Fully restart the API **and** the worker. |
| Errors about a missing table or column | Migrations are not applied: `uv run alembic upgrade head` in `backend`. |
| A backend change has no effect on a background job | Restart the worker. |
| "port is already allocated" | Another program uses 5433 or 6379. Close it, or change the left-hand port in `docker/docker-compose.yml` and in `DATABASE_URL` or `REDIS_URL`. |
| "Cannot connect to the Docker daemon" | Docker Desktop is not running. Open it and wait. |
| Cannot connect to the database | The database is on port **5433**. Use `127.0.0.1`, not `localhost`. |
| Chat says a model is "not configured" | A key or model name is empty in `backend/.env`. |
| Login says "Cannot reach the server" | The API is not running, or `NEXT_PUBLIC_API_URL` is wrong. |
| The browser shows a CORS error | Open `http://localhost:3000`, or set `FRONTEND_ORIGIN` to the address you use and restart the API. |
| Login fails and the message mentions `JWT_SECRET` | Set a secret of at least 32 characters in `backend/.env` and restart the API. |
| `celery worker --beat` fails | Expected on Windows. Use terminal 4 for the clock. |

## Roadmap

Not built yet:

- A team of cooperating AI agents (planner, researcher, reviewer) and the quality-check rerun on a stronger model
- PDF reports (conversation summary, project summary, transparency report)
- Admin pages (users, job status, error log)
- Upload of documents inside a project, and project memory
- Password reset (optional; needs an email service)

## Documentation

- [Scope](docs/spec/Scope.md), [SRS](docs/spec/SRS.md) and [SDD](docs/spec/SDD.md): the requirements and the design
- [Decisions](docs/decisions.md): why things are built the way they are
- [Flow](docs/flow.md): how the main features work step by step
- [Progress](docs/progress.md): what is done and what is left
- [Spec changes](docs/spec-changes.md): every change made to the specs
- [UI design prototype](docs/design/synoras-ui-redesign.html) and [contrast report](docs/design/contrast-report.txt)

## About

Synoras AI is a final year project at COMSATS University Islamabad, Sahiwal campus.
Each computer has its own database and uploaded files, so accounts, chats and documents do not sync through git.
