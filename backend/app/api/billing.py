"""Nimbotics Cloud subscription: status, Stripe Checkout, the Billing Portal and Stripe's webhook (DECISIONS.md D117).

Money is only ever handled on Stripe's own pages; this server stores the customer id and the subscription state.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.api.auth import _app_origin
from app.api.deps import current_user, read_body
from app.api.entitlement import get_billing, get_billing_store, get_stripe
from app.models.billing import BillingStatus, PlanPrice, RedirectLink
from app.models.user import User
from app.services.billing.entitlements import cloud_access
from app.services.billing.settings import BillingSettings
from app.services.billing.signature import SignatureError, verify
from app.services.billing.store import BillingStore
from app.services.billing.stripe_api import StripeClient, StripeError
from app.services.billing.webhooks import handle_event
from app.services.registry import utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])
RETURN_PATH = "/engine"
MAX_WEBHOOK_BYTES = 512 * 1024
STRIPE_DOWN = "The payment service could not be reached; nothing was charged. Try again in a minute."


def _signed_in(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to subscribe to Nimbotics Cloud.")
    return user


def _price(request: Request, billing: BillingSettings) -> PlanPrice | None:
    try:
        info = request.app.state.stripe.get_price(billing.price_id)
    except StripeError:
        log.exception("Could not read price %s", billing.price_id)
        return None
    return PlanPrice(unit_amount=info.unit_amount, currency=info.currency, interval=info.interval)


@router.get("/status", response_model=BillingStatus)
def billing_status(request: Request, user: User | None = Depends(current_user),
                   billing: BillingSettings = Depends(get_billing),
                   store: BillingStore = Depends(get_billing_store)) -> BillingStatus:
    if not billing.enabled:
        return BillingStatus(enabled=False, signed_in=user is not None, cloud_access=True)
    record = store.get(user.user_id) if user else None
    return BillingStatus(
        enabled=True, test_mode=billing.test_mode, signed_in=user is not None,
        cloud_access=user is not None and cloud_access(billing, record, utcnow()),
        status=record.status if record else None,
        current_period_end=record.current_period_end if record else None,
        cancel_at_period_end=record.cancel_at_period_end if record else False,
        can_manage=record is not None, price=_price(request, billing),
    )


@router.post("/checkout", response_model=RedirectLink)
def start_checkout(request: Request, user: User = Depends(_signed_in), billing: BillingSettings = Depends(get_billing),
                   store: BillingStore = Depends(get_billing_store),
                   stripe: StripeClient = Depends(get_stripe)) -> RedirectLink:
    record = store.get(user.user_id)
    if cloud_access(billing, record, utcnow()):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have Nimbotics Cloud; manage it from Billing.")
    back = f"{_app_origin(request)}{RETURN_PATH}"
    try:
        if record is None:
            record = store.set_customer(user.user_id, stripe.create_customer(user.user_id, user.email, user.name),
                                        utcnow())
        url = stripe.create_checkout(record.customer_id, billing.price_id, user.user_id,
                                     success_url=f"{back}?billing=success", cancel_url=f"{back}?billing=cancelled")
    except StripeError as exc:
        log.error("Checkout for %s failed: %s", user.user_id, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, STRIPE_DOWN) from exc
    log.info("Checkout started for %s", user.user_id)
    return RedirectLink(url=url)


@router.post("/portal", response_model=RedirectLink)
def open_portal(request: Request, user: User = Depends(_signed_in), store: BillingStore = Depends(get_billing_store),
                stripe: StripeClient = Depends(get_stripe)) -> RedirectLink:
    record = store.get(user.user_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You have no subscription to manage yet.")
    try:
        return RedirectLink(url=stripe.create_portal(record.customer_id, f"{_app_origin(request)}{RETURN_PATH}"))
    except StripeError as exc:
        log.error("Billing portal for %s failed: %s", user.user_id, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, STRIPE_DOWN) from exc


@router.post("/webhook", status_code=200)
async def stripe_webhook(request: Request, stripe_signature: str | None = Header(default=None),
                         billing: BillingSettings = Depends(get_billing),
                         store: BillingStore = Depends(get_billing_store),
                         stripe: StripeClient = Depends(get_stripe)) -> dict:
    payload = await read_body(request, MAX_WEBHOOK_BYTES)
    try:
        verify(payload, stripe_signature, billing.webhook_secret or "")
        event = json.loads(payload)
        if not isinstance(event, dict):
            raise ValueError("the event is not a JSON object")
    except (SignatureError, ValueError) as exc:
        log.warning("Refused a webhook: %s", exc)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature or payload.") from exc
    event_id = str(event.get("id") or "")
    if not event_id or not store.first_time(event_id, str(event.get("type")), utcnow()):
        return {"received": True, "duplicate": bool(event_id)}
    try:
        outcome = await run_in_threadpool(handle_event, event, store, stripe, utcnow(), billing.price_id or "")
    except StripeError as exc:
        store.forget_event(event_id)
        log.error("Webhook %s could not be handled yet: %s", event_id, exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Try again later.") from exc
    except Exception:
        # Any other failure must not mark the event handled, or Stripe's retry would be skipped as a duplicate.
        store.forget_event(event_id)
        log.exception("Webhook %s failed", event_id)
        raise
    log.info("Webhook %s (%s): %s", event_id, event.get("type"), outcome)
    return {"received": True}
