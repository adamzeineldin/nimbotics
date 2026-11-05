"""Personal tokens: long random secrets, of which the server keeps only a hash (DECISIONS.md D107).

A plain SHA-256 is enough here, unlike for passwords: a token is 32 random bytes, so there is nothing to guess.
"""

from __future__ import annotations

import hashlib
import secrets

PREFIX = "nimb_"


def new_token() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
