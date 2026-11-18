"""A hosted Library whose own address is public (Cloud Run's *.run.app) answers only requests that came through
Cloudflare, which adds a secret header (DECISIONS.md D119). Without it a caller could skip Cloudflare and forge the
visitor address that the password limit counts."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.engine_cli import HOSTED_ONLY
from app.main import create_app
from app.origin_secret import HEADER

SECRET = "s3cret-origin-value"


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr("app.main.DATABASE", tmp_path / "site.db")

    def build(mode: str = "library", origin_secret: str | None = SECRET) -> TestClient:
        return TestClient(create_app(mode=mode, origin_secret=origin_secret, web_dir=None))

    return build


def test_without_the_header_the_library_refuses(make):
    with make() as site:
        refused = site.get("/api/health")
    assert refused.status_code == 403
    assert "nimbotics.net" in refused.text


@pytest.mark.parametrize("value", ["wrong", SECRET + "x", SECRET[:-1], ""])
def test_a_wrong_header_is_refused(make, value):
    with make() as site:
        assert site.get("/api/health", headers={HEADER: value}).status_code == 403


def test_the_right_header_gets_through_on_every_method(make):
    with make() as site:
        assert site.get("/api/health", headers={HEADER: SECRET}).status_code == 200
        # A webhook is a POST; the guard must not care about the method, only the header.
        assert site.post("/api/billing/webhook", headers={HEADER: SECRET}, content=b"{}").status_code != 403


def test_a_non_ascii_header_is_refused_not_a_crash(make):
    with make() as site:
        assert site.get("/api/health", headers={HEADER: "é".encode()}).status_code == 403


def test_no_secret_means_no_guard(make):
    with make(origin_secret=None) as site:
        assert site.get("/api/health").status_code == 200


def test_an_engine_never_uses_it(make):
    with make(mode="engine") as engine:
        assert engine.get("/api/health", headers={"host": "localhost"}).status_code == 200


def test_an_engine_blanks_the_setting():
    assert "NIMBOTICS_ORIGIN_SECRET" in HOSTED_ONLY


# ---------------------------------------------------------------- the visitor's address through the Worker (D120)
# Cloudflare's free plan cannot rewrite the Host header, so a Worker forwards nimbotics.net to Cloud Run. Its
# subrequest's own cf-connecting-ip is not the visitor's, so the Worker sends the visitor's in CLIENT_IP_HEADER.
def _echo_app():
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def echo(request: Request) -> JSONResponse:
        return JSONResponse({"client_ip": getattr(request.state, "client_ip", None)})

    return Starlette(routes=[Route("/", echo)])


def test_the_guard_passes_on_the_workers_visitor_address():
    from app.origin_secret import CLIENT_IP_HEADER, OriginSecretGuard

    with TestClient(OriginSecretGuard(_echo_app(), secret=SECRET)) as client:
        seen = client.get("/", headers={HEADER: SECRET, CLIENT_IP_HEADER: " 203.0.113.9 "}).json()
    assert seen == {"client_ip": "203.0.113.9"}


def test_without_the_header_no_address_is_set():
    from app.origin_secret import OriginSecretGuard

    with TestClient(OriginSecretGuard(_echo_app(), secret=SECRET)) as client:
        assert client.get("/", headers={HEADER: SECRET}).json() == {"client_ip": None}


def test_sign_in_counts_the_workers_address_not_cloudflares():
    from starlette.requests import Request

    from app.api.password_auth import _client

    scope = {"type": "http", "headers": [(b"cf-connecting-ip", b"2a06:98c0:3600::103")], "client": ("10.0.0.1", 1),
             "state": {"client_ip": "203.0.113.9"}}
    assert _client(Request(scope)) == "203.0.113.9"


def test_a_forged_address_header_counts_for_nothing_without_the_guard():
    from starlette.requests import Request

    from app.api.password_auth import _client
    from app.origin_secret import CLIENT_IP_HEADER

    scope = {"type": "http", "client": ("10.0.0.1", 1),
             "headers": [(b"cf-connecting-ip", b"198.51.100.4"), (CLIENT_IP_HEADER.encode(), b"203.0.113.9")]}
    assert _client(Request(scope)) == "198.51.100.4"
