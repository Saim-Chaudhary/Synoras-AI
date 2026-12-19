"""The one call to the Tavily search API (https://docs.tavily.com, POST /search)."""

from urllib.parse import urlparse

import httpx

from app.core.config import Settings

URL = "https://api.tavily.com/search"
SNIPPET_CHARS = 500
TITLE_CHARS = 120
LIMIT_CODES = {429, 432, 433}  # too many requests, plan limit, pay-as-you-go limit

# Tests put an httpx.MockTransport here, so no test ever reaches the internet.
transport: httpx.BaseTransport | None = None


class SearchFailed(Exception):
    """status is "failed" or "rate_limited". The message is safe to show: it never holds the key."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def search(query: str, settings: Settings) -> tuple[list[dict], int]:
    """(results, credits used). Each result: title, url, domain, snippet."""
    body = {"query": query, "search_depth": "basic", "max_results": settings.web_search_max_results, "include_usage": True}
    headers = {"Authorization": f"Bearer {settings.tavily_api_key.get_secret_value()}"}
    try:
        with httpx.Client(transport=transport, timeout=settings.web_search_timeout_seconds) as client:
            response = client.post(URL, json=body, headers=headers)
        if response.status_code in LIMIT_CODES:
            raise SearchFailed("rate_limited", "the web search limit was reached")
        if response.status_code != 200:
            raise SearchFailed("failed", f"the web search service answered {response.status_code}")
        data = response.json()
        results = []
        for item in data.get("results", [])[: settings.web_search_max_results]:
            url = str(item.get("url", ""))
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            domain = parsed.netloc.removeprefix("www.")
            results.append({
                "title": " ".join(str(item.get("title") or domain).split())[:TITLE_CHARS],
                "url": url,
                "domain": domain,
                "snippet": " ".join(str(item.get("content", "")).split())[:SNIPPET_CHARS],
            })
        credits = int((data.get("usage") or {}).get("credits", 1))
    except SearchFailed:
        raise
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
        raise SearchFailed("failed", f"the web search did not answer ({type(error).__name__})") from None
    return results, credits
