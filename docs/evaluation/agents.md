# Task mode compared with one normal reply

Measured on 2026-12-19 on the main laptop with a throwaway user, a separate database and one small fake document (a made-up delivery pilot with two plans). Knowledge base on, scope "All documents".

**Setup that affects the numbers**

- Small cloud = Groq `openai/gpt-oss-20b`, local = `qwen3.5:0.8b`. No OpenRouter key, so every "Strong cloud" step was answered by Groq.
- Defaults: at most 3 subtasks, 1 review loop, 8 model calls, 45 s per task, 3 web searches.
- Normal reply: Web off. Task mode: Web on, as the app sets it.
- Time is wall clock from sending to `done`. Cost is the **estimate** from published token prices for the models only; web search credits are counted separately. Nothing was paid (free plans).
- About a minute between runs because of the free Groq limit per minute. One run of each: a small sample, not a benchmark.

## Results

| Question | Way | Time | Model calls | Web searches (credits) | Est. cost |
|---|---|---|---|---|---|
| 1. Compare the plans, design a rollout, pick one | Normal reply | 4.8 s | 1 | 0 | $0.000278 |
| 1 | Task mode | 23.7 s | 8 | 1 | $0.001100 |
| 2. What could delay the start, and how to avoid it | Normal reply | 4.1 s | 1 | 0 | $0.000254 |
| 2 | Task mode | 34.0 s | 6 | 2 | $0.000608 |
| 3. Pros and cons on wet days, plan for the bridge problem | Normal reply | 4.2 s | 1 | 0 | $0.000253 |
| 3 | Task mode | 15.0 s | 5 | 2 | $0.000660 |
| **Average** | Normal reply | **4.4 s** | **1** | **0** | **$0.000262** |
| **Average** | Task mode | **24.2 s** | **6.3** | **1.7** | **$0.000789** |

**Question 2 took three tries.** The first two ended in a partial result at the 45 s limit (45.6 s and 47.8 s): a subtask rated Low waited for the 0.8b local model, and the abandoned local call kept Ollama busy, which also delays the embeddings. The local wait is now 8 s and the call is really cancelled (decisions A99); the third run is the one in the table. The first two used 1 and 1 credits.

## Against the earlier design (same questions, same laptop)

| | Before | Now |
|---|---|---|
| Task mode average time | 75.9 s | 24.2 s |
| Model calls | 10.3 | 6.3 |
| Est. cost | $0.001915 | $0.000789 |

## What it shows (honest version)

- Task mode still costs about **3 times** as much and takes about **5 times** as long as one reply, and it now also uses web credits.
- It is **not clearly better** on a short document that one search already covers:
  - Question 1: longer and better organised. It was given the software-project headings ("Architecture", "Tech choices") although it is not a build request; that rule was tightened afterwards and questions 1 and 3 were not run again.
  - Question 2: a clear structure with labelled advice, but it adds causes from web pages ("unclear objectives") that have nothing to do with this document.
  - Question 3: it did give a bridge strategy (the normal reply said the document has none), labelled as general knowledge. It also stated things the document does not ("two routes").
- What it adds: an answer when there is no document at all (a build request), web sources with links, a label on each bullet, and a log of every step.
- Limits of the checks:
  - A source label means the model **named** that source, not that the page or document says it. In a real run a claim about a command-line dashboard cited a page about ARP spoofing software.
  - Text inside tables is not labelled.
  - Only one reviewer pass, by the same model family as the researchers.

## A fairer later test

More questions, a larger document where one search cannot find everything, a stronger model for the reviewer, and a person scoring the answers without knowing which way produced them.
