# Progress

Build order. Update this file after every task. Legend: `[ ]` not started, `[~]` in progress, `[x]` done.

Spec status: problems B1 to B9 are resolved in `docs/spec/` (see `decisions.md` and `spec-changes.md`). The seven smaller inconsistencies and the fourteen GraphRAG questions (G1 to G14) were all answered on 2026-11-18 (decisions A20). The specs were not edited for those answers, so where A20 differs from the spec text, A20 wins. **On 2026-11-18 the Knowledge Base module changed from RAG to GraphRAG** (Scope, SRS and SDD updated; nothing built yet).

Rules now in force (see `decisions.md` A6 to A9):
- **A thin sample UI beside each backend feature** (decisions A17): simple, Tailwind only, no extra UI libraries except Cytoscape.js for the knowledge graph panel (decisions A20) and react-markdown with remark-gfm for chat answers (decisions A24), no animations, roughly following the mockups. The final design polish is done at the end. The backend is still tested through `/docs` and automatic tests.
- **Docker is installed and working** (Docker 29.9.3, Compose v5.7.0). Nothing is blocked by Docker any more. PostgreSQL + pgvector and Redis run in containers (`docker/docker-compose.yml`). The database is on port **5433** (a Windows PostgreSQL service already uses 5432). Database code may be run, after its plan is approved.
- Python uses **uv** (`backend/pyproject.toml`). Cloud models: Groq and OpenRouter.

- [~] **1. Foundation**
  - [x] Project folders (frontend, backend, pdf service): checked on disk, created by hand by you
  - [x] Backend libraries installed with uv (`backend/pyproject.toml`)
  - [x] Docker Desktop installed and working (Docker 29.9.3, Compose v5.7.0)
  - [x] Docker Compose for PostgreSQL 18 + pgvector 0.8.7 and Redis 8 (`docker/docker-compose.yml`), data kept in Docker volumes; checked: both healthy, data survives a restart (decisions A14)
  - [x] Backend skeleton: FastAPI app, settings from `backend/.env`, `GET /health`, pytest (`backend/app/main.py`)
  - [x] Database connection (`backend/app/db/`), `GET /health/db` (reports pgvector version; 503 when the database is down)
  - [x] Alembic set up (`backend/alembic/`); migration 0001 enables pgvector, migration 0002 creates `users` (decisions A15)
  - [x] First table: `users` (all 9 columns of SDD 5.2), checked in PostgreSQL with `\d users`; downgrade and upgrade both work
  - [x] Frontend skeleton (Next.js, App Router, Tailwind): starter page replaced; `lib/` helpers and `components/` added (decisions A18)
  - [x] Redis and the Celery worker (used by indexing and graph jobs)
- [~] **2. Login** (FR-1, FR-2): built and tested (99 tests pass; also tried on a live server). Two small items wait for your decision.
  - [x] Register (`POST /auth/register`): rejects a used email and a password under 8 characters; password stored as an argon2 hash
  - [x] Log in (`POST /auth/login`, JWT access token) and `GET /auth/me`
  - [x] 5 failed attempts in a row lock the account for 15 minutes; a successful login resets the counter; a deactivated account gets the same "Invalid login"
  - [x] Reusable `get_current_user` and `require_admin` dependencies (`backend/app/api/deps.py`) for protecting later endpoints
  - [x] **Sample UI:** `/register`, `/login`, `/dashboard` (name, email, Log out); API helper with the backend address from `NEXT_PUBLIC_API_URL`; auth helper that stores the token and attaches it; redirect to `/login` without a valid token (`frontend/`)
  - [x] CORS in the backend (only `FRONTEND_ORIGIN`, default `http://localhost:3000`); 5 tests
  - [x] Clear messages for wrong password, locked account, duplicate email, short password, backend not running; checked by hand in a real browser; `npm run lint`, type check and `npm run build` pass
  - [x] **App shell** (decisions A21, A22): logo files, Inter, favicon and app icon, light and dark themes with all colors defined once in `globals.css`, collapsible sidebar, empty chat screen with greeting and message box, side panel placeholder, theme toggle; static pages. `/dashboard` is replaced by `/chat`. Checked at 1366 × 768, 1024 and 768 wide
  - [ ] Log out: there is no server endpoint. The browser just throws the token away, and it expires after 60 minutes. Waiting for your decision (decisions A16)
  - [ ] Protect or remove the temporary `/dev` endpoints: still open and unprotected. Waiting for your decision (decisions A13, A16)
  - [ ] How the first administrator account is created: not built; it belongs to the Admin step (for now set `role` in the database by hand)
