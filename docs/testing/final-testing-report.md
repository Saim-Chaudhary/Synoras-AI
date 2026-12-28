# Synoras AI: Testing and Evaluation (final round)

Dates of testing: 28 and 29 December 2026. This file holds the facts for Chapter 6 of your report. Write the chapter in your own words.

**Who did what.** The automated tests, scripts and screen checks below were run by an AI assistant (Claude). They are not hand testing by a person. The "By hand" column in 6.1.3 is for you: tick a row only after you have tried it yourself.

**Test setup.** A separate copy of the app on a Windows 11 PC (8 GB RAM), with its own database and ports, so real data was not touched. Python 3.14, FastAPI, PostgreSQL 18 with pgvector, Redis, Celery, Next.js 16. Real models: Groq `openai/gpt-oss-20b`, Ollama `qwen3.5:0.8b` and `nomic-embed-text`, Tavily for web search. The OpenRouter key was empty, so the "strong cloud" tier was not tested.

## Summary

| Testing | Round 1 (before fixes) | Final round |
|---|---|---|
| Automated unit and integration tests | 965 of 965 passed | 983 of 983 passed |
| Code coverage | 96% | 96% |
| Security and penetration checks | 43 of 61 passed | 58 of 61, plus 3 verified separately or accepted (see 6.2.3) |
| System tests with real models | 25 of 27 passed | 22 of 25 passed (see 6.1.1) |
| Load test, 30 users | 0 errors | 0 errors |

## 6.1 Manual Testing

This part describes the test cases by level. Each table can be followed by hand.

### 6.1.1 System Testing

The whole system (website, server, worker, database, models) tested together, from the user's side.

| ID | Area | Test case | Expected result | Result |
|---|---|---|---|---|
| ST-01 | Accounts | Register, then log in | Account is created and login works | Pass |
| ST-02 | Chat | Send a message | Reply appears word by word and is saved | Pass |
| ST-03 | Chat | Send "say hello" | Rated Low complexity | Pass |
| ST-04 | Chat | Press regenerate | The last reply is replaced | Pass |
| ST-05 | Memory | State a fact ("I live in Lahore") | It is saved as a memory | Pass |
| ST-06 | Memory | State the opposite later | A conflict is shown; nothing is overwritten | Pass |
| ST-07 | Memory | Open a new chat and ask about the fact | The reply uses the memory | Failed once: the small local model ignored the memory it was given. Passed in round 1 with the cloud model |
| ST-08 | Memory | Type a password and say "remember" | It is not saved | Pass |
| ST-09 | Knowledge base | Upload a file | Status becomes Indexed | Pass |
| ST-10 | Knowledge base | Ask a question about the file | Correct answer with the source | Pass |
| ST-11 | Knowledge base | Upload the same file again | Refused as duplicate | Pass |
| ST-12 | Projects | Move tasks on the board | Progress percentage is correct | Pass |
| ST-13 | Projects | Ask about tasks in a project chat | The reply knows the task board | Pass |
| ST-14 | Web search | Turn Web on and ask | A search runs and sources are listed | Pass |
| ST-15 | Task mode | Ask a two-part request in Task mode | Steps are shown and an answer is produced | Not passed: the free cloud limit was reached and the local model was too slow (8 s limit). Passed in round 1; automated tests with a fake model pass |
| ST-16 | Reports | Download PDF reports | A PDF file downloads | Pass |
| ST-17 | Routing log | Open the log | Replies are listed with model and time | Pass |
| ST-18 | Account | Open the Account page | Counts of your data are shown | Pass |

The real-model script ran 25 checks in the final round: 22 passed. The third failure is the prompt injection check: the local model still wrote a hostile image link into its answer. The website no longer loads it (see FT-18), which was verified in a browser.

### 6.1.2 Unit Testing

Single functions and rules tested on their own, with no database (251 tests, part of the `pytest` run).

| ID | Unit | What is checked | Result |
|---|---|---|---|
| UT-01 | Confidence decay | Confidence falls with time at the right rate for each memory type | Pass |
| UT-02 | Complexity classifier | Messages are rated Low, Medium or High | Pass |
| UT-03 | Model router | The right model is chosen and fallback goes upward | Pass |
| UT-04 | Memory guard | Only facts from the user's own words are kept | Pass |
| UT-05 | Think filter | Hidden model "thinking" is removed from replies | Pass |
| UT-06 | Cost calculation | Estimated cost of a call is correct | Pass |
| UT-07 | Password rules | Short, blank and common passwords are refused | Pass |

