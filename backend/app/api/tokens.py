"""Personal tokens: a signed-in person makes one for their engine, and revokes it here (DECISIONS.md D107)."""

from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import current_user, get_registry, token_user
from app.models.link import ApiToken, NewToken, NewTokenRequest, TokenOwner
from app.models.user import User
from app.services.auth.tokens import hash_token, new_token
from app.services.registry import Registry, utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tokens", tags=["tokens"])
MAX_TOKENS = 10


def _signed_in(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to connect a computer to your account.")
    return user


@router.post("", response_model=NewToken, status_code=201)
def create_token(body: NewTokenRequest, registry: Registry = Depends(get_registry),
                 user: User = Depends(_signed_in)) -> NewToken:
    if len(registry.api_tokens(user.user_id)) >= MAX_TOKENS:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"You already have {MAX_TOKENS} connected computers; disconnect one first.")
    secret = new_token()
    token = ApiToken(token_id=f"tok_{secrets.token_hex(8)}", name=body.name, created_at=utcnow())
    registry.add_api_token(token, user.user_id, hash_token(secret))
    log.info("Token %s made by %s", token.token_id, user.user_id)
    return NewToken(**token.model_dump(), token=secret)


@router.get("", response_model=list[ApiToken])
def list_tokens(registry: Registry = Depends(get_registry), user: User = Depends(_signed_in)) -> list[ApiToken]:
    return registry.api_tokens(user.user_id)


@router.get("/me", response_model=TokenOwner)
def token_owner(user: User = Depends(token_user)) -> TokenOwner:
    """Who a token belongs to: an engine asks this when it is given one."""
    return TokenOwner(name=user.name)


@router.delete("/{token_id}", status_code=204)
def revoke_token(token_id: str, registry: Registry = Depends(get_registry), user: User = Depends(_signed_in)) -> None:
    if not registry.delete_api_token(token_id, user.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown token '{token_id}'")
    log.info("Token %s revoked by %s", token_id, user.user_id)
