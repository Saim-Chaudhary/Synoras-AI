# Decisions

Every entry has three parts: **Decision**, **Alternatives**, **Reason**. Written in simple words.
Status is one of: `Proposed` (waiting for your approval), `Approved`, `Resolved` (approved and applied to the specs), `Rejected`.

---

## Part A: Decisions about how we work

### A1. Build the project alone, in small steps
- **Status:** Approved (by you)
- **Decision:** One feature at a time. Show a plan first, write code only after you approve it.
- **Alternatives:** Build many features at once; let Claude write code without a plan.
- **Reason:** You must understand and explain every part in your defense. Small steps with a plan make that possible.

### A2. Ignore the team split and the library versions in the Scope document
- **Status:** Approved (by you)
- **Decision:** You are one person, so the three-person task split does not matter. We use the latest stable version of each library, checked in Context7 before use.
- **Alternatives:** Copy the exact versions from the Scope document (for example Next.js 16.4.6).
- **Reason:** The versions in the document are paperwork. Old or made-up versions could fail to install or have bugs.

### A3. Convert the Word documents to Markdown in `docs/spec/`
- **Status:** Approved (done)
- **Decision:** `Scope.md`, `SRS.md`, `SDD.md` are text copies of the Word files. The diagrams and mockups are images, so only their captions are copied.
- **Alternatives:** Keep only the .docx files.
- **Reason:** Markdown is easy for Claude and for you to search and read. The .docx files are kept as the originals.

### A4. The Markdown specs are now the source of truth
- **Status:** Approved (by you)
- **Decision:** We do not edit the Word files. All fixes go into `docs/spec/*.md`, and every change is listed in `docs/spec-changes.md` so you can copy them into Word later.
- **Alternatives:** Edit the Word files; leave the problems unfixed and work around them in code.
- **Reason:** Three documents that disagree make the code impossible to explain in a defense. Markdown is easier to change now, and the change list keeps Word up to date later.

### A5. Folder structure created by hand
- **Status:** Approved (done by you, checked by Claude on disk)
- **Decision:** You created the folders yourself, so you know what each one is for. Claude only checked them.
  - `frontend/` is the website (Next.js, with a `src/` folder and the App Router). It is separate so it can run and be built on its own.
  - `backend/app/` is the FastAPI server. Inside it: `api` (URLs), `core` (settings and security), `db` (database connection), `models` (tables), `schemas` (data shapes), `services` (the real work), `memory`, `rag`, `routing`, `agents` (one folder per big idea in the SDD), `workers` (background jobs).
  - `backend/tests/` holds automatic tests. `backend/uploads/` holds uploaded documents on local disk, as the SDD says.
  - `pdf-service/` is the separate Node.js PDF service the SDD requires (CO-4, SI-7).
  - `docker/` will hold the Docker files for PostgreSQL, Redis and the services.
  - `docs/` holds the specs and these notes.
- **Alternatives:** Let Claude generate the structure; one single folder with frontend and backend mixed; put the SDD parts in separate services.
- **Reason:** Each folder matches a part of the SDD architecture, so the code is easy to find and explain. One backend (not many small services) keeps it simple for one person.

### A6. Docker, PostgreSQL and Redis were blocked until Docker was installed
- **Status:** Resolved on 2026-11-17: you installed Docker Desktop (Docker 29.9.3, Compose v5.7.0; Claude checked both commands work). **Docker, PostgreSQL and Redis work is no longer blocked.** The rule "never run database code" no longer applies. The rule "show a plan and get approval before writing code" (A1) still does. The PostgreSQL + pgvector and Redis containers are not set up yet; that is the next Foundation step. Ollama is still not installed (separate from Docker).
- **Original decision (kept for history):** Docker is not installed yet. You will tell Claude when it is. Until then, all Docker, PostgreSQL and Redis work is marked **Blocked/Waiting** in `progress.md`. Claude may write database code (models, migrations), but must **not** try to run it against a database.
- **Alternatives:** Install PostgreSQL and Redis directly on Windows; use SQLite for now.
- **Reason:** The SDD needs PostgreSQL + pgvector, and SQLite would hide pgvector problems. Waiting for Docker is simpler. Code that has not been run is untested, so migrations written now must be checked once Docker is ready.

### A7. Backend first; the real UI is built at the end
- **Status:** Approved (by you). **Partly replaced by A17 (2026-11-18):** a thin sample UI is now built beside each backend feature; only the final polish waits for the end.
- **Decision:** The final UI is built at the end of the project. The mockups in the spec are only a reference for now. Build the backend first and test every feature through FastAPI's `/docs` page. Do **not** build real frontend screens until you say so.
- **Alternatives:** Build each feature's screen together with its API (as the old build order did).
- **Reason:** One person, one thing at a time. Swagger (`/docs`) is enough to prove each API works, and the API shape is stable before the screens depend on it.
- **Effect:** The "Frontend skeleton (Next.js)" step is postponed. Chat streaming must be testable through `/docs` or a simple client.

### A8. Python tooling: uv, with backend libraries already installed
- **Status:** Approved (by you)
- **Decision:** Python is managed with **uv**. The backend libraries are installed in `backend/` (`pyproject.toml` and `uv.lock`): FastAPI, SQLAlchemy, Alembic, psycopg, pgvector, Celery, Redis, LangChain, LangGraph, langchain-groq, langchain-openai, langchain-ollama, pypdf and others. Add a library with `uv add`, never with plain `pip`.
- **Alternatives:** pip + requirements.txt; Poetry.
- **Reason:** uv is fast and gives a lock file, so the project installs the same way every time.

