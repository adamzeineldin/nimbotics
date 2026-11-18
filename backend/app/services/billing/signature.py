"""Checks the Stripe-Signature header on a webhook (Stripe's documented scheme, without the SDK).

The header is `t=<unix seconds>,v1=<hex>[,v1=<hex>...]`; each v1 is HMAC-SHA256(secret, f"{t}.{raw body}").
"""

from __future__ import annotations

import hashlib
import hmac
import time

TOLERANCE_S = 300


class SignatureError(ValueError):
    pass


def sign(payload: bytes, secret: str, timestamp: int) -> str:
    """The header Stripe would send; used by tests and by `verify`."""
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify(payload: bytes, header: str | None, secret: str, now: float | None = None,
           tolerance_s: int = TOLERANCE_S) -> None:
    """Raises SignatureError unless one v1 signature matches and the timestamp is recent (replay protection)."""
    if not header:
        raise SignatureError("missing Stripe-Signature header")
    timestamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError as exc:
                raise SignatureError("bad timestamp") from exc
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp is None or not signatures:
        raise SignatureError("malformed Stripe-Signature header")
    if abs((time.time() if now is None else now) - timestamp) > tolerance_s:
        raise SignatureError("timestamp outside the tolerance")
    expected = sign(payload, secret, timestamp).split("v1=", 1)[1]
    # Bytes, not str: compare_digest raises on non-ASCII text, and the header is attacker-controlled.
    wanted = expected.encode()
    if not any(hmac.compare_digest(wanted, candidate.encode("latin-1")) for candidate in signatures):
        raise SignatureError("no matching signature")