- [~] **3. Chat** (FR-3, FR-4): built and tested (173 backend tests pass; also tried in a real browser with a fake local model, because there are no API keys and no Ollama yet). See decisions A23 and A24.
  - [x] Send a message and get a streamed reply: classifier, router, Server-Sent Events token by token, reply saved with `model_used`, a `subtasks` row (complexity, tier, model, time, estimated cost), a final `done` event with tier and time; recent history sent as context (last 20 messages, at most 8000 characters)
  - [x] Conversation history: new, reopen, rename, delete, search by title and message text; sidebar grouped by date. Short title made from the first message with the Low tier. Every query is limited to the logged-in user (a chat of another user answers 404)
  - [x] Fallback upward when a tier is unavailable or rate-limited (noted in the log and on the reply); clear error messages, no crash. Stop generating (the half written reply is saved), Regenerate, edit the last message, copy buttons, markdown and code rendering (`react-markdown` + `remark-gfm`, approved, decisions A24), small note under each reply: tier, model, complexity, time, estimated cost
  - [ ] Real answers need keys: `GROQ_API_KEY`/`GROQ_MODEL`, `OPENROUTER_API_KEY`/`OPENROUTER_MODEL` in `backend/.env`, or Ollama installed (`OLLAMA_MODEL`). Until then the chat shows the clear "not configured" error
  - [x] **UI redesign "Constellation ink"** (decisions A25): new tokens and shape scale in `globals.css`, JetBrains Mono for code, split login and register pages, page-like assistant replies, options menu per chat, phone drawer, starter prompts, framed side panel, skip link; contrast checked (small text at least 4.5:1, control edges at least 3:1). Final polish of the other future screens still comes with their features
  - [x] **Animated logo mark and auth redesign** (decisions A26): the dots of the mark drift continuously like bubbles (login, empty chat, "Thinking...", loading; off for reduced motion); login and register with a Log in / Create account switch, show/hide password, password checklist, validation on blur, focus on the first wrong field, Caps Lock note, theme switch. Not added: forgot password, remember me, terms links (nothing to link to yet)
  - [x] **Palette "Deep teal and coral"** (decisions A28, Batch 1): tokens changed in `globals.css`, coral as the live point, teal as the primary, new logo files and favicon in use, contrast script passes on both themes (one light-theme focus-ring adjustment, see A28). Checked in the browser (light and dark, desktop and phone)
  - [x] **Form look refined** (decisions A28, addendum): crisp raised fields and cards, quiet cards, no pill switch on the auth pages, field icons, one solid button and a quiet switch link; same recipe on the project forms, board, notes, composer and search
  - [x] **Batch 2** (decisions A29): login and register redesigned (dark brand panel, Aceternity `background-beams`, Motion Primitives entrance; login picture = memory, register picture = routing; errors only after leaving a field or pressing the button, and cleared on edit), calm motion in the app (sidebar, drawer, side panel, new message, live dot, greeting), original SVG pictures for the empty chat, projects, tasks, memories, graph, 404 and error pages, the exception to rule A17 recorded. Lint, TypeScript and build pass; checked in a browser (reduced motion checked in code and CSS only)
  - [~] Side panel: the graph of an answer is there; sources are under the reply; memory conflicts come with the Memory steps
