"""Answer only requests that came through the site's front door (DECISIONS.md D119).

On Cloud Run the server also has a public *.run.app address. Cloudflare adds a secret header to every request it
forwards (a Transform Rule); a request without it skipped Cloudflare, and could carry a forged `cf-connecting-ip`.
"""

from __future__ import annotations

import hmac

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = "x-nimbotics-origin"
_HEADER_BYTES = HEADER.encode("latin-1")
# The visitor's address, sent by the Cloudflare Worker in front of Cloud Run (deploy/cloudflare-worker, D120): the
# Worker's own subrequest does not carry it in cf-connecting-ip. Trusted only on a request that carried the secret.
CLIENT_IP_HEADER = "x-nimbotics-client-ip"
_CLIENT_IP_BYTES = CLIENT_IP_HEADER.encode("latin-1")
MAX_CLIENT_IP_CHARS = 64
REFUSAL = "This address is not the Nimbotics site. Open https://nimbotics.net instead."


class OriginSecretGuard:
    def __init__(self, app: ASGIApp, secret: str) -> None:
        if not secret:
            raise ValueError("OriginSecretGuard needs a non-empty secret")
        self.app = app
        self._secret = secret.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and not self._carries_secret(scope):
            if scope["type"] == "http":
                await PlainTextResponse(REFUSAL, status_code=403)(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return
        client_ip = self._client_ip(scope)
        if client_ip:
            scope.setdefault("state", {})["client_ip"] = client_ip
        await self.app(scope, receive, send)

    @staticmethod
    def _client_ip(scope: Scope) -> str | None:
        raw = next((value for name, value in scope.get("headers", []) if name == _CLIENT_IP_BYTES), None)
        value = raw.decode("latin-1").strip() if raw is not None else ""
        return value[:MAX_CLIENT_IP_CHARS] or None

    def _carries_secret(self, scope: Scope) -> bool:
        given = next((value for name, value in scope["headers"] if name == _HEADER_BYTES), None)
        # Bytes on both sides: a non-ASCII value is simply unequal, never an exception.
        return given is not None and hmac.compare_digest(given, self._secret)
