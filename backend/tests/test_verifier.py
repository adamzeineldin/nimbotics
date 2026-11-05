"""The verifier (DECISIONS.md D108): real skills from real runs, re-run in physics, against honest and forged claims."""

from __future__ import annotations

import math
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.api import deps, verifications as verifications_api
from app.main import create_app
from app.models.run import RunRecord
from app.models.skill import ExperienceCapsule
from app.models.verification import Verification
from app.services.fleet import ensure_passports
from app.services.jobs import SimulationWorker, create_run, run_guarded
from app.services.registry import Registry, utcnow
from app.services.route_planner import route_waypoints
from app.services.skill_discovery import discover_skill
from app.services.skill_registry import publish_from_run
from app.services.task_families import known_scene
from app.services.task_scene import generate_task
from app.services.transfer import transfer_skill
from app.services.verifier import pending, verify_capsule, verify_pending
from tests import factories

KEY = "test-verifier-key"
SCENE_SEED = 42


@pytest.fixture(scope="module")
def worker():
    w = SimulationWorker()
    yield w
    w.shutdown()


@pytest.fixture(scope="module")
def honest(worker, tmp_path_factory) -> dict[str, ExperienceCapsule]:
    """Skills made by the same code an engine runs: a discovery, and an adaptation of it onto another body."""
    registry = Registry(tmp_path_factory.mktemp("verify") / "made.db")
    passports = {p.robot_id: p for p in worker.submit(ensure_passports, worker, registry).result()}
    run = create_run(registry, "discover", SCENE_SEED, "route_search_v1", source_robot_id="panda_01")
    final = worker.submit(run_guarded, registry, run.run_id,
                          lambda ctx: discover_skill(ctx, "panda_01", SCENE_SEED, passports["panda_01"])).result()
    assert final.status == "succeeded", final.error
    source = publish_from_run(registry, final.run_id)
    run = create_run(registry, "transfer", SCENE_SEED, "t", source_robot_id="panda_01", target_robot_id="ur5e_01",
                     skill_id=source.skill_id)
    final = worker.submit(run_guarded, registry, run.run_id, lambda ctx: transfer_skill(
        ctx, registry, source.skill_id, "ur5e_01", None, passports["ur5e_01"])).result()
    assert final.status == "succeeded", final.error
    return {"source": source, "adapted": publish_from_run(registry, final.run_id)}


def _verify(worker: SimulationWorker, capsule: ExperienceCapsule):
    return worker.submit(verify_capsule, capsule).result()


def _with_validation(capsule: ExperienceCapsule, **changes) -> ExperienceCapsule:
    return capsule.model_copy(update={"validation": capsule.validation.model_copy(update=changes)})


# ---------------------------------------------------------------- honest skills hold up
@pytest.mark.parametrize("which", ["source", "adapted"])
def test_an_honest_skill_is_verified_with_numbers_measured_here(worker, honest, which):
    capsule = honest[which]
    outcome = _verify(worker, capsule)
    assert outcome.status == "verified", outcome.reason
    assert outcome.measured["collisions"] == 0
    assert abs(outcome.measured["endpoint_error_m"] - capsule.validation.endpoint_error_m) < 1e-3
    assert outcome.measured["path_length_m"] > 0


def test_the_verdict_does_not_depend_on_who_says_what_about_the_skill(worker, honest):
    capsule = honest["source"].model_copy(update={"computed_on": "publisher_computer", "published_by": "someone"})
    assert _verify(worker, capsule).status == "verified"