### A9. Cloud models are Groq and OpenRouter
- **Status:** Approved (by you)
- **Decision:** Cloud models come from **Groq** (`langchain-groq`) and **OpenRouter** (through `langchain-openai` with OpenRouter's base URL). The local model runs in Ollama (`langchain-ollama`). Which exact model is "smaller" and which is "stronger" is still open (Part C).
- **Alternatives:** Use OpenAI or Anthropic directly.
- **Reason:** Groq and OpenRouter offer free or cheap access, which suits a student project.

### A10. Free models for all three tiers
- **Status:** Approved (by you)
- **Decision:** Every tier uses a free model. Local (Low): Ollama, model name set later in `.env`. Smaller cloud (Medium): Groq `openai/gpt-oss-20b`. Stronger cloud (High): OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` (backup: `google/gemma-4-31b-it:free`). Model names live in `backend/.env` (`GROQ_MODEL`, `OPENROUTER_MODEL`, `OLLAMA_MODEL`), not in code.
- **Alternatives:** Paid models (`deepseek/deepseek-v4-pro`, Claude); Groq `gpt-oss-120b` for High (bigger daily quota).
- **Reason:** You asked for free tiers only. Free limits (from the docs, 2026-11-17): OpenRouter free models allow 20 requests/min and 50/day (1000/day only after buying $10 of credits); Groq's docs list 30 requests/min, 1000/day, 8K tokens/min for gpt-oss-20b, but I could not confirm it is on the Groq free plan: your key test will show. OpenRouter's data policy for free models is not checked yet: check it before real user memories go through it. Free models get removed, so a missing model gives a clear "model not found" message.
- **Note:** LangChain's docs recommend the `langchain-openrouter` package for OpenRouter. We keep `langchain-openai` with OpenRouter's base URL (A9) because it works.

### A11. The complexity classifier uses simple rules, not a model
- **Status:** Approved (by you)
- **Decision:** `rate(text)` adds up points for message length, "hard task" words (analyze, design, debug), "ordinary task" words (explain, write), code, arithmetic and several questions, then maps the score to Low / Medium / High. Mixed signals, a long message with no task words, or a crash all give High (BR-7, SRS 11.0.E2). Each rating has a `reason`.
- **Alternatives:** Ask a small model to rate each message.
- **Reason:** The SDD does not say how to classify. Rules are instant (PER-5: under 1 second), free, work offline, give the same answer every time, and can be explained line by line. The cost is lower accuracy, and its mistakes go to the stronger model, not the weaker one. It sits behind one function, so a model-based classifier can replace it later. Rules and points are in `backend/app/routing/classifier.py`.

### A12. Estimated cost vs actual cost
- **Status:** Approved (by you)
- **Decision:** With free models the real cost is $0, but the log (FR-22) and the saving against "always the strongest model" (FR-23, PER-10) need an estimate. Each model has a reference price (its published paid price) in `app/routing/pricing.py`. Every reply carries `estimated_cost_usd` (tokens × reference price, SRS Assumption 2) and `actual_cost_usd` (0 on free plans). Unknown models give `None`, not a guess. Local tier is 0 and 0.
- **Alternatives:** Report only $0.
- **Reason:** A $0 cost for everything would make the routing saving impossible to measure. The saving is therefore an estimate (BR-24 already says to label it).

### A13. Retry rule and temporary test endpoints
- **Status:** Approved (by you)
- **Decision:** (1) FR-21's "retry 2 times" applies to cloud calls that cannot connect or get a server error (5xx). A rate-limit error (429) is not retried, because waiting is the only fix and a retry would waste free quota. The LangChain clients are set to 0 retries and our own loop in `model_client.py` does the retrying. (2) `/dev/classify` and `/dev/route` are temporary test endpoints with no login. `/dev/route` with `force_tier` is the Groq/OpenRouter key check, so the separate `/dev/check-llm` from the earlier plan was dropped. They are for local testing on 127.0.0.1 only and must be removed or protected in the Login step. (3) Settings keys default to empty so the app and tests run without a `.env`; missing keys give a clear message when a model is called.
- **Alternatives:** Let the clients retry by themselves (6 times by default, including rate limits); protect the endpoints now.
- **Reason:** Matches FR-21 exactly, protects free quota, and keeps testing simple until login exists.

### A14. Docker setup: images, ports and data
- **Status:** Approved (you asked for this setup; the port change below was needed to make it work)
- **Decision:** `docker/docker-compose.yml` runs two containers. **PostgreSQL 18.7 with pgvector 0.8.7** from the image `pgvector/pgvector:0.8.7-pg18` (the tag is pinned so everyone gets the same versions; it comes from the pgvector docs), and **Redis 8.10** from `redis:8-alpine`. Database `synoras`, user `synoras`, password `synoras_password` (local development only). Data lives in the Docker volumes `synoras_pgdata` and `synoras_redisdata`, so it survives restarts (checked with `down` and `up`). Redis also saves to disk (`appendonly`) so background jobs are not lost. Both ports are bound to `127.0.0.1`, so only your own PC can reach them. PostgreSQL 18 images keep data under `/var/lib/postgresql`, so the volume is mounted there.
- **Port changed from the plan:** the database is on host port **5433**, not 5432. Your PC already runs a Windows PostgreSQL service (`postgresql-x64-18`) on 5432. If the container used 5432 it could not start, or the app would silently talk to the wrong database. That Windows service is untouched. `DATABASE_URL` in `.env`, `.env.example` and the default in `config.py` now use 5433.
- **`127.0.0.1`, not `localhost`:** `localhost` tries IPv6 first, Docker only listens on IPv4, and the first migration run hung for minutes because of it. All addresses use `127.0.0.1`, and the connection has a 5-second timeout so a down database is reported quickly.
- **Alternatives:** Stop the Windows PostgreSQL service to free port 5432 (changes your system); use the Windows PostgreSQL instead of Docker (needs pgvector installed by hand); `postgres:18` plus a manual pgvector install.
- **Reason:** Containers give everyone the same database, and pgvector is already included in this image.

### A15. Alembic, migrations and the `users` table
- **Status:** Approved (you asked for this)
- **Decision:** Alembic lives in `backend/alembic/` (its standard place, not inside `app/db/`). `env.py` takes the database address from `DATABASE_URL` in `.env` (so the app and Alembic always use the same database) and reads the tables from `app/db/base.py`. Two migrations: **0001** turns on pgvector (`CREATE EXTENSION vector`), **0002** creates `users` (made with `alembic revision --autogenerate`, then read and checked by hand). Constraint names follow one fixed pattern (`NAMING_CONVENTION` in `base.py`) so later migrations can rename or drop them.
- **`users` table:** the 9 columns of SDD 5.2. Small additions, none of which change the meaning: `email` is **unique** (SDD 6.1 says "Email already used"); `role` is checked to be `User` or `Administrator` and `status` to be `Active` or `Deactivated`; `role`, `status`, `auto_memory` and `failed_attempts` have database defaults (`User`, `Active`, true, 0); `locked_until` is `TIMESTAMP WITH TIME ZONE` (the SDD only says TIMESTAMP) so comparing it with the current time can never go wrong because of time zones.
- **Not decided yet:** whether an email is compared in lower case. The Login step should save emails in lower case.
- **Alternatives:** Put Alembic inside `app/db/` (non-standard); create tables with `create_all()` (no history, cannot change later).
- **Reason:** Migrations give a history of every change to the database, and one `alembic upgrade head` builds the whole database on a new PC.

### A16. Registration and login
- **Status:** Approved (you asked for this, following SRS FR-1, FR-2, UC-1 and SDD 6.1)
- **Decision (what it does):**
  - `POST /auth/register`, `POST /auth/login`, `GET /auth/me`. No new migration: every column needed (`failed_attempts`, `locked_until`, ...) already exists, and `alembic check` finds nothing to add.
  - **Passwords:** argon2id through `pwdlib` (BR-9), at least 8 characters (BR-10), at most 128 (stops huge passwords from wasting server time). "Password is too short" is checked in our own code so the message is exactly the SDD's.
  - **Emails** are saved and compared in lower case, so `Ali@Mail.com` and `ali@mail.com` are one account. A bad email format is rejected (UC-1 1.1.E2).
  - **Login order follows SDD 6.1:** unknown email or deactivated account → "Invalid login" (same text and status as a wrong password); locked account → "Login is locked, try again later"; wrong password → count it. The 5th wrong password still answers "Invalid login" and starts the lock; the counter goes back to 0. Wrong passwords while locked are not counted. A good login sets the counter to 0 and clears `locked_until`.
  - **Two protections beyond the SDD:** the user's row is locked (`FOR UPDATE`) while we count, so guesses sent at the same instant cannot dodge the counter; and for an unknown email we still do a dummy password check, so reply time does not reveal which emails exist.
  - **Token:** JWT, HS256 only (decoding accepts nothing else, so "alg: none" forgeries fail). It carries user id (`sub`), role, issued-at and expiry; expiry is 60 minutes (`ACCESS_TOKEN_EXPIRE_MINUTES`). `JWT_SECRET` must be at least 32 characters; if it is not, login and register answer 503 with a clear message instead of issuing weak tokens. Claude generated a random secret into your `backend/.env` (git-ignored). Each computer should use its own.
  - **Register returns the token too**, because SRS UC-1 says registering logs the user in.
  - **`get_current_user`** reads the token, loads the user, and answers 401 for a missing, bad, expired or forged token, and also when the account no longer exists or is Deactivated (so deactivating an account stops its old tokens at once). **`require_admin`** adds a 403 for anyone whose role is not Administrator.
  - **Status codes:** 201 registered; 409 email already used; 422 short password or bad input; 401 invalid login or no/bad token; 423 account locked; 403 not an administrator; 503 server missing `JWT_SECRET`.
  - **On /docs** the login is JSON (`email`, `password`) and the Authorize button takes the pasted token (HTTP Bearer).
  - **Tests** run on the real database inside a transaction that is rolled back, so no test rows are left.
- **Left open (needs your decision):**
  1. **Log out (FR-2):** there is no server endpoint. A JWT is stateless: the browser deletes it, and it dies after 60 minutes. A "revoked tokens" list in Redis could be added later if you want logout to cut a token off at once.
  2. **The temporary `/dev/*` endpoints** (A13) are still open to anyone on 127.0.0.1. They can now be protected with `Depends(get_current_user)`, but that means you must log in before testing your Groq and OpenRouter keys. They are not changed yet.
  3. **First administrator:** nothing creates one yet (the Admin step will). For tests and manual checks, change `role` to `Administrator` in the database.
- **Alternatives:** OAuth2 form login (Swagger fills in the login box for you, but the field is called "username" and it duplicates the JSON login); sessions in Redis instead of JWT (logout works at once, but needs Redis on every request); returning only the user from register (a second call is needed to log in).
- **Reason:** JWT needs no database or Redis lookup to check a token, and the rest follows the spec so you can explain it in the defense.

### A17. A thin sample UI beside each backend feature
- **Status:** Approved (by you). This replaces the "backend first, no frontend screens" part of A7. Updated in A20: Cytoscape.js is allowed for the knowledge graph panel. Updated 2026-11-19: `react-markdown` and `remark-gfm` are allowed for chat answers (A24), and the animated logo mark is the one allowed animation (A26).
- **Decision:** From now on, every backend feature gets a thin **sample UI** in `frontend/`, built beside it. It is simple and unpolished, and follows the mockups only roughly. Rules for every page: **Tailwind only, no extra UI libraries except Cytoscape.js (for the knowledge graph panel only) and react-markdown with remark-gfm (for rendering chat answers only), no animations except the logo mark (A26).** The final design polish (colours, fonts, layout, the real look of the mockups) is done at the end of the project. The backend is still tested through `/docs` and automatic tests as before.
- **Alternatives:** Keep all UI for the end (A7); build the polished UI feature by feature.
- **Reason:** A small page next to each feature shows that the feature really works from a browser (CORS, tokens, error messages), and it spreads the UI work over the whole project instead of leaving it all for the end. Keeping pages plain keeps them cheap to build and easy to explain.

### A18. The login sample UI, CORS and how the frontend talks to the backend
- **Status:** Approved (you asked for this; the choices below are mine)
- **Decision (what exists):**
  - **Pages:** `/register`, `/login`, `/dashboard` (shows the logged-in name and email, with a Log out button). `/` just redirects to `/dashboard`, which sends visitors without a valid token to `/login`. Layout of `/login` follows mockup 1 (logo box, two fields, dark Log In button, "or", Create an account).
  - **Backend address:** `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`, see `frontend/.env.example`). It is `127.0.0.1` for the same IPv6 reason as the database (A14). The value is built into the page code, so restart `npm run dev` after changing it.
  - **Token:** saved in the browser's `localStorage` (`frontend/src/lib/auth.ts`) and sent as `Authorization: Bearer <token>`. It survives a refresh. The cost: any script running on the page could read it. That is acceptable for a sample UI; the polish step may move it to an httpOnly cookie (which also needs CSRF protection on the backend).
  - **Route protection is on the client:** `useRequireAuth()` (`frontend/src/lib/use-require-auth.ts`) sends visitors to `/login` when there is no token or when `GET /auth/me` answers 401, and throws the bad token away. Real protection is always the backend (`get_current_user`); the redirect only keeps people from seeing an empty page. Pages that need a login must use this hook.
  - **CORS (backend):** `CORSMiddleware` allows only the origin in `FRONTEND_ORIGIN` (default `http://localhost:3000`), the methods GET/POST/PUT/PATCH/DELETE and the headers `Authorization` and `Content-Type`. Credentials (cookies) stay off because the token is in a header. Open the site as `http://localhost:3000`, not `127.0.0.1:3000`, or change `FRONTEND_ORIGIN`.
  - **Error messages (SDD table 8.2.1):** wrong password, unknown email and deactivated account all show "Wrong email or password." (same on purpose); locked account shows "Too many wrong attempts. Login is locked for 15 minutes. Please try again later."; duplicate email shows under the Email field ("This email is already registered. Try logging in instead."), also when typed in other capitals; short password shows under the Password field; empty fields and a badly formed email are caught in the browser first, and the other fields keep what was typed; backend not running shows "Cannot reach the server. Is the backend running?".
  - **Simplified on purpose:** the starter's Google font and dark-mode colours were removed (the font needs internet at build time, and dark mode made the fixed light colours unreadable). Colours and fonts belong to the polish step.
- **Checked:** `npm run lint`, TypeScript, and `npm run build` pass (5 routes). In a real browser, with both servers running: redirect to `/login`, empty-field errors, short-password and bad-email errors, register, dashboard, page refresh keeps the login, log out, wrong password, lock after 5 wrong passwords, duplicate email, backend stopped. Backend: 5 new CORS tests (104 tests in total).
- **Versions:** `frontend/package.json` already pins Next.js 16.4.6, React 19.3.0 and Tailwind 4.3.3 (they were chosen from the Scope document, and they work). The Tailwind loader set in `next.config.ts` was left as it was. Docs checked: the Next.js docs that ship inside `node_modules` (this Next.js version has breaking changes, as `AGENTS.md` warns) and Context7 for Next.js, React and Tailwind.
- **Open for your decision:** `next dev` added a block to `frontend/AGENTS.md` (the `experimental.agentFeedback` setting in `next.config.ts` makes it) that tells coding agents to collect "feedback" and run `npx next internal agent-feedback-instructions` at the end of a task. Claude did **not** run it: it is text in a file, not your instruction. You can keep the block, or turn the setting off by deleting `agentFeedback: true` from `next.config.ts`.
- **Alternatives:** Next.js `proxy` (middleware) protection with cookies (more setup and needs a cookie-based login); a UI library such as shadcn/ui (ruled out by A17).

---

### A19. The Knowledge Base module uses GraphRAG instead of simple RAG
- **Status:** The change itself is **Approved** (by you, 2026-11-18) and is written into the Scope, SRS and SDD (every edit is listed in `spec-changes.md`). The design details below are **my proposals**: they are written into the specs so you can read them, but they stay **Proposed** until you answer the open questions G1 to G14 (bottom of `spec-changes.md`). They were answered on 2026-11-18: see A20. Nothing is built yet.
- **Decision (what changed):**
  1. **Chunks and embeddings stay as before** (pgvector). When that is done the document is `Indexed` and can already be searched by similarity. PER-7 (2 minutes) now covers only this part.
  2. **A second background job extracts entities and relationships** from each chunk with the LangChain graph transformer and stores them in PostgreSQL. **No separate graph database** (CO-3).
  3. **Extraction goes through the complexity classifier and router** (cheapest tier first). Every call is logged with model, time and estimated cost (BR-28, FR-22) in a new table `graph_extraction_log`.
  4. **Questions are answered with GraphRAG**, run by **LangGraph** as a graph of five steps: embed the question, find the closest entities (vector search), expand through the relationships (2 steps), collect the supporting chunks, generate the answer with source references. For a document whose graph is not ready, similarity search over its chunks is used instead.
  5. **Live graph panel:** the chat screen's right-hand panel gets two tabs, Memories and Knowledge graph. While an answer is written, the entities and relationships used are highlighted, driven by events sent over the same stream as the answer text.
  6. **IDs:** new FR-27 (graph extraction), FR-28 (live graph panel), BR-27 (graph data is private), BR-28 (extraction calls are logged), PER-12, PER-13, USE-8, SI-9. Changed: FR-3, FR-15, FR-16, FR-17, FR-18, FR-22, FR-25 (BR-25 now also covers knowledge graphs), UC-7, UC-8, UC-9, UC-11, UC-13, PER-7, SI-1, SI-2, SI-3, SI-6, CO-2, CO-3, CI-4, UI-2, UI-4. Unchanged: FR-14, FR-19 to FR-21, FR-23 (open, see G4), FR-24, FR-26. Existing IDs were not renumbered.
- **Proposed design (in the SDD):**
  - **Tables:** `graph_entities` (entity_id, user_id, project_id, name, entity_type, description, embedding, created_at), `graph_relations` (relation_id, user_id, project_id, source_entity_id, target_entity_id, relation_type, description, created_at), the link tables `graph_entity_chunks` and `graph_relation_chunks` (back to `document_chunks`), and `graph_extraction_log`. New columns: `documents.graph_status` (Pending, Extracting, Ready, Failed) and `document_chunks.extracted_at` (empty until the chunk was processed: gives progress and lets the job continue after a stop).
  - **Privacy:** every entity and relation carries its owner (`user_id`, and `project_id` for a project), so each knowledge base has its own graph and every query is scoped like the rest of the system (BR-18, BR-20, BR-27).
  - **One entity per knowledge base:** same name (ignoring capitals) and same type is stored once and linked to every chunk that mentions it. Deleting a document removes its chunk links, and entities and relations that no other chunk supports are removed.
  - **Events (SDD Table 4.2.1):** `retrieval_started`, `entities_found`, `graph_expanded`, `chunks_collected`, `model_selected`, `token`, `sources`, `done`, `error`. They come from LangGraph custom events, and one POST request returns one Server-Sent Events stream that carries both the events and the answer text.
- **Libraries checked in Context7:** FastAPI (native `fastapi.sse.EventSourceResponse` and `ServerSentEvent`, and it works over POST), LangGraph (`StateGraph`, `get_stream_writer()`, `stream_mode="custom"` and `"updates"`), Cytoscape.js (adding and removing classes to highlight nodes and edges, adding elements, layouts) and react-force-graph (highlighting through callbacks). **Not found in Context7:** LangChain's graph transformer (`LLMGraphTransformer`). I checked PyPI instead: it is in `langchain-experimental` 0.4.2 (2026-05-22), which needs `langchain-core>=1.4` (installed: 1.8.1) and `langchain-community>=0.4.2` (a new dependency). Its exact API must be confirmed from the installed package before any code is written.
- **Alternatives:** keep simple RAG; a graph database such as Neo4j (rejected: CO-3 says PostgreSQL is the only database); WebSocket (two-way, not needed); the browser's `EventSource` (cannot send the login header and only does GET); our own structured-output extraction instead of the transformer; react-force-graph for drawing.
- **Reason:** GraphRAG can answer questions that need facts from several chunks or documents joined through the entities they share, and the live panel shows the user what the answer was built from, which fits the project's focus on transparency. Keeping the graph in PostgreSQL keeps one database and one set of backups, privacy rules and migrations.
- **Open questions (nothing here is decided):** G1 PER-7 and extraction time; G2 free-tier limits; G3 rating extraction tasks and the undefined "quality check" (and an exception to BR-7); G4 where extraction is logged and FR-23; G5 embedding model and vector size; G6 new dependencies; G7 graph drawing library vs rule A17; G8 streaming format; G9 entity merging; G10 how far GraphRAG goes and its numbers; G11 re-index cost; G12 privacy of document text sent to cloud models; G13 sources are not stored; G14 bookkeeping and proposed numbers.
- **Build plan:** four phases (see `progress.md`): chunks and embeddings, entity extraction, graph retrieval, live graph panel. The last two need the Chat step (streaming) first.

---

### A20. Answers to the open questions (GraphRAG G1 to G14, and inconsistencies 1 to 7)
- **Status:** Approved (by you, 2026-11-18). You said to use Claude's proposed answer for everything you did not decide yourself. The specs and `spec-changes.md` are **not** edited again (your instruction), so where this entry differs from the spec text, **this entry wins** until you ask for the specs to be updated.
- **Your decisions:**
  - **G1:** accepted. PER-7 covers only indexing. Graph extraction runs in the background with no time limit.
  - **G3, the "quality check":** an answer passes when it is non-empty, valid in the expected format, and not a refusal. If it fails, the subtask is retried on the stronger tier. This is the meaning of "quality check" everywhere (FR-21, UC-11 flow 11.2, algorithms 6.2 and 6.8). "Expected format" only matters where a format is expected (for example the structured result of graph extraction); plain chat text only has to be non-empty and not a refusal. *(This is Claude's reading of your sentence.)*
  - **G5:** embeddings come from a **local model run by Ollama**, the same one for chunks, memories and entities (SI-6). Claude picks the exact model and vector size with Context7 when phase 5.1 is built. **This needs Ollama installed first.**
  - **G6:** approved. `langchain-experimental` and `langchain-community` are added when the graph phase (5.2) is built, not before.
  - **G7:** approved. **Rule A17 is now: "Tailwind only, no extra UI libraries except Cytoscape.js (for the knowledge graph panel only), no animations."** The highlight is an instant color change, and the layout runs without animation.
  - **G12:** accepted for a university project. Only your own test documents go to cloud models.
- **Taken from Claude's proposals:**
  - **G2:** extraction starts by itself after Indexed, is resumable, and pauses on a rate limit (HTTP 429).
  - **G3 (second part):** for extraction only, a chunk the classifier is unsure about is treated as Medium, not High. This is an exception to BR-7.
  - **G4:** a new table `graph_extraction_log`. FR-23 (routing log screen) stays as it is.
  - **G8:** Server-Sent Events over a POST request.
  - **G9:** entities are merged only when name and type are the same inside one knowledge base.
  - **G10:** entity-centred GraphRAG only. Starting values: 5 entities, 2 steps, 50 entities, 20 chunks, 150 nodes in the panel.
  - **G11:** a re-index extracts again, and "retry graph" continues with the chunks that are not done.
  - **G13:** link tables store the sources of each reply (chunks, entities, relationships). Their design comes when the Knowledge Base step is built.
  - **G14:** new IDs were appended, and the proposed numbers in PER-12, PER-13 and USE-8 stand.
  - **Inconsistencies 1 to 7:** all approved with the fix proposed in `spec-changes.md`. (1) "Keep both" marks the old memory `past`. (2) `reports` gets `file_path`. (3) `documents` gets `status_message`. (4) Versions in the Scope table say "latest stable". (5) A simple chat message gets one classifier rating and one model call; the full multi-agent pipeline runs only when asked, or when the rating is High and the request needs several steps. (6) Conflicts are checked after the conversation only, at first. (7) The user writes project summaries in version 1.0.
- **Not changed on purpose:** `CLAUDE.md` still has the old wording of rule A17 and of the "do not add packages or pick libraries before the user answers" warning. You asked to keep documentation work minimal, so only `progress.md` and `decisions.md` were updated. Ask for `CLAUDE.md` to be updated when you want.

---

### A21. The UI follows a "Claude-web-style" experience (inspiration only)
- **Status:** Approved (by you, 2026-11-18)
- **Decision:** The layout and interaction patterns of the app are inspired by Claude's web app. **Only the layout and the patterns are borrowed, not its branding, colors or logo.** Synoras keeps its own name and logo (navy `#14213D`, amber `#E9A23B`). The pattern to build towards:
  1. **Left sidebar:** New chat button, search, chat history grouped by date, Projects and Memory sections, collapsible.
  2. **Centered chat column** with a large rounded input at the bottom, streaming replies, markdown and code rendering with copy buttons, Stop generating, Regenerate, and editing a previous message.
  3. **Right-hand side panel** that opens beside the chat (like Claude's artifacts panel). It will hold the live knowledge graph (A19), memory conflicts and source references.
  4. **Light and dark themes** with a calm, warm-neutral palette, navy and amber from the logo as accents, generous spacing and clear typography.
  5. **A greeting on an empty chat**, and good empty, loading and error states.
- **Built now:** only the app shell (sidebar, empty chat screen, side panel placeholder, theme toggle) as static, thin pages. The real chat plugs into it in the chat sprint (step 3 in `progress.md`).
- **Color rule (yours):** the brand colors are defined as theme variables **in one place**, `frontend/src/app/globals.css`. **Components never hard-code a color value** (no hex codes, no Tailwind palette colors like `bg-gray-100`). They use the meaning-based names defined there (`bg-surface`, `text-ink`, `border-line`, `bg-accent`, ...). A search of `frontend/src` for hex codes and palette classes finds nothing outside `globals.css`.
- **Rule A17 still applies:** Tailwind only, no extra UI libraries except Cytoscape.js, no animations.
- **Open for the chat sprint:** markdown rendering and code blocks with copy buttons normally need a library (for example `react-markdown`), and A17 forbids extra UI libraries. This needs your decision when we reach the chat step.

### A22. How the app shell is built
- **Status:** Approved (you asked for this; the choices below are mine)
- **Brand and font:** the five logo files are in `frontend/public/`. The login and register pages use the full logo; the sidebar, the empty chat and the side panel use the mark. Each logo has a light-background and a dark-background file, and the page shows the one that fits the theme. `icon.svg` is the favicon (set in `layout.tsx`) and the app icon (`manifest.json`); the starter's `favicon.ico` was removed. **Inter** comes from `next/font` (downloaded at build time and served from our own site). Two limits of the logo files: the word "Synoras" in `logo-full.svg` is SVG text, and an image cannot use the page's Inter, so it falls back to a system font (fix: turn the text into outlines in the file); and iOS home-screen icons need a PNG, which does not exist yet.
- **Theme:** `data-theme="light"` or `"dark"` on `<html>`. A small script runs before the first paint so there is no flash; the choice is saved in `localStorage` (`synoras_theme`); with no saved choice it follows the computer's setting. Light uses navy as the accent; dark uses amber (navy is too dark on a dark background). Components need no `dark:` classes, because only the variables change. The only `dark:` is for choosing between the two logo files.
- **Pages:** `/chat` is the empty chat. It lives in the route group `src/app/(app)/`, whose layout holds the login guard (`useRequireAuth`), the loading and error screen and the shell, so every later page put in `(app)` gets the shell. `/` and `/dashboard` redirect to `/chat`, and login and register now go to `/chat`. The old dashboard page (name, email, Log out) is gone: the name and email are at the bottom of the sidebar.
- **Behaviour:** the sidebar is 288 px wide, or a 56 px icon strip when collapsed (the choice is remembered, `synoras_sidebar_collapsed`). The side panel starts closed; from 1280 px wide it sits beside the chat, and on narrower screens it covers the right edge. No animations, and no icon library (the icons are small inline SVGs).
- **Still static:** the search box, the chat history (empty, so it shows an empty state), the Projects and Memory sections (empty text), and the message box (Send is disabled, with a preview note).
- **Checked:** lint, TypeScript and `npm run build` pass. In a real browser: login and register pages in both themes, the shell at 1366 × 768 (panel docked), 1024 and 768 wide (no sideways scroll), sidebar collapse, side panel, theme toggle, theme and sidebar choice kept after a reload, the error screen with the backend stopped, and Log out.
- **Docs checked:** the Next.js docs in `node_modules` (fonts, icons, manifest, preventing a flash before hydration) and Context7 for Next.js, Tailwind (dark variant, `@theme inline`) and React (context, `useSyncExternalStore`).
- **Not updated:** `CLAUDE.md` still has the old frontend rules (the old A17 wording, no mention of the color rule). Ask for it to be updated when you want.

### A23. Chat: tables, endpoints and small deviations from the SDD
- **Status:** Approved (you asked for the chat feature; the choices below are mine)
- **Tables** (migration 0003): `chats`, `messages` and `subtasks` as in the SDD, plus: `chats.updated_at` (for ordering and date groups), `subtasks.message_id` (the SDD ties a subtask to a message: here to the reply), `subtasks.kind` (`reply` or `title`), `subtasks.tier`, `subtasks.note` (for example "Planned local, answered by small_cloud. Unavailable: ...") and `subtasks.created_at`. `chats.project_id` is a plain number with **no foreign key** until the Projects step creates that table.
- **Cost is an estimate** (A12): the log row and the note show the estimated cost from the paid price list; on free plans nothing is charged.
- **Not logged:** an attempt where no model answered has no reply, so it has no `subtasks` row (the error is shown to the user). Regenerate deletes the old reply, so its log row goes with it.
- **Not in the prompt yet:** memories (Memory step) and documents (GraphRAG).
- **Endpoints:** `POST/GET /chats`, `GET/PATCH/DELETE /chats/{id}`, `POST /chats/{id}/messages`. A chat of another user answers 404, never 403, so its existence is not revealed (BR-1).

### A24. Chat: streaming, fallback, Stop and the markdown renderer
- **Status:** Approved (you answered the open points on 2026-11-19: use react-markdown; the 3 second Stop delay and the Regenerate behaviour stay as they are)
- **Streaming:** FastAPI's own Server-Sent Events (`EventSourceResponse`). The browser reads it with `fetch` (EventSource cannot POST or send the login header). Checks that could fail (wrong chat, empty text) run in a dependency *before* the stream starts, because an error raised inside a stream is not a clean 404.
- **Fallback:** only for failures where another tier can help (not configured, unavailable, unreachable, server error, rate limited, model not found, bad key). Upward only (Low, then Medium, then High). **Never after the first word was shown**: the half text is kept and the error says so.
- **Stop generating:** with the current uvicorn and FastAPI the server is *not told* when the browser disconnects, so no clean-up code runs. `services/event_pump.py` runs the generator in a thread with a small queue; if nobody reads for 3 seconds the thread closes the generator, and that saves the partial reply. This was found by testing in a real browser (the first version passed its unit tests but lost the reply). Cost: up to about 3 seconds of extra model output after Stop, and a reload within those 3 seconds does not show the partial reply yet.
- **Own database session:** the stream opens its own session (the request's one may already be closed).
- **Limits:** history 20 messages / 8000 characters; one message 8000 characters.
- **Title:** Low tier (falls back upward), at most 6 words; if every tier fails, the first 40 characters of the message. It never replaces a title the user already renamed.
- **Markdown:** `react-markdown` with `remark-gfm` (tables, strikethrough, task lists) draws the answers. It replaced a hand-written renderer, which was removed. Raw HTML in a model's text is shown as plain text and never runs; links are limited to safe protocols by the library's default. `components/chat/markdown.tsx` only adds our token colors and the copy button on code blocks. This is an allowed exception to rule A17 (see A17). Checked in a real browser with a real model: heading, bold, list, table, link, strikethrough, code block with copy button. `npm audit` lists 7 moderate findings, all in the ESLint tooling (dev only), none in these two libraries.
- **Checked:** 173 backend tests (fake models, no keys). In a real browser with a fake local model: streaming, markdown and code, copy, Stop (and the saved partial reply after a reload), Regenerate, edit, title, rename, delete, search by message text, the clear error when no model is available, and a chat that does not exist. Lint, TypeScript and `npm run build` pass.

### A25. UI redesign: "Constellation ink" design system
- **Status:** Approved (you approved the plan on 2026-11-19). Replaces the look of the sample UI; the layout (left sidebar, centered chat column, rounded composer, right side panel) and all behavior are unchanged. No backend change, no new library (A17 exceptions stay: Cytoscape.js, react-markdown, remark-gfm).
- **Idea:** the logo is a constellation of dots. **Amber is the "live point"**: current chat marker, focus glow, the dot while a reply is written, the Stop button, the one dot in the login picture. Navy (light mode) does buttons, links and the brand panel. Everything else is ink on warm paper. No gradients, no shadows on cards, no animations (A17).
- **Colors** (all still only in `globals.css`): dark mode moved from brown-grey to navy-black so the brand navy is also present there. New tokens: `line-strong` (edges of inputs, composer and secondary buttons, at least 3:1), `accent-soft` (selected row), `live` (amber), `on-brand` (text on the navy panel). `ink-faint` darkened to at least 4.5:1 on every background (it was 3.2 to 3.9). All pairs were checked with a contrast script before use.
- **Type:** Inter stays (UI 14 px, chat text 15/26, small notes 12 px, section labels 11 px caps, titles 22 and 30 px, weights 400/500/600). JetBrains Mono (self-hosted by `next/font`) is used for code and for the numbers in the note under each reply.
- **Shape scale** (the only radii allowed): controls 10 px (`rounded-control`), cards and bubbles 16 px (`rounded-card`), code blocks 12 px (`rounded-code`), composer 24 px (`rounded-composer`), round buttons and pills fully round. Touch targets are 40 px.
- **Layout changes:** assistant replies have no bubble (full column width, like a page); the user's message is a right-aligned bubble. Login and register: navy brand panel with a dotted-line picture (`components/constellation.tsx`) next to the form from 1024 px; just the form on a phone. **Below 768 px the sidebar is a drawer** (menu button in the top bar, closes with Escape, with the backdrop, or when a chat is chosen). Rename and delete moved into an options menu ("..." button on each chat, always visible on touch screens, on hover or focus with a mouse). The empty chat has three starter prompts (they only fill the message box). The side panel shows its future tabs (Memories, Knowledge graph, Sources) disabled. A "Skip to the chat" link is the first Tab stop.
- **Checked:** lint, TypeScript, build and 173 backend tests pass; no hard-coded colors. In a real browser (isolated test server and a throwaway user, deleted afterwards): login and register, empty chat, a real streamed reply, Stop, Edit, rename, delete, light and dark themes, phone width 375 px (no sideways scroll, drawer, Escape, choosing a chat). **Not re-checked after the redesign:** Regenerate click, chat search, the error and 404 screens (their logic and files are unchanged; only classes changed).
- **Known limit:** the page background and text colors were not tested with a screen reader; the status line "Writing a reply" is announced politely instead of every word.

### A26. Animated logo mark, and the login and register redesign
- **Status:** Approved (you asked for both on 2026-11-19 and approved the plan). **This makes one exception to rule A17's "no animations": the logo mark.** It must not spread to other things.
- **Animated mark** (`components/animated-mark.tsx`): the same 19 dots as `public/logo-mark.svg` (that file stays, for the favicon and the sidebar). **The dots drift continuously, like bubbles floating** (your clarification: you wanted constant movement, not a pulse with pauses). Each dot wanders on its own small path and at its own speed (5 to 8 s per wander, fixed numbers per dot so the server and browser draw the same), and the amber dot in the middle also breathes a little. Modes: `ambient` (calm: login and register, the empty chat) and `thinking` (the same drift, 2.5 times faster and 1.5 times wider: the "Thinking..." state and the loading screen). Everywhere else it stays still. Only `transform` changes, so nothing around it moves. `prefers-reduced-motion` switches it off; the text next to it never depends on it. The keyframes are in `globals.css` (section 6), colors come from the new token `--mark-dot`.
- **Login and register** (`auth-card.tsx`, `auth-tabs.tsx`, `text-field.tsx`, `lib/validation.ts`), built on these HCI rules: status is always visible ("Logging in...", then a clear offline message); a switch "Log in | Create account" shows both choices at once and uses the same words as the buttons; labels are always above the fields; help comes before the mistake (the password rule is a checklist with an icon and text, not color alone); a field is checked when the person leaves it, then live; an error has an icon and text next to the field, and the cursor moves to the first wrong field; after a wrong password the text is selected for retyping; show/hide password replaces a "confirm password" box; Caps Lock is announced; Enter submits; paste is allowed; browsers fill the fields (`autocomplete`, `inputMode`); on a phone the cursor does not jump into a field (it would open the keyboard), on a computer it does; 48 px main button, 16 px input text (no zoom on iPhone); a theme switch is on these pages too.
- **Not added on purpose:** "Forgot password" (no email service in version 1.0), "Remember me", terms and privacy links (no such pages), social logins. The line "Your chats stay private to your account" is true (BR-1). The tagline "An AI assistant that remembers" is the product's goal; memory itself is not built yet.
- **Checked:** lint, TypeScript, build pass; no hard-coded colors or off-scale radii. In a real browser (isolated test servers, throwaway user, deleted afterwards): empty submit, blur validation, the password checklist, duplicate email (409), wrong password (401), successful registration to `/chat`, Enter to submit, show/hide, Caps Lock, the offline message, phone width (no sideways scroll), light and dark. The drift was measured on the login page: all 19 dots changed position at every half-second sample for 3 seconds (no pauses), up to about 4 px of travel on the 44 px logo, and the amber dot's scale kept changing. **Found and fixed during testing:** clearing the password after a wrong login also showed "Enter your password" beside the real error.
- **Not tested:** the account lock (423) screen (the message is unchanged logic; I did not lock an account), a real screen reader, the operating system's reduced-motion setting (checked by reading the CSS rule only), and the final loading screen at the very moment of login.

### A27. AI Project Workspace: projects, tasks, notes and project chats
- **Status:** Approved (you asked for it and approved the plan on 2026-11-19; where your message and the SDD differed you said to follow the SDD).
- **Deleting a project deletes its chats too** (SRS BR-13 and UC-5), not only its tasks and notes. Your message suggested the chats could become personal chats "unless the SDD says otherwise": it does say otherwise. The database does it (`ON DELETE CASCADE`), and the confirm box says so ("This also deletes all of its chats, tasks and notes. It cannot be undone."). Nothing else is touched: other projects and personal chats stay.
- **Tables** (migration 0004): `projects`, `tasks`, `project_notes` as in SDD 5.2, plus two columns the SDD forgot: `tasks.description` (FR-12 asks for one) and `tasks.created_at` (keeps the order of a column). `chats.project_id` is now a real foreign key to `projects` (`ON DELETE CASCADE`). A project name is unique per user, capitals ignored (a unique index on `(user_id, lower(title))`); an empty or used name is rejected (FR-11, Table 8.2.4).
- **Stored values:** task status `todo`, `in_progress`, `done` (shown To Do, In Progress, Done); note kind `summary` or `decision`.
- **Chat list:** the sidebar shows personal chats only. `GET /chats` leaves project chats out (`?scope=all` returns all); a project's chats are listed in the project (`GET /projects/{id}/chats`). `GET /chats/{id}` now also says which project the chat belongs to, and the top bar shows "Project / chat title".
- **Project context for the model (FR-13):** in a project chat the system prompt gets a short block with the project's name and description (description cut at 1000 characters). Tasks, notes, documents and project memory are not sent yet (memory and the knowledge base come with their steps). A rename of the project shows in the next reply.
- **Endpoints:** `/projects` (create, list with progress and chat count, open, edit, delete), `/projects/{id}/progress`, `/projects/{id}/tasks` and `/projects/{id}/tasks/{task_id}` (create, list, edit or move with `status`, delete), `/projects/{id}/notes` (same), `/projects/{id}/chats` (create, list). Tasks, notes and chats are only reachable through their own project, so one ownership check protects all of them; another user's id answers 404 (BR-14, BR-15).
- **Screens:** sidebar Projects section (list, "+", "All projects"; also in the phone drawer), `/projects` (cards with progress), `/projects/new`, a project page with the tabs Chats, Tasks, Notes (nested routes, so the Back button works) and a disabled Documents tab ("Soon"). The board has three columns (stacked on a phone); a task is moved with buttons (no drag, so it works with a keyboard and on a phone); overdue tasks say "Overdue" with an icon, not only a color; deletes use an inline confirm box with the safe choice focused.
- **Not built (as you said):** the AI-written summary button; documents (the tab is a placeholder).
- **Checked:** 227 backend tests (173 old, 54 new: ownership, names, task moves, progress counts, cascade delete, project context reaching a fake model). Lint, TypeScript and build pass; no hard-coded colors or off-scale radii. In a real browser (isolated test servers, my fake model, a throwaway user deleted afterwards): create with the empty-name error, edit and the duplicate-name error, add tasks, move them through the columns and the progress numbers, notes, a project chat whose model received the project name and description (my fake model echoes its system prompt), a personal chat that did not, Stop (and the saved partial reply), Regenerate, Edit, delete with the confirm text, dark and light, phone width (no sideways scroll, stacked board, drawer with Projects), the page error state with a failing request. **Found and fixed during testing:** the top bar said "New chat" on project pages, and the project name in a chat header was cut too short.
- **Not tested:** a real screen reader, dragging (not built), a project with a very large number of tasks (no paging yet).
- **Fixed on the way:** the lint rule about setting state in an effect led to one small shared hook, `lib/use-load.ts`, for "load when the screen opens".

### A28. The "Deep teal and coral" palette
- **Status:** Approved (you gave the palette and approved the plan on 2026-11-20). Batch 1 of a two-batch request: palette and logo are done; the auth redesign, the two animation libraries and the illustrations (Batch 2) wait for your "continue". This replaces the navy and amber colors of A21 and A25; the **rules** of A21 and A25 (tokens in one place, shape scale, 40 px targets) are unchanged.
- **Logo:** you replaced the files in `frontend/public`. They keep the same 19 dot positions, only the colors changed, so the `Logo` component uses them as they are and the animated mark only needed token changes. `public/icon.svg` is the favicon and app icon (teal-black square, light dots, coral point); `manifest.json` got a `theme_color` and a `background_color` (a JSON file cannot use tokens, so those two values are written there). `public/old-logo/` is your backup of the old logos and was not touched.
- **Meaning of the colors:** teal is the primary (`--accent`: buttons, links, progress). Coral is the live point (`--live`): the selected chat or project row (`--live-soft` fill and a coral marker), the focus glow, the streaming dot and logo, and the Stop button (text on it is `--live-ink`). Never coral text on a light background. Danger is a crimson (hue about 350) and coral is orange-red (hue about 14), and every error also has an icon and text. New tokens: `--live-soft`, `--live-ink`, `--success*` (for later), `--panel` and `--on-panel` (the deep teal-black brand panel, dark in both themes), `--panel-live`. The old `--brand-navy` and `--brand-amber` names are gone; the base colors are `--brand-teal`, `--brand-coral` and `--coral-on-dark`.
- **Contrast:** every text and control pair of both themes was checked by a script that reads the real values from `globals.css` (41 pairs per theme). Text needs 4.5:1 (lowest result: 4.58 light, 5.24 dark); control edges and the focus ring need 3:1 (lowest: 3.25 light, 3.33 dark). **Two honest exceptions:** (1) your light coral `#F2704A` is only 2.75:1 on the light page (3:1 is the target for a graphic), so the **focus ring in the light theme is a darker coral** `#D2472A` (3.8:1 or more), and coral is never the only carrier of meaning (the Stop button has an icon, the streaming dot has the words "Writing...", the marker sits on a tinted row); (2) teal text (`text-accent`) is only used on the page, the sidebar and the surface, never on a hovered row (4.21:1 there).
- **Checked:** lint, TypeScript, build pass; no hard-coded colors in components. In a real browser (isolated test servers, a throwaway user deleted afterwards): login, register, the empty chat, a streaming reply with the coral Stop button and the selected row, a project board with an overdue task, light and dark, desktop and phone width (no sideways scroll); the favicon and manifest are served with the new icon and colors. The wordmark of the animated logo now uses the ink color of `logo-full.svg`.
- **Form look refined (2026-11-20, before Batch 2):** the first version drew every control and card the same way (a strong border and a tinted fill), which looked heavy. Now: a new token `--raised` (light `#FBFEFD`, dark `#132B28`) is the fill of **fields, buttons and cards**, lighter than the page. **Typing controls and secondary buttons keep the strong 3:1 edge; cards, board columns, chips and code blocks use the soft divider border** (a card is not a control). The login and register pages lost the bordered pill switch: a 32 px heading, fields with a mail, lock or user icon, one solid teal button, and a quiet line "New to Synoras? Create an account" (and "Already have an account? Log in"). The password checklist hides while its error is shown (it said the same thing twice). The contrast script now also checks `--raised` (48 pairs per theme, all pass; lowest control edge 3.11 in dark). Tested in a real browser: login, register with the three errors, a wrong password on a phone in dark, the chat, the project list, the board, the project and note forms. **Your screenshot of the old colors came from a dev server on port 3000 that was still serving the old CSS: stop it with Ctrl+C, run `npm run dev` again and hard refresh.**
- **Batch 2 is done (see A29).**

### A29. Aceternity UI and Motion Primitives (exception to rule A17), and the Batch 2 look
- **Status:** Approved (you asked for both libraries, approved the plan, and changed the two auth illustrations: login shows memory only, register shows routing only).
- **What was added and why (the exception to A17, which said "Tailwind only, no animations"):**
  - **Aceternity UI, one component: `background-beams`** (`components/ui/background-beams.tsx`). It is the one subtle moving background on the dark brand panel of the login and register pages. Nowhere else.
  - **Motion Primitives, two components: `text-effect`** (the greeting on the empty chat, word by word) **and `animated-group`** (the fade-and-rise entrance of the auth pages). Both are in `components/motion-primitives/`.
  - **Packages:** `motion` (the animation library both use), plus `clsx` and `tailwind-merge` (the tiny `cn()` helper in `lib/utils.ts` that the copied files import). No other library, and **no `shadcn init`**: it would have rewritten `globals.css` with its own oklch colors and broken rule A21 (colors only from tokens).
  - **How they were installed:** a component is one copied file, not a library. I took each file from its official registry JSON (the same source the CLIs use), then changed it to follow our rules: the beams file had four hard-coded hex colors, `Math.random()` (different on server and browser) and 50 path strings written twice, so it now uses tokens, fixed numbers and a loop; `animated-group` was trimmed (React 19 has no global `JSX` type, and we only need a `div`); `text-effect` has one unused-variable fix.
- **Reduced motion:** everything that moves checks `prefers-reduced-motion`. The beams are drawn still (no moving light); the entrance, the greeting and the new-message fade use the same structure with no movement (`components/motion/safe-motion.tsx`); the illustration animations are CSS and stop in a `@media (prefers-reduced-motion: reduce)` block in `globals.css` (section 7); the sidebar, drawer and side panel transitions get duration 0.
- **Small motion in the app:** sidebar collapse, phone drawer and side panel (about 0.2 s fade and slide); a new message fades in and rises 4 px (only a message added while the chat is open, not history, not each streamed word); a pulsing coral dot beside "Writing..." (while "Thinking..." still shows the moving logo); the greeting words fade in.
- **Login and register:** two columns from 1024 px. Left: a dark panel (dark in both themes, new token `--panel-teal` for bright teal on it), the logo, the promise "An AI that remembers, and tells you what it remembered.", three benefits with small icons, the beams, and a large vertical picture. **Login picture = memory only** (Documents, Memory, Confidence: documents feed a knowledge graph, old memories fade, a conflict is flagged, one memory is at 41%, a Fresh to Faded legend). **Register picture = routing only** (Message, Classifier, Models, Answer: a classifier rates difficulty and the route goes to Local, Small cloud or Strong cloud, then to the answer with a routing log). Both are original SVG, token colors only, a staged fade-in, still under reduced motion. On a phone the panel is a compact header with a small copy of the picture. The old constellation and the idea of two other pictures were dropped (`constellation.tsx` was deleted).
- **Form timing (new rule):** no error on first load. A field's error appears after the person leaves it or presses the button, and **disappears as soon as they edit that field** (before, it re-checked on every key). Only the form state changed, not `lib/validation.ts` or the API calls.
- **Illustrations for empty screens** (`components/illustrations/empty-states.tsx`, flat, dots and lines and one coral point): empty chat, no projects, no tasks (shown in the To do column), no memories and no knowledge graph (both in the side panel), 404 (`app/not-found.tsx`) and error (`app/error.tsx`; this Next.js version gives the error page a `retry` function, not `reset`). The empty chat now shows its picture instead of the moving logo (the logo still moves in the sidebar, the auth pages and while thinking).
- **Auth polish (2026-11-20, after review):** register headline is "The right model for every task." with a short sub-line (login keeps the memory headline); the panel text is small and the pictures are about 1.3 to 1.4 times bigger (both scenes were made shorter, the panel is wider, one centered column shares its edges between text and picture); the "Small cloud" and "Strong cloud" labels no longer touch; text fields use a **teal** focus ring (coral stays for the composer, search and the live dot); the password rule turns teal with a check when met; `html { scrollbar-gutter: stable }` so both pages have the same panel width; `Forgot password?` on login opens `/forgot-password`, a placeholder page (no email service in version 1.0).
- **Login picture reworked (2026-11-20):** wider scene that fills the panel column; the 41% tag and its dashed ring now sit on a faded node inside the graph with a short leader line; the conflict joins a fresh node and an older one; the highlighted retrieval path ends on a fresh node; even spacing above the Fresh to Faded legend; the login headline has the sub-line "Documents become a graph. Memories fade and get checked. Conflicts wait for your choice." Register: stronger dashed lines from the classifier to the models, 10 px more room under "rates difficulty", wider spacing between the model labels.
- **Checked:** lint (0 warnings), TypeScript and `npm run build` pass; the contrast script passes on both themes; no hex code or palette class outside `globals.css`. In a real browser (throwaway users, deleted afterwards): register (short password, server rejects `.test` emails, success), login, wrong password (401 message), a real lock after 5 wrong attempts (423 message), logout; a streamed chat (live dot, Stop, Regenerate and Edit icons shown), side panel and sidebar transitions, the phone drawer, projects and task board empty states, the 404 page; light and dark, desktop and phone. **Not checked in a browser:** the reduced-motion behavior itself (the pane cannot switch that setting); I confirmed the CSS block and the code paths instead. The error page was not triggered on purpose.


### A30. Local model on this PC, and thinking switched off
- **Status:** Approved (you asked for it, 2026-12-05).
- **Decision:** The local tier on this PC is `qwen3.5:0.8b` (testing only; production uses `qwen3.5:9b`), set by `OLLAMA_MODEL` in `.env`. Every Ollama chat call has `reasoning=False` (the `langchain-ollama` parameter that sends `think: false`). As a safety net `routing/think_filter.py` removes `<think>` text from **local** answers only, also when a tag is cut between two streamed pieces; cloud answers are not touched, because they may mention the tag on purpose.
- **Slow or too big:** a timeout (`OLLAMA_TIMEOUT_SECONDS`, 120) or an Ollama server error (for example not enough memory) now counts as "unavailable", so chat falls back to the smaller cloud model instead of showing an error.
- **Classifier:** unchanged (simple rules, A11).
- **Checked:** `/dev/route` with "What is the capital of France?" was answered by Local, no fallback, 11 s. The answer had a factual error, which is expected from a 0.8B model.
- **Known side effect:** the chat title is written by the Low tier inside the same stream, so after the first reply of a new chat the Stop button can stay until the local title is ready.

### A31. The mascot "Pebble" (second exception to "no animations")
- **Status:** Approved (you gave the design, 2026-12-05).
- **Decision:** `components/mascot/` draws it in plain SVG with CSS (no new library). It moves with `transform` and `opacity` only, and stands still under reduced motion (the pose still changes). This is an exception to rule A17, next to the logo mark (A26) and the A29 motion.
- **Styles are in `globals.css` (section 8), not a CSS module:** the `*.css` Tailwind loader in `next.config.ts` also catches `.module.css` files and drops their class names. The build config was not changed.
- **Where:** empty chat, below the messages while and after a reply (it replaces the typing dots), 404 and error pages, and `/dev/mascot` (404 in production). "Show mascot" in the account menu (default on) brings back the old pictures when off. The "saved" and "conflict" states are built but not wired until the Memory step.
- **Chat states:** thinking from Send until the `start` event, routing with the tier while tokens arrive (`fallback` changes the tier), idle on `done` or Stop, error for 6 s on failure. `start` arrives almost at once, so "thinking" is very brief.

### A32. Answers to the GraphRAG build plan
- **Status:** Approved (by you, 2026-12-05). Nothing of it is built yet.
- Personal knowledge bases only in the five stages; `project_id` stays in the tables; project uploads (FR-14) are a later step.
- `EXTRACTION_PROVIDER`: default `groq`; also `openrouter`, `ollama`, and `router` (per-chunk routing as in A19) if it is cheap to add.
- `LLMGraphTransformer` comparison is time-boxed; skip it if it does not install or run quickly.
- "Use knowledge base" is off by default and remembered per chat.

### A33. Chat titles are written in the background
- **Problem:** the title needs its own model call (Local first). The reply stream waited for it, so the Stop button stayed on screen after the reply was finished.
- **Decision:** after saving the reply the stream starts a background thread (`services/title_service.py`) and ends at `done`. The `title` stream event is gone. The browser asks `GET /chats/{id}` again (after 1 s, then less often, for about 3 minutes) and shows the old title until the new one arrives.
- **Alternatives:** FastAPI `BackgroundTasks` (run only after a fully sent response, so a disconnect could skip them); a Celery job (chat would then need the worker running); a second push channel (more code for one word).
- **Limit:** a server restart during that thread loses the title, and the chat stays "New chat".

### A34. Gotcha: never use `.module.css` in the frontend
The `*.css` rule in `frontend/next.config.ts` runs the Tailwind loader on every CSS file, **including `.module.css`**. It drops the CSS module class names: `styles.anything` is `undefined`, with no error, and lint, TypeScript and the build all still pass. Put styles in `src/app/globals.css` with a prefix (as the mascot does with `pebble-`).

### A35. Knowledge base, phase 5.1: upload, chunks, embeddings
- **Status:** Built (Stage 2, 2026-12-05).
- **Tables** (migration 0005): `documents` and `document_chunks` as in SDD 5.2, with extra columns: `failure_reason` (A20 called it `status_message`; renamed as you asked), `chunk_count` and `embedded_count` (progress), `embedding_model` (vectors of two models cannot be compared, so search skips other models), `document_chunks.position`. `graph_status` and `extracted_at` are added with the graph stage, in their own migration.
- **Embeddings:** `nomic-embed-text`, 768 numbers, prefixes `search_document: ` and `search_query: `. The size is fixed in the database: another size needs a new migration and re-indexing.
- **Index:** HNSW with cosine distance. Search sets `hnsw.iterative_scan = strict_order`, so filtering to one user's chunks cannot leave out results.
- **Chunks:** 1000 characters with 150 shared, cut page by page so each chunk has one page number.
- **Jobs:** Celery with Redis; solo pool on Windows. Indexing can be run again safely. If the job cannot be queued the document is marked Failed with the reason. If the worker is not running it waits in Processing.
- **Files:** `backend/uploads/<user id>/<random name>`; the user's file name is only kept in the database. Type is checked by extension and content; limit 20 MB.
- **`/dev/search`** needs a login, unlike the other `/dev` endpoints, because it returns document text.
- **Added:** `POST /documents/{id}/reindex` (FR-16).
- **Limits:** the whole upload is received before the size check; one worker only is assumed; scanned PDFs are not read (no OCR).

### A36. Knowledge graph extraction, phase 5.2
- **Status:** Built (Stage 3, 2026-12-05).
- **Tables** (migration 0006): `graph_entities`, `graph_relations`, `graph_entity_chunks`, `graph_relation_chunks`, `graph_extraction_log`; `documents.graph_status` and `graph_error`; `document_chunks.extracted_at`. Extra to the SDD: `normalized_name`, `document_id` on the link and log tables, `log.note`.
- **Method:** LangChain `with_structured_output` with a Pydantic schema, run by a LangGraph loop (plan, extract a batch, repeat, finish). Cloud models use `function_calling`, Ollama uses `json_schema`.
- **Gotcha found with the real model:** in `json_schema` mode `gpt-oss-20b` on Groq repeated the schema back with the data inside it. The lists had empty defaults, so this was accepted as "nothing found". Both lists are now **required**, so a wrong shape is an error. A test covers it.
- **LLMGraphTransformer (time-boxed):** it installed and ran (in a throwaway environment; no dependency added), but on the 2-piece sample its call was rejected by Groq twice (`tool_use_failed`, "Failed to parse tool call arguments as JSON"), and the library warns that `langchain-experimental` is being sunset. Our method answered in one call (about 1.4 s) with descriptions. **Kept: structured output.** So `langchain-experimental` and `langchain-community` are not added (changes A20 G6). Not compared: other documents or other providers.
- **Provider:** `EXTRACTION_PROVIDER` = `groq` (default), `openrouter`, `ollama`, `router` (rate each piece; unsure = Medium; unavailable tier falls back upward). With groq or openrouter the document text leaves the computer (G12).
- **Batches and limits:** 3 pieces per call. Rate limit: wait (the provider's `retry-after`, else 5 s doubling, 3 times), then pause: graph status Pending and the job is queued again after 120 s, at most 10 times. A wait over 60 s pauses at once.
- **Failures:** a bad answer is tried twice, then the batch is split; a piece that still fails is logged, the rest continue, and the graph ends as Failed with "Retry graph". The document stays Indexed. Retry reads only unfinished pieces.
- **Merging:** same normalized name and type; then, for the same type, embedding similarity of name and description of at least `ENTITY_MERGE_SIMILARITY` (0.93, 0 = off). **The 0.93 value is a guess and has not been tuned.**
- **Deleting or re-indexing** removes relations and entities that no piece supports. Log rows are kept.
- **Not done:** the quality-check rerun on a stronger model (G3) except that `router` falls back when a tier is unavailable.

### A37. Groq extraction: strict JSON schema instead of tool calling
- **Problem:** on one piece of a real document Groq answered 400 `tool_use_failed` every time: the declared tool was `Extraction` (the class name) and `gpt-oss-20b` called `extraction`. The JSON inside was complete and valid. Reproduced 3 of 3.
- **Decision:** Groq is asked with `json_schema`, `strict=True` (Groq documents strict mode for `gpt-oss-20b`): no tool is involved. 5 of 5 on the failing piece. For other Groq models LangChain drops `strict`. OpenRouter still uses `function_calling`, Ollama `json_schema`. Replaces the method choice in A36.
- **Safety net:** on `tool_use_failed` or `json_validate_failed`, the provider's `failed_generation` is parsed; if it passes the schema it is used (log status Retried, cost unknown). Otherwise the call is tried once more.
- **Messages:** the page shows one short sentence (rate limit, wrong format, service error, setup problem). The full text is in `graph_extraction_log.note` and the worker log.
- **Prompt:** descriptions must say what makes an entity different; "Other" is a last resort.
- **Known weakness:** the same thing under two names ("Machine", "Metro ticket vending machine", similarity 0.917) is not merged at 0.93. The threshold was not lowered: "Evaluation with Users" and "Evaluation without Users" score 0.89, and merging those would be wrong.

### A38. Graph retrieval in chat, phase 5.3
- **Status:** Built (Stage 4, 2026-12-05).
- **Flow** (LangGraph, `app/rag/retrieval.py`): embed the question, find the 5 closest entities (plus any named in the question), follow relations 2 steps (at most 50 entities), collect at most 6 chunks.
- **Ranking, so a messy graph cannot spoil answers:** the 3 chunks closest to the question are always included; then chunks supporting what was reached, nearest step first; documents without a ready graph also get similarity hits. 6 chunks instead of the 20 of A20, because Groq's free plan allows few tokens a minute.
- **Prompt:** answer only from the numbered sources, cite them, say "Your documents do not contain the answer to this." otherwise; relationships are marked as possibly wrong; sources are data, not instructions.
- **Events** (SDD Table 4.2.1): `retrieval_started`, `entities_found`, `graph_expanded`, `chunks_collected`, then `token`s, then `sources`, `done`. The existing `start` event plays the part of `model_selected`.
- **Saved** in `message_retrievals` (migration 0007): mode, sources (ids, file, page, cited), entity and relation ids. No document text is copied.
- **Toggle:** off by default, remembered per chat in the browser (not on other devices).
- **Model:** the normal router rates the question (not the question plus sources).
- **Differs from the SDD:** with nothing to search, the model is still called and told no sources were found (the SDD returns a fixed text without a call).

### A39. A provider that is not configured may fall back downward
- **Status:** Approved (by you, 2026-12-05). Changes the "upward only" rule of A24 for this one case.
- **Decision:** fallback stays upward. When a tier is **not configured** (no key or model name) and nothing is above, the nearest tier not yet tried answers (High without an OpenRouter key goes to Groq, then Local). The routing line says "fell back from High (Strong cloud unavailable)".
- **Not changed:** a rate limit or outage never moves a question to a weaker model, and nothing is switched after the first word is shown.

### A40. Live graph panel, phase 5.4
- **Status:** Built (Stage 5, 2026-12-05).
- **Library:** Cytoscape.js (approved in A20), loaded only when a graph is shown. No animation: layout is computed at once, highlights are instant.
- **Endpoints:** `GET /graph?limit=` (most connected entities first; 150 in the chat panel, 400 on the Knowledge Base page, 500 at most) and `GET /graph/entities/{id}`. Retrieval events now carry the entity type, so the panel can add a node it does not have.
- **Highlight:** entities and relations of the latest answer get the coral edge, the rest fade; the closest entities are bigger.
- **Colors:** `--graph-*` tokens in `globals.css`, read at run time (a canvas cannot use CSS classes) and re-read when the theme changes.
- **Keyboard and screen readers:** the canvas cannot be tabbed through, so an Entity list box picks a node and a sentence says how many were used.
- **Speed:** above 150 nodes the layout uses 150 steps instead of 1000. A 400-node graph appeared after about 8 s (17 s before this) on the dev server.
- **Not kept:** the highlight is not restored after a reload or when reopening an old chat.

### A41. Collections, limits, duplicate files and safe delete
- **Status:** Approved (by you, 2026-12-05). Redesign stage 1 of 7. Not in the SDD.
- **Collections:** table `collections`; `documents.collection_id` (empty = "Unsorted"; a document is in at most one). `GET/POST/PATCH/DELETE /collections`, `PATCH /documents/{id}` to move. Deleting a collection **requires** `?documents=delete` or `keep`.
- **One entity set per user:** a collection is a filter over it (used from stage 3), so moving a document extracts nothing again. The same name in two collections is one entity.
- **Limits** (`.env`): 200 documents per user, 50 per collection ("Unsorted" has none of its own), 20 MB per file.
- **Duplicates:** SHA-256 of the file in `documents.file_hash`; the same user cannot upload the same bytes twice, and the message names the first one. Deleting it frees the hash. A Failed copy still counts: re-index or delete it. The index is not unique, so two old identical files cannot stop the migration.
- **Migration 0008** keeps all data and reads old hashes from disk; an unreadable file keeps an empty hash.
- **Safe delete:** mention counts are not stored, they are counted from the link tables. A per-user database lock (`app/db/locks.py`) makes delete wait for the graph job's save (and the reverse), and stops two uploads passing the limit checks together.
- **Known limit:** an entity kept because another document supports it keeps its old description, which may come from the deleted document (to be handled with graph rebuild, stage 2).

### A42. Graph data quality and safe rebuild
- **Status:** Approved (by you, 2026-12-05). Redesign stage 2. Replaces the merging rules of A36.
- **Known names:** each extraction call gets the 40 most important names of the same collection, to reuse.
- **Never merge** (`app/rag/graph_rules.py`, checked first): a single word that is also inside a longer name ("Machine" / "Metro ticket vending machine"); a negation or opposite on one side (with/without, no, un-, high/low); different numbers (added by Claude). When unsure, two entities stay.
- **Merging** is a pass after saving, same type only: similarity >= 0.93 merges; 0.85 to 0.93 is asked as yes/no, 10 pairs in one call, at most 20 pairs per document; a failed question keeps both.
- **Generic entities** are not stored: type Other, shorter than 3 characters, or only filler words. Short capital acronyms (UX, AI, HCI) are kept.
- **Linking pass:** one call per document over at most 40 entities; relations are kept only between listed entities that never share a piece and are not yet related (at most 15), with `graph_relations.linked = true`, shown to the chat model as "(guessed)".
- **Importance** = number of chunks that mention the entity + number of its relations (stored, recomputed after changes).
- **Descriptions** are also kept per mention, so a delete drops the removed document's words. Mentions saved before this have none, so their entity description stays as it is.
- **Safe rebuild** (`POST /documents/{id}/rebuild-graph`, `/collections/{id}/rebuild-graph`): results wait in `document_chunks.pending_extraction`; when every piece has one, the document's links are replaced in one transaction. Otherwise the old graph stays, the status stays Ready with a short note, and the next rebuild continues with the missing pieces.
- **Hub guard:** from an entity with more than 8 relations only 4 are followed, those supported by the chunks closest to the question first.
- **Document nodes** need no new table: the link tables already say which document mentions which entity (shown from stage 3).
- **Measured** (two small test files, Groq): 1 extra call per document (linking, under 1 s, about $0.0001); the most possible is 3 (2 merge checks + 1 linking).
- **Cannot be undone:** a merge joins two entities for good; only a rebuild of the documents separates them again.

### A43. Graph API for large graphs
- **Status:** Approved (by you, 2026-12-05). Redesign stage 3. Extends A40.
- **Overview first:** `GET /graph` shows at most `max_nodes` (default 120, server cap 500; a bigger request is cut, not refused), the most important first, with `truncated` and totals. Unconnected entities are left out unless `include_unconnected`.
- **Filters:** `collection_id`, `unsorted`, `document_id` (repeatable), `entity_type`, `min_connections`, `include_documents` (document nodes and mention counts, built from the link tables). `search` or `entity_id` shows a neighbourhood up to `depth` 3. `limit` still works as the old name of `max_nodes`.
- **Scope:** an entity is in scope when a chunk of a chosen document mentions it; a relation when such a chunk supports it. Somebody else's ids are "not found".
- **Other endpoints:** `/graph/entities/{id}` (mentions per document, connections, up to 20 source passages), `/graph/search` (prefix, part, then similar spelling with PostgreSQL `pg_trgm`), `/graph/health` (`duplicates=false` skips the slow part), `DELETE /graph/unconnected` (with a scope, only entities mentioned nowhere outside it), `POST /graph/focus` and `GET /graph/answers/{message_id}`.
- **"Used" in an answer:** the closest matches (now saved as `message_retrievals.seed_ids`, migration 0010) plus entities of the cited chunks; entities relating two of them are added to connect the picture; at most 40. Replies saved before this have only their cited chunks.
- **Speed** (fake graph, 2000 entities, 2600 relations): overview 84 ms; 500 nodes with documents 460 ms; neighbourhood 180 ms; detail, search and focus under 60 ms; health 37 ms without the duplicate search, 4.5 s with it.

### A44. The Knowledge Base page, redesigned
- **Status:** Approved (by you, 2026-12-05). Redesign stage 4.
- **Layout:** collections on the left (a drop-down on phones), tabs Documents, Graph, Search.
- **Documents:** drop zone, limit meter, filter and sort, status chips (Indexing, Building graph, Ready, Failed, No graph), health badge that opens that document's graph, per-document actions, bulk move and delete. Bulk actions only touch documents that are currently listed.
- **Graph:** overview first, filters behind a "Filters" panel, entity search with suggestions, click or search shows the neighbourhood and a detail card, "Ask about this".
- **A17 exception: `cytoscape-fcose`** (layout plugin), kept after a comparison on made-up graphs: 120 nodes 240 ms and 102 crossing edges against 848 ms and 163 with the built-in layout; 800 nodes 2.0 s, 171 overlaps and 4900 crossings against 8.3 s, 920 and 24000. No animation. Its types are declared in `src/types/`.
- **Large graphs:** only 25 important entities are named until zoomed in or pointed at; above 200 entities lines have no arrows.
- **"Use in chat" and "Ask about this"** open a new chat with the knowledge base on and the question started. They search the **whole** knowledge base until the scope menu of stage 5.
- **Rebuild progress:** the status says it is rebuilding and counts the new results.
- **Removed:** the per-document entity list (replaced by the Graph tab).

### A45. Chat: attach files, document scope, clickable citations, answer graph
- **Status:** Approved (by you, 2026-12-05). Redesign stage 5. Replaces the "Use knowledge base" tick box of A38 and the whole-graph side panel of A40.
- **Scope:** No documents (default), All, one collection, or Selected documents; remembered per chat in the browser (an old tick carries over as "All"). Sent as `scope` with the message. Search, entity matching and relation following are all limited to it. A deleted collection or document simply finds nothing.
- **Attach:** paperclip or drag and drop; uploads start at once into Unsorted (or the chosen collection) and stay in the knowledge base. The new file is added to the chat's scope ("Selected documents", unless the scope already covers it). A message may be sent before the file is ready; a note says the answer cannot use it.
- **Citations:** numbers without a source are removed (`app/rag/citations.py`; code is left alone), when saving, when reading old replies, and in the `sources` event, which now carries the corrected text. `[n]` opens the passage (`GET /documents/chunks/{id}`), read live: after a delete or re-index it says the source is no longer available.
- **Side panel:** only the part of the graph one answer used (newest, or "Show in graph" on an older one), the same after a reload. "Open in Knowledge Base" shows those entities there.
- **"Use in chat"** now selects exactly that document.
- **Not done:** a duplicate attached from chat is refused with a message and is not added to the scope.

### A46. Sidebar restructure and pinned chats
- **Status:** Approved (by you, 2026-12-05). Redesign stage 6. Replaces the sidebar layout of A21/A27.
- **Order:** New chat; main sections (Chats, Knowledge Base, Memory, Projects; Reports and Admin are added to the same list in `nav.tsx`); Recent chats with search, "Pinned" first, then dates (this part scrolls); your projects, foldable and remembered; account menu.
- **Why:** with 18 chats the old Knowledge Base, Projects and Memory entries were off screen.
- **Chat actions:** a "..." button on hover or focus (always on touch screens): Pin or Unpin, Rename, Delete. Near the bottom the menu opens upwards.
- **Pinning:** `chats.pinned` (migration 0011), set with `PATCH /chats/{id}`; pinned chats come first; pinning or renaming does not change the chat's date.
- **Collapsed:** icons with tooltips that also show on keyboard focus; search expands the sidebar; the account menu works from the letter.
- **Log out** moved into the account menu, so it cannot be pressed by accident.
- **Memory** has its own page, marked "coming soon".
- **Low windows:** projects give up room first, then the whole sidebar scrolls.

### A47. Memory, stage M1 (backend): scope and where it differs from the SDD
- **Status:** Approved (by you, 2026-12-06). Your brief wins where it differs from SDD 6.3 and 6.4.
- **Built:** the memory data, the decay maths, collecting facts after a reply, using them in chat, conflicts, re-check prompts, the daily job and the `/memories` API. **Not built:** the Memories page and the chat prompts (the next stage), project memory (it comes with project documents).
- **Switch:** the existing `users.auto_memory` is the `memory_enabled` switch (no second flag). Its default is ON (`server_default true`, migration 0002), and a test checks that a new user has it on. `PATCH /settings/memory` changes it; `GET /settings/memory` reads it.
- **Statuses:** `active`, `needs_check`, `archived` (instead of the SDD's `current`, `needs_reverification`, `past`). Only the user archives (`PATCH status=archived`). An archived memory is never used in answers, never re-checked, never swept and never compared with new facts.
- **Tables (migration 0012):** `memories`, `memory_versions`, `memory_conflicts`, `memory_rechecks` (new: which memory was asked about in which chat), `message_memories` (SDD). `memory_versions` keeps a **snapshot after each event** (created, edited, confirmed, conflict_resolved, restored) instead of only the old text: the old text is simply the row before, so nothing is lost and "restore" can pick any row.
- **Clock:** `app/core/clock.py`. Code asks `clock.now()` (endpoints use the `get_now` dependency) and tests replace it, so nobody waits for days.
- **Alternatives:** a second `memory_enabled` column or a `user_settings` table; keep the SDD statuses.
- **Reason:** fewer moving parts; the names say what the user sees.

### A48. Memory fades with time, per type
- **Status:** Approved. Replaces the single `DECAY_RATE` of B4.
- **Decision:** `confidence = exp(-rate × days since last_confirmed_at)`. Rates per day: stable 0.001, slow 0.005, fast 0.03 (half-lives about 693, 139 and 23 days), threshold 0.5 for all types. All are settings (`MEMORY_DECAY_*`, `MEMORY_THRESHOLD`). The maths is in `app/memory/decay.py`, with no database and no clock.
- **Always correct:** the number is computed from the date, never counted up by a job. Every read (list, recall, re-check) first runs `store.sweep`: **one `UPDATE`** that marks `needs_check` every active memory whose `last_confirmed_at` is older than a per-type cutoff (no Python loop). The daily job also refreshes the stored `confidence` column the same way. Running it twice changes nothing.
- **Reset:** confirm, edit, restore, resolving a conflict, or the user restating the fact set `last_confirmed_at = now`. **Using a memory in an answer does not reinforce it** (the SDD's `lastAccessed` is not kept).
- **A memory below the threshold** is not used in answers until the user confirms or edits it.

### A49. Collecting memories after a reply
- **Status:** Approved.
- **Decision:** after a reply is saved, the stream starts a tiny background thread that puts one Celery job (`memory.extract`, ids only) in Redis, and moves on. The job reads the user's message plus the 3 messages before it, and asks the small model (structured output, `app/memory/extraction.py`) for candidate facts: text, type, category. It returns nothing when nothing is worth keeping. Every failure (Redis down, no model, bad answer, Ollama down) is logged and ignored: the chat never feels it.
- **Provider:** `MEMORY_EXTRACTION_PROVIDER` = `groq` (default), `ollama` (nothing leaves the PC) or empty (not collected). **With groq, the user's message is sent to Groq** (same as graph extraction).
- **Secrets:** `safety.secret_in` runs on the user message **before anything is sent to a model**: a message with a password, key, token, private key or card number (Luhn-checked) is never read, and such messages are also left out of the context. A candidate that still contains a secret is dropped, and so is manual input (422).
- **Off:** with the switch off, nothing is queued, and the job itself checks again.

### A50. Restating, contradicting, and "when unsure, ask"
- **Status:** Approved.
- **Decision:** a candidate is compared (embedding, cosine) with the user's 3 nearest non-archived memories:
  1. similarity below 0.75: a new memory (no model asked);
  2. one text has a negation word and the other not, or they hold opposite words (likes/dislikes, with/without, always/never...): **conflict**, even if the vectors say "same" and without asking a model (`safety.opposite`, a plain word check that cannot be talked out of it);
  3. 0.90 or more: the user said it again: **confirm** (clock reset, a `confirmed` version, no duplicate);
  4. 0.75 to 0.90: a model judges same / contradicts / unrelated. Same = confirm, unrelated = keep looking, contradicts **or no answer** = conflict.
- A conflict never changes the stored memory. The same pending conflict is not queued twice. Per-user cap `MEMORY_MAX_PER_USER` (200): a new fact is skipped at the cap, but a restatement still confirms.

### A51. Using memories in chat
- **Status:** Approved.
- **Decision:** in `stream_reply`, before the model is called, the top `MEMORY_TOP_K` (5) closest **active** memories above the threshold are added to the system prompt as "What you know about the user (from earlier chats)", with the instruction to use them naturally and not to mention memory unless it helps. All model tiers get it. If the user has **no active memory, there is no embedding call at all**. Memory off, or any failure: the prompt is unchanged.
- **Stream:** a new event `memories_used` (`memories: [{memory_id, text}]`) right after `start`, only when memories were used. Every old event and its order are unchanged.
- **Saved:** `message_memories` links the reply to the memories it used (also for a stopped, half-saved reply). The chat history API does not return them yet (the UI stage will).

### A52. "Is this still true?" prompts
- **Status:** Approved.
- **Decision:** `GET /memories/recheck?chat_id=` returns memories with status `needs_check`, **at most 2 different ones per chat** (`MEMORY_RECHECK_PER_CHAT`). Order: stable, then slow, then fast; within a type the lowest confidence first. What was asked is stored in `memory_rechecks`, so the cap holds across reloads; a reload returns the same memories while they are still unanswered, and a third one is never added to the chat.

### A53. Conflict choices and the API
- **Status:** Approved.
- **Decision:** `keep_old` leaves the text and counts as a confirmation. `use_new` writes a `conflict_resolved` version, replaces text, type and category, and embeds again. `keep_both` keeps the old memory (confirmed) and creates the new one (the A20 note "keep both marks the old memory past" is **not** followed: your brief says keep both). A resolved conflict cannot be resolved again (409). If the embedding fails, nothing changes (503). A memory, version, conflict or chat of another user is always 404. `DELETE /memories` needs `{"confirm": true}`. Manual add refuses the exact same text twice (409) and works even when memory is off.

### A54. Running the daily job on Windows
- **Status:** Approved, after a real check. `celery worker --beat` is **refused on Windows** ("-B option does not work on Windows"), so the embedded beat cannot be used.
- **Decision:** two ways. (1) Start the clock as a second program next to the worker: `uv run celery -A app.workers.celery_app beat --loglevel=info` (checked: it starts; it sends `memory.daily_sweep` every day at 03:00 UTC; it writes `celerybeat-schedule*` files, now in `.gitignore`). (2) No beat: `uv run python -m app.workers.run_daily_memory_sweep`, by hand or from Windows Task Scheduler. Because reads sweep too (A48), the app stays correct if neither is running.

### A55. Lint for the memory code
- **Status:** Approved. `ruff` is a dev dependency with a light config in `pyproject.toml` (rules E, F, I, B; line length 140; `B008` ignored because FastAPI uses `Depends` in defaults; fixture imports allowed in tests). It is run on the memory files only and the older code is not reformatted. No mypy. The command is in `CLAUDE.md`.

### A56. A judge for facts that are less alike, in the same category (memory stage M2-0)
- **Status:** Approved (by you, 2026-12-06). Adds to A50.
- **Problem:** "I live in Lahore" then "I moved to Karachi" may score below the 0.75 line and become two separate memories.
- **Decision:** after the word rule, a stored memory that is **in the same category** and at least `MEMORY_SAME_CATEGORY_SIMILARITY` (0.55) similar, but below 0.75, goes to the model judge: same = confirm, contradicts or no answer = **conflict**, unrelated = keep looking (and finally a new memory). The word rule still runs first, but only from 0.75 up: below that, words alone prove nothing ("likes tea" and "does not like coffee" are different things).
- **Category match:** lowercase, trimmed, one trailing "s" removed ("Preferences" = "preference"). It is a plain rule, not a model, so "identities" does not match "identity".
- **Cost limit:** `MEMORY_MAX_JUDGE_CALLS_PER_MESSAGE` (3) for **all** judge calls (old and new band) for the facts of one message, shared by the up to 5 facts. Worst case: 3 extra model calls per message; usually 0 or 1, because a call only happens when a stored memory is close enough. When the limit is reached, a line is logged and: the 0.55 to 0.75 band becomes a new memory (nothing shows a conflict), the 0.75+ band stays a conflict (when unsure, ask).

### A57. Small endpoints for the Memory screens (stage M2-0)
- **Status:** Approved.
- `GET /memories/summary` returns `{active, needs_check, archived, pending_conflicts}` in one call (after a sweep), for the page header and the sidebar badge. It is a separate endpoint so the M1 list keeps its shape.
- `GET /memories/activity?chat_id=&message_id=` returns what the background job made from one user message: new memories and pending conflicts. The job runs after the reply, so the stream cannot say it; the chat screen asks a few times (decisions of M2-2). Filtered by user: a chat or message of another user gives empty lists, not an error.
- Each message in `GET /chats/{id}` has `memories_used: [{memory_id, text}]` (empty when none), read in one query from `message_memories`. A deleted memory disappears from the list.
- **Relevance floor (added to M2-0 at your request):** `MEMORY_MIN_RELEVANCE` (default 0.45, 0 = no floor). Recall adds only memories whose cosine similarity to the user's message is at least this, still at most `MEMORY_TOP_K`, still only active ones above the confidence threshold. If none passes, there is **no "What you know about the user" block and no `memories_used` event**. One log line (`Memory: N found but all below the relevance floor ...`, with the best score) says when memories existed but were all filtered. `memories_used` and `message_memories` list only what was really added.
- **Default 0.55 (measured 2026-12-06 with the real `nomic-embed-text`, 12 sample memories, 16 related and 14 unrelated questions; the script is a throwaway outside the repo).** The best score of each question against the memories: related 0.46 to 0.72, unrelated 0.41 to **0.55**. Unrelated texts really do score high with this model. Passing at each floor (related / unrelated): 0.45 = 16/16 and **12/14**; 0.50 = 15/16 and 5/14; 0.55 = 13/16 and 1/14; 0.56 = 12/16 and 0/14. So 0.45 let almost everything through and was changed to 0.55. Why not higher: weak but real questions score low ("What is my name?" 0.53, "Who am I?" 0.51, "dinner" vs "vegetarian" 0.46), and they are missed at 0.55. A wrongly shown "used memory" costs more trust (it is visible in the chip) than a missed one, so the floor leans strict. Sample is small: tune it with the log line and your own memories.
- **A lower floor for "stable" memories only: tested, NOT added (2026-12-06).** Idea: identity questions ("What is my name?" 0.53, "Who am I?" 0.51) fall under 0.55. Measured with the real model, best score of each question against **stable sample memories only** (name, birthplace, sister, mother tongue, gender): 8 identity questions score 0.52 to 0.71, 14 unrelated questions score 0.39 to 0.54 ("hello" 0.54, "capital of France" 0.53). Passing at a stable floor (identity / unrelated): 0.45 = 8/8 and **6/14**; 0.46 = 8/8 and 5/14; 0.48 = 8/8 and **4/14**; 0.50 = 8/8 and 3/14; 0.52 = 8/8 and 2/14 (but the lowest identity score is 0.522, so the margin is two thousandths); 0.55 = 5/8 and 0/14. Your rule was to skip it if more than about 2 of 14 unrelated pass; the 0.45 to 0.48 range lets through 4 to 6, so no `MEMORY_MIN_RELEVANCE_STABLE` setting exists. Stable memories are rarely wrong to show, but "hello" pulling in "mother tongue is Urdu" is exactly the noise the floor is for. If identity questions matter more later, a better fix than a lower number is a cheap rule (questions with "I", "me", "my name") or a model check.

### A58. The Memory page (stage M2-1)
- **Status:** Built and checked in a browser (2026-12-06). Replaces the "coming soon" placeholder.
- **Where:** `frontend/src/components/memory/` (page, header, card, form, history dialog, conflicts tab, danger zone, provider), `lib/memories.ts`, route `app/(app)/memory/page.tsx`. The sidebar's "coming soon" label is gone.
- **Shared state:** `MemoryProvider` (in the `(app)` layout) holds the counts from `GET /memories/summary` and the on/off switch (`users.auto_memory`). The counts are asked again when the address changes and after every action on the page (confirm, edit, archive, delete, resolve, restore, add, delete all): no polling. The sidebar badge and the chat (next stage) read the same state.
- **Page:** tabs Active, Needs check, Archived, Conflicts (badge when something is pending); arrow keys move between tabs. The whole list (at most 200) is loaded once and searched and filtered in the browser (text and category search, type and category filters); 20 are shown, then "Show more". `/memory?tab=conflicts` opens a tab.
- **Card:** text; type in plain words (Long-lasting, Medium, Short-term); category; a small meter and words ("87% sure · Check in 40 days" or "Needs a check"); source ("From a chat" link, or "Added by you (or its chat was deleted)": the database cannot tell those two apart, because deleting a chat empties the link); actions Still true, Edit, Archive or Make active, History, Delete (a confirm box). What each action did is shown at the top of the list, because the card often moves to another tab.
- **History:** a native `<dialog>` (focus stays inside, Escape closes, the page behind is hidden from screen readers); Restore is hidden for the row that equals the current memory.
- **Conflicts:** "You told me before" and "Now you said", three buttons with a one-line explanation each. After a choice the card says what was done and stays until you leave the tab.
- **Danger zone:** the word DELETE must be typed; it says how many were deleted.
- **Switch off:** "Memory is off. Nothing new is saved or used. Your existing memories are kept." The memories stay editable.
- **Checked:** lint, TypeScript, build, no console errors; light and dark theme, narrow width (the sidebar becomes a drawer, controls stack), keyboard (tabs, switch, dialog), touch targets of 40 px. Frontend tests: there is no test runner (A17), so it was a manual browser pass with a separate demo user and made-up data (a throwaway script outside the repo).

### A59. Memory inside the chat (stage M2-2)
- **Status:** Built and checked in a browser (2026-12-06), production build, demo user only. No backend change.
- **"Used N memories":** `UiMessage.memoriesUsed` is filled by the `memories_used` stream event and, after a reload, by `memories_used` in `GET /chats/{id}`. A chip under the reply opens a small panel: the memories, "Open the Memory page", and "Not relevant or wrong?" per memory, which opens `/memory?edit=ID` (the page switches to the right tab, scrolls to the card and opens its edit form once).
- **"Is this still true?" cards** (`memory-recheck.tsx`): one `GET /memories/recheck` per chat, when a chat is opened or when a new chat gets its number (first message); never when memory is off. Still true, Change (inline edit, the caret at the end), Remove (confirm box) and Later. **Later** keeps the memory ids per chat in `localStorage` (try/catch), so a reload does not show them again; the server already caps it at 2 per chat. The cards never block sending, are limited to 45% of the window height, and keyboard focus goes to the message box after an answer.
- **Saved and conflict notices:** the job runs after "done", so the chat looks at `GET /memories/activity` **at most 3 times** (about 3, 9 and 19 seconds after the reply), stops at the first non-empty answer, and only when memory is on; a new message, another chat or leaving cancels it. A saved memory shows "Saved to memory: ..." with Undo (delete). A conflict shows "I noticed something that does not match what I remembered." with "Review it" (`/memory?tab=conflicts`). Both can show together. Nothing is polled when memory is off (checked in the server log).
- **Mascot:** `saved` and `conflict` are new chat states; they last 4 seconds, then idle. They use the existing Show mascot setting and reduced-motion handling.
- **Sidebar badge:** the Memory item shows pending conflicts plus memories that need a check (also in the collapsed sidebar, with an accessible label). The count comes from the shared `MemoryProvider`, which is asked again after every action and each new notice. `MemoryProvider` now sits above `ChatProvider`.
- **Checked in the browser** (a throwaway API launcher with a fake chat model and no extraction, a throwaway script that plays the worker for the demo user, a production build on `http://127.0.0.1:3000` so your own `localhost` login was not touched): the chip and panel live, the cards (Later and reload, Still true, Change, Remove), the badge going 4 to 3 to 2 to 6 as things changed, the saved-only and conflict mascot states, Undo, both deep links, memory off (no calls, no chip, no cards, no notice), dark theme, a 390 px frame (no sideways scrolling), the collapsed sidebar, keyboard (reverse Tab into the card, Enter, focus return), and no JavaScript errors.
- **Found and fixed during the pass:** the recheck request was sent twice, the Change box started with the caret at the start, the cards were tall on a short window (now one row, and capped), and Undo gave no feedback when a conflict line was also shown.
- **Known limits:** the real worker was not run (its output was played by a script); the poll can miss a memory that a slow worker saves after about 19 seconds (it then only shows on the Memory page and in the badge after the next refresh); the "saved" notice cannot say which of several saved facts is which beyond their text.

### A60. Memory final pass (stage M2-3)
- **Status:** Done (2026-12-06).
- **Checks run:** the whole backend suite, ruff on the memory code, `npm run lint`, `npx tsc --noEmit`, `npm run build`, `npm audit`, and a last look at every memory screen in light and dark (Memory page: Active, Needs check, Conflicts, history dialog, add form with an error; chat: chip, cards), the collapsed sidebar and a 390 px frame, with no console errors. Production dependencies: 0 vulnerabilities. Dev tooling: 8 (7 moderate, 1 critical in `cross-spawn`, used only by the lint chain); `npm audit fix` is offered but was **not** run, because it rewrites `package-lock.json` and is outside the memory work.
- **Found and fixed:** (1) the history dialog's backdrop used the light text color, so it washed the page grey in dark theme; it now uses the canvas color. (2) One memory test counted every `message_memories` row in the database, so it failed as soon as the dev database held other rows (my demo user's); it now looks only at the memory it deletes. No other test reads a whole memory table.
- **Still undone (carried to `docs/progress.md`):** project memory (it comes with project documents); tuning the extraction prompt and the judge with a real model, and re-checking `MEMORY_MIN_RELEVANCE` (0.55) with real memories; the real worker end to end (the browser pass played the worker with a script); a screen reader pass (only the keyboard and the accessibility labels were checked); the "identity questions score just under the floor" gap (A57); `npm audit fix` for the dev-tooling findings.
- **Suggested next:** a real end-to-end run with Groq or local Ollama and the worker (a short checklist is in `progress.md`), then project memory together with project documents, then the multi-agent step.

### A69. Memory comes only from what the user said, checked in code
- **Status:** Built (2026-12-14, your brief). Changes A49 and A50.
- **Problem, from a real test:** (1) the extractor was shown the 3 messages before, assistant replies included, and nothing checked where a fact came from: an invented reply became a "fact" about the user, and even "ok thanks" made it return old facts again, which reset their confidence without the user confirming. (2) "Remember that my FYP is called ..." once saved nothing. That exact miss could not be reproduced; the likely cause is Groq's free limit (seen here: 100 requests a day for `gpt-oss-20b`), because a failed job still shows as "succeeded" in Celery.
- **Decision:** the model must return `evidence` (the user's own words) with every fact. `app/memory/guard.py` drops a fact when the quote is not in the **new** message, sits in a question, a supposition, a joke or quoted text, uses a word that only an assistant said, has a name or number the user never said, adds more than 2 new words, or is about a password or card. An **explicit request** ("remember that", "don't forget", "note that I ...") is kept even when the model returns nothing or cannot be reached: the user's words are stored. Restating confirms without a model only when nothing is swapped or new ("Lahore" to "Karachi" goes to the judge). The chat prompt now says not to guess facts about the user. The worker logs the outcome of each memory job (never text). FYP is saved with the existing types: `slow`, category `project`.
- **Alternatives:** a prompt rule only (a request, not a guarantee); not showing assistant replies at all (then "yes, that one" could not be understood).
- **Cost, accepted:** a true fact can be missed (for example a one-word answer whose noun only the assistant said). A missed fact can be added by hand; an invented one is worse.
- **Test:** 45 fake messages against the real extraction model, 45 passed; their recorded answers are in `tests/data/memory_matrix.json`.

### A70. The summary paragraph
- **Status:** Built (2026-12-14). Not in the SRS; your request.
- **Decision:** "What Synoras knows about you": one third person paragraph from **active** memories only, written by `MEMORY_EXTRACTION_PROVIDER` in a Celery job (`memory.summary`), stored in `memory_summaries` (migration 0013). Every name and number in it must appear in the memories and it may have at most 140 words; otherwise one retry, then the old text stays. The row keeps which memories it used: if one is deleted, archived or edited, the text is blanked at once and never returned, and a new one is written without waiting. If memories were only added, the old text stays and a new one is written at most every `MEMORY_SUMMARY_MIN_SECONDS` (180); the Refresh button does not wait. Nothing changed = no model call. Fewer than 2 memories, memory off, or no provider = no summary. "Delete all memories" deletes it. It is not used in chat.
- **Limit:** the check covers names and numbers, not every ordinary word.

### A71. A Memory page that stays short
- **Status:** Built (2026-12-14). Changes A58 (cards, filtering in the browser, 20 per "Show more").
- **Decision:** compact rows with two chips and a "more" menu; press a row for the details. Grouped by category with counts (only the first group open; a search opens all) or one list; sort newest, oldest or needs attention first. Search, filters, sorting and paging happen on the server, 25 at a time: `GET /memories` got `category`, `sort`, `limit`, `offset` (without them it behaves as before), plus `GET /memories/categories`, `GET /memories/{id}` and `POST /memories/bulk` (archive or delete several). Select mode asks before acting. A link from a chat shows that memory at the top of the page.

---

## Part B: Problems found in the documents

All of B1 to B9 are **Resolved**: you approved them and they are applied to the specs. The exact places are listed below. The full change list with one-line reasons is in `docs/spec-changes.md`.

### B1. `last_accessed` was missing from the `memories` table
- **Status:** Resolved
- **Problem:** The decay algorithm and FR-6 use "the time a memory was last used", but the data dictionary had only `last_confirmed`.
- **Fix applied:** Added `last_accessed` (timestamp, starts as the creation time, updated when a memory is used in a reply).
- **Alternatives:** Reuse `last_confirmed` for both. Simpler, but then using a memory would look like the user confirmed it.
- **Reason:** One extra column, and it matches the algorithm.
- **Changed:** SDD 5.2 (`memories`), SDD 6.2, SDD 6.3, SDD 6.4, SDD 7.1 (FR-6, FR-8).

### B2. Memory status names differed between documents
- **Status:** Resolved
- **Problem:** SRS and data dictionary said Current / Needs Re-verification / Past; the SDD state diagram said Active / Needs Re-verification / Superseded / Deleted.
- **Fix applied:** Names are **Current, Needs Re-verification, Past** on screen, and `current`, `needs_reverification`, `past` in the database. A deleted memory is really removed, so no "Deleted" status. (The account status "Active/Deactivated" on `users` is a different thing and stays.)
- **Alternatives:** Use the state-diagram names; keep a `deleted` status (soft delete).
- **Reason:** The data dictionary is what the database follows, and the SRS words are what the user sees. Real deletion matches "a deleted memory shall not be used".
- **Changed:** SDD 4.3 (text), SDD 5.2 (`memories.status`), SDD 6.3, SDD 6.4, SDD 7.1 (FR-7, FR-10). SRS already used these names (USE-3).

### B3. The conflict tables were missing
- **Status:** Resolved
- **Problem:** A pending conflict (user closed the prompt without choosing) had no place to be stored.
- **Fix applied:** New table `memory_conflicts` (conflict_id, memory_id, new_statement, status pending/resolved, choice, created_at, resolved_at). `memory_versions` got a `reason` column (`edited` or `conflict_replaced`).
- **Alternatives:** Store pending statements as a special kind of memory. Shorter, but mixes unconfirmed text with real memories and could be used in a reply by mistake.
- **Reason:** A separate table keeps unconfirmed text away from real memories and gives the transparency report its "conflicts resolved" list.
- **Changed:** SDD 5 (intro text), SDD 5.2 (`memory_conflicts`, `memory_versions`), SDD 6.3, SDD 7.1 (FR-9, FR-10).

### B4. The decay formula was not defined
- **Status:** Resolved
- **Problem:** `decayFormula(...)` and `DECAY_RATE` were never defined.
- **Fix applied:** `confidence = exp(-DECAY_RATE × days since last confirmed)`, `DECAY_RATE` starts at 0.01 per day (about 50% after 70 days) and is a setting. It is calculated from dates, so running the job twice never decays twice. Only "days since last confirmed" is used at first. "Lack of use" can be added later using `last_accessed`.
- **Alternatives:** Linear decay (can go below zero); step decay (drops at fixed ages).
- **Reason:** Exponential decay is easy to explain: "unconfirmed facts fade a little each day." The rate is meant to be tuned by experiment, so it must be a setting.
- **Changed:** SDD 3.2.2, SDD 5.2 (`memories.confidence`), SDD 6.4; SRS 4 Table 4.8 (FR-8); Scope 7 (Persistent Memory Management), Scope 14 (Memory Confidence Decay).

### B5. `memories` had no embedding column
- **Status:** Resolved
- **Fix applied:** Added `embedding` (vector) to `memories`. The algorithms recompute it whenever a memory's text changes.
- **Alternatives:** Search memories by keyword only (worse, and contradicts the SRS).
- **Reason:** Memory retrieval (FR-6, PER-3) and the conflict check need vector similarity.
- **Changed:** SDD 5.2 (`memories`), SDD 6.3, SDD 6.4, SDD 7.1 (FR-5, FR-6).

### B6. No place to record which memories a reply used, or which model answered
- **Status:** Resolved
- **Fix applied:** New link table `message_memories` (message_id, memory_id) and a `messages.model_used` column.
- **Alternatives:** Store the list as text inside the message (harder to query for the report).
- **Reason:** The chat screen ("N memories used", model name) and the transparency report need this data.
- **Changed:** SDD 5.2 (`message_memories`, `messages`), SDD 6.2, SDD 7.1 (FR-6).

### B7. Missing owners and user settings
- **Status:** Resolved
- **Fix applied:** `user_id` added to `chats`, `documents`, `reports`. `users.auto_memory` added. `documents` also got `file_type` and `created_at`.
- **Alternatives:** Work out the owner through the project (fails for personal items).
- **Reason:** One simple owner check for every privacy rule (BR-1, BR-18, BR-20, BR-21, BR-23).
- **Changed:** SDD 5.2 (`chats`, `documents`, `reports`, `users`), SDD 7.1 (FR-4, FR-5, FR-7, FR-16, FR-24).

### B8. Logging tables for agent steps and admin actions were missing
- **Status:** Resolved
- **Fix applied:** New tables `agent_steps` and `system_log`. They are built later: `agent_steps` with the multi-agent step, `system_log` with the admin step.
- **Alternatives:** Log to plain text files (harder to show in the admin page).
- **Reason:** BR-6, BR-26 and FR-26 require them.
- **Changed:** SDD 5 (intro text), SDD 5.2 (`agent_steps`, `system_log`), SDD 6.2, SDD 7.1 (FR-22, FR-25, FR-26).

### B9. Small inconsistencies
- **Status:** Resolved (three parts, as you decided)
  1. **Confidence units:** stored as 0 to 1, shown as a percentage. *Changed:* SDD 3.2.2, SDD 5.2 (`memories.confidence`), SRS Table 4.8 (FR-8).
  2. **Summaries and decisions:** new simple table `project_notes` (kind = Summary or Decision). *Changed:* SDD 4.1 (text), SDD 5 (intro), SDD 5.2 (`project_notes`), SDD 7.1 (FR-11); SRS Table 4.11 (FR-11).
  3. **Password reset:** no email service in version 1.0; the reset link is an optional, later feature. *Changed:* SDD 8.1.1 and Table 8.2.1; SRS Table 3.13 (UC-13, flow 13.2), Table 4.25 (FR-25), UI-1.
- **Alternatives:** Build email sending now; show the reset link on the admin screen.
- **Reason:** An email service is extra work that does not help the core ideas of the project.

---

## Part C: Decisions to make later
- ~~Which cloud models to use for "smaller" and "stronger"~~ decided in A10 (free models).
- Which local model to run in Ollama (when you install it), and which embedding model and vector size to use (decided in A20: a local embedding model through Ollama; the exact model and size are chosen when phase 5.1 is built).
- ~~GraphRAG open questions G1 to G14~~ answered in A20.
- Whether to keep a fallback when OpenRouter's free daily limit (50 requests) is reached, for example Groq `gpt-oss-120b`.
- ~~How to turn a conversation into memories~~ decided in A49 (the prompt is in `backend/app/memory/extraction.py`; tune it with real use).
- Admin features (FR-25, FR-26) are now the last step in the build order.
- Optional later: password reset.

## Part D: Open inconsistencies waiting for your approval
Seven more small inconsistencies are listed at the bottom of `docs/spec-changes.md` ("Open inconsistencies"), and fourteen open questions about GraphRAG (G1 to G14, decisions A19) follow them. All of them were answered in A20. **None of them is fixed.** Examples: what "keep both" does to the old memory, a missing `file_path` on `reports`, and whether normal chat messages go through the router.

### A61. Redesign of the whole frontend from the prototype
- **Status:** Built (approved by you on 2026-12-14, one run for stages R1 to R5). Frontend only. The look follows `docs/design/synoras-ui-redesign.html`.
- **Supersedes:** the earlier "washi and sumi" proposal (never committed here) and the colours, fonts and shapes of A21, A25 and A28. Their rule that colours live only in `globals.css` stays.
- **Stages:** R0 preview, R1 tokens and controls, R2 shell and chat, R3 Knowledge Base and Memory, R4 the other screens, R5 checks.

### A62. Fonts (exception to A17, fonts only)
- **Status:** Approved (you chose them). Figtree for the interface and your own messages; Bricolage Grotesque for titles and headings; Newsreader for the assistant's prose; JetBrains Mono for code and the routing line.
- **How:** `@fontsource-variable` npm packages loaded with `next/font/local`, Latin subset, `font-display: swap`, SIL OFL licences in `frontend/src/fonts/licences/`. Other alphabets fall back to the computer's fonts.

### A63. Colour and motion choices that differ from the prototype
- Control edges reach 3:1 (you chose this over the prototype's hairline). The coral used for marks is `#e05d3c` (you approved it). Controls are at least 40 px. Every colour is a token with a light and a dark value; graph types differ by shape as well as colour.
- With no saved choice the theme is now **light** (before, it followed the computer).
- Under reduced motion every CSS animation and transition is off.

### A64. Where the screens differ from the prototype (decided by Claude)
- Knowledge Base and Memory tabs stay in the page, not in the top bar. Documents are rows in one bordered list, not a table, because each row has many actions.
- Kept the Chats item, the Projects list in the sidebar and the drawer breakpoint at 768 px. The side panel sits beside the chat from 980 px.
- The conflict card is now radio buttons with "Save my choice" and "Decide later"; nothing is preselected (BR-4). The same three API calls are used.
- Added Ctrl K (Cmd K) for chat search, and a banner on the Memory page when updates wait for a choice.
- Not built, because the app has no such feature: reply ratings, example search chips, "Ask about this" on search results, a toast system, the prototype's project extras.
- The mascot beside the newest reply is the live one (it replaces the one under the messages). Older replies show a still one.
- `frontend/scripts/contrast.mjs` did not exist before; it was written for this work.
- Fixed on the way: with reduced motion on, the login pages threw a hydration error (the server could not know the setting). `lib/use-still-motion.ts` makes the first draw match.

### A65. The documents menu beside the message box
- **Status:** Approved (by you, 2026-12-14, in two steps: the pill, then the list).
- **Decision:** our own menu instead of a `<select>`, because the browser draws a select's list and CSS cannot restyle it. It does its own keyboard work (arrows, Home, End, Enter, Escape, Tab) and uses the menu roles with ticks. "Selected documents" opens a checklist inside it; the separate Choose button is gone.
- **Outline:** the pill uses the light `line` colour, an exception to the 3:1 edge: the icon and text identify the control, and the focus ring stays.

### A66. Sidebar animations
- **Status:** Approved (by you, 2026-12-14).
- **Decision:** one sidebar frame that changes width (260 to 64 px) with its two contents cross-fading; the phone drawer slides fully from the left; the teal highlight of the main navigation slides (`motion` layoutId); the Projects list unfolds; the chat and account menus fade in; hover colours ease. About 0.15 to 0.22 s, none under reduced motion.
- **Exception:** the width and the list height are animated, beyond the "transform and opacity only" rule, because the page has to follow smoothly (the prototype does the same).
- **Right side panel (added the same day, approved by you):** beside the chat its width grows from 0 to 288 px so the chat moves with it; on narrower screens it slides in from the right. The content keeps its full width, so the graph is not redrawn on every frame. The tab highlight slides and the tab content fades.

### A67. The new chat screen's entrance
- **Status:** Approved (by you, 2026-12-14).
- **Decision:** mascot, greeting, question and the three ideas come in one after another in about half a second, with plain CSS (`rise-in`, `pop-in` in `globals.css`); the message box does not move; none under reduced motion. The word-by-word blur greeting (Motion Primitives `text-effect`, A29) is removed.

### A68. Checking that local thinking is off, and a timing line
- **Status:** Approved (by you, 2026-12-14).
- **Finding:** on this PC (`qwen3.5:0.8b`, Ollama 0.40.22, `langchain-ollama` 1.1.0) the app already sends `think: false` for chat streaming, titles and extraction, and no thinking comes back. The same model thinks when `think` is not sent. So the flag (A30) was not changed, and nothing was upgraded. The slow reply on the second laptop (`qwen3.5:9b`) is **not explained yet**.
- **Decision:** `OLLAMA_DEBUG_TIMING` (default off) logs one line per local reply or title: the `think` value, time to the first visible text, total, load and prompt time, token counts and visible characters. No message text. It is logged as a warning because the app sets up no logging, so a lower level would not be printed. Extraction calls are not logged.
- **Thinking tokens:** Ollama gives no separate count, and with `reasoning=False` LangChain drops any thinking text, so `output_tokens` compared with `visible_chars` is the sign to look for.

### A72. Project tracking: what it is and the switch
- **Status:** Built (asked for by you, 2026-12-18, one run). Projects section only.
- **Decision:** the chats of a project are read in the background and **updates are suggested**; you accept or reject each one. Accepted facts and the task board form the "project state", added to the prompt of chats **of that project only** (never other projects, never normal chats). Personal memory is not changed.
- **Switch:** `projects.tracking_enabled` (default on), "Use project tracking" on the Progress tab. Off = no reading and no state block. Migration 0014.
- **Reused (not rebuilt):** `Project`, `Task`, `project_service` (`own_project`, `update_task`, `create_task`: accepting a task change goes through them), project chats (`chats.project_id`), `project_context_text`, the memory safety rules (`app/memory/safety.py`), the word helpers of `app/memory/guard.py`, `profile.only_from_facts`, `extraction_llm.ask_structured`, the Celery setup and the "ask, queue, run" pattern of the memory summary.

### A73. Reading a chat: the model proposes, code decides
- **Tables (migration 0014):** `project_chat_digests` (where the reading stopped, a short digest, retries), `project_suggestions` (kind, payload, evidence, status, **content hash, unique per project**, so a rejected idea cannot come back), `project_facts` (accepted decisions, tech, solutions, notes), `project_state`, and `project_tracking_runs` (one row per model reading: the daily count and a visible record of failures; the one table beyond your list). All cascade with the project and the user.
- **When:** after every reply in a project chat one delayed job is queued per chat (`app/tracking/scheduler.py`). When it fires the chat must have been quiet `PROJECT_TRACKING_QUIET_MINUTES` (5) and have `PROJECT_TRACKING_MIN_NEW_MESSAGES` (4) new messages; if people are still talking it runs again later. "Check this chat for updates" skips both rules (but not the daily cap). Provider empty: skipped quietly.
- **Rules in code (`app/tracking/guard.py`):** the quote must be inside an analysed message (found by code, which also gives the message id); `task_done` needs a real task of this project, the quote in a **user** message with a "finished" word and none of "not / yet / still / will / need to ...", and a word of the task in that message (the payload is the task's own title); a decision must be the user's; names and numbers must be in the chat; a fact is at least 3 words and one quoted statement gives one fact; one short sentence, no code (code blocks are cut out before the model sees them), no secrets (memory rules; a message with a secret is hidden from the model); no repeat of a task, a pending, rejected or accepted suggestion or a fact (fuzzy match plus hash). Caps: 150 facts and 40 pending per project.
- **Failures:** a rate limit or bad answer is logged (no chat text), recorded as a run, the chat is **not** marked read, and one retry is queued `PROJECT_TRACKING_RETRY_MINUTES` later; the button resets this. Daily cap `PROJECT_TRACKING_MAX_RUNS_PER_DAY` (30 per user): logged as a warning and shown as "paused, try later" in the UI.
- **Known limit:** the memory secret rule reads "the token is kept in a cookie" as a secret (`token ... is <word>`). Such a sentence is dropped, or an edit is refused with a clear message. Kept on purpose (you asked to reuse the rules and not to change memory behaviour).

### A74. Accepting, rejecting, editing
- `/projects/{id}/tracking`: overview and switch, suggestions (paged, `pending` by default), accept (optionally with edited text), reject, accept all, check a chat, facts (list, edit, delete), state (get, refresh). Every endpoint goes through `get_project`: another user's project answers 404.
- Accepting `task_done` calls `update_task(... "done")`, `task_new` calls `create_task`, so the board changes exactly as by hand. A task that was deleted meanwhile gives 409. Edited text must pass the same short-sentence/no-secret check.

### A75. The project state
- Made **only** from accepted facts and the task board (`app/tracking/state.py`). The plain version is written in code at once (done tasks = built, open tasks = left, decisions and notes, tech and solutions). A model version (about 150 to 250 words, in four sections) is queued (debounced `PROJECT_TRACKING_STATE_DEBOUNCE_SECONDS`, hash compared) and kept only if it passes: every name and number is in the sources, a done task is not "left", an open task is not "built", at most 260 words; two failures keep the plain version. A change on the board shows in the state at once (the hash of facts and tasks is compared on every read).

### A76. In the chat
- `chat_stream._project_state` adds a block to the system prompt for chats with `project_id` only: the open tasks (live from the board), decisions, tech, built so far, cut to `PROJECT_TRACKING_PROMPT_TOKENS` (400, about 4 characters a token), least important first. Never a model call. Event `project_state_used` shows the chip "Using project notes". The project chat prompt always says: if asked what was built or decided and it is not in the state or the chat, say so and ask.
- Not kept after a reload: the chip is live only (it would need a column on `messages`).

### A77. The screens
- Progress tab (`/projects/[id]/progress`, badge with the waiting count): switch, project state card with Refresh, Suggested updates inbox (evidence quote, Accept, Edit, Reject, Accept all, paged), accepted items with Edit and Delete. In a project chat: "N suggested updates · Review", the paused note and "Check this chat for updates" (`components/projects/tracking-notice.tsx`). Looks at the server only a few times (on open, after a reply, 2, 6 and 12 minutes later, when the tab is shown, and 6 times after the button): no permanent loop. Tokens and shapes from `globals.css` only (new `.tracking-*` classes); no new colours, so the contrast report is unchanged (0 failing pairs).

### A78. Settings
- `PROJECT_TRACKING_PROVIDER` (not set = `MEMORY_EXTRACTION_PROVIDER`; empty = off), `_MAX_RUNS_PER_DAY`, `_QUIET_MINUTES`, `_MIN_NEW_MESSAGES`, `_RETRY_MINUTES`, `_MAX_MESSAGES_PER_RUN`, `_MAX_FACTS`, `_MAX_PENDING`, `_STATE_DEBOUNCE_SECONDS`, `_PROMPT_TOKENS`. With groq the chat text (no code blocks, no secrets) is sent to Groq.

## Logout and the Account page (A79 to A82, 2026-12-18)

### A79. Sessions: how logout really ends a token
- The login token is a JWT checked on every request (`get_current_session` in `api/deps.py`). It now carries `ver` (the user's `token_version`) and `jti` (its own id). A token is refused when `ver` differs from `users.token_version`, or when its `jti` is in `revoked_tokens`.
- **Log out** (`POST /auth/logout`) writes the token's `jti` in `revoked_tokens` (kept until the token would have expired anyway, expired rows are deleted at each logout). Other devices stay signed in. **Log out of all devices** (`POST /auth/logout-all`) and **change password** add 1 to `token_version`. A token made before this feature has neither claim: it still works (`ver` counts as 0) and its logout ends every session, because it cannot be named.
- Smallest design that fits the stateless JWT: one column, one small table, one extra lookup per request (a primary key read). No session table, no refresh tokens.
- Browser: `lib/session.ts` clears every `synoras_*` key except the device preferences (theme, mascot, sidebar, project list folding), sends a stop event to the chat, and leaves with a **full page load** to `/login`, so React's cached chats, memories and projects are thrown away. A 401 anywhere (`authFetch`, the chat stream) does the same with the message "You were signed out." and never redirects when already on a login page (no loop). A logout in another tab (storage event) and Back from the browser cache (`pageshow`) are handled in `useRequireAuth`.
- `users.created_at` ("Member since") was added at the same time; existing accounts get the date of their first chat.

### A80. FR-2: the lock no longer reveals which emails exist
- The lock (5 wrong in a row, 15 minutes) was already there, but only a real email ever answered "locked": five guesses then showed whether an email was registered. Now an email without a usable account is counted too, in `login_throttle` (stored as a SHA-256 hash, rows older than a day are deleted when a new one is made), with the same slow password work, the same 401 five times, then the same 423. `authenticate` reads the time from `app/core/clock.py`, so tests use the fake clock. Registering still answers "Email already used" (UC-1 says so; a rate limit for that is not built).

### A81. Account page and deleting the account
- `/account`: initials avatar (no pictures), name (trimmed, 1 to 100, no control characters), email read-only, role, member since, change password, "Your data" counts (one endpoint, four COUNTs), the memory switch (same component as the Memory page), log out of all devices, danger zone.
- **Change password** and **delete account** need the current password. A wrong one counts like a wrong login (the same counter, so 5 in a row lock the account for 15 minutes: a stolen session cannot guess the password here). The answer is **400**, not 401, because the browser takes 401 as "signed out". The new password follows BR-10 (8 characters) and must differ from the old one. The changing device gets a new token; every other session ends.
- **Delete account** (`DELETE /account` with `{password, confirm: "DELETE"}`): no user id in the address, it is always the token's owner. One `DELETE FROM users`; every table of a user already points at `users` with ON DELETE CASCADE, so chats, messages, documents, chunks, graph, collections, memories, versions, summaries, projects, tasks, notes and tracking data go in one transaction. Then `uploads/<user_id>/` is removed (only that folder). Queued jobs find nothing and do nothing (checked by a test; a job that raced the delete cannot write, the foreign keys refuse it).

### A82. Tests that keep the delete honest
- `tests/account_helpers.py` fills one row in **every** table from the model list, so a table added later is filled too and the test fails until the table is cleaned up.

### A83. One page layout for every page except chat (2026-12-18)
- Same frame and header everywhere: `components/page/page-frame.tsx` (`PageFrame` width default/narrow/wide, `PageHeader` with a 30 px title, a line of explanation and the main actions on the right, `EmptyState` without a box). The Account page's `Section` (title and explanation left, content right, thin line between) is the pattern for settings-like pages.
- Cards are gone from lists: Projects, project chats, notes, documents and memories are rows between two thin lines. Tabs are underline tabs (Memory, Knowledge Base, the project tabs), not a grey pill. The memory summary is a tinted block, the danger zones are a line and a red title. The Tasks board keeps its columns (a board needs them) but without borders. Forms that open in place keep a bordered panel. The shared `tracking-card` and `tracking-list` classes were flattened for the Progress tab. No behaviour changed.
- The account menu (sidebar) is a card with name, email, Profile and Log out; "Show mascot" moved to a Preferences row on the Account page (`components/switch.tsx` is the shared switch).

## Task mode, the multi-agent module (A84 to A91, 2026-12-19)

### A84. When it runs
- Only when the user asks: the "Task mode" toggle in the composer (off by default, off again in another chat), or the chip "This looks complex. Run it as a multi-step task?". The chip appears when the classifier rates the message **High** and it has at least two parts (`app/agents/suggest.py`, rules only). It answers the same message again as a task. Normal chat is unchanged.

### A85. The graph and the agents
- LangGraph (installed 1.2.22, no pin needed): `plan -> classify -> research -> review`, per subtask. The final answer is **not** a node: it is streamed with the same `StreamedReply`, fallback rule and citation clean-up as chat.
- Planner: 2 to `AGENT_MAX_SUBTASKS` subtasks; unreadable twice means one subtask with the whole request (the planner step is logged as failed).
- Researcher: only existing retrieval (documents within the chat's scope, memories, project state) and the chat. A finding without a real source tag is dropped by code.
- Everything read from documents, memories, the chat or another agent is inside `<data>` blocks that cannot be closed from inside; loops, subtasks and tiers are decided by code.

### A86. Tiers and fallbacks
- Researcher and responder: the subtask's tier (the responder: the hardest subtask). Planner and reviewer: the small cloud tier. `AGENT_LOCAL_ONLY=true`: every step on Ollama, no fallback to a cloud model.
- Fallbacks are `router.next_tier`, as in chat, so the A39 step down also applies (without an OpenRouter key a rate-limited Groq step can end on the local model).
- A tier that is not set up in `.env` does not count towards the model call limit: no model was asked.

### A87. The review loop
- At most `AGENT_MAX_REVIEW_LOOPS` (2) send-backs **for the whole task** (SRS BR-5), not per subtask. After that the findings are accepted and the gaps are passed to the responder. A loop is skipped when the call limit has no room for the remaining subtasks and the answer.
- A Low or Medium subtask that is sent back is researched one tier stronger (FR-21, the quality check), and the new findings are **added** to the old ones. An unreadable researcher answer also moves one tier up.
- The planned quality check for normal chat replies is still not built.

### A88. Failures, limits, Stop
- A step is tried 3 times in all (FR-19), with `AGENT_RETRY_DELAY_SECONDS` between. Then the task ends with a partial result **written by code** that names the step. If no model has answered at all, the task stops with a message and nothing is saved.
- A step has `AGENT_STEP_TIMEOUT_SECONDS`. Python cannot kill a thread, so a call that is too slow is abandoned, not cancelled: it can still use tokens.
- Caps: model calls, task time, tasks per user per day (UTC). Stop sets `agent_runs.cancel_requested`, checked between steps (and about once a second while the answer is written); pressing Stop again just disconnects.

### A89. The log and saving
- Migration 0016: `agent_runs` and `agent_steps`. One row per step with role, subtask, complexity, tier, model, time, tokens, estimated cost, retries, status (`success`, `retried`, `failed`, `cancelled`). This extends the SDD's `agent_steps`: rows belong to a run (not only to a message), and agent names are planner, researcher, reviewer, responder.
- A task's answer has no `subtasks` row; its steps are the routing log (FR-22). Titles, memory extraction and project tracking run as after a normal reply.
- Deleting the chat or account removes the rows. Regenerating only empties the link, so the daily limit still counts the task. Deleting a chat does lower that count (accepted).
- Endpoints (owner only): `GET /chats/{chat}/messages/{message}/steps`, `POST /agent-runs/{run}/cancel`, `GET /settings/agents`.

### A90. The screens
- "Steps" panel above the answer (open while it runs), a totals line under it, the toggle and chip in the composer, the Stop button. Styles are `.task-*` in `globals.css`; no token or library was added.

### A91. UI audit (2026-12-19)
- Every page, both themes, 1280 and 390 px, scanned with axe-core (kept outside the project). Fixed: 16 px fields on phones, account button name, chat heading, heading order on Knowledge Base, keyboard access to wide code and tables, Memory tabs wrapping, the Task button crowding the document menu.
- Also fixed: the title job crashed when its reply had been replaced meanwhile.

## Faster Task mode, web search, project from a plan (A92 to A100, 2026-12-19)
These replace the parts of A85 to A87 that say otherwise.

### A92. Why the build request failed
- The researcher dropped every finding without a source tag and the responder could use findings only, so with no document there was nothing to write. Now general knowledge is a source (`general`), an untagged finding counts as general knowledge, and "not found" may only be said about the user's own documents or memories.

### A93. Web search: when
- Tavily over plain `httpx` (basic depth, no new dependency). Off without `TAVILY_API_KEY` or with `WEB_SEARCH_ENABLED=false`, and the chip is hidden. Only when the "Web" chip is on; off for each new chat; Task mode switches it on (and it can be switched off).
- `WEB_SEARCH_MAX_PER_DAY` (30) per user, chat and Task mode together, counted from `web_searches`. A failed, limited or skipped search adds one note to the answer.

### A94. Privacy of the query
- The query writer (chat: a rewrite call; Task mode: the planner) sees **only the user's own messages**, never memories, documents, project notes or replies.
- `app/websearch/privacy.py` then checks in code: secrets (`memory/safety.py`) stop the search; e-mails, long numbers, the user's name, runs of 4 words copied from private text and full names found there are removed. Only the query length is logged.
- Limit: code cannot recognise every name. The chat shows the exact query sent.
- A message holding a secret is not searched at all.

### A95. Web in normal chat
- One rewrite call (small cloud, then local, `router.call_with_fallback`), logged in `subtasks` as `search_query`; one search; results go into the system prompt inside `<data>` blocks, numbered after the document sources. Citations open the page. A suggestion chip appears for time-sensitive words.
- A Low question is still answered by the local model (FR-21), which on this laptop is slow and reads web results poorly.

### A96. Storage
- Migration 0017: `web_searches` (log and daily limit, no query text) and `message_extras` (the query and links shown under a reply, and the plan's tasks). Web text and answers are never read by memory.

### A97. Task mode, faster
- One planner call, 1 to 3 subtasks; researchers and searches run at the same time (cloud only, the local model one at a time); **one** review of all findings, skipped for a single subtask from general knowledge and web; at most 1 loop; 8 model calls; 45 s (local only: at least 420 s). This still meets BR-5 and keeps the retry and partial-result rules.
- Per-agent output limits and, for Groq's gpt-oss, `reasoning_effort=low`, so that several calls fit the free tokens per minute. A rate-limited cloud step waits and retries; it never drops to the local model.
- The task time limit and Stop also apply while the answer is being written.

### A98. Layout and projects
- Code decides that a request is a project plan (a build request, or "project plan"); the planner's opinion alone is not enough. A plan answer has fixed headings, repaired with one extra call if missing.
- Code writes the Sources list from what was really used (only the cited web pages), and labels every bullet without a number "(General knowledge)". Tables are not labelled.
- "Create project with N tasks": a dialog with editable names and tick boxes; nothing is created before the user confirms; owner only; once. It uses `project_service.create_project` and `create_task`.

### A99. Local model inside a task
- A local attempt gets 8 s, then the next tier answers (except in local-only mode). It is read as a stream and the connection is closed, so Ollama stops: a left-over generation also delayed the embeddings.

### A100. The Steps panel
- Live timeline while running, one row per stage (side-by-side steps are one row); afterwards one line "Steps · N steps · time · models + Web". Reviewer remarks show only when work was sent back.

### A101. Web answers in normal chat are not written by the local model (deliberate change to FR-21, 2026-12-19)
- **Decided by the user** after the real check: a Low question with Web on took 51 s on the 0.8b model and the answer was muddled. Web results have to be combined, which that model does badly.
- With Web on, the reply is planned on at least `WEB_ANSWER_MIN_TIER`: `low`, `medium` (default, small cloud) or `high`. The rating is still logged as it was (for example Low), only the tier is raised. A harder question is never moved down.
- The query rewrite stays on the cheap tier. Task mode is not affected.
- Found in the real check: the Groq model writes citations as "【2】". The existing citation cleaner now also runs for web-only answers (chat and Task mode), so they are links.
- Fallbacks are the existing ones; in addition the local model is the last resort for a web reply when no cloud model can answer (without this, two unreachable cloud providers would end in an error). The routing line says "Planned small_cloud, answered by local".
- A message with a password or key is not searched and keeps its rated tier, so switching Web on never sends it to a cloud it would not otherwise reach.
- Trade-off: a simple web question now uses the cloud free plan, and its text is sent to the provider.

## Project chats know their project (A102 to A104, 2026-12-20)

### A102. One project block for every chat of a project
- **Cause of the bug:** the project state was added only when it had "built", "decisions" or "tech" items. A new project has only To Do tasks, so the block was empty and the model had just the name and "do not guess". This replaces the block of A76.
- `app/services/project_context.py` builds one block in `prepare_turn`, so normal chat, web answers and Task mode get the same: name and description, the board **numbered in creation order** (a number stays with its task when it is done), open tasks with status and description, done tasks as titles, the saved plan, accepted facts, other notes (newest first), digests of the project's other chats.
- Code, not the model, says which task "the first task" is (the one in progress, else the first To Do) and which is "the next task" (the first To Do).
- Cap `PROJECT_CONTEXT_TOKENS` (900, about 4 characters a token). The plan takes at most about 500 and leaves room for the rest; digests go first, then done tasks, then older notes.
- "Use project tracking" off removes facts and digests; the board and notes are plain project data and stay.
- Rules: the board and plan are facts; "start task N" gets a step-by-step guide; "do not guess" only for claims found nowhere above. The assistant cannot change the board, so it says to move the task to In Progress on the Tasks tab rather than pretending to do it.
- The data is inside a `<data>` block and marked as data, not instructions.

### A103. The plan is kept as a note
- Creating a project from a plan saves the answer's text as the note "Project plan": pinned (listed first), with `project_notes.source_chat_id` (migration 0018; emptied if the chat is deleted). It is editable and deletable like any note, and is **not** an accepted fact.
- A note the user titles "Project plan" counts as the plan too, for projects made before this.

### A104. Moving the chat
- The dialog has "Move this chat into the project" (on by default); it sets the chat's `project_id` after the same owner check. The chat then leaves the sidebar list and is found in the project.

## Code in tables, and Pebble's own life (A105 to A107, 2026-12-20)

### A105. Code inside table cells
- A Markdown cell cannot hold a code block, so models wrote `bash<br>mkdir ...`. Raw HTML is still never run. `lib/remark-cells.ts` changes the parsed tree: a literal `<br>` becomes a line break; a cell or inline code that starts with a language name (bash, sh, shell, powershell, cmd, python, js, ts, text) on its own line becomes a small wrapped code block with that name as a tag. Fenced blocks outside tables are unchanged.
- The system prompt (normal and project chats, and the Task mode responder, which includes it) now says: no commands or code in tables; steps as a numbered list with one code block each.
- No frontend test setup exists, so `frontend/scripts/check-markdown.mjs` draws the broken answer and checks the HTML.

### A106. The mascot acts by itself
- One store (`lib/mascot-life.ts`) holds the emote and the idle life, so there is one emote at a time and one set of timers. Features only call `emitMascotEvent(...)`. Priority: error, celebrate, happy, (click,) wave, idle.
- Timers run only while a primary mascot is shown and the tab is visible. Idle: blink every 3 to 6 s, a look to the side and an antenna wiggle now and then; drowsy after 60 s without activity, asleep after 3 min.
- **Where:** there was no floating mascot, the sidebar "mark" is the still logo and the login pages had no Pebble, so a small one was added to the sidebar footer (the top bar on phones) and above the login and register forms; the empty-chat hero is primary too. Message avatars only think, and blink happily once.
- Primary and message mascots no longer breathe and sway endlessly, so an idle page costs no CPU.
- New ones are decoration: hidden from screen readers, never focused. The empty-chat hero keeps its existing click-for-a-tip button.
- "Mascot animations" on the Account page (`synoras_mascot_animations`, kept at logout). Off: still, except thinking. Reduced motion: still expressions and bubbles only.

### A107. Clicking the mascot
- Asked for during the work: a click plays hearts, giggle, wink, surprise or spin in turn; five quick clicks make it dizzy. Mouse and touch only (decoration takes no focus). It never interrupts an error or a celebration, and does nothing with animations off.

## Routing log, administration, PDF reports, project documents and memory (A108 to A119, 2026-12-26)

### A108. Routing log (FR-23)
- One read-only query joins normal replies (`subtasks`), task steps (`agent_steps`) and web searches (`web_searches`); nothing is copied into a new table. `subtasks` got token counts and an "estimated" flag (migration 0019), and titles and report summaries are logged there too.
- Saving = what the same tokens would have cost on the strongest configured model, minus what was paid. Missing tokens are estimated from text length and marked "estimated". Local is free. A web search costs 0 unless `WEB_SEARCH_PRICE_PER_CREDIT` is set.
- CSV cells starting with `=`, `+`, `-` or `@` are escaped, so a spreadsheet does not run them.

### A109. Administration (FR-25, BR-25)
- The role is read from the database on every request. No admin endpoint returns anything a user wrote: only counts.
- The first administrator is made with `python -m app.cli` (create-admin, promote-admin, demote-admin). There is no web way.
- An admin cannot deactivate themselves; the last active admin cannot be deactivated, demoted or deleted.
- Reset links are single use, stored hashed, valid 1 hour, shown once. SMTP is optional. The token is in the URL fragment, so it is not sent to the web server or written in its logs. **Consequence:** an admin who holds a link could set the password and sign in as that user; every link is in the audit log and using it ends all sessions.

### A110. Monitoring (FR-26)
- Celery signals write `job_runs`; an ASGI wrapper writes unhandled API errors to `error_events` (error type and route only, never messages or bodies, at most 1000 rows). Writing it happens in a thread.
- A Windows solo worker cannot answer a ping while it runs a job, so "Not answering" can mean "busy".

### A111. `/dev` endpoints
- Off (404) unless `DEV_ENDPOINTS_ENABLED=true`, and then for administrators only. The knowledge base Search tab used `/dev/search`, so it now uses the new `POST /documents/search`.

### A112. PDF reports (FR-24)
- `reports/` holds a small Node script with `pdfkit` (no headless browser): JSON in, PDF out. The backend decides what is in it, hides secrets, caps sizes and replaces characters the built-in fonts cannot show (the report says so).
- One short small-cloud summary call (local if the cloud is unreachable, left out if both fail).
- The limit of 10 reports per user per hour is kept in memory, so it starts again when the API restarts.

### A113. Project documents (FR-14): `documents.project_id`, not an automatic collection
- An automatic collection was suggested. The column `documents.project_id` already existed, and a collection could be renamed, deleted or have documents moved out, so the column is simpler and safer.
- Each knowledge base (personal, or one project) has its own graph entities, so nothing is linked across them. The per collection limit also applies per project.

### A114. Project chats and documents
- A project chat starts with the scope "Project documents". With no indexed document it behaves like a chat without documents.
- The rule for project documents is softer than for the personal knowledge base: the model may add general knowledge and must say so (a project chat is also used for planning).

### A115. Project memory (FR-6, FR-11)
- A project's memory is its accepted facts, notes, plan and task board; personal memories stay personal. Up to 20 facts are all listed; above that the 10 closest to the question (embeddings, migration 0021), inside the same token limit. If Ollama cannot embed, the newest facts are used.

### A116. A task whose listener left is closed properly
- Closing the unfinished steps from the server's thread tried to send progress events through LangGraph and failed, so the run stayed "running". Events are now ignored there.

### A117. A given-up local attempt does not use up the call limit
- In Task mode a local attempt is given 8 seconds. On a slow PC these attempts used the 8 model calls and no answer was written. When another model takes over, the local attempt is not counted. In local-only mode it still counts.

### A118. Database container
- `init: true` for PostgreSQL: a health check left over on a busy PC made the server restart itself.

### A119. Admin tests do not depend on existing data
- `uv run pytest` uses the database in `.env`. Inside the rolled back transaction the admin tests first hide existing administrators and monitoring rows.

## Fixes after full testing (2026-12-29)

### A120. New passwords must not be blank or very common (stricter than BR-10)
- Besides 8 characters, a short list of the most used passwords and all-space passwords are refused when a password is set. Logging in with an older password still works (`app/core/passwords.py`).

### A121. Request limits
- At most 10 new accounts per hour from one network address (`REGISTER_LIMIT_PER_HOUR`, kept in the server's memory). A request body is at most 1 MB, or the upload limit plus 1 MB for document uploads (`app/core/http_guard.py`).

### A122. Outside images are never loaded
- An image in an AI reply is shown as text, and the website's Content-Security-Policy allows pictures only from the site itself. Text in a hostile document could otherwise send private data away in an image address.

### A123. Browser headers and /docs
- The API and website send security headers. `/docs` stays on by default; `API_DOCS_ENABLED=false` switches it off.
