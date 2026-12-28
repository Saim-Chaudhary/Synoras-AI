"""BUG-03: many "Create project" clicks at the same moment make one project.

This needs real, separate database connections, so it cannot use the rolled back test
session. It removes its own user afterwards (everything of a user is deleted with them).
"""

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.main import app
from app.models.chat import Chat, Message
from app.models.project import Project
from app.models.user import User
from app.models.web import MessageExtra
from app.services import project_service

SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"


def test_five_clicks_make_one_project(database_available, monkeypatch):
    if not database_available:
        pytest.skip("PostgreSQL container is not running")
    real_create = project_service.create_project

    def slow_create(*args, **kwargs):
        """Pause right after the project is written: the moment in which the other clicks arrive."""
        project = real_create(*args, **kwargs)
        time.sleep(0.3)
        return project

    monkeypatch.setattr(project_service, "create_project", slow_create)
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, jwt_secret=SECRET)
    client = TestClient(app)
    email = f"clicks-{uuid4().hex}@example.com"
    user_id = None
    try:
        body = client.post("/auth/register", json={"name": "C", "email": email, "password": "test-password"}).json()
        user_id = body["user"]["user_id"]
        headers = {"Authorization": f"Bearer {body['access_token']}"}
        with get_session_factory()() as db:
            chat = Chat(user_id=user_id, title="plan")
            db.add(chat)
            db.flush()
            message = Message(chat_id=chat.chat_id, sender="assistant", text="A plan")
            db.add(message)
            db.flush()
            db.add(MessageExtra(message_id=message.message_id, plan={"project_name": "P", "tasks": [{"title": "one"}]}))
            db.commit()
            url = f"/chats/{chat.chat_id}/messages/{message.message_id}/project"

        def click(number):
            plan = {"name": f"Project {number}", "tasks": [{"title": "one"}]}
            return client.post(url, json=plan, headers=headers).status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            codes = sorted(pool.map(click, range(5)))
        assert codes == [201, 409, 409, 409, 409]
        with get_session_factory()() as db:
            assert db.scalar(select(func.count()).select_from(Project).where(Project.user_id == user_id)) == 1
    finally:
        app.dependency_overrides.clear()
        if user_id is not None:
            with get_session_factory()() as db:
                db.execute(delete(User).where(User.user_id == user_id))
                db.commit()
