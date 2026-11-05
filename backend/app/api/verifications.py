"""The verifier's verdicts on skills from engines (DECISIONS.md D108). Its key is not a person's token."""

from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.api.deps import get_registry
from app.config import VERIFIER_KEY
from app.models.verification import VerdictRequest, Verification
from app.services.registry import Registry, utcnow
from app.services.sharing import apply_verdict

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/verifications", tags=["verifications"])


def _verifier(authorization: str | None = Header(default=None)) -> None:
    if not VERIFIER_KEY:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "This site has no verifier set up.")
    scheme, _, key = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(key.strip().encode(), VERIFIER_KEY.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Only the verifier can post a verdict.")


@router.post("", response_model=Verification, status_code=201, dependencies=[Depends(_verifier)])
def post_verdict(body: VerdictRequest, registry: Registry = Depends(get_registry)) -> Verification:
    capsule = registry.get_skill(body.skill_id)
    if capsule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown skill '{body.skill_id}'")
    if capsule.computed_on != "publisher_computer":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only skills from an engine get a verdict; the Library ran this one itself.")
    verdict = Verification(status=body.status, reason=body.reason, checked_at=utcnow(), simulator=body.simulator,
                           measured=body.measured)
    apply_verdict(registry, capsule, verdict)
    log.info("Verdict on %s: %s", body.skill_id, body.status)
    return verdict
