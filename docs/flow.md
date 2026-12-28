# Flow

How each feature works, in plain words. Each feature lists: what the user does, which files are involved (in order), and each file's job. Entries are short.

**Rule:** update this file after every task. File names below are filled in when the feature is built. Until then they say "not built yet".

---

## Overview of the whole system

Think of Synoras AI as a restaurant:

- **The browser (Next.js)** is the dining room. The user sees screens and clicks buttons.
- **The backend (FastAPI)** is the waiter and the kitchen manager. It checks who you are, takes your request, decides what to do, and brings back the answer.
- **The database (PostgreSQL + pgvector)** is the pantry. It keeps users, chats, memories, documents, and the "meaning numbers" (embeddings) used to find similar text.
- **The background worker (Celery + Redis)** is the night cleaning crew. It does slow jobs so the user does not wait: summarizing old chats into memories, lowering memory confidence every day, and reading uploaded documents.
- **The AI models** are the chefs. A small local one (Ollama) cooks easy dishes. A smaller cloud model cooks medium ones. A stronger cloud model cooks hard ones. A router decides which chef gets which dish.
- **The PDF service (Node.js)** is the printer. It turns report data into a PDF file.

The big idea: the AI **remembers** you between chats, and it **never changes a memory without asking you**.

How a memory lives:
- It starts **Current** with confidence 100% (stored as 1.0).
- Every day the worker lowers it: `confidence = exp(-DECAY_RATE × days since last confirmed)`.
- If it is used in a reply while below 50%, it becomes **Needs Re-verification** and the user is asked to confirm or edit it.
- If new information contradicts it, a **conflict** is saved as pending, the user chooses, and the old text goes to the version history (**Past**).
- Deleting a memory removes it completely.

Main database tables: `users`, `projects`, `project_notes`, `tasks`, `chats`, `messages`, `memories`, `memory_versions`, `memory_conflicts`, `message_memories`, `documents`, `document_chunks`, `graph_entities`, `graph_relations`, `graph_entity_chunks`, `graph_relation_chunks`, `graph_extraction_log`, `subtasks`, `agent_steps`, `reports`, `system_log` (see SDD Section 5.2).

Typical trip of one chat message:
1. You type a message in the browser.
2. The backend finds your memories that are about this message.
3. It sends your message + those memories to an AI model and streams the answer back word by word.
4. Later (after the chat ends or sits idle 30 minutes), the worker turns the chat into new memories, and asks you if any of them contradict old ones.

---

## Folder layout

```
Synoras_AI/
  frontend/        the website the user sees (Next.js, TypeScript, Tailwind)
    src/app/       pages and layouts (App Router): each folder here becomes a web address
    src/app/globals.css  the ONLY place with color values: brand colors, light and dark palettes and the class names (bg-surface, text-ink, ...)
    src/app/(app)/  pages that need a login and are shown inside the app shell ("(app)" is only a grouping folder, not part of the address)
    src/components/  pieces several pages share (logo, button, icons, auth-card, constellation, text-field, status-screen), app-shell/ (sidebar, top bar, side panel, chat-history), chat/ (chat-provider, chat-screen, message-item, markdown, composer, empty-chat, copy-button), projects/ (projects-provider, project-shell, project-form, task-form, note-form, progress-bar)
    src/lib/       helpers: api.ts (calls the backend), auth.ts (keeps the token), chats.ts (chat endpoints), stream.ts (reads the reply stream), group-chats.ts and format.ts (sidebar date groups, the note under a reply), use-require-auth.ts (the login guard), theme.ts (light/dark), use-persisted.ts (remembered settings)
  backend/         the server brain (FastAPI, Python)
    app/
      api/         the URLs the website can call (one file per feature)
      core/        settings, security helpers (password hashing, tokens)
      db/          database connection (session.py) and the Base class for tables (base.py)
      models/      database tables written as Python classes
      schemas/     the shape of data going in and out of the API (Pydantic)
      services/    the real work for each feature, called by api/
      memory/      memory extraction, decay, conflict detection
      rag/         document reading, chunking, embedding, search
      routing/     complexity classifier and model router
      agents/      planner, researcher, reviewer, response agent (LangGraph)
      workers/     background jobs (Celery): summaries, daily decay, indexing
    alembic/       database migrations (one file per change to the tables); alembic.ini is its settings file
    tests/         automatic tests
    uploads/       uploaded documents (stored on local disk; the DB keeps only the path)
  pdf-service/     small Node.js service that turns report data into PDF files
    src/           its code
  docker/          Docker files to run the database, Redis and the services
  docs/            specs (spec/), decisions, flow, progress, spec-changes
```

Rule of thumb: `api/` receives a request, `services/` does the work, `models/` talks to the database, `schemas/` checks the data.

## Foundation
Backend skeleton is built. For now we build the backend only and test it through FastAPI's `/docs` page. PostgreSQL (with pgvector) and Redis now run in Docker containers.