# ---------------------------------------------------------------- made-up claims do not
@pytest.mark.parametrize("forge, why", [
    (lambda c: _with_validation(c, endpoint_error_m=c.validation.endpoint_error_m + 0.005), "endpoint"),
    (lambda c: _with_validation(c, simulated_seconds=c.validation.simulated_seconds / 2), "time"),
    (lambda c: _with_validation(c, min_clearance_m=c.validation.min_clearance_m + 0.02), "clearance"),
    (lambda c: _with_validation(c, endpoint_error_m=math.nan), "endpoint"),
    (lambda c: _with_validation(c, simulated_seconds=math.inf), "time"),
    (lambda c: c.model_copy(update={"executed_trace_task_frame": c.executed_trace_task_frame[:2]}), "path"),
    (lambda c: c.model_copy(update={"executed_trace_task_frame": []}), "path"),
    (lambda c: c.model_copy(update={"executed_trace_task_frame": [(p[0], p[1], p[2] + 0.05) for p in c.executed_trace_task_frame]}), "path"),
    (lambda c: c.model_copy(update={"executed_trace_task_frame": c.executed_trace_task_frame * 100}), "path"),
])
def test_a_made_up_number_is_refuted(worker, honest, forge, why):
    outcome = _verify(worker, forge(honest["source"]))
    assert outcome.status == "refuted"
    assert why in outcome.reason


def test_an_easier_layout_than_the_one_named_is_refuted(worker, honest):
    capsule = honest["source"]
    easier = capsule.task.model_copy(update={"obstacles": []})
    outcome = _verify(worker, capsule.model_copy(update={"task": easier}))
    assert outcome.status == "refuted" and "layout" in outcome.reason


def test_a_layout_that_is_not_the_one_its_seed_makes_is_refuted(worker, honest):
    capsule = honest["source"]
    other = generate_task(SCENE_SEED + 1, "wall_reach_v1")
    outcome = _verify(worker, capsule.model_copy(update={"task": other.model_copy(update={"seed": SCENE_SEED})}))
    assert outcome.status == "refuted" and "layout" in outcome.reason


def _nudged(point: tuple, by: float) -> tuple:
    return tuple(v + by for v in point)


def test_last_bit_differences_between_computers_are_not_an_accusation(worker, honest):
    """Measured for real: layouts generated on ARM and x86 differ in the last bits, while the physics agrees to 1e-16.
    Exact comparison here refuted 74 of 83 honest skills when they were re-run on x86."""
    capsule = honest["source"]
    tiny = 1e-13
    task = capsule.task.model_copy(update={
        "start": _nudged(capsule.task.start, tiny), "target": _nudged(capsule.task.target, tiny),
        "obstacles": [o.model_copy(update={"center": _nudged(o.center, tiny), "half_size": _nudged(o.half_size, tiny)})
                      for o in capsule.task.obstacles]})
    placement = capsule.placement.model_copy(update={"translation": _nudged(capsule.placement.translation, tiny)})
    outcome = _verify(worker, capsule.model_copy(update={"task": task, "placement": placement}))
    assert outcome.status == "verified", outcome.reason


@pytest.mark.parametrize("by", [0.01, math.nan])
def test_a_really_different_layout_or_placement_is_still_refuted(worker, honest, by):
    capsule = honest["source"]
    moved_task = capsule.task.model_copy(update={"target": _nudged(capsule.task.target, by)})
    assert _verify(worker, capsule.model_copy(update={"task": moved_task})).status == "refuted"
    placement = capsule.placement.model_copy(update={"translation": _nudged(capsule.placement.translation, by)})
    assert _verify(worker, capsule.model_copy(update={"placement": placement})).status == "refuted"


def test_a_layout_with_a_renamed_or_extra_obstacle_is_refuted(worker, honest):
    capsule = honest["source"]
    first = capsule.task.obstacles[0]
    extra = capsule.task.model_copy(update={"obstacles": [*capsule.task.obstacles, first]})
    assert _verify(worker, capsule.model_copy(update={"task": extra})).status == "refuted"
    renamed = capsule.task.model_copy(update={"obstacles": [first.model_copy(update={"name": "other"}), *capsule.task.obstacles[1:]]})
    assert _verify(worker, capsule.model_copy(update={"task": renamed})).status == "refuted"


def test_moving_the_robot_is_refuted(worker, honest):
    capsule = honest["source"]
    moved = capsule.placement.model_copy(update={"translation": (0.1, 0.0, 0.0)})
    outcome = _verify(worker, capsule.model_copy(update={"placement": moved}))
    assert outcome.status == "refuted" and "placed" in outcome.reason


def test_a_route_that_is_not_the_named_strategy_is_refuted(worker, honest):
    capsule = honest["source"]
    bent = [(p[0], p[1] + 0.02, p[2]) for p in capsule.waypoints_task_frame]
    outcome = _verify(worker, capsule.model_copy(update={"waypoints_task_frame": bent}))
    assert outcome.status == "refuted" and "route" in outcome.reason


