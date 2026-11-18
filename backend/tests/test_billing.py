"""Nimbotics Cloud subscriptions (DECISIONS.md D117): settings, Stripe signatures, entitlements, the billing API with a
fake Stripe, the paid cloud feed and sharing gate, and an engine's pull against it."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import auth as auth_api
from app.api import deps, imports as imports_api, password_auth
from app.main import create_app
from app.models.billing import SubscriptionRecord
from app.services import library_link
from app.services.billing.entitlements import cloud_access
from app.services.billing.settings import OFF, BillingConfigError, BillingSettings, load_billing
from app.services.billing.signature import SignatureError, sign, verify
from app.services.billing.stripe_api import StripeClient, StripeError, parse_subscription
from app.services.library_link import LinkError
from app.services.registry import Registry

SECRET = "test-secret"
WHSEC = "whsec_test_123"
PRICE = "price_test_cloud"
STRIPE_ON = BillingSettings(mode="stripe", secret_key="sk_test_abc", webhook_secret=WHSEC, price_id=PRICE)
NOW = datetime(2026, 11, 17, tzinfo=UTC)


# ---------------------------------------------------------------- settings
def test_billing_is_off_unless_asked():
    assert load_billing({}) == OFF
    assert load_billing({"NIMBOTICS_BILLING": "off"}) == OFF


def test_an_engine_never_bills():
    env = {"NIMBOTICS_BILLING": "stripe", "STRIPE_SECRET_KEY": "sk_test_x", "STRIPE_WEBHOOK_SECRET": "w",
           "STRIPE_PRICE_ID": "p", "NIMBOTICS_PUBLIC_URL": "https://nimbotics.test"}
    assert load_billing(env, server_mode="engine") == OFF
    assert load_billing(env, server_mode="library").enabled


def test_stripe_without_its_keys_refuses_to_start():
    with pytest.raises(BillingConfigError, match="STRIPE_WEBHOOK_SECRET, STRIPE_PRICE_ID"):
        load_billing({"NIMBOTICS_BILLING": "stripe", "STRIPE_SECRET_KEY": "sk_test_x"})
    with pytest.raises(BillingConfigError, match="NIMBOTICS_APP_URL or NIMBOTICS_PUBLIC_URL"):
        load_billing({"NIMBOTICS_BILLING": "stripe", "STRIPE_SECRET_KEY": "sk_test_x", "STRIPE_WEBHOOK_SECRET": "w",
                      "STRIPE_PRICE_ID": "p"})
    with pytest.raises(BillingConfigError, match="off or stripe"):
        load_billing({"NIMBOTICS_BILLING": "paypal"})


def test_test_mode_is_read_from_the_key():
    assert STRIPE_ON.test_mode
    assert not BillingSettings(mode="stripe", secret_key="sk_live_abc", webhook_secret="w", price_id="p").test_mode


# ---------------------------------------------------------------- signatures
def test_a_signed_payload_verifies():
    body = b'{"id": "evt_1"}'
    verify(body, sign(body, WHSEC, 1_000), WHSEC, now=1_010)


@pytest.mark.parametrize("change", ["body", "secret", "old", "header"])
def test_bad_signatures_are_refused(change):
    body = b'{"id": "evt_1"}'
    header = sign(body, WHSEC, 1_000)
    args = {"body": (b'{"id": "evt_2"}', header, WHSEC, 1_000), "secret": (body, header, "whsec_other", 1_000),
            "old": (body, header, WHSEC, 1_000 + 301), "header": (body, "t=1000", WHSEC, 1_000)}[change]
    with pytest.raises(SignatureError):
        verify(*args[:3], now=args[3])


def test_non_ascii_signatures_are_refused_not_crashed():
    with pytest.raises(SignatureError):
        verify(b"{}", "t=5,v1=\u00e9", WHSEC, now=5)


def test_any_matching_v1_signature_counts():
    body = b"{}"
    good = sign(body, WHSEC, 5).split("v1=")[1]
    verify(body, f"t=5,v1={'0' * 64},v1={good}", WHSEC, now=5)


# ---------------------------------------------------------------- entitlements
def _record(status: str | None, period_end: datetime | None = NOW + timedelta(days=20)) -> SubscriptionRecord:
    return SubscriptionRecord(user_id="u", customer_id="cus_1", subscription_id="sub_1", status=status,
                              current_period_end=period_end, updated_at=NOW)


def test_a_site_that_does_not_bill_is_open():
    assert cloud_access(OFF, None, NOW)


@pytest.mark.parametrize(("status", "allowed"), [
    ("active", True), ("trialing", True), ("past_due", True), ("canceled", False), ("unpaid", False),
    ("incomplete", False), ("incomplete_expired", False), ("paused", False), (None, False),
])
def test_only_live_subscriptions_count(status, allowed):
    assert cloud_access(STRIPE_ON, _record(status), NOW) is allowed


def test_no_record_and_stale_periods_have_no_access():
    assert not cloud_access(STRIPE_ON, None, NOW)
    assert not cloud_access(STRIPE_ON, _record("active", NOW - timedelta(days=4)), NOW)
    assert cloud_access(STRIPE_ON, _record("active", NOW - timedelta(days=2)), NOW)


def test_period_end_is_read_from_the_subscription_or_its_item():
    old = parse_subscription({"id": "sub_1", "customer": "cus_1", "status": "active", "current_period_end": 1_800_000_000,
                              "items": {"data": [{"price": {"id": PRICE}}]}})
    new = parse_subscription({"id": "sub_1", "customer": {"id": "cus_1"}, "status": "active",
                              "items": {"data": [{"price": {"id": PRICE}, "current_period_end": 1_800_000_000}]},
                              "metadata": {"user_id": "u"}})
    assert old.current_period_end == new.current_period_end == datetime.fromtimestamp(1_800_000_000, UTC)
    assert (old.price_id, new.customer_id, new.user_id) == (PRICE, "cus_1", "u")


# ---------------------------------------------------------------- a fake Stripe
class FakeStripe:
    def __init__(self) -> None:
        self.customers: list[dict] = []
        self.checkouts: list[dict] = []
        self.subscriptions: dict[str, dict] = {}
        self.down = False
        self.calls: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.method} {request.url.path}")
        if self.down:
            raise httpx.ConnectError("down", request=request)
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        path = request.url.path
        if path == "/v1/customers":
            self.customers.append({**form, "idempotency": request.headers.get("idempotency-key")})
            return httpx.Response(200, json={"id": f"cus_{len(self.customers)}"})
        if path == "/v1/checkout/sessions":
            self.checkouts.append(form)
            return httpx.Response(200, json={"url": f"https://checkout.stripe.com/c/pay/cs_test_{len(self.checkouts)}"})
        if path == "/v1/billing_portal/sessions":
            return httpx.Response(200, json={"url": "https://billing.stripe.com/p/session/test"})
        if path.startswith("/v1/subscriptions/"):
            sub = self.subscriptions.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json=sub) if sub else httpx.Response(404, json={"error": {"type": "invalid"}})
        if path == f"/v1/prices/{PRICE}":
            return httpx.Response(200, json={"unit_amount": 1500, "currency": "usd", "recurring": {"interval": "month"}})
        return httpx.Response(404, json={"error": {"type": "invalid_request_error"}})

    def subscribe(self, sub_id: str, customer: str, status: str = "active") -> None:
        period_end = int((datetime.now(UTC) + timedelta(days=30)).timestamp())
        self.subscriptions[sub_id] = {"id": sub_id, "customer": customer, "status": status,
                                      "cancel_at_period_end": False,
                                      "items": {"data": [{"price": {"id": PRICE}, "current_period_end": period_end}]}}


def _event(event_type: str, obj: dict) -> dict:
    return {"id": f"evt_{uuid.uuid4().hex[:12]}", "type": event_type, "data": {"object": obj}}


def _post_event(client: TestClient, event: dict, secret: str = WHSEC) -> httpx.Response:
    body = json.dumps(event).encode()
    return client.post("/api/billing/webhook", content=body,
                       headers={"stripe-signature": sign(body, secret, int(time.time())),
                                "content-type": "application/json"})


class Person:
    def __init__(self, client: TestClient, name: str) -> None:
        self.client = client
        made = client.post("/api/auth/register", json={
            "name": name, "email": f"{name}.{uuid.uuid4().hex[:8]}@example.com", "password": "correct horse battery"})
        assert made.status_code == 201, made.text
        self.user_id = made.json()["user_id"]
        self.cookie = client.cookies.get(deps.SESSION_COOKIE)
        client.cookies.clear()
        self.token = self.call("POST", "/api/tokens", json={"name": "test computer"}).json()["token"]

    def call(self, method: str, url: str, **kw) -> httpx.Response:
        self.client.cookies.clear()
        self.client.cookies.set(deps.SESSION_COOKIE, self.cookie)
        try:
            return self.client.request(method, url, **kw)
        finally:
            self.client.cookies.clear()

    def bearer(self) -> dict[str, str]:
        return {"authorization": f"Bearer {self.token}"}


@pytest.fixture(scope="module")
def stripe() -> FakeStripe:
    return FakeStripe()


@pytest.fixture(scope="module")
def site(tmp_path_factory, stripe):
    root = tmp_path_factory.mktemp("billing")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", SECRET)
        mp.setattr(auth_api, "SESSION_SECRET", SECRET)
        mp.setattr("app.main.DATABASE", root / "site.db")
        mp.setattr(imports_api, "ARTIFACT_DIR", root / "artifacts")
        password_auth.SIGNUPS.clear()
        app = create_app(mode="library", billing=STRIPE_ON, stripe_transport=httpx.MockTransport(stripe.handler))
        with TestClient(app) as client:
            yield client


def _checkout_and_pay(person: Person, stripe: FakeStripe, sub_id: str) -> str:
    made = person.call("POST", "/api/billing/checkout")
    assert made.status_code == 200, made.text
    customer = f"cus_{len(stripe.customers)}"
    stripe.subscribe(sub_id, customer)
    done = _post_event(person.client, _event("checkout.session.completed",
                                             {"mode": "subscription", "subscription": sub_id, "customer": customer}))
    assert done.status_code == 200, done.text
    return customer


def test_signed_out_status_shows_the_price(site):
    status = site.get("/api/billing/status").json()
    assert status["enabled"] and status["test_mode"] and not status["signed_in"] and not status["cloud_access"]
    assert status["price"] == {"unit_amount": 1500, "currency": "usd", "interval": "month"}


def test_checkout_needs_sign_in(site):
    assert site.post("/api/billing/checkout").status_code == 401


def test_checkout_makes_one_customer_and_a_session(site, stripe):
    carol = Person(site, "carol")
    first = carol.call("POST", "/api/billing/checkout").json()
    again = carol.call("POST", "/api/billing/checkout").json()
    assert first["url"].startswith("https://checkout.stripe.com/")
    assert again["url"] != first["url"]
    mine = [c for c in stripe.customers if c["metadata[user_id]"] == carol.user_id]
    assert len(mine) == 1 and mine[0]["idempotency"] == f"customer-{carol.user_id}"
    session = stripe.checkouts[-1]
    assert session["mode"] == "subscription" and session["line_items[0][price]"] == PRICE
    assert session["client_reference_id"] == carol.user_id
    assert session["success_url"].endswith("/engine?billing=success")
    status = carol.call("GET", "/api/billing/status").json()
    assert status["signed_in"] and not status["cloud_access"] and status["can_manage"]


def test_unpaid_accounts_cannot_pull_or_share(site):
    dave = Person(site, "dave")
    assert site.get("/api/cloud/skills").status_code == 401
    refused = site.get("/api/cloud/skills", headers=dave.bearer())
    assert refused.status_code == 402 and "subscription" in refused.json()["detail"]
    assert site.get("/api/cloud/skills", headers={"authorization": "Bearer nope"}).status_code == 401
    shared = site.post("/api/imports", content=b"PK", headers={**dave.bearer(), "content-type": "application/zip"})
    assert shared.status_code == 402
    # Browsing stays free.
    assert site.get("/api/skills").status_code == 200


def test_a_paid_subscription_opens_the_cloud_and_ending_it_closes_it(site, stripe):
    erin = Person(site, "erin")
    customer = _checkout_and_pay(erin, stripe, "sub_erin")
    status = erin.call("GET", "/api/billing/status").json()
    assert status["cloud_access"] and status["status"] == "active" and status["current_period_end"]
    assert site.get("/api/cloud/skills", headers=erin.bearer()).status_code == 200
    assert erin.call("POST", "/api/billing/checkout").status_code == 409
    assert erin.call("POST", "/api/billing/portal").json()["url"].startswith("https://billing.stripe.com/")

    stripe.subscriptions["sub_erin"]["status"] = "canceled"
    assert _post_event(site, _event("customer.subscription.deleted", {"id": "sub_erin", "customer": customer})
                       ).status_code == 200
    assert not erin.call("GET", "/api/billing/status").json()["cloud_access"]
    assert site.get("/api/cloud/skills", headers=erin.bearer()).status_code == 402


def test_the_event_body_is_not_trusted_for_state(site, stripe):
    """A stale event claims active; Stripe says canceled; canceled is stored."""
    fay = Person(site, "fay")
    customer = _checkout_and_pay(fay, stripe, "sub_fay")
    stripe.subscriptions["sub_fay"]["status"] = "canceled"
    _post_event(site, _event("customer.subscription.updated", {"id": "sub_fay", "customer": customer, "status": "active"}))
    assert fay.call("GET", "/api/billing/status").json()["status"] == "canceled"


def test_bad_signatures_duplicates_and_strangers(site, stripe):
    gus = Person(site, "gus")
    customer = _checkout_and_pay(gus, stripe, "sub_gus")
    event = _event("customer.subscription.updated", {"id": "sub_gus", "customer": customer})
    assert _post_event(site, event, secret="whsec_wrong").status_code == 400
    assert _post_event(site, event).json() == {"received": True}
    before = len(stripe.calls)
    assert _post_event(site, event).json() == {"received": True, "duplicate": True}
    assert len(stripe.calls) == before
    stripe.subscribe("sub_stranger", "cus_not_ours")
    _post_event(site, _event("customer.subscription.created", {"id": "sub_stranger", "customer": "cus_not_ours"}))
    assert "GET /v1/subscriptions/sub_stranger" not in stripe.calls


def test_a_second_subscription_ending_keeps_the_live_one(site, stripe):
    hal = Person(site, "hal")
    customer = _checkout_and_pay(hal, stripe, "sub_hal_1")
    stripe.subscribe("sub_hal_2", customer, status="canceled")
    _post_event(site, _event("customer.subscription.deleted", {"id": "sub_hal_2", "customer": customer}))
    assert hal.call("GET", "/api/billing/status").json()["cloud_access"]


def test_stripe_down_means_retry_later(site, stripe):
    ivy = Person(site, "ivy")
    customer = _checkout_and_pay(ivy, stripe, "sub_ivy")
    event = _event("customer.subscription.updated", {"id": "sub_ivy", "customer": customer})
    stripe.subscriptions["sub_ivy"]["status"] = "past_due"
    stripe.down = True
    try:
        assert _post_event(site, event).status_code == 503
        assert ivy.call("POST", "/api/billing/portal").status_code == 502
    finally:
        stripe.down = False
    assert _post_event(site, event).json() == {"received": True}
    assert ivy.call("GET", "/api/billing/status").json()["status"] == "past_due"


def test_non_object_bodies_are_refused(site):
    body = b"[1, 2]"
    answer = site.post("/api/billing/webhook", content=body,
                       headers={"stripe-signature": sign(body, WHSEC, int(time.time()))})
    assert answer.status_code == 400


def test_a_failure_that_is_not_stripe_lets_the_retry_through(site, stripe):
    kim = Person(site, "kim")
    customer = _checkout_and_pay(kim, stripe, "sub_kim")
    stripe.subscriptions["sub_kim"]["status"] = "canceled"
    broken = dict(stripe.subscriptions["sub_kim"])
    stripe.subscriptions["sub_kim"] = {k: v for k, v in broken.items() if k != "id"}  # parse_subscription: KeyError
    event = _event("customer.subscription.deleted", {"id": "sub_kim", "customer": customer})
    with pytest.raises(KeyError):
        _post_event(site, event)
    stripe.subscriptions["sub_kim"] = broken
    assert _post_event(site, event).json() == {"received": True}
    assert kim.call("GET", "/api/billing/status").json()["status"] == "canceled"


def test_another_price_grants_nothing(site, stripe):
    lou = Person(site, "lou")
    lou.call("POST", "/api/billing/checkout")
    customer = f"cus_{len(stripe.customers)}"
    stripe.subscribe("sub_lou", customer)
    stripe.subscriptions["sub_lou"]["items"]["data"][0]["price"]["id"] = "price_some_other_product"
    _post_event(site, _event("customer.subscription.created", {"id": "sub_lou", "customer": customer}))
    assert not lou.call("GET", "/api/billing/status").json()["cloud_access"]


def test_a_failed_price_read_is_remembered_briefly():
    calls = []

    def down(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(500, json={"error": {"type": "api_error"}})

    client = StripeClient("sk_test_x", transport=httpx.MockTransport(down))
    for _ in range(3):
        with pytest.raises(StripeError):
            client.get_price(PRICE)
    assert calls == [f"/v1/prices/{PRICE}"]


def test_portal_needs_a_customer(site):
    assert Person(site, "jo").call("POST", "/api/billing/portal").status_code == 404


def test_a_site_that_does_not_bill(tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path / "free.db")
        with TestClient(create_app(mode="library", billing=OFF)) as free:
            assert free.get("/api/cloud/skills").status_code == 200
            # A revoked or foreign token must not block a feed that is free anyway.
            assert free.get("/api/cloud/skills", headers={"authorization": "Bearer revoked"}).status_code == 200
            assert free.get("/api/billing/status").json() == {
                "enabled": False, "test_mode": False, "signed_in": False, "cloud_access": True, "status": None,
                "current_period_end": None, "cancel_at_period_end": False, "can_manage": False, "price": None}
            assert free.post("/api/billing/webhook", content=b"{}").status_code == 404


def test_an_engine_has_no_billing_routes(tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path / "engine.db")
        with TestClient(create_app(mode="engine", billing=STRIPE_ON), base_url="http://localhost") as engine:
            assert engine.get("/api/billing/status").status_code == 404
            assert engine.get("/api/cloud/skills").status_code == 404


# ---------------------------------------------------------------- an engine pulling
def _library(routes: dict[str, httpx.Response]) -> httpx.Client:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return routes.get(request.url.path, httpx.Response(404, json={"detail": "Not Found"}))

    client = httpx.Client(base_url="https://library.test", transport=httpx.MockTransport(handler))
    client.seen = seen  # type: ignore[attr-defined]
    return client


def test_pull_says_why_a_paid_library_refuses(tmp_path):
    registry = Registry(tmp_path / "e.db")
    client = _library({"/api/cloud/skills": httpx.Response(402, json={"detail": "Subscribe first."})})
    with pytest.raises(LinkError) as refused:
        library_link.plan_pull(registry, client, "tok")
    assert (refused.value.status_code, refused.value.detail) == (402, "Subscribe first.")
    assert client.seen[0].headers["authorization"] == "Bearer tok"  # type: ignore[attr-defined]


def test_pull_from_an_older_library_uses_its_public_list(tmp_path):
    registry = Registry(tmp_path / "e.db")
    client = _library({"/api/skills": httpx.Response(200, json=[])})
    plan = library_link.plan_pull(registry, client, None)
    assert plan.found == () and [r.url.path for r in client.seen] == ["/api/cloud/skills", "/api/skills"]  # type: ignore[attr-defined]
    assert "authorization" not in client.seen[1].headers  # type: ignore[attr-defined]