**Start the database and Redis**
- **User does:** runs `docker compose -f docker/docker-compose.yml up -d` from the project root, then `uv run alembic upgrade head` in `backend/`.
- **Files, in order:**
  1. `docker/docker-compose.yml`: describes the two containers (PostgreSQL 18 + pgvector, Redis 8), their ports (database on 5433, Redis on 6379, both only on your PC) and the volumes that keep the data.
  2. `backend/alembic/env.py`: reads `DATABASE_URL` from `.env` and the table list from `app/db/base.py`, then connects.
  3. `backend/alembic/versions/0001_enable_pgvector_extension.py`: turns on pgvector.
  4. `backend/alembic/versions/0002_create_users_table.py`: creates the `users` table.
- **Result:** an empty but ready database with the `users` table. The data stays when containers stop.

**Check that the app can reach the database**
- **User does:** opens `GET /health/db` on the `/docs` page.
- **Files, in order:**
  1. `app/api/health.py`: receives the request, asks the database `SELECT 1` and which pgvector version is installed. If the database is down it answers 503 without showing the address or user name.
  2. `app/db/session.py`: builds the connection from `DATABASE_URL` (5-second connect timeout) and hands one session to each request (`get_db`).
  3. `app/models/user.py` (with `app/db/base.py`): the `users` table written as a Python class. Later tables follow the same pattern; each new model is also listed in `app/models/__init__.py`.
- **Result:** `{"status": "ok", "database": "reachable", "pgvector": "0.8.7"}`, or a 503 error.

**Start the server and see it work**
- **User does:** runs `uv run fastapi dev app/main.py` in `backend/`, then opens `http://127.0.0.1:8000/docs`.
- **Files, in order:**
  1. `app/main.py`: creates the FastAPI app and plugs in the URL files.
  2. `app/api/health.py`: `GET /health` answers `{"status": "ok"}` (no database).
  3. `app/core/config.py`: reads `backend/.env` once (keys, model names, database and Redis URLs). Keys are hidden when printed.
- **Result:** the Swagger page lists the endpoints; `.env.example` shows what to put in `.env`.

## Login and registration

**Register, log in and log out in the browser (sample UI)**
- **User does:** opens `http://localhost:3000` (both servers must run), fills in the register or login form, later clicks Log out.
- **Files, in order:**
  1. `frontend/src/app/page.tsx`: `/` only redirects to `/chat` (`/dashboard` redirects there too).
  2. `frontend/src/lib/use-require-auth.ts`: the login guard used by the `(app)` layout. No token, or `GET /auth/me` answers 401, sends the visitor to `/login`. It also gives the page the user and a `logout` function.
  3. `frontend/src/app/login/page.tsx` and `register/page.tsx`: the forms. They check the input in the browser first (empty fields, email format, 8+ characters), call `auth.ts`, and turn each failure into a message next to the field or above the button. A visitor who already has a token is sent to `/chat`. The card shows the full logo.
  4. `frontend/src/lib/auth.ts`: `login()` and `register()` call the backend and keep the token in the browser's `localStorage`; `authFetch()` adds `Authorization: Bearer <token>` to a request and throws away a token the backend refuses; `logout()` deletes the token.
  5. `frontend/src/lib/api.ts`: `apiFetch()` sends the request to `NEXT_PUBLIC_API_URL`, and turns every backend error into one `ApiError` (status, message, per-field messages). "Server not running" becomes status 0.
  6. `backend/app/main.py` (CORS): lets the page at `FRONTEND_ORIGIN` call the API from the browser.
  7. `frontend/src/app/(app)/layout.tsx` and the app shell: show the name and email and the Log out button in the sidebar.
- **Result:** after registering or logging in you land on `/chat`; a refresh keeps you logged in; Log out deletes the token and returns to `/login`.
- **To protect a new page:** make it a client component and start it with `const { user, errorMessage, logout } = useRequireAuth();`. To call a protected endpoint, use `authFetch("/path")` from `lib/auth.ts`.

**The app shell: the frame around every page after login (sample UI, decisions A21 and A22)**
- **User does:** logs in and lands on `/chat`; collapses the sidebar, opens the side panel, switches between the light and dark theme.
- **Files, in order:**
  1. `frontend/src/app/layout.tsx`: the root page. Loads the fonts, runs the theme script before the first paint, and sets the favicon.
  2. `frontend/src/app/globals.css`: **the only place with color values.** The brand colors, the light and dark palettes, and the class names components use (`bg-surface`, `text-ink`, `border-line`, `bg-accent`, ...). To change a color, change it here.
  3. `frontend/src/app/(app)/layout.tsx`: the login guard (`useRequireAuth`), the loading and error screen (`components/status-screen.tsx`), and the shell. Every page inside `(app)` gets the shell.
  4. `components/app-shell/shell-context.tsx`: the state the parts share: the user, whether the sidebar is collapsed (remembered) and whether the side panel is open.
  5. `components/app-shell/app-shell.tsx`: puts together sidebar, top bar with the page, and side panel.
  6. `components/app-shell/sidebar.tsx` and `chat-history.tsx`: logo mark, New chat, search, chat history grouped by date, Projects and Memory sections, the user and Log out; an icon strip when collapsed.
  7. `components/app-shell/topbar.tsx` with `theme-toggle.tsx` (uses `lib/theme.ts`) and `side-panel.tsx`: the theme and panel buttons, and the placeholder panel.
  8. `frontend/src/app/(app)/chat/page.tsx` with `components/chat/empty-chat.tsx` (greeting) and `composer.tsx` (the message box; Send is disabled until the chat feature exists).
  9. `components/logo.tsx` (shows the light or dark logo file), `button.tsx`, `icon-button.tsx`, `icons.tsx`: the shared pieces.