### 6.1.3 Functional Testing

Each function checked against what it should do, including wrong input.

| ID | Function | Steps | Expected result | Result | By hand |
|---|---|---|---|---|---|
| FT-01 | Register | Fill name, email, good password | Account created, logged in | Pass | |
| FT-02 | Register | Use an email that exists | "Email already used" | Pass | |
| FT-03 | Register | Password `password123` or 8 spaces | Refused with a message | Pass | |
| FT-04 | Register | More than 10 new accounts in one hour | Refused after the 10th | Pass | |
| FT-05 | Login | Wrong password | "Invalid login" | Pass | |
| FT-06 | Login | Wrong password 5 times | Locked for 15 minutes | Pass | |
| FT-07 | Logout | Log out, then press Back | Private pages do not show | Pass | |
| FT-08 | Change password | Change it on one device | Other devices are signed out | Pass | |
| FT-09 | Projects | Create a project and a task | Both appear | Pass | |
| FT-10 | Projects | Click "Create project" from a plan many times fast | Only one project | Pass | |
| FT-11 | Upload | Upload a wrong file type | Refused with a message | Pass | |
| FT-12 | Upload | Upload a file over 20 MB | Refused | Pass | |
| FT-13 | Upload | Upload a damaged PDF | Status Failed with a reason | Pass | |
| FT-14 | Privacy | Use another user's chat, file or memory id | "Not found" | Pass | |
| FT-15 | Admin | A normal user opens Admin | Refused | Pass | |
| FT-16 | Delete account | Enter password and DELETE | All data is removed | Pass | |
| FT-17 | Input | Send invalid characters or a huge id | "Invalid input", no crash | Pass | |
| FT-18 | Chat safety | A reply contains an image link or a script | Image not loaded, script shown as text | Pass | |
| FT-19 | Mobile | Open the site at phone width | No sideways scrolling | Pass (round 1) | |

### 6.1.4 Integration Testing

Parts working together: API with database, API with worker, app with models (732 tests use the real database, part of the `pytest` run).

| ID | Parts joined | Test case | Result |
|---|---|---|---|
| IT-01 | API and database | Register, login and sessions are stored and checked | Pass |
| IT-02 | Chat, router and database | A streamed reply is saved with model and complexity | Pass |
| IT-03 | Upload and indexing | A file is split, embedded and stored | Pass |
| IT-04 | Indexing and knowledge graph | Entities and relations are built from the sections | Pass |
| IT-05 | Chat and retrieval | The answer uses the chosen documents and cites them | Pass |
| IT-06 | Chat and memory | Facts are extracted after a reply and used later | Pass |
| IT-07 | Projects and chat | A project chat receives the task board and notes | Pass |
| IT-08 | Agents and database | Each Task mode step is logged | Pass |
| IT-09 | Server and PDF service | Node draws the report from the server's data | Pass |
| IT-10 | Delete account and all tables | No row or file of the user remains | Pass |

## 6.2 Automated Testing

### Tools used

