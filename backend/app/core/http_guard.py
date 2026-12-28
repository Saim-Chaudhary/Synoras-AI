"""Protections added to every request and answer of the API (round 1 testing: BUG-07, BUG-10).

Written as a plain ASGI middleware: it only wraps the two functions that receive the request
and send the answer, so the streamed chat reply is not held back.
"""

from fastapi import HTTPException
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

from app.core.config import get_settings

MB = 1024 * 1024
# The longest text the API accepts is a few thousand characters, so 1 MB is far more than enough.
MAX_BODY_BYTES = 1 * MB
# A file upload also carries the form lines around the file.
UPLOAD_OVERHEAD_BYTES = 1 * MB

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",  # answers hold private data: never keep a copy
}
API_POLICY = "default-src 'none'; frame-ancestors 'none'"
# The /docs pages load their own scripts and styles, so the strict policy would leave them blank.
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def body_limit(method: str, path: str) -> int:
    """How many bytes a request may send. Only the two upload addresses get the file limit."""
    parts = [part for part in path.split("/") if part]
    is_upload = method == "POST" and (
        parts == ["documents"] or (len(parts) == 3 and parts[0] == "projects" and parts[2] == "documents")
    )
    if is_upload:
        return get_settings().max_upload_mb * MB + UPLOAD_OVERHEAD_BYTES
    return MAX_BODY_BYTES


class HttpGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        limit = body_limit(scope["method"], path)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if not path.startswith(DOCS_PATHS):
                    headers.setdefault("Content-Security-Policy", API_POLICY)
            await send(message)

        too_large = f"The request is too large. The limit is {limit // MB} MB."
        announced = dict(scope["headers"]).get(b"content-length", b"")
        if announced.isdigit() and int(announced) > limit:  # refuse before reading any of it
            await JSONResponse({"detail": too_large}, status_code=413)(scope, receive, send_with_headers)
            return

        received = 0

        async def counted_receive():
            """For a sender that does not say the size first: count while reading."""
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(status_code=413, detail=too_large)
            return message

        await self.app(scope, counted_receive, send_with_headers)
