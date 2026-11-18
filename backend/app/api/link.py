"""An engine connecting to the Library, copying public work and sharing its own (engine mode only; D107)."""

from __future__ import annotations

import asyncio
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import get_registry, get_worker
from app.config import ARTIFACT_DIR, LINK_TOKEN_PATH
from app.models.link import ConnectRequest, LinkStatus, PullResult, ShareRequest, ShareResult
from app.services import library_link as link
from app.services.fleet import add_robot, fleet_ids
from app.services.jobs import SimulationWorker
from app.services.library_link import LinkError, TokenStore
from app.services.model_store import ensure_catalog_model
from app.services.registry import Registry
from app.services.robot_catalog import get_robot_decl
from app.services.storage import StoreError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/link", tags=["link"])
ADDED_BY = "Library"
_pulling = asyncio.Lock()  # Two pulls at once would both try to save the same skills.


def _client(request: Request) -> httpx.Client:
    return request.app.state.library_client


def _store() -> TokenStore:
    return TokenStore(LINK_TOKEN_PATH)


def _status(request: Request) -> LinkStatus:
    connection = _store().load()
    return LinkStatus(connected=connection is not None, user_name=connection.user_name if connection else None,
                      library_url=link.library_url(_client(request)))


@router.get("/status", response_model=LinkStatus)
def get_status(request: Request) -> LinkStatus:
    return _status(request)


@router.put("/token", response_model=LinkStatus)
def set_token(body: ConnectRequest, request: Request) -> LinkStatus:
    try:
        link.connect(_store(), _client(request), body.token)
    except LinkError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    return _status(request)


@router.delete("/token", status_code=204)
def forget_token() -> None:
    """This computer forgets the token; revoking it on the Library is the person's own page (it needs their sign-in)."""
    _store().forget()


@router.post("/pull", response_model=PullResult)
async def pull(request: Request, registry: Registry = Depends(get_registry),
               worker: SimulationWorker = Depends(get_worker)) -> PullResult:
    client = _client(request)
    async with _pulling:
        try:
            connection = _store().load()
            plan = await run_in_threadpool(link.plan_pull, registry, client,
                                           connection.token if connection else None)
        except LinkError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc
        added = []
        for robot_id in sorted(plan.robots - set(fleet_ids(registry))):
            try:
                # Download off the simulation worker (an engine fetches a missing arm), then compute its passport on it.
                await run_in_threadpool(ensure_catalog_model, get_robot_decl(robot_id))
                await worker.call(add_robot, worker, registry, robot_id, ADDED_BY)
                added.append(robot_id)
            except (ValueError, KeyError, StoreError):
                log.exception("Could not add %s for a pulled skill", robot_id)
        return await run_in_threadpool(link.apply_pull, registry, plan, link.library_url(client), added)


@router.post("/share", response_model=ShareResult)
def share(body: ShareRequest, request: Request, registry: Registry = Depends(get_registry)) -> ShareResult:
    connection = _store().load()
    if connection is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Connect this computer to your Library account first.")
    try:
        return link.share(registry, _client(request), connection.token, body.skill_id, ARTIFACT_DIR)
    except LinkError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
