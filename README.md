<p align="center">
  <img src="docs/assets/banner.svg" alt="Synoras AI" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Next.js-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js">
  <img src="https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB" alt="React">
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript">
  <img src="https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square&logo=langchain&logoColor=white" alt="LangChain">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white" alt="Redis">
  <img src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
</p>

---

## What is Synoras AI?

Synoras AI is a web app for chatting with AI, with **smart model routing**: each message goes to a model of the right size.
Its **Knowledge Base** answers from your own documents using **graph retrieval**, and shows the sources.
Its **long-term memory** keeps facts you told it, fades them with time and asks before changing one. **PDF reports** are part of the design and are still to be built.

### Status

| Built | Still to come |
|---|---|
| Register, login, logout, account page | Final design polish |
| Chat, and Task mode (a team of AI agents for complex requests) | A quality check that reruns weak normal replies |
| Project workspaces: tasks, notes, chats, documents, memory and progress tracking | |
| Knowledge Base with graph retrieval | |
| Memory: collects facts, fades with time, conflicts, the Memory page, and memory inside the chat | |
| Routing and cost log, PDF reports, admin and monitoring pages | |

Details are in [`docs/progress.md`](docs/progress.md).

## Main features built so far

- **Chat with routing.** A rule-based classifier rates each message and picks a model:

  | Rating | Model tier | Runs on | Setting |
  |---|---|---|---|
  | Low | Local | your computer (Ollama) | `OLLAMA_MODEL` |
  | Medium | Small cloud | Groq | `GROQ_MODEL` |
  | High | Strong cloud | OpenRouter | `OPENROUTER_MODEL` |

  Replies are streamed, with Stop, Regenerate, edit, search, rename, delete and pin.
