"""Server modes (DECISIONS.md D104).

full     one server does everything (the hackathon site; the default)
library  the hosted Library: reads, sharing, sign-in, blog; never simulates
engine   `nimbotics-engine` on the user's computer: simulates, keeps its data local, answers the hosted site
"""

from __future__ import annotations

import re
from typing import Literal

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

Mode = Literal["full", "library", "engine"]
MODES: tuple[Mode, ...] = ("full", "library", "engine")
LOCAL_ORIGINS = r"http://(localhost|127\.0\.0\.1)(:\d+)?"
# An engine answers only on this computer; any other Host header is a DNS rebinding attempt (DECISIONS.md D107).
ENGINE_HOSTS = ["localhost", "127.0.0.1"]
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
ENGINE_OFFLINE = ("This site does not run simulations. Runs happen in the Nimbotics engine on your computer: "
                  "start it (the /engine page says how), then try again.")


def parse_mode(value: str | None) -> Mode:
    mode = (value or "full").strip().lower()
    if mode not in MODES:
        raise ValueError(f"NIMBOTICS_MODE must be one of {', '.join(MODES)}; got {value!r}")
    return mode  # type: ignore[return-value]


def simulates(mode: Mode) -> bool:
    return mode != "library"


def cors_origin_regex(mode: Mode, override: str | None, site_origin: str) -> str:
    """Origins that may call this API with cookies. Only an engine opens itself to the hosted site."""
    if override:
        return override
    if mode == "engine":
        return f"{LOCAL_ORIGINS}|{re.escape(site_origin.rstrip('/'))}"
    return LOCAL_ORIGINS


class EngineOriginGuard:
    """Refuse state-changing requests from other websites. CORS only stops them reading the answer, and a request
    with no body or a plain content type reaches the app without asking first; an engine holds a person's token."""

    def __init__(self, app: ASGIApp, allow_origin_regex: str) -> None:
        self.app = app
        self.allowed = re.compile(allow_origin_regex)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            origin = dict(scope["headers"]).get(b"origin")
            if origin is not None and not self.allowed.fullmatch(origin.decode("latin-1")):
                await JSONResponse({"detail": "Other websites may not use this engine."}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