def test_a_strategy_the_planner_never_makes_is_refuted(worker, honest):
    capsule = honest["source"]
    strategy = capsule.strategy.model_copy(update={"clearance_m": 0.5})
    waypoints = route_waypoints(capsule.task, strategy.route_class, 0.5)
    outcome = _verify(worker, capsule.model_copy(update={"strategy": strategy, "waypoints_task_frame": list(waypoints)}))
    assert outcome.status == "refuted" and "route" in outcome.reason


def test_a_route_that_really_collides_is_refuted_for_that_reason(worker, honest):
    """Everything is self-consistent, numbers included; only running it shows the wall is in the way."""
    capsule = honest["source"]
    strategy = capsule.strategy.model_copy(update={"route_class": "direct", "clearance_m": 0.0})
    waypoints = route_waypoints(capsule.task, "direct", 0.0)
    outcome = _verify(worker, capsule.model_copy(update={"strategy": strategy, "waypoints_task_frame": list(waypoints)}))
    assert outcome.status == "refuted" and ("contact" in outcome.reason or "collision" in outcome.reason.lower())


# ---------------------------------------------------------------- not comparable is not an accusation
@pytest.mark.parametrize("change, why", [
    (lambda c: c.model_copy(update={"source_robot_id": "up_strangers_arm_1"}), "uploaded"),
    (lambda c: c.model_copy(update={"source_model_hash": "another-version"}), "model"),
    (lambda c: c.model_copy(update={"environment": {**c.environment, "simulator": "MuJoCo 1.0.0"}}), "MuJoCo"),
    (lambda c: c.model_copy(update={"task": c.task.model_copy(update={"scene_id": "designed_abc_s3"})}), "task type"),
])
def test_what_cannot_be_compared_fairly_stays_inconclusive(worker, honest, change, why):
    outcome = _verify(worker, change(honest["source"]))
    assert outcome.status == "inconclusive"
    assert why in outcome.reason


def test_known_scene_is_strict_about_task_types():
    assert known_scene("wall_reach_v1_s42") and known_scene("shelf_v1_s1")
    assert not known_scene("designed_abc_s3") and not known_scene("wall_reach_v1") and not known_scene("x")


# ---------------------------------------------------------------- the Library takes verdicts
@pytest.fixture(scope="module")
def site(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("verify-site") / "site.db")
        mp.setattr(verifications_api, "VERIFIER_KEY", KEY)
        with TestClient(create_app(mode="library")) as c:
            yield c


def _shared(site: TestClient, skill_id: str | None = None, **changes) -> ExperienceCapsule:
    """A public skill and run from an engine, on the Library."""
    registry: Registry = site.app.state.registry
    sid = skill_id or f"skill_reach_over_{datetime.now(UTC).strftime('%f%H%M%S')}"
    rid = f"run_{sid}"
    registry.save_run(RunRecord(run_id=rid, run_type="discover", status="succeeded", source_robot_id="panda_01",
                                task_seed=7, planner="p", simulator="MuJoCo", created_at=utcnow(),
                                computed_on="publisher_computer", visibility="public", owner_id="email:owner"))
    return registry.save_skill(factories.capsule(sid).model_copy(update={
        "provenance": {"run_id": rid}, "computed_on": "publisher_computer", "visibility": "public",
        "owner_id": "email:owner", "published_by": "owner", **changes}))


def _verdict(capsule: ExperienceCapsule, status: str = "verified", reason: str = "held up") -> dict:
    return {"skill_id": capsule.skill_id, "status": status, "reason": reason, "simulator": "MuJoCo 3.17.0",
            "measured": {"endpoint_error_m": 0.0006, "collisions": 0}}


def _post(site: TestClient, body: dict, key: str | None = KEY):
    return site.post("/api/verifications", json=body, headers={"authorization": f"Bearer {key}"} if key else {})


