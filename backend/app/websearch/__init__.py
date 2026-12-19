"""Web search, shared by normal chat ("Web" chip) and Task mode (decisions A93 to A96).

    privacy.py  what may leave the computer as a search query (enforced in code)
    tavily.py   the one HTTP call
    service.py  is it available, the daily limit, the web_searches log
    chat.py     normal chat: write the query, search, add the results to the prompt
"""
