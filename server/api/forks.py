"""Fork execution API routes."""

from __future__ import annotations

import logging
import sys
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..dependencies import require_user
from ..services.access import get_visible_session
from ..storage.repositories import ForkRepository

logger = logging.getLogger(__name__)
router = APIRouter(tags=["forks"])
fork_repo = ForkRepository()


class ForkRequest(BaseModel):
    """Parameters for forking a session at a specific event with an alternative LLM response."""
    fork_point_event_id: str
    injected_response: str
    injected_tool_calls: list[dict[str, Any]] = []


@router.post("/api/sessions/{session_id}/fork")
async def create_fork(
    session_id: str,
    request: ForkRequest,
    current_user: dict = Depends(require_user),
) -> dict[str, Any]:
    """Fork a session at a specific event, injecting an alternative LLM response."""
    session_data = get_visible_session(session_id, current_user["id"])

    try:
        sdk_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "sdk")
        if sdk_path not in sys.path:
            sys.path.insert(0, sdk_path)

        from culpa.models import Session
        from culpa.fork import CulpaForker

        session = Session.model_validate(session_data)

        forker = CulpaForker(session)
        result = forker.fork_at(
            event_id=request.fork_point_event_id,
            new_response=request.injected_response,
            injected_tool_calls=request.injected_tool_calls,
        )

        fork_data = result.model_dump()
        stored = fork_repo.create(fork_data)
        return stored or fork_data

    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Fork failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Fork execution failed: {e}")


@router.get("/api/forks/{fork_id}")
async def get_fork(
    fork_id: str,
    current_user: dict = Depends(require_user),
) -> dict[str, Any]:
    """Retrieve a fork result by ID."""
    fork = fork_repo.get(fork_id)
    if fork is None:
        raise HTTPException(status_code=404, detail=f"Fork {fork_id!r} not found")
    get_visible_session(fork["session_id"], current_user["id"])
    return fork


@router.get("/api/sessions/{session_id}/forks")
async def list_session_forks(
    session_id: str,
    current_user: dict = Depends(require_user),
) -> dict[str, Any]:
    """List all forks for a session."""
    get_visible_session(session_id, current_user["id"])

    forks = fork_repo.list_for_session(session_id)
    return {"session_id": session_id, "forks": forks}