def test_only_the_verifier_key_can_post_a_verdict(site):
    capsule = _shared(site)
    assert _post(site, _verdict(capsule), key=None).status_code == 401
    assert _post(site, _verdict(capsule), key="wrong").status_code == 401
    assert site.app.state.registry.get_skill(capsule.skill_id).verification is None


def test_verdicts_are_switched_off_without_a_key(site, monkeypatch):
    monkeypatch.setattr(verifications_api, "VERIFIER_KEY", None)
    assert _post(site, _verdict(_shared(site)), key="anything").status_code == 503
    assert _post(site, _verdict(_shared(site)), key="").status_code == 503


def test_a_verified_verdict_is_stored_on_the_skill_and_its_run_with_the_librarys_own_time(site):
    capsule = _shared(site)
    before = utcnow()
    done = _post(site, {**_verdict(capsule), "checked_at": "2000-01-01T00:00:00Z"})
    assert done.status_code == 201, done.text
    saved = site.get(f"/api/skills/{capsule.skill_id}").json()["capsule"]
    assert saved["verification"]["status"] == "verified" and saved["visibility"] == "public"
    assert datetime.fromisoformat(saved["verification"]["checked_at"]) >= before
    run = site.get(f"/api/runs/{capsule.provenance['run_id']}").json()
    assert run["verification"]["status"] == "verified"


def test_a_refuted_skill_leaves_the_public_library_and_cannot_return(site):
    capsule = _shared(site)
    registry: Registry = site.app.state.registry
    assert _post(site, _verdict(capsule, "refuted", "The endpoint error was 9.1 mm, not 0.6 mm.")).status_code == 201
    assert site.get(f"/api/skills/{capsule.skill_id}").status_code == 404
    assert site.get(f"/api/runs/{capsule.provenance['run_id']}").status_code == 404
    held = registry.get_skill(capsule.skill_id)
    assert held.visibility == "private" and held.published_by is None
    assert "9.1 mm" in held.verification.reason
    from app.services import sharing
    with pytest.raises(sharing.SharingError, match="did not hold up"):
        sharing.plan(registry, "skill", capsule.skill_id, "public", "email:owner")


def test_a_refutation_leaves_someone_elses_adapted_skill_in_place(site):
    parent = _shared(site)
    child = _shared(site, parent_skill_id=parent.skill_id, lineage=[parent.skill_id], owner_id="email:other")
    assert _post(site, _verdict(parent, "refuted")).status_code == 201
    assert site.get(f"/api/skills/{child.skill_id}").status_code == 200


def test_a_verdict_is_only_for_engine_work(site):
    registry: Registry = site.app.state.registry
    ours = registry.save_skill(factories.capsule(f"skill_reach_over_{datetime.now(UTC).strftime('%f%S')}a"))
    assert _post(site, _verdict(ours)).status_code == 409
    assert _post(site, {**_verdict(ours), "skill_id": "nope"}).status_code == 404


@pytest.mark.parametrize("field, value", [("status", "inconclusive"), ("status", "certainly"), ("reason", ""),
                                          ("reason", "x" * 1001), ("measured", {"a": "b"})])
def test_a_malformed_verdict_is_refused(site, field, value):
    capsule = _shared(site)
    assert _post(site, {**_verdict(capsule), field: value}).status_code == 422


def test_an_unverified_engine_skill_cannot_replace_but_a_verified_one_may_compete(site):
    """Verified by physics here, it earns the same standing as the Library's own: the improve rule decides."""
    from app.services import sharing
    registry: Registry = site.app.state.registry
    scene = f"wall_reach_v1_s{datetime.now(UTC).microsecond + 1000}"
    task = factories.capsule("x").task.model_copy(update={"scene_id": scene})
    registry.save_skill(factories.capsule(f"skill_rival_{scene}").model_copy(update={
        "task": task, "provenance": {"run_id": f"r_{scene}"},
        "validation": factories.capsule("x").validation.model_copy(update={"simulated_seconds": 99.0})}))
    ours = _shared(site, task=task, visibility="private", validation=factories.capsule("x").validation.model_copy(
        update={"simulated_seconds": 1.0}))
    with pytest.raises(sharing.SharingError, match="not re-run"):
        sharing.plan(registry, "skill", ours.skill_id, "public", "email:owner")
    assert _post(site, _verdict(ours)).status_code == 201
    assert sharing.plan(registry, "skill", ours.skill_id, "public", "email:owner").visibility == "public"