- **Web search** (the "Web" chip, needs a free [Tavily](https://tavily.com) key). One search per message, with the exact query and the links shown under the reply. Personal and document text is kept out of the query.
- **Task mode** (off until you switch it on in the message box). A planner splits the request, researchers work side by side from your documents, memories, the web and general knowledge, a reviewer checks once, and a responder writes a structured answer with sources. A build request becomes a project plan that you can turn into a project with its tasks. It is slower and costs more than a normal reply: see [`docs/evaluation/agents.md`](docs/evaluation/agents.md).
- **Knowledge Base.** Collections, documents (PDF, TXT, Markdown), a graph view you can explore, and search.
- **Attach files in chat**, and choose which part of the Knowledge Base an answer may use.
- **Cited sources** that you can click.
- **Project workspaces** with a task board, notes and project chats.
- **Pebble**, the mascot.
- Light theme (default) and dark theme, a phone layout, keyboard support and reduced-motion support.
- One design for every screen: colours, fonts and shapes are tokens in `frontend/src/app/globals.css`. The fonts (Figtree, Bricolage Grotesque, Newsreader, JetBrains Mono, all SIL OFL) are bundled, so the app needs no internet for them. `node scripts/contrast.mjs` (from `frontend/`) checks text contrast in both themes.

## Tech stack

| Part | Used |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Cytoscape.js (graph) |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| AI | LangChain, LangGraph, Ollama, Groq, OpenRouter |
| Data | PostgreSQL 18 + pgvector, Redis |
| Background jobs | Celery |
| Running locally | Docker (database and Redis only), uv, npm |

## Requirements

Install these once:

| Tool | Why | Get it |
|---|---|---|
| Git | download the project | <https://git-scm.com/downloads> |
| Docker Desktop | runs PostgreSQL and Redis | <https://www.docker.com/products/docker-desktop/> |
| uv | installs Python 3.14 and the backend libraries | <https://docs.astral.sh/uv/getting-started/installation/> |
| Node.js 20.9 or newer (includes npm) | runs the frontend | <https://nodejs.org> |
| Ollama | runs the embedding model and the local chat model | <https://ollama.com> |

The Ollama models:

| Model | Used for | Which computer |
|---|---|---|
| `nomic-embed-text` | embeddings (needed for documents) | **every computer** |
| `qwen3.5:0.8b` | local chat | a weak laptop |
| `qwen3.5:9b` | local chat | the project PC |

> **Use the same embedding model on every computer** (`nomic-embed-text`, 768 numbers). Changing it means indexing all documents again, and another size also needs a database migration.

## First-time setup

Do the steps in this order. The commands work in PowerShell.

### 1. Download the project

```bash
git clone https://github.com/Saim-Chaudhary/Synoras-AI.git
cd Synoras-AI
```

If you already have the folder, get the newest code instead:

```bash
git pull
```

### 2. Start the database and Redis

Open Docker Desktop and wait until it is running. Then, from the project folder:

```bash
docker compose -f docker/docker-compose.yml up -d
docker compose -f docker/docker-compose.yml ps
```

The first time, Docker downloads the images. Wait until both services show `healthy`.

### 3. Set up the backend

```bash
cd backend
Copy-Item .env.example .env      # macOS / Linux: cp .env.example .env
uv sync
```

Copy the file **only once**: copying again overwrites your keys.

Make a login secret:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Open `backend/.env` in a text editor and fill in:

| Setting | What to put |
|---|---|
| `JWT_SECRET` | the secret you just made (at least 32 characters; each computer uses its own) |
| `GROQ_API_KEY` | your key from [console.groq.com](https://console.groq.com) |
| `OPENROUTER_API_KEY` | your key from [openrouter.ai](https://openrouter.ai) (optional) |
| `OLLAMA_MODEL` | `qwen3.5:0.8b` or `qwen3.5:9b`; leave empty to skip the local model |
| `GROQ_MODEL`, `OPENROUTER_MODEL` | already filled in; change only if a model is no longer offered |

Leave the other lines as they are. They already match the Docker setup.

Then build the database tables:

```bash
uv run alembic upgrade head
```

> `backend/.env` holds your keys. It is ignored by git: never commit it. Save it as plain UTF-8 **without BOM** (do not write it with PowerShell's `Set-Content -Encoding utf8`).

### 4. Download the Ollama models

```bash
ollama pull nomic-embed-text
ollama pull qwen3.5:0.8b         # on the project PC: ollama pull qwen3.5:9b
```

### 5. Set up the frontend

From the project folder (if you are still in `backend/`, run `cd ..` first):

```bash
cd frontend
npm install
cd ../reports
npm install        # the PDF report builder
```

## Running the app

First make sure Docker Desktop and Ollama are running, and start the containers from the project folder:

```bash
docker compose -f docker/docker-compose.yml up -d
```

Then open **three terminals**, each starting in the project folder.

**Terminal 1: API**

```bash
cd backend
uv run fastapi dev app/main.py
```

**Terminal 2: worker** (indexes documents and builds the graph)

```bash
cd backend
uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info
```

**Terminal 3: frontend**

```bash
cd frontend
npm run dev
```

**Terminal 4 (optional): the clock for the daily memory job**

```bash
cd backend
uv run celery -A app.workers.celery_app beat --loglevel=info
```

> **About the worker**
> - **Restart it after any backend code change** (`Ctrl+C`, then run the command again). Unlike the API, it does not reload by itself.
> - `--pool=solo` is there because this project runs on Windows.
> - **It also collects memories** after chat replies, and writes the summary at the top of the Memory page. Without the worker, chat works but nothing new is remembered and no summary is written.
> - **The daily memory job** (marks old memories "needs a check") needs the clock in terminal 4. `worker --beat` is **not possible on Windows** (Celery refuses it). If you do not want a fourth terminal, run the job by hand or from Windows Task Scheduler: `uv run python -m app.workers.run_daily_memory_sweep` (from `backend/`). Nothing breaks if it never runs: memory age is also checked every time memories are read.
> - **If it is not running**, uploaded documents stay on **Indexing** with the message "Waiting to be indexed. If this stays, check that the worker is running."

To stop, press `Ctrl+C` in each terminal. To stop the containers (your data is kept):

```bash
docker compose -f docker/docker-compose.yml down
```

> **Never add `-v` to `down`.** It deletes the database data.

### After you pull new code

```bash
cd backend
uv sync
uv run alembic upgrade head
cd ../frontend
npm install
cd ../reports
npm install
```

Check `backend/.env.example` for new settings, then restart the API, the worker and the frontend. Migrations 0019 to 0021 add token counts for the routing log, the admin and monitoring tables, and embeddings for project facts. Run `alembic upgrade head` **before** using the app, or login fails with a server error. Earlier: migration (0018) adds pinned project notes with a source chat. Migration 0017 adds web search (tables `web_searches` and `message_extras`); add `TAVILY_API_KEY` to `backend/.env` to use it. Migration 0016 adds the Task mode log (tables `agent_runs` and `agent_steps`); restart the API and the worker after it. Migration 0015 adds sessions for logout (`users.token_version`, `users.created_at`, tables `revoked_tokens` and `login_throttle`); migration 0014 added project tracking (the worker must be restarted: it runs the analysis of project chats).

## Where to open it

| What | Address |
|---|---|
| The app | <http://localhost:3000> |
| API documentation (try the endpoints) | <http://127.0.0.1:8000/docs> |
| Database check | <http://127.0.0.1:8000/health/db> |

Open the app with `localhost`, not `127.0.0.1`: the backend only accepts the address in `FRONTEND_ORIGIN`. Create an account on first use.

The frontend looks for the API at `http://127.0.0.1:8000`. To change that, copy `frontend/.env.example` to `frontend/.env.local`, edit it, and restart `npm run dev`.

Some `/dev` endpoints are temporary test tools and are not all protected by a login. Use them only on your own computer.

## Settings that matter

All are in `backend/.env`. Restart the API **and** the worker after changing them.

| Setting | Default | What it does |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3.5:0.8b` | local chat model; empty means "no local model" |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | how long to wait for the local model before using the cloud |
| `OLLAMA_DEBUG_TIMING` | `false` | `true` prints a timing line for every local reply in the server terminal (no message text) |
| `GROQ_API_KEY`, `GROQ_MODEL` | key empty | the small cloud tier |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | key empty | the strong cloud tier (optional) |
| `PROJECT_CONTEXT_TOKENS` | `900` | the most a project's chats are told about the project (board, plan, notes, facts, summaries) |
| `AGENT_LOCAL_ONLY` | `false` | Task mode: `true` runs every step on Ollama, nothing goes to a cloud model |
| `AGENT_MAX_SUBTASKS`, `AGENT_MAX_REVIEW_LOOPS` | `3`, `1` | subtasks in one task, and how often the reviewer may send work back (at most 2) |
| `AGENT_MAX_MODEL_CALLS_PER_TASK`, `AGENT_MAX_TASKS_PER_DAY` | `8`, `20` | limits that protect the free plans |
| `AGENT_MAX_WEB_SEARCHES_PER_TASK` | `3` | web searches in one task |
| `AGENT_STEP_TIMEOUT_SECONDS`, `AGENT_TASK_TIMEOUT_SECONDS`, `AGENT_RETRY_DELAY_SECONDS` | `120`, `45`, `2` | time limits and the wait before a retry |
| `TAVILY_API_KEY` | empty | web search; empty means switched off everywhere |
| `WEB_SEARCH_ENABLED`, `WEB_SEARCH_MAX_PER_DAY` | `true`, `30` | switch, and searches per user per day (chat and Task mode together) |
| `WEB_SEARCH_MAX_RESULTS`, `WEB_SEARCH_TIMEOUT_SECONDS` | `4`, `10` | results per search, and how long to wait |
| `WEB_ANSWER_MIN_TIER` | `medium` | with Web on, the weakest tier that writes a chat answer: `low` (local), `medium` (small cloud) or `high` |
| `EXTRACTION_PROVIDER` | `groq` | who builds the knowledge graph: `groq`, `openrouter`, `ollama` or `router` |
| `PROJECT_TRACKING_PROVIDER` | not set | who reads project chats and suggests updates (Projects, Progress tab): not set = same as `MEMORY_EXTRACTION_PROVIDER`, `groq`, `ollama` or empty (off). With groq the chat text (no code blocks, no secrets) is sent to Groq. Also `PROJECT_TRACKING_MAX_RUNS_PER_DAY` (30), `_QUIET_MINUTES` (5), `_MIN_NEW_MESSAGES` (4): see `.env.example` |
| `MEMORY_EXTRACTION_PROVIDER` | `groq` | who writes memories from your messages: `groq` (the message is sent to Groq), `ollama` (stays on your computer) or empty (nothing is collected) |
| `MEMORY_DECAY_STABLE`, `_SLOW`, `_FAST` | `0.001`, `0.005`, `0.03` | how fast a memory fades per day (half-lives about 693, 139 and 23 days) |
| `MEMORY_THRESHOLD` | `0.5` | below this a memory needs a check and is not used in answers |
| `MEMORY_RECHECK_PER_CHAT` | `2` | "is this still true?" questions in one chat |
| `MEMORY_RESTATE_SIMILARITY`, `MEMORY_CONFLICT_SIMILARITY` | `0.90`, `0.75` | how alike a new fact and a stored one must be to count as "said again" or to be checked for a contradiction |
| `MEMORY_SAME_CATEGORY_SIMILARITY`, `MEMORY_MAX_JUDGE_CALLS_PER_MESSAGE` | `0.55`, `3` | facts in the same category that are at least this alike are also checked for a contradiction; the most checks for one message |
| `MEMORY_MIN_RELEVANCE` | `0.55` | a memory is added to an answer only if it is at least this similar to your message (0 = always the closest ones). Raise it if unrelated memories appear. Very short identity questions ("Who am I?") can score just below it and miss; measured numbers are in `docs/decisions.md` (A57) |
| `MEMORY_SUMMARY_MIN_SECONDS` | `180` | after new memories, the summary on the Memory page is rewritten at most this often (a deleted or changed memory does not wait) |
| `MEMORY_TOP_K`, `MEMORY_MAX_PER_USER` | `5`, `200` | memories added to one answer, and the most one user can keep |
| `MAX_UPLOAD_MB` | `20` | largest file |
| `MAX_DOCUMENTS_PER_USER` | `200` | documents one user can keep |
| `MAX_DOCUMENTS_PER_COLLECTION` | `50` | documents in one collection ("Unsorted" has no limit of its own) |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | `nomic-embed-text`, `768` | keep the same on every computer |
| `PROJECT_FACTS_ALL`, `PROJECT_FACTS_TOP_K` | `20`, `10` | up to the first number all project facts are sent; above it, the closest ones |
| `WEB_SEARCH_PRICE_PER_CREDIT` | `0` | price used for web searches in the routing log |
| `DEV_ENDPOINTS_ENABLED` | `false` | switches on `/dev/*` (administrators only) |
| `RESET_LINK_MINUTES` | `60` | how long a password reset link works |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | empty, `587` | optional: also email the reset link |
| `REPORT_NODE_COMMAND`, `REPORT_TIMEOUT_SECONDS`, `REPORTS_PER_HOUR` | `node`, `30`, `10` | PDF reports |

**Without an OpenRouter key**, the app still works: High-rated messages are answered by the Groq model.

**Without a local model**, Low-rated messages go to the cloud instead. Documents still need Ollama for `nomic-embed-text`.

**Privacy (web):** with the Web chip on, a short search query is sent to Tavily. It is written from your own messages only and checked for personal, memory and document text, and it is shown under the reply.

**Privacy (memory):** with `MEMORY_EXTRACTION_PROVIDER=groq`, your chat messages are sent to Groq to find facts worth remembering, and your saved memories are sent to it to write the summary. A message that contains a password, key or card number is never sent. Use `ollama` to keep it on your computer. You can switch memory off per user (`PATCH /settings/memory`).

**Privacy:** with `EXTRACTION_PROVIDER=groq` or `openrouter`, the **text of your documents is sent to that service**. Cloud chat answers also send your messages, and the document pieces used for the answer. `ollama` keeps graph building on your computer (not yet tested with a real model).

## Administrator

There is no web way to make the first one. From `backend/`:

```bash
uv run python -m app.cli promote-admin --email you@example.com   # an account that exists
uv run python -m app.cli create-admin                            # or a new one
```

It shows the database name and asks you to type it. The Admin item then appears in the sidebar (`/admin`): accounts (deactivate, reactivate, one-time password reset link) and the system page. An administrator cannot read anyone's chats, memories or documents.

**Removing demo accounts:** users can delete their own account on the Account page (log in as the demo user, then `/account`, Delete account). The admin page can deactivate an account but not delete it.

**`/dev` endpoints** are switched off. Set `DEV_ENDPOINTS_ENABLED=true` to use them; they then need an administrator's token.

## Tests and checks

Backend, from `backend/`:

```bash
uv run pytest
```

The tests use fake models, so no keys or tokens are needed. Some tests use the real database: start the containers first, or those tests are skipped. The backend lint (ruff) is set up for the memory code only: `uv run ruff check app/memory app/models/memory.py app/api/memories.py app/schemas/memory.py app/core/clock.py tests/test_memory_*.py tests/memory_helpers.py app/tracking app/models/tracking.py app/api/tracking.py app/schemas/tracking.py tests/tracking_helpers.py tests/test_tracking_*.py` (from `backend/`). Task mode and web search: `uv run ruff check app/agents app/websearch app/models/agent.py app/models/web.py app/api/agents.py app/api/web.py app/schemas/agent.py app/schemas/web.py tests/test_agents.py tests/test_web.py`. The login and account code has its own check: `uv run ruff check app/api/account.py app/api/auth.py app/api/deps.py app/services/account_service.py app/services/auth_service.py app/core/security.py app/schemas/auth.py tests/test_account.py tests/account_helpers.py`.

Frontend, from `frontend/`:

```bash
npm run lint          # lint
npx tsc --noEmit      # type check
npm run build         # production build
```

## Common problems

| Problem | Likely cause and fix |
|---|---|
| Login fails with a server error after pulling | Migrations are not applied: `uv run alembic upgrade head` in `backend/`. |
| "Node not available" when exporting a PDF | Install Node.js, or set `REPORT_NODE_COMMAND` to its full path, and restart the API. |
| "Report generation failed" | Run `npm install` in `reports/`, then try again. |
| The system page says the worker is "Not answering" | It may be busy with a long job (a Windows worker cannot answer then), or it is not running. |
| Documents stay on **Indexing** | The worker is not running. Start it (terminal 2). |
| A document shows **Failed** | Check that Ollama is running and `ollama list` shows `nomic-embed-text`. Then re-index the document. |
| The graph fails or stays on **Building graph** | Check `GROQ_API_KEY` (or your `EXTRACTION_PROVIDER`) and read the worker's terminal. Free plans have limits, so the worker may be waiting. |
| Simple messages are answered by a cloud model, not the local one | Start Ollama, and check that `OLLAMA_MODEL` matches a name in `ollama list`. |
| The local model is slow | Compare `ollama run <model> --verbose hi` with the same command plus `--think=false`. Thinking must be off (the app switches it off). If the app is still slow, set `OLLAMA_DEBUG_TIMING=true`, restart the API and read the `Ollama timing` line: a high `load` means the model was being loaded, a high `prompt_time` means a long prompt, and `output_tokens` far above what `visible_chars` needs (about 4 characters per token) means it was still thinking. |
| Chat says a model is "not configured" | A key or model name is empty in `backend/.env`. |
| "Cannot connect to the Docker daemon" | Docker Desktop is not running. Open it and wait. |
| `/health/db` says `unreachable` | The containers are not up. Run `docker compose -f docker/docker-compose.yml ps` and wait for `healthy`. |
| Cannot connect to the database | The database is on port **5433**, not 5432. Check `DATABASE_URL` uses `127.0.0.1:5433`, not `localhost`. |
| "port is already allocated" | Another program uses 5433 or 6379. Close it, or change the left-hand port in `docker/docker-compose.yml` and in `DATABASE_URL` or `REDIS_URL`. |
| Errors about a missing table or column | Migrations are not applied: `uv run alembic upgrade head` in `backend/`. |
| A backend change has no effect on indexing | You forgot to restart the worker. |
| Nothing is remembered from my chats | The worker is not running, memory is switched off (`GET /settings/memory`), `MEMORY_EXTRACTION_PROVIDER` is empty, or Ollama is not running (memories are compared with the embedding model). |
| `celery worker --beat` says "-B option does not work on Windows" | Expected. Use terminal 4 (`celery ... beat`) or the one-shot command above. |
| The login page says "Cannot reach the server" | The API is not running, or `NEXT_PUBLIC_API_URL` is wrong. |
| The browser console shows a CORS error | Open `http://localhost:3000`, or set `FRONTEND_ORIGIN` to the address you use and restart the API. |
| Login does not work and the message mentions `JWT_SECRET` | Set a secret of at least 32 characters in `backend/.env` and restart the API. |

## Folder map

| Folder | What it holds |
|---|---|
| `backend/app/api/` | the URLs (endpoints) |
| `backend/app/services/` | the app's logic |
| `backend/app/models/`, `schemas/` | database tables, and request and response shapes |
| `backend/app/rag/` | indexing, graph building and retrieval |
| `backend/app/routing/` | classifier, router and model calls |
| `backend/app/workers/` | Celery jobs |
| `backend/alembic/` | database migrations |
| `backend/tests/` | backend tests |
| `backend/uploads/` | uploaded files (not in git) |
| `frontend/src/app/` | pages |
| `frontend/src/components/` | screen parts |
| `frontend/src/lib/` | calls to the backend and helpers |
| `docker/` | PostgreSQL and Redis setup |
| `docs/` | specs (`spec/`), decisions, flow and progress |
| `mockups/` | screen designs |
| `reports/` | the small Node program that writes PDF reports (`pdf-service/` is unused) |

## Team notes

- We work on two computers: a laptop and the project PC.
- **Each computer has its own database and its own uploaded files.** Git does not copy them, so accounts, chats and documents **do not sync**. Upload the documents again on the other computer.
- Each computer has its own `backend/.env`. Share keys privately, never through git.
- The local chat model may differ between computers. The embedding model must not.

## Project documents

The requirements and design are in [`docs/spec/`](docs/spec/) (Scope, SRS, SDD). Working notes: [`decisions.md`](docs/decisions.md), [`flow.md`](docs/flow.md), [`progress.md`](docs/progress.md).

---

<p align="center"><sub>Final year project, COMSATS Sahiwal.</sub></p>

## Logout and account

- `POST /auth/logout` ends the session of the token you send (the server remembers it as revoked until it would have expired). `POST /auth/logout-all` ends every session of the user.
- `GET /auth/me`, `PATCH /auth/me` (name only), `POST /auth/change-password` (returns a new token for this device, ends the others), `GET /account/overview` (counts for the Account page), `DELETE /account` (password and the word DELETE; removes the user and all their data, and their uploaded files). All of them only work on the account of the token.
- Five wrong passwords in a row (login, change password or delete account) lock the account for 15 minutes; an email that does not exist behaves the same, so the lock does not reveal which emails are registered.
- In the app: the account menu (bottom of the sidebar) has Profile (`/account`) and Log out.
