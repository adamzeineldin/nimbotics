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