# ---------------------------------------------------------------- the queue
def test_the_queue_holds_only_engine_work_without_a_verdict_oldest_first():
    made = factories.capsule("skill_a", minute=1).model_copy(update={"computed_on": "publisher_computer"})
    older = factories.capsule("skill_b", minute=0).model_copy(update={"computed_on": "publisher_computer"})
    ours = factories.capsule("skill_c")
    done = made.model_copy(update={
        "skill_id": "skill_d", "verification": Verification(status="verified", reason="r", checked_at=utcnow(), simulator="s")})
    assert [c.skill_id for c in pending([made, ours, done, older])] == ["skill_b", "skill_a"]


class _FakeLibrary:
    """Records what the verifier would send; nothing is decided by this class."""

    base_url = "http://library.test"

    def __init__(self, skills: list[ExperienceCapsule], post_status: int = 201) -> None:
        self.skills, self.posts, self.post_status = skills, [], post_status

    def get(self, path: str, **_):
        import httpx
        assert path == "/api/skills"
        return httpx.Response(200, json=[s.model_dump(mode="json") for s in self.skills],
                              request=httpx.Request("GET", "http://library.test" + path))

    def post(self, path: str, json: dict, headers: dict, **_):
        import httpx
        self.posts.append((path, json, headers))
        return httpx.Response(self.post_status, json={}, request=httpx.Request("POST", "http://library.test" + path))


def test_verify_pending_posts_verdicts_but_not_inconclusive_ones(worker, honest):
    good = honest["source"].model_copy(update={"computed_on": "publisher_computer"})
    fake = _with_validation(honest["adapted"], simulated_seconds=0.01).model_copy(update={"computed_on": "publisher_computer"})
    unknown = good.model_copy(update={"skill_id": "skill_uploaded", "source_robot_id": "up_strangers_arm_1"})
    library = _FakeLibrary([good, fake, unknown])
    summary = verify_pending(library, KEY, worker, limit=10)
    assert (summary.verified, summary.refuted, summary.inconclusive, summary.failed) == (1, 1, 1, 0)
    sent = {p[1]["skill_id"]: p[1]["status"] for p in library.posts}
    assert sent == {good.skill_id: "verified", fake.skill_id: "refuted"}
    assert all(p[0] == "/api/verifications" and p[2]["authorization"] == f"Bearer {KEY}" for p in library.posts)


def test_verify_pending_respects_its_limit_and_reports_a_refused_post(worker, honest):
    good = honest["source"].model_copy(update={"computed_on": "publisher_computer"})
    library = _FakeLibrary([good, good.model_copy(update={"skill_id": "skill_other"})], post_status=500)
    summary = verify_pending(library, KEY, worker, limit=1)
    assert summary.failed == 1 and len(library.posts) == 1


def test_a_crash_on_one_skill_is_inconclusive_and_the_queue_goes_on(worker, honest, monkeypatch):
    good = honest["source"].model_copy(update={"computed_on": "publisher_computer"})
    broken = good.model_copy(update={"skill_id": "skill_broken"})
    real = verify_capsule

    def flaky(capsule):
        if capsule.skill_id == "skill_broken":
            raise RuntimeError("the model would not load")
        return real(capsule)

    monkeypatch.setattr("app.services.verifier.verify_capsule", flaky)
    library = _FakeLibrary([broken.model_copy(update={"created_at": datetime(2020, 1, 1, tzinfo=UTC)}), good])
    summary = verify_pending(library, KEY, worker, limit=10)
    assert summary.inconclusive == 1 and summary.verified == 1
    assert [p[1]["skill_id"] for p in library.posts] == [good.skill_id]


def test_the_verifier_command_needs_a_key(capsys, monkeypatch):
    from app import verifier_cli
    monkeypatch.delenv("NIMBOTICS_VERIFIER_KEY", raising=False)
    assert verifier_cli.main(["--library", "https://nimbotics.net"]) == 2
    assert "NIMBOTICS_VERIFIER_KEY" in capsys.readouterr().err
