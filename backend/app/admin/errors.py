"""Records an API error that nothing else handled, then lets it go on as before (a 500).

A plain ASGI wrapper, not an @app.middleware function: that kind can get in the way of the
streamed chat answers and of noticing that the browser went away.
"""

from starlette.concurrency import run_in_threadpool

from app.admin import monitoring
from app.db.session import get_session_factory


class RecordUnhandledErrors:
    def __init__(self, app, api):
        self.app = app
        self.api = api  # the FastAPI app, to use a test's replacement session factory

    async def __call__(self, scope, receive, send):
        try:
            await self.app(scope, receive, send)
        except Exception as error:
            if scope["type"] == "http":
                route = getattr(scope.get("route"), "path", "unknown route")  # the template, not the address
                factory = self.api.dependency_overrides.get(get_session_factory, get_session_factory)()
                # in a thread: when the database is what failed, waiting for it must not stop other requests
                await run_in_threadpool(monitoring.record_error, factory, "api", f"{scope['method']} {route}", error)
            raise