- **Result:** a calm Claude-style screen: sidebar on the left, a greeting and a large rounded message box in the middle, and an optional panel on the right. The theme and the sidebar choice are remembered.
- **To add a page to the shell:** create `src/app/(app)/<name>/page.tsx`. **To use a color:** use a name from `globals.css` (never a hex code or a Tailwind palette color); add a new name there if you need one.

**Register (backend, tested on `/docs`)**
- **User does:** sends name, email and password to `POST /auth/register` (on `/docs`: open it, click Try it out).
- **Files, in order:**
  1. `app/api/auth.py`: receives the request, turns any `AuthError` into a status code (409, 422, 401, 423).
  2. `app/schemas/auth.py`: checks the shape: name, a valid email, password not absurdly long.
  3. `app/services/auth_service.py` (`register_user`): refuses a password under 8 characters or an email already used, saves the email in lower case and the password as a hash, saves the user.
  4. `app/core/security.py`: `hash_password` (argon2id), and later `create_access_token`.
  5. `app/models/user.py`: the `users` row. The database's UNIQUE rule on `email` is the last safety net.
- **Result:** 201 with the new user and an access token (registering also logs you in).

**Log in**
- **User does:** sends email and password to `POST /auth/login`, copies the `access_token`.
- **Files, in order:**
  1. `app/api/auth.py`: receives it and checks that the server has a `JWT_SECRET`.
  2. `app/services/auth_service.py` (`authenticate`): finds the user (row locked while we count). Unknown or deactivated → "Invalid login". Locked → "Login is locked". Wrong password → `failed_attempts` + 1, and at 5 a 15-minute `locked_until`. Right password → counter 0.
  3. `app/core/security.py`: `verify_password`, `create_access_token` (signed JWT, 60 minutes).
- **Result:** `{"access_token": "...", "token_type": "bearer"}`.

**Use a protected endpoint**
- **User does:** on `/docs` clicks Authorize, pastes the token, then calls `GET /auth/me`. (Outside `/docs`: header `Authorization: Bearer <token>`.)
- **Files, in order:**
  1. `app/api/deps.py` (`get_current_user`): reads the header, checks the token, loads the user, refuses unknown or deactivated accounts with 401. `require_admin` adds a 403 for non-administrators.
  2. `app/core/security.py` (`decode_access_token`): checks signature and expiry.
  3. The endpoint itself receives the `User`. **Any later endpoint is protected by adding `user: User = Depends(get_current_user)`** and must filter its data by `user.user_id` (privacy rules BR-1 and others).
- **Result:** the user's details, or 401 / 403.

## Chat
**Goal:** the user writes a message and watches the answer appear word by word, in a chat that is saved (FR-3, FR-4, FR-20 to FR-22).

**1. Open the chat screen** (`/chat` is a new chat, `/chat/12` is chat 12)
- **User does:** goes to the page. The sidebar loads `GET /chats` (newest first, grouped by date in the browser by `lib/group-chats.ts`). A chat from the sidebar loads `GET /chats/{id}` with its messages and the routing note of each reply.
- **Files, in order:** `components/chat/chat-provider.tsx` (all chat state, reads the address) -> `lib/chats.ts` -> `app/api/chats.py` -> `services/chat_service.py` (`own_chat` returns 404 for a chat of someone else).

**2. Send a message** (`POST /chats/{id}/messages`, the answer is a stream of Server-Sent Events)
- **User does:** types, presses Enter. For the first message the browser first creates the chat (`POST /chats`) and changes the address to `/chat/{id}` without reloading.
- **Files, in order:**
  1. `app/api/chats.py` `get_turn`: checks the chat belongs to the user, saves the user message. This happens *before* streaming, so a wrong chat is a normal 404 and the message is never lost.
  2. `services/chat_service.py` `build_prompt`: system prompt + recent history (20 messages, 8000 characters, oldest dropped first).
  3. `services/event_pump.py` `pump`: runs the generator below in a thread and hands its events to the web server (decisions A24 explains why).
  4. `services/chat_stream.py` `stream_reply`: `routing/classifier.py` rates the message -> tier -> `routing/model_client.py` `StreamedReply` streams from the model; `routing/router.py` `tiers_from` gives the order of tiers to try (a failing tier falls back one tier up, before the first word only).
  5. Events sent, in order: `start` (complexity, planned tier), `fallback` (only if a tier failed), `token` (many), `done` (message id, tier, model, seconds, tokens, estimated cost). `error` replaces `done` if no model could answer.
  6. The full reply is saved in `messages` (with `model_used`) and one row in `subtasks` (kind `reply`). After the first reply a title is written in a background thread (`services/title_service.py`) with the Low tier (logged as kind `title`). The stream does not wait for it: the browser asks `GET /chats/{id}` again until the new title is there, and shows the old one meanwhile (A33).
