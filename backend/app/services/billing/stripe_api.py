"""The few Stripe API calls the Library makes, over httpx (no SDK: the engine shares this package and never bills).

Customers, Checkout Sessions (mode=subscription), Billing Portal sessions, and reading a subscription or price.
Webhooks never trust the event body for state: they read the subscription back from Stripe (`get_subscription`), so
events that arrive late or out of order cannot leave an old status behind.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

log = logging.getLogger(__name__)
API_BASE = "https://api.stripe.com"
TIMEOUT_S = 15.0
PRICE_CACHE_S = 3600
# The price is read for anonymous page views: fail fast, and remember a failure for a minute.
PRICE_TIMEOUT_S = 3.0
PRICE_FAILURE_CACHE_S = 60


class StripeError(RuntimeError):
    """Stripe could not be reached or refused the request. The message is safe to log, not to show."""


@dataclass(frozen=True)
class SubscriptionState:
    subscription_id: str
    customer_id: str
    status: str
    price_id: str | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    user_id: str | None  # subscription metadata, set at checkout


@dataclass(frozen=True)
class PriceInfo:
    unit_amount: int | None  # smallest currency unit (cents)
    currency: str
    interval: str | None


def _when(value: object) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if isinstance(value, int | float) and value > 0 else None


def parse_subscription(obj: dict) -> SubscriptionState:
    """Older API versions put current_period_end on the subscription, newer ones on each item; read either."""
    items = (obj.get("items") or {}).get("data") or []
    first = items[0] if items else {}
    period_end = obj.get("current_period_end") or first.get("current_period_end")
    customer = obj.get("customer")
    return SubscriptionState(
        subscription_id=str(obj["id"]),
        customer_id=str(customer["id"] if isinstance(customer, dict) else customer),
        status=str(obj.get("status") or "unknown"),
        price_id=((first.get("price") or {}).get("id")),
        current_period_end=_when(period_end),
        cancel_at_period_end=bool(obj.get("cancel_at_period_end")),
        user_id=(obj.get("metadata") or {}).get("user_id"),
    )


class StripeClient:
    def __init__(self, secret_key: str, transport: httpx.BaseTransport | None = None,
                 base_url: str = API_BASE) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=TIMEOUT_S, transport=transport,
                                  auth=(secret_key, ""))
        self._prices: dict[str, tuple[float, PriceInfo | None]] = {}

    def close(self) -> None:
        self._http.close()

    def _call(self, method: str, path: str, data: dict | None = None, idempotency_key: str | None = None,
              timeout: float = TIMEOUT_S) -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        try:
            answer = self._http.request(method, path, data=data, headers=headers, timeout=timeout)
        except httpx.HTTPError as exc:
            raise StripeError(f"Stripe unreachable: {type(exc).__name__}") from exc
        if answer.status_code >= 400:
            error = {}
            try:
                error = answer.json().get("error") or {}
            except ValueError:
                pass
            raise StripeError(f"Stripe {method} {path} answered {answer.status_code}: "
                              f"{error.get('type', '?')} {error.get('code') or ''}".strip())
        return answer.json()

    def create_customer(self, user_id: str, email: str | None, name: str) -> str:
        data = {"name": name, "metadata[user_id]": user_id, **({"email": email} if email else {})}
        # One customer per account even if two checkouts start at once (Stripe keeps keys for 24 hours).
        return str(self._call("POST", "/v1/customers", data, idempotency_key=f"customer-{user_id}")["id"])

    def create_checkout(self, customer_id: str, price_id: str, user_id: str, success_url: str, cancel_url: str) -> str:
        data = {
            "mode": "subscription", "customer": customer_id, "client_reference_id": user_id,
            "line_items[0][price]": price_id, "line_items[0][quantity]": "1",
            "subscription_data[metadata][user_id]": user_id,
            "success_url": success_url, "cancel_url": cancel_url,
        }
        return str(self._call("POST", "/v1/checkout/sessions", data)["url"])

    def create_portal(self, customer_id: str, return_url: str) -> str:
        return str(self._call("POST", "/v1/billing_portal/sessions",
                              {"customer": customer_id, "return_url": return_url})["url"])

    def get_subscription(self, subscription_id: str) -> SubscriptionState:
        return parse_subscription(self._call("GET", f"/v1/subscriptions/{subscription_id}"))

    def get_price(self, price_id: str) -> PriceInfo:
        cached = self._prices.get(price_id)
        if cached:
            age, info = time.monotonic() - cached[0], cached[1]
            if info is not None and age < PRICE_CACHE_S:
                return info
            if info is None and age < PRICE_FAILURE_CACHE_S:
                raise StripeError("price unavailable (cached failure)")
        try:
            obj = self._call("GET", f"/v1/prices/{price_id}", timeout=PRICE_TIMEOUT_S)
        except StripeError:
            self._prices = {**self._prices, price_id: (time.monotonic(), None)}
            raise
        info = PriceInfo(unit_amount=obj.get("unit_amount"), currency=str(obj.get("currency") or "usd"),
                         interval=(obj.get("recurring") or {}).get("interval"))
        self._prices = {**self._prices, price_id: (time.monotonic(), info)}
        return info
