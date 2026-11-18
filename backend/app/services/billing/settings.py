"""Billing settings, read once when the app is made. Billing is off unless a hosted site turns it on."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

BillingMode = Literal["off", "stripe"]
REQUIRED_FOR_STRIPE = ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID")
# Stripe sends people back to the site; that address must be configured, never read from a request's Host header.
SITE_ADDRESS = ("NIMBOTICS_APP_URL", "NIMBOTICS_PUBLIC_URL")


class BillingConfigError(ValueError):
    """Billing was asked for but cannot work; the server refuses to start rather than take money it cannot track."""


@dataclass(frozen=True)
class BillingSettings:
    mode: BillingMode = "off"
    secret_key: str | None = None
    webhook_secret: str | None = None
    price_id: str | None = None

    @property
    def enabled(self) -> bool:
        return self.mode == "stripe"

    @property
    def test_mode(self) -> bool:
        """Stripe test keys start sk_test_ (or rk_test_ for restricted keys)."""
        return bool(self.secret_key and "_test_" in self.secret_key[:8])


OFF = BillingSettings()


def load_billing(env: Mapping[str, str] = os.environ, server_mode: str = "full") -> BillingSettings:
    """NIMBOTICS_BILLING=stripe turns billing on; an engine never bills, whatever its environment says."""
    mode = (env.get("NIMBOTICS_BILLING") or "off").strip().lower()
    if server_mode == "engine" or mode == "off":
        return OFF
    if mode != "stripe":
        raise BillingConfigError(f"NIMBOTICS_BILLING must be off or stripe; got {mode!r}")
    missing = [key for key in REQUIRED_FOR_STRIPE if not (env.get(key) or "").strip()]
    if not any((env.get(key) or "").strip() for key in SITE_ADDRESS):
        missing.append(" or ".join(SITE_ADDRESS))
    if missing:
        raise BillingConfigError(f"NIMBOTICS_BILLING=stripe needs {', '.join(missing)}")
    return BillingSettings(mode="stripe", secret_key=env["STRIPE_SECRET_KEY"].strip(),
                           webhook_secret=env["STRIPE_WEBHOOK_SECRET"].strip(), price_id=env["STRIPE_PRICE_ID"].strip())
