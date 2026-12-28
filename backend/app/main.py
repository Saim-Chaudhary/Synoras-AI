"""Entry point: creates the FastAPI app and plugs in the URL files from app/api/."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from app.admin.errors import RecordUnhandledErrors
from app.api import (
    account,
    admin,
    agents,
    auth,
    chats,
    collections,
    dev_routing,
    dev_search,
    documents,
    graph,
    health,
    memories,
    projects,
    reports,
    routing_log,
    tracking,
    web,
)
from app.core.config import get_settings
from app.core.http_guard import HttpGuard
from app.core.security import AuthConfigError

docs_on = get_settings().api_docs_enabled
app = FastAPI(
    title="Synoras AI",
    docs_url="/docs" if docs_on else None,
    redoc_url="/redoc" if docs_on else None,
    openapi_url="/openapi.json" if docs_on else None,
)

app.add_middleware(RecordUnhandledErrors, api=app)  # writes unhandled errors to error_events (FR-26)

app.add_middleware(HttpGuard)  # body size limit and security headers

# CORS: a browser only lets a web page call another address (the API on port 8000) if that
# API says so. Only the frontend's own address is allowed, and only the headers it needs.
# No cookies are used (the token travels in the Authorization header), so credentials stay off.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(AuthConfigError)
def auth_not_configured(request: Request, error: AuthConfigError) -> JSONResponse:
    """The server cannot make or check tokens: say so clearly instead of a bare 500."""
    return JSONResponse(status_code=503, content={"detail": str(error)})


@app.exception_handler(DataError)
@app.exception_handler(OverflowError)
def value_not_storable(request: Request, error: Exception) -> JSONResponse:
    """A value the database or Python cannot hold: a zero byte in a text, an id with 30 digits,
    a date after the year 9999. That is a mistake in the input, not a broken server."""
    return JSONResponse(status_code=422, content={"detail": "That input contains a value that is not allowed."})


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(account.router)
app.include_router(admin.router)
app.include_router(chats.router)
app.include_router(agents.router)
app.include_router(web.router)
app.include_router(projects.router)
app.include_router(tracking.router)
app.include_router(documents.router)
app.include_router(collections.router)
app.include_router(graph.router)
app.include_router(memories.router)
app.include_router(memories.settings_router)
app.include_router(reports.router)
app.include_router(routing_log.router)
app.include_router(dev_search.router)  # needs a login: it returns document text
app.include_router(dev_routing.router)  # temporary test endpoints, see dev_routing.py