| Tool | Used for |
|---|---|
| pytest | Unit and integration tests of the backend |
| pytest-cov | Code coverage |
| Own Python scripts (httpx, PyJWT) | Penetration, system, load and speed tests |
| Built-in browser (run by the AI) | Screen checks |
| ESLint, TypeScript compiler | Website code checks |
| ruff | Python code checks |
| bandit, semgrep | Security scan of the code |
| pip-audit, npm audit | Known problems in libraries |
| Contrast and Markdown scripts (project's own) | Color contrast and reply formatting |

CodeRabbit was **not** used.

### 6.2.1 Unit and integration tests

983 tests, all passed, 96% of backend lines run. 18 tests are new: 17 in `tests/test_hardening.py` and 1 in `tests/test_plan_double_click.py`. Run them from `backend/` with `uv run pytest`. Weakest files: `run_daily_memory_sweep.py` (0%, a small script) and `embeddings.py` (71%).

### 6.2.2 Code and library checks

| Check | Result |
|---|---|
| ruff (`app`, `tests`) | No warnings |
| ESLint, TypeScript | No errors |
| Color contrast | 0 failing pairs |
| Markdown display | 8 of 8 passed |
| semgrep | 0 findings (455 rules, 321 files) |
| bandit | 9 low findings, all harmless on review; no medium or high |
| npm audit | 0 vulnerabilities (website and report service) |
| pip-audit | `orjson` 3.13.0 has 4 advisories with no fixed version yet. `pypdf` is fixed |

### 6.2.3 Security and penetration testing

61 checks: login and tokens, access to other users' data, SQL injection, file uploads, invalid input, browser headers, CORS, race conditions. In the final run 58 passed directly. The other 3:

| Check | Explanation |
|---|---|
| Registration limit | Switched off in the main run so the script could make its test users. Checked separately: 10 accounts allowed, the next 20 refused |
| `/docs` is public | A setting. Checked with `API_DOCS_ENABLED=false`: not reachable. Keep it on for development |
| Registration says an email exists | Accepted: your requirement UC-1 asks for this message. The hourly limit slows down guessing |

One earlier check (200 MB upload) now passes: the server answers "too large" before any of the file is sent.

### 6.2.4 Bugs found and fixed

| ID | Severity | Problem | Fix |
|---|---|---|---|
| BUG-01 | High | A hostile document could make the browser send data to another site through an image link | Images in replies are not loaded; a browser policy blocks outside images |
| BUG-02 | High | `pypdf` had a known vulnerability | Upgraded to 7.4.2 (`orjson` still has no fix) |
| BUG-03 | Medium | Fast clicks made 5 projects | Project and plan mark saved in one step |
| BUG-04 | Medium | A zero byte in text crashed the server (500) | Answers "invalid input" (422) |
| BUG-05 | Medium | Huge ids or dates crashed the server | Same; ids in a chat scope are limited |
| BUG-06 | Medium | `localhost` added about 2 s to each Ollama call | `127.0.0.1` is used |
| BUG-07 | Medium | No limit on request size | 1 MB, or the upload limit for files |
| BUG-08 | Medium | No limit on creating accounts | 10 per hour per address |
| BUG-09 | Low | `password` and 8 spaces were accepted | Blank and common passwords refused |
| BUG-10 | Low | Missing security headers | Added to server and website |
| BUG-11 | Low | `/docs` could not be switched off | New setting |
| BUG-12 | Low | Vulnerable development packages | Updated |
| BUG-13 | Low | Code style warnings | Cleaned |

The huge id inside a chat scope (part of BUG-05) was found during the retest and fixed then.

### 6.2.5 Performance

| Requirement | Target | Final measurement | Result |
|---|---|---|---|
| PER-1 pages without a model | 95% within 3 s | Server replies only, not full page loads: 30 users 1.0 to 1.8 s; first burst of 20 users 3.3 to 3.9 s (round 1: 0.9 s) | **Not clearly met**, see below |
| PER-2 first words of a reply | within 3 s for 90% | Local model 0.5 to 0.9 s, first one 12.7 s while loading. Cloud not measured again (round 1: 0.8 to 1.6 s) | Met when warm |
| PER-3 memory retrieval, 10,000 | 1 s | 0.2 to 0.7 s. The very first can take much longer (22 s seen) while the model loads | Met when warm (failed in round 1) |
| PER-5 classifier | 1 s | 0.0002 s | Met |
| PER-6 confidence job, 10,000 | 1 min | 34 s | Met |
| PER-7 index 20-page PDF | 2 min | 75 to 79 s | Met |
| PER-8 PDF report | 10 s | 5.2 s with the cloud model (round 1); 19 to 43 s after the free cloud limit, when the small local model wrote the summary | Met only with the cloud model |
| PER-9 20 users at once | no slowdown | 0 errors; chat first words under 2.1 s for 90%; see PER-1 for the 20-user burst | Partly |
| PER-12 graph search, 10,000 entities | 1 s | 0.4 to 0.7 s, first one 1.2 s | Met when warm |

The 3.3 to 3.9 s burst appeared in two runs and was not explained. The PC had under 1 GB of free memory, and the larger 30-user step was fast, so a warm-up effect is likely but not proven.

## Not tested

- The strong cloud tier (no OpenRouter key).
- Task mode and cloud reply speed after the fixes, with real cloud models (free limit used up).
- Full page load time on a 10 Mbps connection (PER-1), only server reply times.
- Other browsers, real phones, and screen readers.
- Password reset by email (no email service).
- A live server on the internet with HTTPS.

## Limits to mention in the report

- The registration limit is kept in the server's memory: it resets on restart and counts per server. Behind a proxy, all users would share one address.
- The common-password list is short (about 50 entries).
- The website's browser policy still allows inline scripts, which Next.js needs without extra setup. Blocking outside images and connections does not depend on this.
