"""The cloud feed engines pull from (DECISIONS.md D117). On a site that bills it needs a subscribed account's token.

It serves the same public skills and runs the Library's pages show; what a subscription buys is the engine's sync.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_registry, mark, require_run
from app.api.entitlement import cloud_reader
from app.models.run import RunRecord
from app.models.skill import ExperienceCapsule
from app.models.user import User
from app.services.registry import Registry

router = APIRouter(prefix="/api/cloud", tags=["cloud"])


@router.get("/skills", response_model=list[ExperienceCapsule])
def cloud_skills(registry: Registry = Depends(get_registry),
                 _user: User | None = Depends(cloud_reader)) -> list[ExperienceCapsule]:
    """Public skills only, as a signed-out visitor sees them: a pull copies the shared Library, never private work."""
    return [mark(s, None) for s in registry.list_skills(viewer=None)]


@router.get("/runs/{run_id}", response_model=RunRecord)
def cloud_run(run_id: str, registry: Registry = Depends(get_registry),
              _user: User | None = Depends(cloud_reader)) -> RunRecord:
    return require_run(registry, run_id, None)