- **Browser side:** `lib/stream.ts` reads the events (`fetch`, because `EventSource` cannot send the login header or POST) -> `chat-provider.tsx` updates the messages -> `message-item.tsx` and `markdown.tsx` draw them.
- **Result:** the reply is on screen and saved; the note under it shows tier, model, complexity, time and estimated cost.

**3. Stop, Regenerate, Edit**
- **Stop generating:** the browser cancels the request. The server notices that nobody reads any more (after about 3 seconds), closes the model stream and saves the half written reply with the note "Stopped before the reply was finished". The screen keeps the text at once.
- **Regenerate / edit the last message:** the same endpoint with `action` = `regenerate` or `edit`. The last reply (and for edit, the old text) is replaced; the old reply's `subtasks` row goes with it.

**4. Rename, delete, search:** `PATCH /chats/{id}`, `DELETE /chats/{id}`, `GET /chats?q=text` (title or any message text, case-insensitive). All limited to the user's own chats.

**Local model (Low tier):** `routing/model_client.py` builds Ollama with thinking off; `routing/think_filter.py` removes any `<think>` text. With `OLLAMA_DEBUG_TIMING=true` each local reply prints a timing line (times and token counts, no text; A68). If it is too slow or does not fit in memory, the next tier up answers.

**The mascot while you chat**
- **User does:** sends a message and watches the little figure under it.
- **Files, in order:**
  1. `components/chat/chat-provider.tsx`: turns the stream events into a mascot state (thinking, routing with the tier, idle, error).
  2. `components/chat/chat-mascot.tsx`: shows the mascot and "Thinking..." or "Writing..." under the messages.
  3. `components/mascot/mascot.tsx`: eyes that follow the pointer, hover label, hop and tip on click.
  4. `components/mascot/mascot-art.tsx`: the drawing. Poses and movement are in `app/globals.css`, section 8.
  5. `components/app-shell/user-menu.tsx`: the "Show mascot" switch.
- **Result:** the figure shows what the system is doing. `/dev/mascot` shows every pose.

## Memory
Not built yet.

## Documents and GraphRAG
Not built yet. This is the planned flow after the spec change of 2026-11-18 (decisions A19). **File names are proposals; the open questions G1 to G14 in `spec-changes.md` are not answered yet.** In short: the document is chunked and embedded (phase 1), a second job turns the chunks into a knowledge graph (phase 2), questions are answered by walking that graph (phase 3), and the chat screen shows the walk live (phase 4).

**Upload and index a document (phase 5.1, FR-14, FR-15)**
- **User does:** picks a PDF, TXT or Markdown file (max 20 MB) in the personal knowledge base or in a project.
- **Files, in order (planned):**
  1. `backend/app/api/documents.py`: checks type and size, saves the file on disk, creates the `documents` row with status Processing, queues the job.
  2. `backend/app/workers/documents.py`: the Celery job `processDocument`.
  3. `backend/app/rag/chunking.py`: reads the text (pypdf for PDF), splits it into chunks, keeps the page number.
  4. The embedding model turns each chunk into a vector and the chunk is saved in `document_chunks`.
- **Result:** the document is Indexed and can be searched by similarity. Its graph status is Pending.

**Build the knowledge graph (phase 5.2, FR-27)**
- **User does:** nothing. It starts by itself after Indexed, and the document list shows "Graph: Extracting, 12 of 40 sections".
- **Files, in order (planned):**
  1. `backend/app/workers/documents.py`: the Celery job `extractGraph` takes the chunks that have no `extracted_at` yet, one by one.
  2. `backend/app/routing/classifier.py` and `router.py`: rate the chunk and pick the cheapest suitable model (same rules as chat).
  3. `backend/app/rag/extraction.py`: asks the model for entities and relationships (LangChain graph transformer), checks the result, retries twice.
  4. `backend/app/rag/graph_store.py`: finds or creates each entity (same name and type in the same knowledge base), links it to the chunk, saves the relationships.
  5. `graph_extraction_log`: one row per call with model, time and estimated cost.
- **Result:** the document's graph status becomes Ready. If a limit is hit, the job pauses, and a retry continues with the chunks that are not done.

**Ask a question and watch the graph (phases 5.3 and 5.4, FR-17, FR-28)**
- **User does:** in the chat, chooses the knowledge base to ask and sends a question, with the Knowledge graph tab open.
- **Files, in order (planned):**
  1. `frontend/src/lib/stream.ts`: sends the POST request with the login token and reads the Server-Sent Events stream.
  2. `backend/app/api/chat.py`: starts the GraphRAG run and streams its events and the answer text.
  3. `backend/app/rag/graph_retrieval.py`: the LangGraph graph of steps: embed, entities found (vector search in `graph_entities`), graph expanded (2 steps through `graph_relations`), chunks collected, answer. Each step sends an event. Documents whose graph is not ready are searched by similarity.
  4. `backend/app/routing/router.py`: picks the model that writes the answer.
  5. `frontend/src/components/graph-panel.tsx`: draws the graph (loaded from the graph endpoint) and highlights the entities and relationships named in the events.
