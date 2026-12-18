from __future__ import annotations

import platform

import mujoco
import numpy as np
from fastapi import APIRouter, Request

from app.config import GL_BACKEND, GL_RENDERER, MENAGERIE_COMMIT, META_MODEL_ID, MODEL_API_KEY, RENDER_EFFECTS
from app.engine_version import ENGINE_API, engine_version
from app.modes import simulates

router = APIRouter(prefix="/api", tags=["health"])


def _render(mode: str) -> dict | None:
    """How this server draws its videos; None where nothing simulates. An engine checked this before it started."""
    if not simulates(mode):
        return None
    return {"backend": GL_BACKEND, "renderer": GL_RENDERER, "effects": RENDER_EFFECTS}


@router.get("/health")
def health(request: Request) -> dict:
    mode = request.app.state.mode
    return {
        "status": "ok",
        # Lets the hosted site find a running engine on this computer (DECISIONS.md D104).
        "mode": mode,
        "capabilities": {"simulate": simulates(mode), "render": _render(mode)},
        # Lets the site tell a person their engine is too old for it (D110).
        # "lab": this engine serves the Lab's pages itself, as the Mac app's does (D125).
        "engine": {"version": engine_version(), "api": ENGINE_API, "lab": request.app.state.serves_lab},
        "versions": {
            "python": platform.python_version(),
            "mujoco": mujoco.__version__,
            "numpy": np.__version__,
            "menagerie_commit": MENAGERIE_COMMIT,
        },
        "reasoning": {
            # Key presence only; whether a run actually used Meta is recorded per run.
            "mode": "meta_configured" if MODEL_API_KEY else "offline",
            "model_id": META_MODEL_ID if MODEL_API_KEY else None,
            "label": "Meta Muse Spark available" if MODEL_API_KEY
            else "Offline deterministic planner",
            "note": "Per-run provider and model calls are recorded in each transfer run's results.reasoning",
        },
    }
