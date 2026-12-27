"""Decides which sessions a user may open."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..storage.repositories import SessionRepository
from ..storage.team_repository import TeamRepository

session_repo = SessionRepository()
team_repo = TeamRepository()


def get_visible_session(session_id: str, user_id: str) -> dict[str, Any]:
    """Return a session the user owns or a teammate shared. Raises 404 otherwise, so IDs can't be probed."""
    session = session_repo.get(session_id)
    if session is not None:
        if session["user_id"] == user_id:
            return session
        if session["visibility"] == "team" and session["user_id"] in team_repo.get_teammate_ids(user_id):
            return session
    raise HTTPException(status_code=404, detail=f"Session {session_id!r} not found")
