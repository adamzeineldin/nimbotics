"""Connecting the app to an account through the person's browser (the Library's side; DECISIONS.md D125).

The app's pages are served by the engine on the person's computer, so the Library's sign-in cookie never reaches
them. Instead the engine starts a pairing here and keeps a secret; the person opens the pairing on this site, where
they are signed in, compares the short code with the one the app shows and approves; the engine then shows its
secret and collects a personal token (D107). The code is what stops someone being sent a link that would connect a
stranger's computer to their account without noticing.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from app.api.deps import current_user, get_registry
from app.api.tokens import MAX_TOKENS
from app.models.link import (ApiToken, NewToken, Pairing, PairingClaim, PairingRequest, PairingStarted, PairingView)
from app.models.user import User
from app.services.auth.tokens import hash_token, new_token
from app.services.daily_counts import DailyCounts
from app.services.registry import Registry, utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pairings", tags=["pairings"])

PAIRING_LIFETIME = timedelta(minutes=10)
# Anyone can start a pairing (the engine has no account yet), so the day's total is capped.
MAX_PAIRINGS_PER_DAY = 5000
COUNT_KEY = "pairings"
# No 0/O, 1/I/L: the code is compared by eye between the app and the browser.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_HALF = 4
TOKEN_NAME = "Nimbotics app"
GONE = "This connection request has ended. Start again from the Nimbotics app."


def _new_code() -> str:
    letters = [secrets.choice(CODE_ALPHABET) for _ in range(CODE_HALF * 2)]
    return f"{''.join(letters[:CODE_HALF])}-{''.join(letters[CODE_HALF:])}"


def _signed_in(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to connect the Nimbotics app to your account.")
    return user


def _live(registry: Registry, pairing_id: str) -> Pairing:
    pairing = registry.get_pairing(pairing_id)
    if pairing is None or pairing.expires_at <= utcnow():
        raise HTTPException(status.HTTP_404_NOT_FOUND, GONE)
    return pairing


@router.post("", response_model=PairingStarted, status_code=201)
def start_pairing(body: PairingRequest, registry: Registry = Depends(get_registry)) -> PairingStarted:
    if not DailyCounts(registry.engine).take(COUNT_KEY, MAX_PAIRINGS_PER_DAY):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many connection requests today. Try again tomorrow.")
    pairing = Pairing(pairing_id=secrets.token_hex(16), challenge=body.challenge, code=_new_code(),
                      expires_at=utcnow() + PAIRING_LIFETIME)
    registry.add_pairing(pairing)
    return PairingStarted(pairing_id=pairing.pairing_id, code=pairing.code, expires_at=pairing.expires_at)


@router.get("/{pairing_id}", response_model=PairingView)
def view_pairing(pairing_id: str, registry: Registry = Depends(get_registry),
                 user: User = Depends(_signed_in)) -> PairingView:
    pairing = _live(registry, pairing_id)
    return PairingView(code=pairing.code, expires_at=pairing.expires_at, approved=pairing.user_id == user.user_id)


@router.post("/{pairing_id}/approve", status_code=204)
def approve_pairing(pairing_id: str, registry: Registry = Depends(get_registry),
                    user: User = Depends(_signed_in)) -> None:
    _live(registry, pairing_id)
    if len(registry.api_tokens(user.user_id)) >= MAX_TOKENS:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"You already have {MAX_TOKENS} connected computers; disconnect one first.")
    if not registry.approve_pairing(pairing_id, user.user_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Someone else already answered this connection request.")
    log.info("Pairing %s approved by %s", pairing_id, user.user_id)


@router.post("/{pairing_id}/claim", response_model=None)
def claim_pairing(pairing_id: str, body: PairingClaim,
                  registry: Registry = Depends(get_registry)) -> NewToken | JSONResponse:
    """The engine's call: 202 while nobody has approved, the token once (and only once) after."""
    pairing = _live(registry, pairing_id)
    shown = hashlib.sha256(body.verifier.encode()).hexdigest()
    if not hmac.compare_digest(shown, pairing.challenge):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This computer did not start this connection request.")
    if pairing.user_id is None:
        return JSONResponse({"status": "pending"}, status_code=status.HTTP_202_ACCEPTED)
    if not registry.take_pairing(pairing_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, GONE)
    secret = new_token()
    made = utcnow()
    token = ApiToken(token_id=f"tok_{secrets.token_hex(8)}", name=f"{TOKEN_NAME}, connected {made:%Y-%m-%d}",
                     created_at=made)
    registry.add_api_token(token, pairing.user_id, hash_token(secret))
    log.info("Token %s made for %s through pairing %s", token.token_id, pairing.user_id, pairing_id)
    return NewToken(**token.model_dump(), token=secret)