- [~] **4. Memory** (FR-5 to FR-10; decisions A47 to A60). **Built and checked** (2026-12-06): backend (M1, M2-0), Memory page (M2-1), memory in chat (M2-2) and the final pass (M2-3). Left: the items marked open below.
  - [x] Migration 0012: `memories`, `memory_versions`, `memory_conflicts`, `memory_rechecks`, `message_memories`; switch = `users.auto_memory` (default on)
  - [x] Decay per type, computed from dates, read-time sweep (one UPDATE) and daily job; half-lives 23 / 139 / 693 days
  - [x] Collecting after each reply (Celery job, small model, structured output, secret filter before the model, failures ignored)
  - [x] Restating confirms, contradictions become conflicts, negation rule, cap of 200
  - [x] Memories in chat (top 5, active and above 50% only), `memories_used` event, `message_memories`
  - [x] `/memories` API: list with filters, add, edit, confirm, delete, delete all, versions, restore, conflicts and resolve, re-check (2 per chat), `/settings/memory`
  - [x] Tests: decay, writing, conflicts, time and re-check, chat, tasks, user isolation (fake model, fake clock). 492 backend tests pass (111 new); ruff clean on the memory code
  - [ ] **Run the daily job:** a second terminal with `uv run celery -A app.workers.celery_app beat --loglevel=info` (`worker --beat` is refused on Windows), or `uv run python -m app.workers.run_daily_memory_sweep` once a day
  - [x] **Stage M2-0 (backend additions, A56, A57):** judge for same-category facts (0.55 to 0.75, at most 3 judge calls per message), `memories_used` in the chat history, `GET /memories/summary`, `GET /memories/activity`, relevance floor `MEMORY_MIN_RELEVANCE` (0.55, measured with the real embedding model); 518 tests
  - [x] **Stage M2-1: Memory page (A58)** built and checked in a browser: tabs, search and filters, cards, add, edit, archive, history and restore, conflicts, delete, delete all with typed confirmation, on/off switch. Relevance floor measured: `MEMORY_MIN_RELEVANCE` default 0.55 (A57)
  - [x] **Stage M2-2: memory in chat (A59)** built and checked in a browser: "Used N memories" chip and panel, "Is this still true?" cards, saved and conflict notices with Undo and Review, mascot saved and conflict states, sidebar badge (also collapsed), `/memory?edit=` and `?tab=conflicts` links, memory off. Stable-only relevance floor tested and NOT added (A57)
  - [x] **Stage M2-3: final pass (A60):** backend tests, ruff, lint, `tsc`, build, `npm audit`, every memory screen in light and dark, collapsed sidebar and narrow frame, no console errors; two small fixes (dark dialog backdrop, a fragile test)
  - [ ] **Run the real worker end to end** with a real extraction model (the browser pass played the worker with a script): start Docker, Ollama (`nomic-embed-text`), the API, the worker and the clock; set `MEMORY_EXTRACTION_PROVIDER`; chat "I live in Lahore", then "I moved to Karachi"; watch the notice, the Memory page and the Conflicts tab
  - [ ] Project memory (comes with project documents)
  - [ ] A screen reader pass on the Memory page and the chat cards (only keyboard use and labels were checked)
  - [ ] `npm audit fix` for the dev-tooling findings (`cross-spawn`, 1 critical, 7 moderate; production dependencies have 0)
  - [ ] Re-check `MEMORY_MIN_RELEVANCE` (0.55) with your own memories (watch the log line); it misses weak questions like "Who am I?"
  - [ ] Try the extraction with real Groq and Ollama and tune the prompt in `backend/app/memory/extraction.py`
- [ ] **5. Documents and GraphRAG** (FR-14 to FR-17, FR-27, FR-28; decisions A19). Split into four phases. Each phase gets its own sample UI and tests. **All open questions are answered (decisions A20).** Phase 5.1 needs **Ollama installed first** (the embedding model is local). Phases 5.3 and 5.4 also need the Chat step (3) first, because they use its streaming.
  - [x] **Phase 5.1 Chunks and embeddings** (FR-14 personal only, FR-15, FR-16; PER-7 not measured)
    - [x] `nomic-embed-text`, 768 numbers
    - [x] Upload with validation (PDF, TXT, MD, up to 20 MB) and the Knowledge Base page
    - [x] Background indexing (Celery): status Processing, then Indexed or Failed
    - [x] Document list: delete, re-index
    - [x] Plain similarity search with source references (`/dev/search`)
    - [ ] Upload inside a project (follow-up after Stage 5)
    - [ ] Measure indexing time for a large document (PER-7)
  - [x] **Phase 5.2 Entity extraction** (FR-27; FR-22, BR-28; decisions A36)
    - [x] Graph tables, migration 0006, `graph_status`, `extracted_at`
    - [x] Structured output extraction (graph transformer compared and not used), providers, batches, log
    - [x] Resumable Celery job, rate limit pause, counts and list on the Knowledge Base page
    - [x] Merge duplicates; remove unsupported graph entries after delete or re-index
    - [x] Real document (HCI assignment, 6 pieces): Ready, 26 entities, 27 relations; Groq format error fixed (A37)
    - [ ] Tune the merge threshold with more documents (duplicate names can remain)
    - [ ] Test with `EXTRACTION_PROVIDER=ollama`, `openrouter` and `router` on real models
    - [ ] Quality-check rerun on the stronger model (G3)
  - [x] **Phase 5.3 Graph retrieval** (FR-17, BR-27; decisions A38; PER-12 not measured)
    - [x] LangGraph retrieval with similarity fallback; cited sources; stream events; toggle per chat
    - [ ] Test on a larger document: the 6-piece test document is sent whole, so it cannot show what the graph adds
  - [x] **Phase 5.4 Live graph panel** (FR-28; decisions A40; USE-8 not user-tested, PER-13 only partly measured)
    - [x] Graph endpoint, side panel and Knowledge Base graph with Cytoscape.js, highlight from the stream events
    - [ ] Keep the highlight for old chats
