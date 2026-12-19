"""Task mode: planner, researcher, reviewer and responder (FR-18 to FR-22; decisions A84 to A90).

    prompts.py   what each agent is told, and how its JSON answer is checked
    engine.py    one agent step: tier, fallback, retries, time limit, one log row
    evidence.py  what the researcher may read (documents, memories, project, this chat)
    pipeline.py  the LangGraph graph: plan, then classify / research / review for each subtask
    stream.py    the events sent to the browser, the final answer, saving
    suggest.py   the cheap rule behind "Run it as a multi-step task?"
    service.py   reading the log (owner only), Stop, the daily limit
"""
