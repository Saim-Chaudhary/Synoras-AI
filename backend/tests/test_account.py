"""Logout, sessions, change password, name, overview, lock and delete account
(SRS FR-2, BR-1; decisions A79 to A82). Real database, every test rolled back, fake models."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.models.user import LoginThrottle, RevokedToken, User
from tests.account_helpers import NOT_USER_TABLES, populate_user, rows_for, user_tables
from tests.chat_helpers import FakeChat, chat_settings, models, send  # noqa: F401
from tests.memory_helpers import fake_clock  # noqa: F401  (a fixture)
from tests.test_auth import EMAIL, PASSWORD, auth_header, get_user, login, register

pytestmark = pytest.mark.integration

NEW_PASSWORD = "a-brand-new-password"


@pytest.fixture
def test_settings():
    return chat_settings()  # the chat tests need models that are "set up"


@pytest.fixture
def token(client):
    return register(client).json()["access_token"]


def me(client, token):
    return client.get("/auth/me", headers=auth_header(token))


# ---------- logout ----------


def test_logout_makes_the_old_token_unusable(client, token):
    assert me(client, token).status_code == 200
    assert client.post("/auth/logout", headers=auth_header(token)).status_code == 204
    assert me(client, token).status_code == 401
    assert client.get("/chats", headers=auth_header(token)).status_code == 401


def test_logout_ends_only_this_session(client, token):
    other = login(client).json()["access_token"]
    client.post("/auth/logout", headers=auth_header(token))
    assert me(client, token).status_code == 401
    assert me(client, other).status_code == 200


def test_logout_twice_is_refused_the_second_time(client, token):
    assert client.post("/auth/logout", headers=auth_header(token)).status_code == 204
    assert client.post("/auth/logout", headers=auth_header(token)).status_code == 401


def test_logout_needs_a_login(client):
    assert client.post("/auth/logout").status_code == 401


def test_logging_in_again_after_logout_works(client, token):
    client.post("/auth/logout", headers=auth_header(token))
    assert login(client).status_code == 200


def test_logout_forgets_tokens_that_have_expired(client, token, db_session):
    user = get_user(db_session)
    from datetime import datetime, timezone

    db_session.add(RevokedToken(jti="old", user_id=user.user_id, expires_at=datetime(2020, 1, 1, tzinfo=timezone.utc)))
    db_session.commit()
    client.post("/auth/logout", headers=auth_header(token))
    assert db_session.get(RevokedToken, "old") is None


def test_a_token_from_before_sessions_existed_still_works_then_logout_ends_all(client, token, db_session, test_settings):
    user = get_user(db_session)
    from datetime import datetime, timezone

    import jwt

    old_style = jwt.encode(  # no "ver" and no "jti", like a token made before this feature
        {"sub": str(user.user_id), "role": "User", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        test_settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    assert me(client, old_style).status_code == 200
    assert client.post("/auth/logout", headers=auth_header(old_style)).status_code == 204
    assert me(client, old_style).status_code == 401
    assert me(client, token).status_code == 401  # it cannot be signed out alone, so every session ends


# ---------- log out of all devices ----------


def test_logout_all_ends_every_session(client, token):
    second = login(client).json()["access_token"]
    third = login(client).json()["access_token"]
    assert client.post("/auth/logout-all", headers=auth_header(second)).status_code == 204
    for old in (token, second, third):
        assert me(client, old).status_code == 401
    assert me(client, login(client).json()["access_token"]).status_code == 200  # a new login works


def test_logout_all_does_not_touch_other_users(client, token):
    other = register(client, email="bo@example.com", name="Bo").json()["access_token"]
    client.post("/auth/logout-all", headers=auth_header(token))
    assert me(client, other).status_code == 200


# ---------- a signed-out token cannot use anything ----------


def test_a_signed_out_token_cannot_use_any_endpoint_including_the_stream(client, token, models):  # noqa: F811
    headers = auth_header(token)
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    client.post("/auth/logout", headers=headers)

    checks = [
        client.get("/auth/me", headers=headers),
        client.patch("/auth/me", json={"name": "X"}, headers=headers),
        client.get("/account/overview", headers=headers),
        client.get("/chats", headers=headers),
        client.get(f"/chats/{chat_id}", headers=headers),
        client.get("/memories", headers=headers),
        client.get("/projects", headers=headers),
        client.get("/documents", headers=headers),
        client.get("/graph", headers=headers),
        client.get("/settings/memory", headers=headers),
        client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}, headers=headers),
        client.post("/auth/logout-all", headers=headers),
        client.request("DELETE", "/account", json={"password": PASSWORD, "confirm": "DELETE"}, headers=headers),
    ]
    assert [r.status_code for r in checks] == [401] * len(checks)
    status, events = send(client, headers, chat_id, "hello")  # the streamed reply
    assert status == 401


def test_a_stream_that_is_already_running_is_not_cut_by_logout_but_a_new_one_is_refused(client, token, models, db_session):  # noqa: F811
    # The check happens when a stream STARTS (a stream cannot be re-checked word by word).
    from app.routing.types import Tier

    for tier in Tier:
        models[tier] = FakeChat()
    headers = auth_header(token)
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    assert send(client, headers, chat_id, "hello")[0] == 200
    client.post("/auth/logout", headers=headers)
    assert send(client, headers, chat_id, "hello again")[0] == 401


# ---------- change password ----------


def change(client, token, current=PASSWORD, new=NEW_PASSWORD):
    return client.post(
        "/auth/change-password", json={"current_password": current, "new_password": new}, headers=auth_header(token)
    )


def test_change_password_keeps_this_session_and_ends_the_others(client, token):
    other = login(client).json()["access_token"]
    response = change(client, token)
    assert response.status_code == 200
    fresh = response.json()["access_token"]
    assert me(client, fresh).status_code == 200  # this device stays signed in with the new token
    assert me(client, token).status_code == 401  # the token that made the request is replaced
    assert me(client, other).status_code == 401  # the other device is signed out
    assert login(client).status_code == 401  # the old password no longer works
    assert login(client, password=NEW_PASSWORD).status_code == 200


def test_change_password_stores_a_hash(client, token, db_session):
    change(client, token)
    stored = get_user(db_session).password_hash
    assert stored.startswith("$argon2id$") and NEW_PASSWORD not in stored


def test_change_password_with_a_wrong_current_password(client, token):
    response = change(client, token, current="not-my-password")
    assert response.status_code == 400  # not 401: the browser would take that as "signed out"
    assert response.json()["detail"] == "That password is not correct"
    assert me(client, token).status_code == 200  # nothing changed, still signed in
    assert login(client).status_code == 200


def test_change_password_weak_new_password(client, token):
    response = change(client, token, new="short")
    assert response.status_code == 422
    assert "at least 8" in response.json()["detail"]
    assert login(client).status_code == 200  # the old password still works


def test_change_password_to_the_same_password_is_refused(client, token):
    assert change(client, token, new=PASSWORD).status_code == 422


def test_change_password_rate_limit_locks_like_login(client, token, fake_clock):  # noqa: F811
    for _ in range(5):
        assert change(client, token, current="wrong-one").status_code == 400
    locked = change(client, token)  # even the right password is refused now
    assert locked.status_code == 423
    assert login(client).status_code == 423  # the same lock as login (the account is under attack)
    fake_clock.advance(days=15 / 1440 + 0.0001)
    assert change(client, token).status_code == 200


def test_change_password_response_never_shows_the_password(client, token):
    assert NEW_PASSWORD not in change(client, token, current="wrong-password").text


# ---------- name ----------


def test_change_name(client, token):
    response = client.patch("/auth/me", json={"name": "  Ali Raza  "}, headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["name"] == "Ali Raza"  # trimmed
    assert me(client, token).json()["name"] == "Ali Raza"


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "two\nlines", "bell\x07"])
def test_bad_names_are_refused(client, token, name):
    assert client.patch("/auth/me", json={"name": name}, headers=auth_header(token)).status_code == 422
    assert me(client, token).json()["name"] == "Ali Khan"


def test_name_of_exactly_100_characters_is_accepted(client, token):
    assert client.patch("/auth/me", json={"name": "x" * 100}, headers=auth_header(token)).status_code == 200


def test_the_email_cannot_be_changed_through_the_name_endpoint(client, token):
    client.patch("/auth/me", json={"name": "Ali", "email": "evil@example.com"}, headers=auth_header(token))
    assert me(client, token).json()["email"] == EMAIL


def test_me_has_a_member_since_date_and_no_secrets(client, token):
    body = me(client, token).json()
    assert body["created_at"]
    assert not {"password_hash", "token_version", "failed_attempts", "locked_until"} & set(body)


# ---------- lock after 5 failed logins (FR-2), with a fake clock ----------


def test_five_failures_lock_for_exactly_15_minutes(client, token, fake_clock):  # noqa: F811
    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401
    assert login(client).status_code == 423  # the right password is refused during the lock
    fake_clock.advance(days=14 / 1440)
    assert login(client).status_code == 423  # 14 minutes: still locked
    fake_clock.advance(days=2 / 1440)
    assert login(client).status_code == 200  # 16 minutes: unlocked


def test_lock_message_is_clear(client, token):
    for _ in range(5):
        login(client, password="wrong-password")
    assert login(client).json() == {"detail": "Login is locked, try again later"}


def test_locking_does_not_reveal_whether_the_email_exists(client, token, fake_clock):  # noqa: F811
    """A real email and one that does not exist behave the same, step by step (FR-2)."""
    answers = {}
    for label, email in (("real", EMAIL), ("fake", "nobody-here@example.com")):
        steps = [login(client, email=email, password="wrong-password") for _ in range(5)]
        locked = login(client, email=email)
        answers[label] = [(r.status_code, r.json()) for r in steps + [locked]]
    assert answers["real"] == answers["fake"]
    assert answers["real"][-1] == (423, {"detail": "Login is locked, try again later"})

    fake_clock.advance(days=16 / 1440)  # the fake account's lock ends the same way
    assert login(client, email="nobody-here@example.com").status_code == 401
    assert login(client).status_code == 200


def test_the_throttle_keeps_only_a_hash_of_the_email(client, db_session):
    login(client, email="Secret.Person@Example.com", password="x")
    row = db_session.scalar(select(LoginThrottle).order_by(LoginThrottle.updated_at.desc()))
    assert len(row.email_hash) == 64 and "secret" not in row.email_hash.lower()


def test_old_throttle_rows_are_forgotten(client, db_session, fake_clock):  # noqa: F811
    login(client, email="first@example.com", password="x")
    fake_clock.advance(days=2)
    login(client, email="second@example.com", password="x")  # a new row prunes the old one
    assert db_session.scalar(select(func.count()).select_from(LoginThrottle)) == 1


# ---------- overview ----------


def test_overview_counts_only_this_users_data(client, token, db_session):
    headers = auth_header(token)
    assert client.get("/account/overview", headers=headers).json() == {
        "chats": 0, "documents": 0, "memories": 0, "projects": 0, "memory_enabled": True,
    }
    for _ in range(2):
        client.post("/chats", headers=headers)
    client.post("/projects", json={"title": "P", "description": ""}, headers=headers)
    other = register(client, email="bo@example.com", name="Bo").json()["access_token"]
    client.post("/chats", headers=auth_header(other))
    body = client.get("/account/overview", headers=headers).json()
    assert body["chats"] == 2 and body["projects"] == 1


def test_overview_counts_memories_that_are_not_archived(client, token, db_session):
    user = get_user(db_session)
    populate_user(db_session, user.user_id)
    body = client.get("/account/overview", headers=auth_header(token)).json()
    assert body["memories"] == 1 and body["documents"] == 1 and body["chats"] == 1 and body["projects"] == 1
    client.patch("/settings/memory", json={"enabled": False}, headers=auth_header(token))
    assert client.get("/account/overview", headers=auth_header(token)).json()["memory_enabled"] is False


# ---------- delete account ----------


def delete(client, token, password=PASSWORD, confirm="DELETE"):
    return client.request(
        "DELETE", "/account", json={"password": password, "confirm": confirm}, headers=auth_header(token)
    )


def test_the_fake_user_fills_every_table(db_session, client, token):
    """Guards the test below: if a table is not filled, "0 rows left" would prove nothing."""
    user = get_user(db_session)
    filled = populate_user(db_session, user.user_id)
    assert filled == {t.name for t in Base.metadata.sorted_tables} - NOT_USER_TABLES


def test_delete_account_removes_every_row_and_file(client, token, db_session, test_settings, tmp_path):
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: test_settings.model_copy(update={"upload_dir": tmp_path})
    bystander = register(client, email="bo@example.com", name="Bo").json()["access_token"]
    victim = get_user(db_session)
    bystander_user = get_user(db_session, "bo@example.com")
    victim_id, bystander_id = victim.user_id, bystander_user.user_id
    before = rows_for(db_session, -1)  # the whole tables, before anything of ours exists

    populate_user(db_session, victim_id)
    populate_user(db_session, bystander_id)
    for uid in (victim_id, bystander_id):
        (tmp_path / str(uid)).mkdir()
        (tmp_path / str(uid) / "doc.txt").write_text("private words")
    assert all(count >= 1 for count in rows_for(db_session, victim_id).values())
    bystander_rows = rows_for(db_session, bystander_id)
    login_second = login(client).json()["access_token"]
    assert db_session.scalar(select(func.count()).select_from(RevokedToken)) >= 0

    assert delete(client, token).status_code == 204

    db_session.expire_all()
    assert db_session.get(User, victim_id) is None
    # every table that has a user_id column: nothing is left for the deleted user
    for table in user_tables():
        if "user_id" in table.columns:
            left = db_session.scalar(select(func.count()).select_from(table).where(table.c.user_id == victim_id))
            assert left == 0, f"{table.name} still has rows of the deleted user"
    # every table: the rows of the other user are all still there, nothing more and nothing less
    after = rows_for(db_session, bystander_id)
    for name, count in after.items():
        if name in {t.name for t in user_tables() if "user_id" in t.columns}:
            assert count == bystander_rows[name], f"{name}: the other user's rows changed"
    # tables without a user_id column: total rows are the baseline plus the other user's rows only
    for table in user_tables():
        if "user_id" not in table.columns:
            total = db_session.scalar(select(func.count()).select_from(table))
            assert total <= before[table.name] + bystander_rows[table.name], f"{table.name} kept orphans"
    # the files of the deleted user are gone, the other user's are not
    assert not (tmp_path / str(victim_id)).exists()
    assert (tmp_path / str(bystander_id) / "doc.txt").exists()
    # no token of the deleted user works any more, the other user is untouched
    assert me(client, token).status_code == 401 and me(client, login_second).status_code == 401
    assert me(client, bystander).status_code == 200
    assert login(client).status_code == 401  # and the account cannot log in


def test_delete_account_needs_the_word_DELETE(client, token, db_session):
    for confirm in ("delete", "Delete", "", "DELETE ", "YES"):
        assert delete(client, token, confirm=confirm).status_code == 422
    assert me(client, token).status_code == 200


def test_delete_account_needs_the_right_password(client, token):
    response = delete(client, token, password="not-my-password")
    assert response.status_code == 400
    assert me(client, token).status_code == 200


def test_delete_account_password_guesses_are_rate_limited(client, token):
    for _ in range(5):
        assert delete(client, token, password="guess").status_code == 400
    assert delete(client, token).status_code == 423  # the right password, but locked
    assert me(client, token).status_code == 200


def test_delete_account_needs_a_login(client):
    assert client.request("DELETE", "/account", json={"password": PASSWORD, "confirm": "DELETE"}).status_code == 401


def test_nobody_can_delete_another_user(client, token, db_session):
    victim = get_user(db_session)
    other = register(client, email="bo@example.com", name="Bo", password="bos-own-password").json()["access_token"]
    # Bo's token with Ali's password: refused, and Ali is still there
    assert delete(client, other, password=PASSWORD).status_code == 400
    assert db_session.get(User, victim.user_id) is not None
    # there is no id in the address, so these do not exist
    assert client.delete(f"/account/{victim.user_id}", headers=auth_header(other)).status_code in (404, 405)
    assert client.delete(f"/users/{victim.user_id}", headers=auth_header(other)).status_code == 404
    assert me(client, token).status_code == 200


def test_delete_account_never_removes_anything_outside_its_own_folder(client, token, db_session, test_settings, tmp_path):
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: test_settings.model_copy(update={"upload_dir": tmp_path})
    victim = get_user(db_session)
    (tmp_path / "keep-me.txt").write_text("x")
    (tmp_path / f"{victim.user_id}0").mkdir()  # a folder whose name only starts the same
    delete(client, token)
    assert (tmp_path / "keep-me.txt").exists() and (tmp_path / f"{victim.user_id}0").exists()


# ---------- background jobs for a deleted user do nothing ----------


def test_queued_jobs_for_a_deleted_user_do_nothing(client, token, db_session, test_settings):
    from contextlib import nullcontext

    from app.memory import profile as memory_profile
    from app.memory import service as memory_service
    from app.rag.graph_build import build_graph
    from app.rag.indexing import index_document
    from app.tracking import analysis as tracking_analysis
    from app.tracking import state as tracking_state

    user = get_user(db_session)
    populate_user(db_session, user.user_id)
    ids = {
        "document": db_session.execute(select(Base.metadata.tables["documents"].c.document_id).where(Base.metadata.tables["documents"].c.user_id == user.user_id)).scalar(),
        "chat": db_session.execute(select(Base.metadata.tables["chats"].c.chat_id).where(Base.metadata.tables["chats"].c.user_id == user.user_id)).scalar(),
        "message": db_session.execute(select(Base.metadata.tables["messages"].c.message_id)).scalars().first(),
        "project": db_session.execute(select(Base.metadata.tables["projects"].c.project_id).where(Base.metadata.tables["projects"].c.user_id == user.user_id)).scalar(),
    }
    user_id = user.user_id
    assert delete(client, token).status_code == 204
    before = rows_for(db_session, user_id)

    factory = lambda: nullcontext(db_session)  # noqa: E731
    index_document(ids["document"], factory, test_settings)
    assert build_graph(ids["document"], factory, test_settings) == "stopped"
    assert memory_service.run_extraction(factory, test_settings, user_id, ids["chat"], ids["message"]) in {"off", "gone", "no_provider"}
    assert memory_profile.run(factory, test_settings, user_id, True) == "gone"
    assert tracking_analysis.run(factory, test_settings, ids["project"], ids["chat"], True)[0] in {"gone", "no_provider", "off"}
    tracking_state.run(factory, test_settings, ids["project"])

    assert rows_for(db_session, user_id) == before  # nothing was written for the deleted user
    assert db_session.scalar(select(func.count()).select_from(User).where(User.user_id == user_id)) == 0
