"""Turning a verified Stripe event into a stored subscription (DECISIONS.md D117).

The event only says which subscription changed; its state is read back from Stripe, so a late or reordered event can
never store an older status. Events for customers this Library did not create are ignored.
"""

from __future__ import annotations

import logging
from datetime import datetime

from app.models.billing import SubscriptionRecord
from app.services.billing.entitlements import ACCESS_STATUSES
from app.services.billing.store import BillingStore
from app.services.billing.stripe_api import StripeClient, SubscriptionState

log = logging.getLogger(__name__)
SUBSCRIPTION_EVENTS = frozenset({
    "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
    "customer.subscription.paused", "customer.subscription.resumed",
})
CHECKOUT_COMPLETED = "checkout.session.completed"


def _ids(event_type: str, obj: dict) -> tuple[str | None, str | None]:
    """(subscription id, customer id) named by the event, or Nones for an event that is not about one."""
    if event_type == CHECKOUT_COMPLETED:
        if obj.get("mode") != "subscription":
            return None, None
        return obj.get("subscription"), obj.get("customer")
    if event_type in SUBSCRIPTION_EVENTS:
        return obj.get("id"), obj.get("customer")
    return None, None


def _keeps_other(current: SubscriptionRecord | None, state: SubscriptionState) -> bool:
    """An account that paid twice keeps its live subscription when the other one ends."""
    return (current is not None and current.subscription_id not in (None, state.subscription_id)
            and current.status in ACCESS_STATUSES and state.status not in ACCESS_STATUSES)


def handle_event(event: dict, store: BillingStore, stripe: StripeClient, now: datetime, price_id: str) -> str:
    """What happened, for the log. Raises StripeError when Stripe cannot be read (the webhook answers 500 and Stripe
    retries)."""
    event_type = str(event.get("type") or "")
    obj = (event.get("data") or {}).get("object") or {}
    subscription_id, customer_id = _ids(event_type, obj)
    if not subscription_id or not isinstance(subscription_id, str):
        return f"ignored {event_type or 'an untyped event'}"
    user_id = store.user_for_customer(str(customer_id)) if customer_id else None
    if user_id is None:
        log.warning("Stripe event %s names customer %s, which no account here made", event.get("id"), customer_id)
        return "ignored: unknown customer"
    state = stripe.get_subscription(subscription_id)
    if state.customer_id != customer_id:
        log.warning("Subscription %s belongs to %s, not %s", subscription_id, state.customer_id, customer_id)
        return "ignored: customer mismatch"
    if state.price_id != price_id:
        # Another product on the same Stripe account (or a plan switch in the portal) is not Nimbotics Cloud.
        log.warning("Subscription %s is on price %s, not %s", subscription_id, state.price_id, price_id)
        return "ignored: another price"
    current = store.get(user_id)
    if _keeps_other(current, state):
        return f"kept {current.subscription_id}; {subscription_id} is {state.status}"
    record = store.apply(user_id, state, now)
    return f"{record.user_id}: {record.status}"
