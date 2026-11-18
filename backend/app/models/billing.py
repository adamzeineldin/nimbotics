"""Nimbotics Cloud subscription records and what pages see of them (DECISIONS.md D117)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SubscriptionRecord(BaseModel):
    """One account's Stripe customer and its latest subscription state, as read back from Stripe."""

    model_config = ConfigDict(frozen=True)
    user_id: str
    customer_id: str
    subscription_id: str | None = None
    status: str | None = None
    price_id: str | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    updated_at: datetime


class PlanPrice(BaseModel):
    model_config = ConfigDict(frozen=True)
    unit_amount: int | None
    currency: str
    interval: str | None


class BillingStatus(BaseModel):
    """What the signed-in visitor's page shows. `enabled` false: this site does not charge, so the cloud is open."""

    model_config = ConfigDict(frozen=True)
    enabled: bool
    test_mode: bool = False
    signed_in: bool
    cloud_access: bool
    status: str | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    can_manage: bool = False
    price: PlanPrice | None = None


class RedirectLink(BaseModel):
    """A Stripe-hosted page (Checkout or the Billing Portal) to send the browser to."""

    model_config = ConfigDict(frozen=True)
    url: str