- **Result:** the answer streams in with its sources, while the used entities and relationships light up in the panel.

## Projects and tasks
**Goal:** the user keeps work in separate projects, each with its own chats, a task board and notes, and chats inside a project know what the project is about (FR-11, FR-12, FR-13, UC-5, UC-6).

**1. Create, open, edit, delete a project**
- **User does:** "+" in the sidebar or New project on `/projects` -> name and optional description. The project page (`/projects/12`) has Edit and Delete.
- **Files, in order:** `app/(app)/projects/new/page.tsx` + `components/projects/project-form.tsx` -> `components/projects/projects-provider.tsx` (the list, shared with the sidebar) -> `lib/projects.ts` -> `app/api/projects.py` -> `services/project_service.py` (`own_project`: another user's project answers 404; a used name answers 409).
- **Delete:** an inline confirm box says the chats, tasks and notes go too; the database removes them (`ON DELETE CASCADE`, migration 0004).

**2. The task board** (tab Tasks, `/projects/12/tasks`)
- **User does:** adds a task (title, optional description and due date) in To Do, moves it with the buttons, edits or deletes it. The progress under the project name updates.
- **Files, in order:** `app/(app)/projects/[id]/tasks/page.tsx` + `components/projects/task-form.tsx` -> `lib/projects.ts` -> `POST/GET /projects/{id}/tasks`, `PATCH/DELETE /projects/{id}/tasks/{task_id}` (a move is a PATCH with `status`) -> `project_service.py`. `GET /projects/{id}/progress` counts the tasks per status.
- **Browser side:** a move changes the screen at once and is undone, with a message, if the server fails.

**3. Notes** (tab Notes): `app/(app)/projects/[id]/notes/page.tsx` + `components/projects/note-form.tsx` -> `/projects/{id}/notes` (kind summary or decision, title, text; add, edit, delete).

**4. A chat inside a project** (tab Chats)
- **User does:** New chat in this project, then writes as usual. The top bar shows "Project / chat title".
- **Files, in order:**
  1. `app/(app)/projects/[id]/page.tsx`: the button calls `startProjectChat` of `components/chat/chat-provider.tsx`, which remembers the project and opens `/chat`.
  2. On the first message the provider creates the chat with `POST /projects/{id}/chats` (a normal chat otherwise) and the rest is the normal chat flow.
  3. `services/chat_service.py` `prepare_turn`: loads the chat's project and `build_prompt` adds `project_context_text` (name and description) to the system prompt.
- **Result:** the model is told the project's name and description in every reply of that chat. The project's chats are listed in the project, not in the sidebar chat list (`GET /chats` skips them).

## Memory (backend, decisions A47 to A55)
Conflicts are part of it (below). Screens come in the next stage.

- **Collecting:** the chat stream saves the reply, then `memory/service.py` `start_extraction` starts a thread that checks the switch (`users.auto_memory`) and puts `memory.extract` (ids only) in Redis. The worker runs `run_extraction`: it reads the user's message and the 3 before it; **a message with a secret stops here** (`safety.secret_in`), before any model is called; `ask_candidates` (small model, structured output) returns facts or nothing; each fact goes through `store.save_candidate`. Any failure is logged and ignored.
- **Deciding (`save_candidate`):** the 3 nearest non-archived memories of the user, nearest first. Below 0.55: new memory. From 0.55 to 0.75 **and the same category**: a model judges (A56). Below 0.75 otherwise: new memory. A negation or opposite word on one side only: conflict (no model). 0.90 or more: confirm. 0.75 to 0.90: a model says same (confirm), unrelated (keep looking) or contradicts / no answer (conflict). Nothing close: create it (embedding, version `created`), unless the user is at the cap.
- **Conflict:** a pending row in `memory_conflicts`. `POST /memories/conflicts/{id}/resolve`: keep_old (confirm), use_new (version `conflict_resolved`, new text and embedding), keep_both (old confirmed, new created).
- **Time:** `confidence = exp(-rate × days since last_confirmed_at)`, per type (`memory/decay.py`). `store.sweep` is one UPDATE that marks stale active memories `needs_check`; it runs before every read. `memory.daily_sweep` (beat at 03:00 UTC, or `python -m app.workers.run_daily_memory_sweep`) also refreshes the stored confidence. Confirm, edit, restore, resolve or restating reset the clock; being used in an answer does not.
- **Using (chat):** `chat_stream._recall` calls `memory_service.recall_for_chat`: switch off or no active memory = nothing (no embedding call); otherwise the closest `MEMORY_TOP_K` active memories above the confidence threshold **and at least `MEMORY_MIN_RELEVANCE` similar to the message** (A57) go into the system prompt (none passing = no block, no event, one log line), the event `memories_used` is sent after `start`, and `message_memories` is filled when the reply is saved. Any failure = an answer without memories.
- **Re-check:** `GET /memories/recheck?chat_id=`: at most 2 `needs_check` memories per chat (stable first, then lowest confidence), remembered in `memory_rechecks`.
- **Screens' data (A57):** `GET /memories/summary` (counts for the header and the sidebar badge), `GET /memories/activity` (what one message produced), and `memories_used` on every message of `GET /chats/{id}`.
- **Privacy:** every function takes the user's id; another user's memory, version, conflict or chat is a 404.

## The Memory page (frontend, decisions A58)
`components/memory/memory-page.tsx` loads `GET /memories` and `GET /memories/conflicts` once (`useLoad`), filters in the browser, and calls one function of `lib/memories.ts` per button. `memory-provider.tsx` (in the `(app)` layout) keeps the counts of `GET /memories/summary` and the on/off switch; it asks again when the address changes and after each action (`refreshSummary`). A card tells the page what changed (`onChanged`, `onDeleted`), and the page replaces the memory in its list and shows a short message. Resolving a conflict reloads the list, because the memories changed.

## Memory in the chat (frontend, decisions A59)
`MemoryProvider` (above `ChatProvider`) gives the chat the on/off state and `refreshSummary`. **Used memories:** the stream event `memories_used` (or `memories_used` of a reloaded message) fills `UiMessage.memoriesUsed`, and `message-item.tsx` shows `UsedMemories` under the reply. **Cards:** `MemoryRecheck` (above the composer) asks `GET /memories/recheck` once per chat. **Notices:** on "done", `ChatProvider` starts `watchMemoryActivity` (3 looks at `GET /memories/activity`, only when memory is on); a result sets `memoryNotice` and the mascot state `saved` or `conflict`, and `MemoryNotice` shows it with Undo or a link to `/memory?tab=conflicts`. **Sidebar:** `nav.tsx` reads `attention` (conflicts plus needs-check) from the provider.

## Memory: what may be saved, the summary, the compact page (A69 to A71)
- **Extraction:** `ask_candidates` gives the model the earlier messages as background and the new message separately. Each fact comes with `evidence`; `memory/guard.py` `supported()` drops what the user did not say. For an explicit "remember that", `explicit_request()` and `fallback_fact()` keep the user's words if the model gives nothing.
- **Summary:** after a change (API endpoints, or the extraction job) `profile.request()` blanks a paragraph that used a removed memory and queues `memory.summary`. The worker (`profile.run`) compares fingerprints, asks the model, checks names, numbers and length, and saves. The page reads `GET /memories/summary-text` (`POST .../refresh`); it asks again every 3 seconds while one is being written.
- **Page:** `memory-page.tsx` asks `GET /memories/categories` for the groups and counts; each open group is a `memory-list.tsx` that loads `GET /memories` 25 at a time; `memory-row.tsx` is one row with its menu. After any action a `version` number goes up and everything reloads.

## Multi-agent with routing

**Mascot events** (decisions A106)
1. A feature calls `emitMascotEvent(...)` from `lib/mascot-life.ts` (chat provider, plan dialog, Knowledge Base, Tasks, login, register).
2. The store keeps one emote by priority; `components/mascot/mascot.tsx` (primary ones) reads it and `mascot-art.tsx` draws the face.
3. CSS in `globals.css` moves it; `components/mascot/companion.tsx` is the small one in the sidebar, top bar and login pages.

**Task mode** (FR-18 to FR-22, decisions A84 to A100)
1. The composer sends `task_mode: true` (and `web: true`). `api/chats.get_turn` checks the daily limit and saves the message.
2. `agents/stream.py` creates the `agent_runs` row and sends `start`.
3. `agents/pipeline.py` (LangGraph): planner (one call) → web searches and researchers side by side (`evidence.py` collects documents, memories, project state, chat, web) → one review → at most one more research round.
4. Every step goes through `agents/engine.py`: tier, fallback, time limit, retries, one `agent_steps` row.
5. The responder streams the answer. `agents/layout.py` checks the headings, labels bullets, writes the Sources list and reads the task list (`replace`).
6. The answer is saved with its web and plan data, then `sources`, `done`. A failed step, a limit or Stop gives `partial`.
7. "Create project": `plan-project.tsx` → `POST /chats/{chat}/messages/{message}/project` (`api/web.py`).

**Web search in normal chat** (decisions A93 to A96)
1. "Web" chip on: the message is sent with `web: true`.
2. `websearch/chat.py`: a rewrite call writes the query from the user's messages only → `privacy.py` cleans it → `tavily.py` searches once → `service.py` logs it.
3. The results are added to the system prompt as data; events `web_searching`, `web`. The answer is written by at least `WEB_ANSWER_MIN_TIER` (small cloud), with the local model as last resort (A101).
4. `message_extras` keeps the query and links; `web-sources.tsx` shows them, also after a reload.

**Model layer: classify a message and run it on a tier** (FR-20, FR-21; SDD 6.2)
- **User does:** for now, you send a message to `POST /dev/route` on the `/docs` page. (`POST /dev/classify` only rates it, for free.)
- **Files, in order:**
  1. `app/api/dev_routing.py`: receives the request, turns failures into readable errors (429, 502, 503). Temporary: no login.
  2. `app/schemas/routing.py`: checks the input (no empty message) and shapes the answer.
  3. `app/routing/router.py`: rates the message, picks the tier, falls back to the smaller cloud model if the local model is missing.
  4. `app/routing/classifier.py`: adds up points (length, task words, code) and returns Low / Medium / High with a reason. Unsure or crashed means High.
  5. `app/routing/types.py`: the names `Complexity` and `Tier`, the Low→local, Medium→small, High→strong map, and `ModelCallError`.
  6. `app/routing/model_client.py`: builds the Ollama / Groq / OpenRouter client from `.env` settings, calls it, retries twice if the provider cannot be reached, returns text, seconds and tokens.
  7. `app/routing/pricing.py`: turns tokens into estimated cost (published paid price) and actual cost (0 on free plans).
- **Result:** you see the complexity and why, which tier and model answered, the answer, the time, the tokens, the estimated and actual cost, and whether a fallback happened.

## PDF reports
Not built yet.

## Admin (last step)
Not built yet.

---

### Entry template (copy for each feature)

**Feature name**
- **User does:** one or two sentences.
- **Files, in order:**
  1. `path/to/file` — its job in one line.
  2. `path/to/next_file` — its job in one line.
- **Result:** what the user sees or what is saved.

## Knowledge base (documents)

**Before using it:** `ollama pull nomic-embed-text`, and start the worker from `backend/`:
`uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info`

**1. Upload** (page `/knowledge`): the browser sends the file to `POST /documents`.
- The server checks the type and size, saves the file in `backend/uploads/` under a random name, adds a row with status Processing, and puts a job in Redis.

**2. Indexing** (the worker, `app/rag/indexing.py`):
- reads the text (PDF page by page, TXT and Markdown as they are);
- cuts it into overlapping pieces;
- asks Ollama for a vector for each piece, 16 at a time, and saves them; the progress number goes up after each batch;
- ends with Indexed, or Failed with a reason you can read.

**3. Watching:** while something is Processing, the page asks for the list every 1.5 s. The mascot thinks, then looks happy (saved) or sorry (failed).

**4. Search:** `POST /dev/search` turns the question into a vector and returns the closest pieces of YOUR indexed documents, with file name, page and similarity. No model writes an answer yet.

**5. Delete:** removes the row, its pieces and the file. **Re-index** runs step 2 again.

## Knowledge graph (after indexing)

1. When a document becomes Indexed, a second job is queued (`documents.graph_status` = Pending). Documents indexed before this step have a **Build graph** button.
2. The worker (`app/rag/graph_build.py`) reads the pieces that are not done, 3 at a time, and asks the model for entities and relations (`app/rag/extraction_llm.py`).
3. Each piece is saved in one go (`app/rag/graph_store.py`): equal names are one entity, generic names are dropped, links to the piece are stored, `extracted_at` is set. One log row records model, time and estimated cost.
4. Rate limit: wait, then pause and continue later by itself. A piece the model cannot read is logged and skipped.
5. End: Ready, or Failed with a reason and **Retry graph**. The document stays searchable in every case.
6. The Knowledge Base page shows the progress and a badge with the numbers; the badge opens that document's graph.

**After pulling new code, restart the worker:** unlike the backend server, it does not reload by itself.

## Collections, limits and duplicate files

- A document is in one collection or in "Unsorted". The API is `/collections`; the screen is the Knowledge Base page.
- On upload the server locks your knowledge base, then checks: same file already there (SHA-256)? your total limit? room in the collection? Only then is the file saved.
- Deleting a document removes its pieces and graph links, then any entity or relation no other document supports, then the file. It also works while the document is still being indexed.

## After the pieces are read (graph quality)

1. **Merge:** equal names are one entity already. Close ones are merged, unless a name rule forbids it; borderline pairs are asked to the model.
2. **Link:** one call suggests relations between entities from different pieces (marked as guessed).
3. **Score:** importance = mentions + relations.

**Rebuild graph:** the document is read again while the old graph stays in use; the new one replaces it only when every piece succeeded.

## How the graph screens get data

- Overview: `GET /graph` (top entities, "showing X of Y"). Narrow it with a collection, documents, types or a minimum number of connections.
- Click or search: `GET /graph?entity_id=...&depth=2` shows the neighbourhood; `GET /graph/entities/{id}` the detail; `GET /graph/search?q=` the suggestions.
- One chat answer: `GET /graph/answers/{message_id}` returns only its small connected piece.

## The Knowledge Base page

- **Left:** All documents, Unsorted, your collections. The choice limits the Documents and Graph tabs; uploads go into the chosen collection.
- **Documents tab:** `components/knowledge/documents-tab.tsx` and `document-row.tsx`.
- **Graph tab:** `graph-tab.tsx`, `entity-search.tsx`, `entity-card.tsx`; drawing in `components/graph/graph-canvas.tsx`.
- **Search tab:** passages only, no answer.

## Asking with documents in chat

1. **Choose** the scope next to the message box (No documents, All, a collection, Selected), or **attach** a file: it is uploaded, indexed and added to the scope.
2. The message is sent with the scope. The backend rates the question as usual, then `app/rag/retrieval.py` embeds it, finds entities, follows relations and collects passages, only inside the scope. The browser shows each step.
3. The passages are numbered and added to the model's instructions. The answer streams with [1], [2]; numbers without a source are removed at the end.
4. Under the reply: the cited file and page (press to read the passage), the other passages searched, and the search mode in the routing line.
5. The side panel shows only the part of the graph that answer used, with **Open in Knowledge Base**.

## The sidebar

`components/app-shell/`: `sidebar.tsx` (layout), `nav.tsx` (main sections), `chat-history.tsx` (pinned and dated chats), `projects-section.tsx`, `user-menu.tsx` (settings and Log out).

## The design (A61 to A64)
- `app/globals.css`: all colours (light and dark), the shape scale, the four font roles, the mascot movements and the reduced-motion rule. `app/layout.tsx` loads the font files.
- `lib/theme.ts`: light unless the person chose dark. `lib/use-dismiss.ts`: popovers close on Escape or an outside press and give focus back.
- `components/graph/graph-types.ts` and `type-mark.tsx`: one shape and colour per entity type, used by the canvas and the legends.
- `scripts/contrast.mjs`: reads the tokens and checks every pair. `/dev/design` and `/dev/mascot` (development only) show the tokens, controls and mascot states.

## Project tracking (A72 to A78)
1. A reply is saved in a chat that belongs to a project: `scheduler.start` makes sure one delayed job waits for the chat (`tracking.analyse`, Celery).
2. When it runs (`analysis.run`): provider set? tracking on? chat quiet for 5 minutes? at least 4 new messages (the button skips these two)? under the daily cap? Then the new messages (code blocks cut out, secret messages hidden) go to the model with the task list, the accepted facts and the digest of earlier runs.
3. Every proposal passes `guard.py` (quote really there, task_done only for a real task the user said works, no secrets or code, no repeats) and is stored as a **pending suggestion**. The chat is marked read. A failed run is recorded, not marked read, and tried once more later.
4. Progress tab: Accept / Edit / Reject. Accept runs the normal task code (`update_task`, `create_task`) or saves a fact; reject keeps the hash. Then `state.request` rewrites the plain project state at once and queues the model version (`tracking.state`), which is checked in code.
5. The next message in a chat **of that project**: `chat_service.prepare_turn` calls `services/project_context.build`, which puts the numbered task board, the plan note, accepted facts, notes and summaries of other chats into the system prompt (at most about 900 tokens, decisions A102) and `chat_stream` sends `project_state_used` (chip "Using project notes"). Other projects and normal chats never get it.
6. "Create project with N tasks" (`api/web.py`) also saves the plan as a pinned note and can move the chat into the project (A103, A104).

## Logout, sessions and the Account page (A79 to A82)
1. Login or register: the token carries the user's `token_version` and a random `jti`.
2. Every request: `get_current_session` decodes it, loads the user, refuses a deactivated account, a different `token_version`, or a `jti` found in `revoked_tokens`. The streamed chat uses the same check when the stream starts.
3. Log out (user menu): the browser sends the stop event, calls `POST /auth/logout` (the `jti` is stored), clears its `synoras_*` data and loads `/login`. Log out of all devices and change password add 1 to `token_version` instead.
4. Any 401: `sessionEnded()` clears the same data and goes to `/login` with "You were signed out." (not when already on a login page).
5. Login with a wrong password: user row counted, or for an email without an account a hashed row in `login_throttle`; the 5th wrong starts 15 minutes of 423 for both.
6. Delete account: password (counted like a login) and the word DELETE, one `DELETE FROM users` (cascades), then the folder `uploads/<id>`, then the browser clears itself and loads `/login`.

## Routing log, administration, reports and project documents (A108 to A119)

**Routing log:** page `/routing` → `GET /routing/log` and `/routing/summary` → one query over `subtasks`, `agent_steps` and `web_searches`, always filtered by the user. "Download CSV" streams the same rows.

**Admin:** `/admin` asks `/admin/users`; `require_admin` reads the role from the database. "Reset link" stores a hash in `password_reset_tokens` and shows the link once → the user opens `/reset-password#token=...` → `POST /auth/reset-password` sets the password, ends all sessions and clears the lock. Every admin action is a row in `admin_actions`.

**Monitoring:** Celery signals → `job_runs`; unhandled errors → `error_events`; `/admin/system` reads them and pings the worker, Redis, the database and Ollama (refreshed every 15 s while visible).

**PDF report:** "Export PDF" → `POST /reports` → ownership and rate limit → `app/reports/build.py` collects the data → `render.py` cleans it and runs `node reports/index.js` (retried once) → the browser downloads the file.

**Project documents:** Documents tab → `POST /projects/{id}/documents` → the same Celery indexing and graph jobs, stored with `project_id` → a project chat searches only those documents.

**Project facts:** `project_context.build` lists every fact up to 20; above that it embeds the question and takes the 10 closest.

## Every API request (A121, A123)

Browser → CORS → `HttpGuard` (refuses a too large body with 413, adds security headers) → `RecordUnhandledErrors` → endpoint. A value the database cannot hold answers 422.
