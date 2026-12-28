"""Tests for the bugs found in the first testing round (docs/testing/round1-bug-report.md)."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.passwords import password_problem
from app.core.rate_limit import register_attempts
from app.db.session import get_db
from app.main import app

SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"


@pytest.fixture
def client(db_session):
    settings = Settings(_env_file=None, jwt_secret=SECRET, register_limit_per_hour=3)

    def session_like_the_app():
        """The app gives each request its own session; after an error it is rolled back."""
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = session_like_the_app
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def register(client, email="hard@example.com", password="test-password", name="Hard"):
    return client.post("/auth/register", json={"name": name, "email": email, "password": password})


def login_header(client) -> dict:
    return {"Authorization": f"Bearer {register(client).json()['access_token']}"}


# BUG-09: weak passwords
@pytest.mark.parametrize("password", ["short", "        ", "password", "Password123", "12345678"])
def test_weak_password_is_refused(client, password):
    assert register(client, password=password).status_code == 422


def test_ordinary_password_is_allowed():
    assert password_problem("blue-river-42") is None


# BUG-08: registration limit
def test_fourth_account_in_an_hour_is_refused(client):
    for number in range(3):
        assert register(client, email=f"n{number}@example.com").status_code == 201
    assert register(client, email="n4@example.com").status_code == 429
    register_attempts.reset()
    assert register(client, email="n4@example.com").status_code == 201


# BUG-04 and 05: values the database cannot store
def test_zero_byte_is_refused_not_a_crash(client):
    headers = login_header(client)
    assert client.post("/chats", json={"title": "a\u0000b"}, headers=headers).status_code == 422
    assert client.post("/projects", json={"title": "a\u0000b"}, headers=headers).status_code == 422
    assert client.post("/auth/login", json={"email": "a\u0000@b.com", "password": "whatever-1"}).status_code == 422


def test_huge_id_is_refused_not_a_crash(client):
    headers = login_header(client)
    for path in ("/chats/99999999999999999999999999", "/projects/99999999999999999999999999"):
        assert client.get(path, headers=headers).status_code in (404, 422)


def test_last_date_of_the_calendar_is_refused_not_a_crash(client):
    headers = login_header(client)
    response = client.get("/routing/log?to=9999-12-31", headers=headers)
    assert response.status_code in (200, 422)


def test_huge_id_in_a_chat_scope_is_refused_before_the_reply_starts(client):
    headers = login_header(client)
    chat_id = client.post("/chats", json={}, headers=headers).json()["chat_id"]
    for scope in ({"mode": "collection", "collection_id": 10**20}, {"mode": "documents", "document_ids": [10**20]}):
        response = client.post(f"/chats/{chat_id}/messages", json={"text": "hi", "scope": scope}, headers=headers)
        assert response.status_code == 422


# BUG-07: request size
def test_oversized_request_is_refused_before_it_is_read(client):
    response = client.post("/auth/login", content=b"x" * (2 * 1024 * 1024), headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_oversized_request_without_a_length_is_refused(client):
    chunks = (b"x" * 65536 for _ in range(40))
    response = client.post("/auth/login", content=chunks, headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_upload_address_accepts_more_than_one_megabyte(client):
    files = {"file": ("big.txt", b"words " * 400_000, "text/plain")}
    assert client.post("/documents", files=files).status_code == 401  # size is fine, login is missing


# BUG-10: security headers
def test_api_answers_carry_security_headers(client):
    headers = client.get("/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["cache-control"] == "no-store"
    assert "default-src 'none'" in headers["content-security-policy"]


def test_docs_page_still_loads_its_scripts(client):
    response = client.get("/docs")
    assert response.status_code == 200 and "content-security-policy" not in response.headers


# BUG-06: no slow "localhost" lookup
def test_localhost_for_ollama_becomes_127_0_0_1():
    settings = Settings(_env_file=None, ollama_base_url="http://localhost:11434")
    assert settings.ollama_base_url == "http://127.0.0.1:11434"
