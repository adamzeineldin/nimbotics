"""Who may use the cloud feed (pulling skills into an engine) and share to the cloud (DECISIONS.md D117)."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.models.billing import SubscriptionRecord
from app.services.billing.settings import BillingSettings

# past_due keeps access while Stripe retries the card; unpaid, canceled, incomplete and paused do not.
ACCESS_STATUSES = frozenset({"active", "trialing", "past_due"})
# A paid period that ended this long ago without a renewal webhook is treated as over, in case webhooks stopped.
STALE_GRACE = timedelta(days=3)
SUBSCRIBE_CODE = "subscription_required"
SUBSCRIBE_MESSAGE = ("Pulling skills from the cloud and sharing to it need a Nimbotics Cloud subscription. "
                     "Subscribe on the Engine page of the site, then try again.")


def cloud_access(settings: BillingSettings, record: SubscriptionRecord | None, now: datetime) -> bool:
    """A site that does not bill is open to everyone; otherwise only a live subscription counts."""
    if not settings.enabled:
        return True
    if record is None or record.status not in ACCESS_STATUSES:
        return False
    return record.current_period_end is None or now <= record.current_period_end + STALE_GRACE
