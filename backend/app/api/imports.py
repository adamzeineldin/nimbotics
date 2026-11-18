"""An engine shares a verified run and its skill with the Library (DECISIONS.md D107)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import get_registry, read_body, started_by, token_user
from app.api.entitlement import check_cloud_access, get_billing, get_billing_store
from app.config import ARTIFACT_DIR, DAILY_IMPORTS
from app.models.link import ImportResult
from app.models.user import User
from app.services.auth.passwords import AttemptLimiter
from app.services.billing.settings import BillingSettings
from app.services.billing.store import BillingStore
from app.services.imports import ImportRefused, check_bundle, read_bundle, store_bundle
from app.services.registry import Registry

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/imports", tags=["imports"])

MAX_BUNDLE_BYTES = 32 * 2**20
MAX_UNPACKED_BYTES = 64 * 2**20
IMPORTS = AttemptLimiter(limit=DAILY_IMPORTS, window_s=24 * 3600)


def _take(registry: Registry, data: bytes, user: User) -> ImportResult:
    bundle = read_bundle(data, MAX_UNPACKED_BYTES)
    check_bundle(registry, bundle, user, ARTIFACT_DIR)
    return store_bundle(registry, bundle, user, ARTIFACT_DIR, started_by(user))


@router.post("", response_model=ImportResult, status_code=201)
async def import_bundle(request: Request, registry: Registry = Depends(get_registry),
                        user: User = Depends(token_user), billing: BillingSettings = Depends(get_billing),
                        store: BillingStore | None = Depends(get_billing_store)) -> ImportResult:
    """The request body is the bundle (services/imports.py). The work starts private to the token's owner.
    On a site that bills, sharing to the cloud needs a live subscription (D117)."""
    check_cloud_access(user, billing, store)
    if not IMPORTS.allowed(user.user_id):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many imports today; try again tomorrow.")
    data = await read_body(request, MAX_BUNDLE_BYTES)
    try:
        result = await run_in_threadpool(_take, registry, data, user)
    except ImportRefused as exc:
        log.info("Import by %s refused (%d)", user.user_id, exc.status_code)
        raise HTTPException(exc.status_code, exc.detail) from exc
    IMPORTS.hit(user.user_id)
    log.info("Import by %s: run %s, skill %s", user.user_id, result.run_id, result.skill_id)
    return result
