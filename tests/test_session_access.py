"""Every route that exposes a session must follow the same access rule."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import server.storage.database as db_mod
from server.main import app
from server.services.auth import create_access_token, hash_password
from server.storage.database import init_db
from server.storage.repositories import ForkRepository, SessionRepository
from server.storage.team_repository import TeamRepository

ROUTES = [
    ("GET", "/api/sessions/s1"),
    ("GET", "/api/sessions/s1/events"),
    ("GET", "/api/sessions/s1/events/e1"),
    ("GET", "/api/sessions/s1/timeline"),
    ("GET", "/api/sessions/s1/forks"),
    ("GET", "/api/forks/f1"),
    ("POST", "/api/sessions/s1/fork"),
]
FORK = {"fork_point_event_id": "e1", "injected_response": "other"}


@pytest.fixture(autouse=True)
def setup_db(tmp_path, monkeypatch):
    monkeypatch.setenv("CULPA_DB_PATH", str(tmp_path / "test.db"))
    db_mod._connection = None
    conn = init_db(str(tmp_path / "test.db"))
    pw = hash_password("password123")
    for uid in ("owner", "teammate", "stranger"):
        conn.execute(
            "INSERT INTO users (id, email, password_hash, name, plan) VALUES (?, ?, ?, ?, 'pro')",
            (uid, f"{uid}@example.com", pw, uid),
        )
    conn.commit()
    SessionRepository().create(
        {
            "session_id": "s1",
            "name": "demo",
            "started_at": "2026-01-01T00:00:00Z",
            "events": [
                {
                    "event_id": "e1",
                    "session_id": "s1",
                    "sequence": 0,
                    "event_type": "llm_call",
                    "timestamp": "2026-01-01T00:00:01Z",
                    "model": "m",
                    "messages": [],
                    "response_content": "hi",
                }
            ],
        },
        user_id="owner",
    )
    ForkRepository().create(
        {"fork_id": "f1", "session_id": "s1", "fork_point_event_id": "e1", "injected_response": "x"}
    )
    teams = TeamRepository()
    teams.create("t1", "Team", "owner")
    teams.add_member("t1", "teammate")
    yield conn
    db_mod._connection = None


def call(method: str, path: str, user: str | None = None) -> int:
    client = TestClient(app)
    if user:
        client.cookies.set("culpa_token", create_access_token(user, f"{user}@example.com"))
    return client.request(method, path, json=FORK if method == "POST" else None).status_code


@pytest.mark.parametrize("method,path", ROUTES)
def test_private_session(method, path):
    assert call(method, path) == 401
    assert call(method, path, "stranger") == 404
    assert call(method, path, "teammate") == 404
    assert call(method, path, "owner") == 200


@pytest.mark.parametrize("method,path", ROUTES)
def test_team_session(setup_db, method, path):
    setup_db.execute("UPDATE sessions SET visibility = 'team' WHERE id = 's1'")
    setup_db.commit()
    assert call(method, path, "teammate") == 200
    assert call(method, path, "stranger") == 404
