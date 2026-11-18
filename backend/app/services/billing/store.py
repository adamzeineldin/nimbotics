"""Subscriptions and processed webhook events, in the Library's own database (SQLite file or Postgres).

Its own tables and metadata, created next to the registry's on the same engine; an engine never makes them.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, String, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.models.billing import SubscriptionRecord
from app.services.billing.stripe_api import SubscriptionState


class BillingBase(DeclarativeBase):
    pass


class SubscriptionRow(BillingBase):
    __tablename__ = "billing_subscriptions"
    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    subscription_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    status: Mapped[str | None] = mapped_column(String, nullable=True)
    price_id: Mapped[str | None] = mapped_column(String, nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BillingEventRow(BillingBase):
    """Stripe event ids already handled: Stripe delivers at least once."""

    __tablename__ = "billing_events"
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    event_type: Mapped[str] = mapped_column(String)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _aware(value: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; everything stored here is UTC."""
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def _record(row: SubscriptionRow) -> SubscriptionRecord:
    return SubscriptionRecord(
        user_id=row.user_id, customer_id=row.customer_id, subscription_id=row.subscription_id, status=row.status,
        price_id=row.price_id, current_period_end=_aware(row.current_period_end),
        cancel_at_period_end=bool(row.cancel_at_period_end), updated_at=_aware(row.updated_at) or row.updated_at,
    )


class BillingStore:
    def __init__(self, engine: Engine) -> None:
        BillingBase.metadata.create_all(engine)
        self._session = sessionmaker(engine, expire_on_commit=False)

    def get(self, user_id: str) -> SubscriptionRecord | None:
        with self._session() as s:
            row = s.get(SubscriptionRow, user_id)
            return _record(row) if row else None

    def user_for_customer(self, customer_id: str) -> str | None:
        with self._session() as s:
            row = s.scalars(select(SubscriptionRow).where(SubscriptionRow.customer_id == customer_id)).first()
            return row.user_id if row else None

    def set_customer(self, user_id: str, customer_id: str, now: datetime) -> SubscriptionRecord:
        """Remember the account's Stripe customer; an account that already has one keeps it (two checkouts at once
        get the same customer from Stripe's idempotency key, and the second insert just reads the first)."""
        try:
            with self._session.begin() as s:
                row = s.get(SubscriptionRow, user_id)
                if row is None:
                    row = SubscriptionRow(user_id=user_id, customer_id=customer_id, cancel_at_period_end=False,
                                          updated_at=now)
                    s.add(row)
                    s.flush()
                return _record(row)
        except IntegrityError:
            stored = self.get(user_id)
            if stored is None:
                raise
            return stored

    def apply(self, user_id: str, state: SubscriptionState, now: datetime) -> SubscriptionRecord:
        """Store the subscription as Stripe reports it now. A customer id that differs from the stored one is refused
        by the caller before this point, so one account never takes over another's subscription."""
        with self._session.begin() as s:
            row = s.get(SubscriptionRow, user_id)
            if row is None:
                row = SubscriptionRow(user_id=user_id, customer_id=state.customer_id)
                s.add(row)
            row.subscription_id = state.subscription_id
            row.status = state.status
            row.price_id = state.price_id
            row.current_period_end = state.current_period_end
            row.cancel_at_period_end = state.cancel_at_period_end
            row.updated_at = now
            s.flush()
            return _record(row)

    def first_time(self, event_id: str, event_type: str, now: datetime) -> bool:
        """Record the event; False when it was already handled."""
        try:
            with self._session.begin() as s:
                s.add(BillingEventRow(event_id=event_id, event_type=event_type, received_at=now))
            return True
        except IntegrityError:
            return False

    def forget_event(self, event_id: str) -> None:
        """Handling failed: let Stripe's retry run it again."""
        with self._session.begin() as s:
            row = s.get(BillingEventRow, event_id)
            if row is not None:
                s.delete(row)