- [x] **6. Projects and tasks** (FR-11 to FR-13): built and tested (227 backend tests; also tried in a real browser, decisions A27). Project memory waits for the Memory step.
  - [x] Create, open, rename, delete projects (duplicate or empty name rejected; delete asks first and also deletes the project's chats, tasks and notes, BR-13); sidebar Projects section and a Projects page
  - [x] Task board (To Do, In Progress, Done): add, edit, move with buttons, due date with an Overdue marker, delete; progress counts and percent
  - [x] Project notes (summaries and decisions): add, edit, delete. The AI-written summary button comes later
  - [~] Project context in chat: chats inside a project, header with the project name, project name and description given to the model. Project memory and project documents come with the Memory and Documents steps (the Documents tab is a disabled placeholder)
- [~] **7. Memory conflict handling** (FR-9, FR-10)
  - [x] Detect contradictions before saving (A50), conflicts API with keep old, use new, keep both (A53), version history and restore
  - [ ] Conflict screen and a "pending conflicts" prompt in chat (UI stage)
- [~] **8. Multi-agent with routing** (FR-18 to FR-23)
  - Model layer built early because it needs no database (decisions A10 to A13). 54 offline tests pass. **Waiting for you:** test the real Groq and OpenRouter keys on `/docs` (`POST /dev/route`). Ollama is **still waiting**: it is not installed (this is separate from Docker).
  - [x] Complexity classifier (Low, Medium, High): rules, FR-20, PER-5
  - [x] Three model tiers with time and estimated cost (`app/routing/model_client.py`): Ollama (not tested, not installed), Groq, OpenRouter, 2 retries (FR-21)
  - [~] Router and model fallbacks: done = choose tier, local unavailable → smaller cloud. Not done = quality-check rerun on the stronger model
  - [ ] Saving each routing decision to `subtasks` / `agent_steps` (FR-22): the database is ready; those tables are not created yet
  - [ ] Planner, researcher, reviewer, response agents (LangGraph)
  - [ ] Logging (`subtasks`, `agent_steps`) and the routing and cost log screen
- [ ] **9. PDF reports** (FR-24)
  - [ ] Node.js PDF service
  - [ ] Conversation summary, project summary, AI transparency report
- [ ] **10. Admin** (FR-25, FR-26) — last step
  - [ ] Admin dashboard: list users, deactivate and reactivate (not your own account)
  - [ ] `system_log` for every admin action
  - [ ] Monitoring page: background job status and recent errors

## GraphRAG build in five stages (started 2026-12-05)
- [x] **Stage 1:** local model with thinking off (decisions A30) and the mascot (A31). 242 backend tests; checked in a browser, light and dark.
- [x] **Stage 2:** upload, chunks, embeddings (phase 5.1; decisions A35). 261 backend tests; tried with real Ollama, Celery worker and browser
- [x] **Stage 3:** entity and relation extraction (phase 5.2; decisions A36). 273 backend tests; real Groq run on the 2-piece sample
- [x] **Stage 4:** graph retrieval in chat (phase 5.3; decisions A38). 290 backend tests; real questions on the HCI assignment
- [x] **Stage 5:** live graph panel (phase 5.4; decisions A40). 300 backend tests; checked in a browser, light, dark and phone width
- [ ] **Follow-up after Stage 5:** project knowledge bases, upload inside a project (FR-14)
- [ ] Later: wire the mascot's "saved" and "conflict" states (Memory steps)
- [x] The chat's Stop button no longer waits for the title: it is written in the background (A33)

## Memory fixes, summary and compact page (A69 to A71, 2026-12-14)
- [x] Facts only from the user's own words (code guard); explicit "remember that" always kept; chat told not to guess
- [x] Summary paragraph on the Memory page (migration 0013, `memory.summary` task)
- [x] Compact rows, groups, sorting, server search and paging, select mode; checked with 200 fake memories
- [x] 650 backend tests, ruff, frontend lint, `tsc`, build, contrast; end to end with the real worker and Groq (scripted chat replies, demo user, deleted afterwards)
- [ ] On the second laptop: pull, `uv run alembic upgrade head`, restart the API and the worker
- [ ] Groq's free plan allows few requests a day per model (100 seen for `gpt-oss-20b`): a failed extraction is not retried later (explicit requests are still kept)
- [ ] A screen reader pass on the new rows and menu

## Local model speed (A68, 2026-12-14)
- [x] Checked that the app sends `think: false` (it does on this PC); tests for it; `OLLAMA_DEBUG_TIMING` line
- [ ] On the second laptop (`qwen3.5:9b`): pull, restart the API, set `OLLAMA_DEBUG_TIMING=true`, send "hi" and read the line

## Blocked / waiting
- Docker: **no longer blocked** (installed and working; database and Redis containers are running).
- Ollama: installed, with `qwen3.5:0.8b` (testing) and `nomic-embed-text`. Not blocked any more.
- The OpenRouter key is empty in `backend/.env`: High-rated messages are answered by the smaller cloud model (A39) until you add it.
- Your real-key test of Groq and OpenRouter on `/docs` (`POST /dev/route`).
- Your decision on the `AGENTS.md` "feedback" block that `next dev` added (keep it, or remove `agentFeedback: true` from `frontend/next.config.ts`): see decisions A18.
- Final design polish of all screens: at the end of the project (decisions A17).

## Optional, later
- [ ] Password reset (needs an email service; not in version 1.0)
- [ ] Testing the memory conflict detector (target 85% precision, 80% recall) and routing savings (target 30%)

## Knowledge Base redesign in seven stages (started 2026-12-05)
- [x] **1. Collections, limits, duplicate files, safe delete** (A41): backend and migration 0008; 313 tests. No screens yet.
- [x] **2. Graph data quality** (A42): merge rules, linking, generic filter, importance, safe rebuild, hub guard; migration 0009; 344 tests
- [x] **3. Graph API for large graphs** (A43): filters, caps, neighbourhoods, detail, search, health, focus; migration 0010; 361 tests. The screens still use only the old parts (stage 4)
- [x] **4. Knowledge Base page** (A44): collections, documents, graph and search tabs; 362 tests; checked in a browser, light, dark and phone, with 3 documents and a made-up 800-entity graph
- [x] **5. Chat** (A45): attach, scope menu, clickable citations, answer graph; 378 tests; checked in a browser
- [x] **6. Sidebar** (A46): main sections, pinned chats, collapsed tooltips, phone drawer, Memory placeholder; migration 0011; 381 tests
- [x] **7. Final pass:** 381 tests, lint, type check, build, migrations from an empty database and back; docs brought up to date

## Left undone after the redesign
- [ ] Upload inside a project (FR-14); project documents tab is still a placeholder
- [ ] Memory page (the page is a placeholder; the backend is built, A47), Reports and Admin pages
- [ ] Try on real models: `ollama`, `openrouter` and `router` extraction; rebuild and the hub guard
- [ ] Tune the merge thresholds and the entity types with more real documents
- [ ] Measure indexing time of a large file (PER-7), and a file near 20 MB
- [ ] Check with a screen reader and on a real phone
- [ ] Protect or remove the `/dev` endpoints (`/dev/search` already needs a login)

## Known limitations (knowledge base)
- **Duplicates can remain.** Merging is cautious on purpose (A42): "Machine" and "Metro ticket vending machine", or "with Users" and "without Users", stay separate by rule. Existing documents keep their old graph until they are rebuilt.
- **A rebuild or build interrupted by killing the worker** can stay in "Extracting"; `POST /documents/{id}/graph` continues it.
- **Some relations are wrong or reversed.** Retrieval treats them as hints; the source text is what the answer must follow.
- **The topic of a document can change the routing.** The classifier rates definition questions that contain topic words like "evaluation" as High ("What is evaluation without users?" counts as mixed signals). Without an OpenRouter key such a question now falls back to Groq (A39), but the rating itself is unchanged.
- **Low questions are answered by the small local model**, which is slow on the test PC (23 to 47 s) and may follow the citation instruction poorly.
- **A large graph is slow to appear** (about 8 s for 400 entities on the dev server) and the page is busy while it is laid out.

## Redesign from the prototype (decisions A61 to A64, 2026-12-14)
- [x] Tokens, fonts, controls, mascot; app shell and chat; Knowledge Base, graph and Memory; login pages, projects, error screens, logo files
- [x] Checks: lint, TypeScript, build, contrast (both themes), browser pass with a demo user (sample API answers for documents, graph and memory states)
- [ ] Check with a screen reader and on a real phone
- [ ] Check documents, graph and memory with your own real data (Ollama and the worker were not running)
- [ ] 8 npm advisories in the lint tooling (`npm audit`)
- [ ] The side panel's Memories tab is still the old placeholder ("No memories yet")
- [x] Documents menu in the message box: pill and our own list (A65)
- [x] Sidebar and right side panel animations (A66)
- [x] New chat screen entrance (A67)

## Project tracking (A72 to A78, 2026-12-18)
- [x] Migration 0014 (five tables and `projects.tracking_enabled`), analysis job, suggestions API, project state, prompt block for the chats of that project only, Progress tab, chat notice and "Using project notes" chip
- [x] 714 backend tests (62 new, fake models, none skipped); ruff clean on the memory and tracking code; frontend lint, `tsc`, build, contrast pass
- [x] Real check with a throwaway demo user (deleted afterwards): real Groq analysis of two scripted chats, nothing wrongly marked done, accept and reject, model-written state, the prompt of a new chat contained the state and the prompts of a second project and a normal chat did not; Progress tab checked in light, dark and 390 px wide; the check button went through the real worker
- [ ] On the second laptop: pull, `uv sync`, `uv run alembic upgrade head`, restart the API, the **worker** (it runs the analysis) and the frontend
- [ ] Try it with a real project of yours and tune the prompt in `backend/app/tracking/analysis.py`
- [ ] "Using project notes" is not kept after a reload; project documents and project memory are still not built
- [ ] Groq's daily limit is shared with memory and the graph: tracking uses at most `PROJECT_TRACKING_MAX_RUNS_PER_DAY` readings

## Logout and Account page (A79 to A82, 2026-12-18)
- [x] Migration 0015 (`users.token_version`, `users.created_at`, tables `revoked_tokens` and `login_throttle`); real logout, log out of all devices, change password with other sessions ended, name change, `GET /account/overview`, `DELETE /account`
- [x] FR-2 checked: the lock worked, but leaked which emails exist; fixed (A80)
- [x] Frontend: user menu with Profile and Log out, `/account`, `lib/session.ts` cleanup, 401 handling without a loop, Back and other-tab handling
- [x] 757 backend tests (43 new in `tests/test_account.py`, none skipped); ruff clean on the new files and the memory code; frontend lint, `tsc` and build pass; contrast unchanged (no token changed)
- [x] Real check in a browser with throwaway demo users (deleted afterwards): register, menu, Profile, name, password (wrong then right), logout, Back, old token refused, login, log out of all devices (second session refused), garbage token ("You were signed out"), lockout (real and unknown email identical), dark theme, 390 px width, delete account and the rows gone
- [ ] On the second laptop: pull, `uv sync`, `uv run alembic upgrade head`, restart the API (and the worker), `npm install`, `npm run dev`
- [ ] Not built: email change, avatar upload, two-factor, password reset by email, a rate limit on registering. The browser check did not upload documents (the file removal is covered by a test)

## Layout pass on all pages (A83, 2026-12-18)
- [x] Account menu, Account page, Projects (list, new, overview, Tasks, Notes, Progress), Memory and Knowledge Base use the same frame, header, flat rows and underline tabs; checked in a real browser in light and dark with a throwaway demo user (deleted afterwards); `tsc`, lint and build pass; no colour token changed
- [ ] Not changed on purpose: the chat screen. Not checked at 390 px for the pages of this pass (only the Account page was); the Graph tab and the document rows inside Knowledge Base were restyled only at their outer frame

## Code in tables and mascot emotes (A105 to A107, 2026-12-20)
- [x] `<br>` and code inside table cells are drawn properly; prompts ask for no code in tables
- [x] Mascot: idle life, sleep, wave, happy, celebrate, confused, click reactions, Account switch, gallery
- [ ] Not tried on a real phone or with a screen reader
- [ ] The click reactions are mouse and touch only

## Project chats know their project (A102 to A104, 2026-12-20)
- [x] Numbered task board, plan note, notes, facts and summaries of other chats in every project chat (cap about 900 tokens)
- [x] Plan saved as a pinned note with a link to its chat; "Move this chat into the project"; migration 0018
- [ ] On each laptop: `uv run alembic upgrade head` in `backend/`, then restart the API and worker
- [ ] A short question in a project chat is rated Low and goes to the local model, which can get it wrong on the test laptop
- [ ] Projects made before this have no plan note: add a note titled "Project plan" to include it

## Task mode fixes and web search (A92 to A100, 2026-12-19)
- [x] A build request with no document gets a project plan (the failing case: 5 steps, about 8 s, project created from it)
- [x] Faster Task mode, new layout, Steps panel, "Create project with N tasks"
- [x] Web search (Tavily) in normal chat and Task mode, privacy filter, daily limit, migration 0017
- [x] 840 backend tests (fake models and a fake Tavily, none skipped); ruff clean on the new code; frontend lint, `tsc`, build, contrast pass
- [x] Real check with a throwaway user in a separate database; comparison rerun in `docs/evaluation/agents.md`
- [ ] On the second laptop: pull, `uv sync`, `uv run alembic upgrade head`, add `TAVILY_API_KEY`, restart the API and worker, `npm install`, `npm run dev`
- [ ] Source labels name a source but do not prove it says the claim; web results are sometimes poor pages
- [ ] Not tried for real: OpenRouter, local-only mode, a failed Tavily call, Stop in a browser, memories or a project chat inside a task
- [x] With Web on, a chat answer is written by at least the small cloud model (`WEB_ANSWER_MIN_TIER`, A101)
- [ ] Not built: the routing and cost log view (FR-23)

## Task mode, multi-agent (A84 to A91, 2026-12-19)
- [x] FR-18 to FR-22: planner, researcher, reviewer, responder (LangGraph), tiers, retries and partial results, limits, Stop, step log (migration 0016), events, Steps panel, toggle and suggestion chip
- [x] 797 backend tests (40 new in `tests/test_agents.py`, fake models, none skipped); ruff clean on the new code; frontend lint, `tsc`, build, contrast pass
- [x] Real check with a throwaway user in a separate database: simple question (no chip), complex question in Task mode (6 steps, citation, log), forced failure (retry, partial result, failed step named), light, dark, 390 px; comparison in `docs/evaluation/agents.md`
- [x] UI audit of every page (A91)
- [ ] On the second laptop: pull, `uv sync`, `uv run alembic upgrade head`, restart the API and worker, `npm install`, `npm run dev`
- [ ] Task mode did not answer better than one reply in the small test (it cited the document for things it does not say). Try a stronger reviewer model and a larger test
- [ ] Not tried for real: OpenRouter (no key here), local only mode, memories and a project chat inside a task, Stop in a browser (all covered by tests with fake models except memories and project chat, which have no task test)
- [ ] Not built: the routing and cost log view (FR-23), a quality check for normal chat replies

## Remaining features, one run (started 2026-12-25)

### Part 1: routing and cost log (FR-23): done
- [x] Migration 0019 (token counts on `subtasks`, kind `report`), `GET /routing/log`, `/routing/summary`, `/routing/models`, `/routing/log.csv`
- [x] Page `/routing` (scope, date, complexity, model, source, cards, charts with table view, sortable paged table, CSV), sidebar item, links from a chat's menu and the project page
- [x] 897 backend tests passed on a separate database (`synoras_test`); ruff, frontend lint and `tsc` clean
- [ ] Browser check (done at the end, with the other parts)

### Part 2: admin, first admin, /dev switch, monitoring (FR-25, FR-26): done
- [x] Migration 0020; `/admin` API and pages (users with counts only, search, deactivate, reactivate, reset link, admin log, System page); `/reset-password`; `python -m app.cli` (create, promote, demote); `/dev` off by default, then admins only; the Search tab now uses `POST /documents/search`
- [x] 932 backend tests passed (test database); frontend lint and `tsc` clean
- [ ] Your account is NOT an administrator yet: run `uv run python -m app.cli promote-admin --email ...` after `alembic upgrade head`

### Part 3: PDF reports (FR-24): done
- [x] `reports/` (Node, PDFKit, JSON in, PDF out); `POST /reports` (conversation, project, AI transparency) with ownership, limits, secret hiding, one retry, 10 per hour; "Export PDF" in the chat menu and on the project page
- [x] 948 backend tests passed (16 new, one runs the real Node program); frontend lint and `tsc` clean
- [ ] Browser check comes with the final checks

### Part 4: project documents and project memory (FR-14, FR-11, FR-6, FR-13): done
- [x] Project "Documents" tab (upload, status, re-index, delete); `documents.project_id` is used (no auto collection); separate graph entities per knowledge base; project chats read the project's documents by default; deleting a project removes files, chunks and graph
- [x] Project memory = accepted facts, notes and plan; above 20 facts the closest 10 are picked by embedding (migration 0021)
- [x] 963 backend tests passed; frontend lint and `tsc` clean


### Checkpoint, Part 5: real checks (2026-12-26)

Done, with demo users in the test database:

- **Local only** (`AGENT_LOCAL_ONLY=true`, real `qwen3.5:0.8b`): every step ran on the local model and nothing went to the cloud. It works but is slow (about 3 to 4 minutes) and the small model's answers are weak.
- **Stop button** (cancel endpoint): the run ends as "cancelled" and keeps what was done.
- **Connection dropped during a task**: failed. The run stayed "running" for ever. Fixed in `agents/stream.py`, with a test. Checked again for real.
- **Tavily failure** (HTTP 500 faked inside the check's own process): the task continued and said web search was not available.
- **Memory and project chat in Task mode**: the memory and the project decision were both used.
- **Model call limit**: local attempts that were given up used up the 8 calls, so no answer was written. Fixed in `agents/engine.py`, with a test (not re-run against the real cloud, to save calls).
- **Database restarts**: under this load the PostgreSQL container restarted itself twice and recovered on its own. A health check left over on the busy PC was the cause; `init: true` was added to `docker/docker-compose.yml`. It takes effect the next time the containers are recreated.
- Also: recording an API error no longer blocks other requests (`admin/errors.py`).

Not done: the **Strong tier** check, because `OPENROUTER_API_KEY` is not configured.

### Checkpoint: final checks and browser check (2026-12-26)

- Backend: **965 tests passed, 0 skipped**; `alembic check` clean; ruff clean on the new code.
- Frontend: lint, type check and build pass; contrast 0 failing pairs (no colors changed); markdown check 8 passed.
- Browser (demo users in the test database, headless Chrome, light, dark, 390 px): routing log and CSV, 403 page, admin users and system page, reset link flow, the three report types, project document upload, a project chat answering from it. No sideways scrolling.
- Fixed from the browser check: the project header cut off its Delete button at 390 px; the used reset token stayed in the address bar; clearer text when the worker does not answer.
- Still under 40 px, from before this work: the mascot button and the `[1]` source link inside an answer.
- Not done: Strong tier (no OpenRouter key); sending a reset link by real email (no SMTP server).
- All demo data was deleted afterwards.

## Full testing and fixes (2026-12-28 to 29)

- [x] Round 1: tests, penetration test, load and speed (`testing/round1-bug-report.md`)
- [x] BUG-01 to BUG-13 fixed; 983 tests pass (`testing/final-testing-report.md`)
- [ ] `orjson` advisories: no fixed version yet
- [ ] Try again with real cloud models: Task mode, memory in a new chat, cloud reply speed (the free Groq limit was used up)
- [ ] PER-1: a burst of 20 users gave 3.3 to 3.9 s for the slowest replies; not explained
- [ ] PER-8: over 10 s when the local model has to write the report summary
- [ ] Your own manual testing: "By hand" column of 6.1.3
