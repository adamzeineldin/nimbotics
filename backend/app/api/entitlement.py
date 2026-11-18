"""Dependencies for the paid cloud (DECISIONS.md D117): billing settings, the store, and the subscription check."""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request, status

from app.api.deps import get_registry
from app.models.user import User
from app.services.auth.tokens import hash_token
from app.services.billing.entitlements import SUBSCRIBE_MESSAGE, cloud_access
from app.services.billing.settings import BillingSettings
from app.services.billing.store import BillingStore
from app.services.billing.stripe_api import StripeClient
from app.services.registry import Registry, utcnow

CONNECT_MESSAGE = ("This Library charges for its cloud feed: connect this computer to your account (the Connect "
                   "button in the Lab), then try again.")
BILLING_OFF = "This site does not charge for its cloud, so there is nothing to pay for."


def get_billing(request: Request) -> BillingSettings:
    return request.app.state.billing


def get_billing_store(request: Request) -> BillingStore | None:
    """None on an engine (and before startup); only consulted when billing is on."""
    return getattr(request.app.state, "billing_store", None)


def get_stripe(request: Request, billing: BillingSettings = Depends(get_billing)) -> StripeClient:
    if not billing.enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, BILLING_OFF)
    return request.app.state.stripe


def optional_token_user(authorization: str | None = Header(default=None),
                        registry: Registry = Depends(get_registry)) -> User | None:
    """The token's owner, None with no token at all; a token that is sent but unknown is refused."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    user = registry.user_for_token(hash_token(token.strip())) if scheme.lower() == "bearer" and token.strip() else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This computer's connection is not valid; connect it again.")
    return user


def check_cloud_access(user: User | None, billing: BillingSettings, store: BillingStore | None) -> None:
    """Raises 401 (no account on the request) or 402 (no live subscription) on a site that bills."""
    if not billing.enabled:
        return
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CONNECT_MESSAGE)
    if store is None or not cloud_access(billing, store.get(user.user_id), utcnow()):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, SUBSCRIBE_MESSAGE)


def cloud_reader(request: Request, billing: BillingSettings = Depends(get_billing),
                 store: BillingStore | None = Depends(get_billing_store),
                 registry: Registry = Depends(get_registry)) -> User | None:
    """A Library that does not bill serves its feed to anyone and ignores tokens, even revoked ones."""
    if not billing.enabled:
        return None
    user = optional_token_user(request.headers.get("authorization"), registry)
    check_cloud_access(user, billing, store)
    return user
