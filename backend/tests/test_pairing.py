"""Signing in from the app (DECISIONS.md D125): an engine pairs with a Library account through the person's browser.

The engine asks the Library for a pairing and keeps a secret. The person opens the pairing's page on the Library,
where they are signed in, checks the short code and approves. Only the engine that holds the secret can then collect
a personal token. No password and no cookie ever reach the app.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import auth as auth_api
from app.api import deps, link as link_api, pairings as pairings_api, password_auth
from app.main import create_app
from app.services.registry import utcnow

SECRET = "test-secret"
VERIFIER = "v" * 43
CHALLENGE = hashlib.sha256(VERIFIER.encode()).hexdigest()


class Person:
    def __init__(self, client: TestClient, name: str) -> None:
        self.client = client
        made = client.post("/api/auth/register", json={
            "name": name, "email": f"{name}.{uuid.uuid4().hex[:8]}@example.com", "password": "correct horse battery"})
        assert made.status_code == 201, made.text
        self.cookie = client.cookies.get(deps.SESSION_COOKIE)
        client.cookies.clear()

    def call(self, method: str, url: str, **kw) -> httpx.Response:
        self.client.cookies.clear()
        self.client.cookies.set(deps.SESSION_COOKIE, self.cookie)
        try:
            return self.client.request(method, url, **kw)
        finally:
            self.client.cookies.clear()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("pairing")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", SECRET)
        mp.setattr(auth_api, "SESSION_SECRET", SECRET)
        password_auth.SIGNUPS.clear()
        mp.setattr("app.main.DATABASE", root / "site.db")
        with TestClient(create_app(mode="library", web_dir=None)) as site:
            mp.setattr("app.main.DATABASE", root / "engine.db")
            mp.setattr(link_api, "LINK_TOKEN_PATH", root / "engine" / "library_token.json")
            with TestClient(create_app(mode="engine", library_client=site), base_url="http://localhost") as engine:
                yield {"site": site, "engine": engine}


@pytest.fixture(scope="module")
def alice(world) -> Person:
    return Person(world["site"], "alice")


@pytest.fixture(scope="module")
def mallory(world) -> Person:
    return Person(world["site"], "mallory")


def _start(site: TestClient, challenge: str = CHALLENGE) -> dict:
    made = site.post("/api/pairings", json={"challenge": challenge})
    assert made.status_code == 201, made.text
    return made.json()


# ---------------------------------------------------------------- the Library's side
def test_a_pairing_has_an_id_a_short_code_and_an_end(world):
    pairing = _start(world["site"])
    assert len(pairing["pairing_id"]) >= 32
    assert len(pairing["code"].replace("-", "")) == 8
    assert "challenge" not in pairing and "verifier" not in pairing


def test_a_challenge_must_be_a_sha256(world):
    assert world["site"].post("/api/pairings", json={"challenge": "short"}).status_code == 422


def test_a_pairing_nobody_approved_gives_no_token(world):
    pairing = _start(world["site"])
    waiting = world["site"].post(f"/api/pairings/{pairing['pairing_id']}/claim", json={"verifier": VERIFIER})
    assert waiting.status_code == 202
    assert "token" not in waiting.text


def test_only_a_signed_in_person_sees_or_approves_a_pairing(world):
    pairing = _start(world["site"])
    assert world["site"].get(f"/api/pairings/{pairing['pairing_id']}").status_code == 401
    assert world["site"].post(f"/api/pairings/{pairing['pairing_id']}/approve").status_code == 401


def test_the_page_shows_the_same_code_the_app_shows(world, alice):
    pairing = _start(world["site"])
    seen = alice.call("GET", f"/api/pairings/{pairing['pairing_id']}")
    assert seen.status_code == 200
    assert seen.json()["code"] == pairing["code"]


def test_an_approved_pairing_gives_its_token_once_to_the_holder_of_the_secret(world, alice):
    site = world["site"]
    pairing = _start(site)
    path = f"/api/pairings/{pairing['pairing_id']}"
    assert alice.call("POST", f"{path}/approve").status_code == 204
    assert site.post(f"{path}/claim", json={"verifier": "w" * 43}).status_code == 403
    claimed = site.post(f"{path}/claim", json={"verifier": VERIFIER})
    assert claimed.status_code == 200, claimed.text
    token = claimed.json()["token"]
    owner = site.get("/api/tokens/me", headers={"Authorization": f"Bearer {token}"})
    assert owner.status_code == 200 and owner.json()["name"] == "alice"
    assert site.post(f"{path}/claim", json={"verifier": VERIFIER}).status_code == 404
    assert any(t["name"].startswith("Nimbotics app") for t in alice.call("GET", "/api/tokens").json())


def test_a_wrong_secret_does_not_use_the_pairing_up(world, alice):
    site = world["site"]
    pairing = _start(site)
    path = f"/api/pairings/{pairing['pairing_id']}"
    alice.call("POST", f"{path}/approve")
    assert site.post(f"{path}/claim", json={"verifier": "w" * 43}).status_code == 403
    assert site.post(f"{path}/claim", json={"verifier": VERIFIER}).status_code == 200


def test_a_second_person_cannot_take_over_an_approved_pairing(world, alice, mallory):
    pairing = _start(world["site"])
    path = f"/api/pairings/{pairing['pairing_id']}"
    assert alice.call("POST", f"{path}/approve").status_code == 204
    assert mallory.call("POST", f"{path}/approve").status_code == 409
    token = world["site"].post(f"{path}/claim", json={"verifier": VERIFIER}).json()["token"]
    owner = world["site"].get("/api/tokens/me", headers={"Authorization": f"Bearer {token}"})
    assert owner.json()["name"] == "alice"


def test_a_pairing_ends_after_its_time(world, alice, monkeypatch):
    pairing = _start(world["site"])
    path = f"/api/pairings/{pairing['pairing_id']}"
    later = utcnow() + pairings_api.PAIRING_LIFETIME + timedelta(seconds=1)
    monkeypatch.setattr(pairings_api, "utcnow", lambda: later)
    assert alice.call("GET", path).status_code == 404
    assert alice.call("POST", f"{path}/approve").status_code == 404
    assert world["site"].post(f"{path}/claim", json={"verifier": VERIFIER}).status_code == 404


def test_an_unknown_pairing_is_not_found(world, alice):
    assert alice.call("GET", "/api/pairings/" + "0" * 32).status_code == 404
    assert world["site"].post("/api/pairings/" + "0" * 32 + "/claim", json={"verifier": VERIFIER}).status_code == 404


def test_starting_pairings_is_capped_per_day(world, monkeypatch):
    monkeypatch.setattr(pairings_api, "MAX_PAIRINGS_PER_DAY", 0)
    assert world["site"].post("/api/pairings", json={"challenge": CHALLENGE}).status_code == 429


def test_an_engine_has_no_pairing_desk_of_its_own(world):
    assert world["engine"].post("/api/pairings", json={"challenge": CHALLENGE}).status_code == 404


# ---------------------------------------------------------------- the engine's side
def test_the_engine_pairs_and_ends_up_connected(world, alice):
    engine = world["engine"]
    assert engine.post("/api/link/pairing/claim").status_code == 409  # nothing was started
    started = engine.post("/api/link/pairing")
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["url"].endswith(f"/connect?pairing={body['pairing_id']}")
    assert len(body["code"].replace("-", "")) == 8
    assert "verifier" not in started.text

    waiting = engine.post("/api/link/pairing/claim")
    assert waiting.status_code == 200 and waiting.json() == {**waiting.json(), "connected": False, "pending": True}

    assert alice.call("POST", f"/api/pairings/{body['pairing_id']}/approve").status_code == 204
    done = engine.post("/api/link/pairing/claim")
    assert done.status_code == 200, done.text
    assert done.json()["connected"] is True and done.json()["user_name"] == "alice"
    assert "nimb_" not in done.text
    assert engine.get("/api/link/status").json()["connected"] is True
    assert engine.post("/api/link/pairing/claim").status_code == 409  # used up
    engine.delete("/api/link/token")


def test_a_reloaded_lab_gets_the_waiting_pairing_back(world):
    engine = world["engine"]
    engine.app.state.pairing = None
    assert engine.get("/api/link/pairing").status_code == 404
    started = engine.post("/api/link/pairing").json()
    again = engine.get("/api/link/pairing")
    assert again.status_code == 200 and again.json() == started
    assert "verifier" not in again.text
    engine.app.state.pairing = None


def test_an_engine_pairing_that_ran_out_says_so(world, monkeypatch):
    engine = world["engine"]
    assert engine.post("/api/link/pairing").status_code == 200
    later = utcnow() + pairings_api.PAIRING_LIFETIME + timedelta(seconds=1)
    monkeypatch.setattr(pairings_api, "utcnow", lambda: later)
    assert engine.post("/api/link/pairing/claim").status_code == 410
    assert engine.post("/api/link/pairing/claim").status_code == 409
