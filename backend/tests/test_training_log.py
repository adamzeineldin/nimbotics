"""Training-data log (D119): recording, outcome joining, privacy filtering and the JSONL export.

Muse is exercised only against a mocked HTTP transport (no network, no cost).
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.models.run import RunRecord
from app.models.verification import Verification
from app.services import training_log
from app.services.reasoning.meta_client import Conversation, MetaChatClient, MetaReasoningError
from app.services.reasoning.meta_muse import MetaMuseProvider
from app.services.reasoning.offline import OfflinePlanner
from app.services.registry import Registry
from app.services.sharing import apply_verdict
from app.services.training_log.export import ExportOptions, export, meta_path
from app.services.training_log.outcomes import is_public, outcome_for
from app.services.training_log.recorder import REDACTED, record, training_scope
from app.services.training_log.store import TrainingLogStore
from app.training_export_cli import main as export_main
from tests.factories import capsule
from tests.test_reasoning import IDS, Script, _completion, _context, _tool_call

API_KEY = "sk-test-secret-key-0123456789"
NOW = datetime(2026, 11, 17, tzinfo=UTC)


@pytest.fixture
def registry(tmp_path) -> Registry:
    return Registry(tmp_path / "registry.db")


@pytest.fixture
def store(registry):
    """The recorder pointed at a fresh registry; whatever it pointed at before is restored afterwards."""
    previous = training_log.current_store()
    s = TrainingLogStore(registry.engine)
    training_log.configure(s)
    yield s
    training_log.configure(previous)


def _client(script: Script) -> MetaChatClient:
    return MetaChatClient(API_KEY, "muse-spark-1.3", transport=httpx.MockTransport(script))


def _conversation(kind: str = "scout") -> Conversation:
    return Conversation(system="You plan.", user='{"goal": "stack a cube"}', tools=[], run_tool=lambda _n, _a: {},
                        submit_tool="", final_instruction="Answer with JSON.", schema_name="plan",
                        schema={"type": "object"}, kind=kind, max_rounds=0)


def _run(run_id: str, status: str = "succeeded", visibility: str = "public", **extra) -> RunRecord:
    return RunRecord(run_id=run_id, run_type="transfer", status=status, task_seed=7, planner="p", simulator="mujoco",
                     created_at=NOW, visibility=visibility, **extra)


def _skill_for(run_id: str, skill_id: str, visibility: str = "public"):
    c = capsule(skill_id)
    return c.model_copy(update={"provenance": {"run_id": run_id}, "visibility": visibility})


def _example(store, *, run_id: str | None = None, visibility: str = "public", source: str = "muse", answer=True):
    with training_scope(run_id=run_id, visibility=visibility):
        return record(kind="propose", source=source, model_id="muse-spark-1.3" if source == "muse" else None,
                      messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
                      answer={"role": "assistant", "content": '{"ranking": []}'} if answer else None)


# ---------------------------------------------------------------------------------------------------------- recording


def test_muse_call_is_recorded_with_exact_messages_answer_and_latency(store):
    answer = {"role": "assistant", "content": '{"task_family": "stack"}', "reasoning_content": "thinking"}
    script = Script([httpx.Response(200, json=_completion(answer))])
    with training_scope(feature="scout", owner_id="u1", visibility="private"):
        _client(script).converse(_conversation())
    [example] = list(store.iter_all())
    sent = script.bodies()[0]
    assert example.feature == "scout" and example.kind == "scout" and example.source == "muse"
    assert example.model_id == "muse-spark-1.3" and example.fallback is False
    assert example.messages == sent["messages"] and example.response_format == sent["response_format"]
    assert example.answer == answer and example.error is None
    assert example.latency_s is not None and example.latency_s >= 0
    assert example.calls[0]["prompt_tokens"] == 100
    assert example.owner_id == "u1" and example.visibility == "private" and example.run_id is None


def test_tool_rounds_keep_the_whole_exchange(store):
    script = Script([
        httpx.Response(200, json=_completion(_tool_call("check_candidate", {"candidate_id": "over@0.08"}))),
        httpx.Response(200, json=_completion(_tool_call(
            "submit_ranking", {"ranking": ["over@0.12"], "rationale": "wider"}, "c2"))),
    ])
    MetaMuseProvider(API_KEY, "muse-spark-1.3", transport=httpx.MockTransport(script)).propose_strategies(_context())
    [example] = list(store.iter_all())
    assert example.feature == "transfer_planner" and example.kind == "propose"
    assert example.messages == script.bodies()[-1]["messages"]
    assert [m["role"] for m in example.messages] == ["system", "user", "assistant", "tool"]
    assert example.tools and example.answer["tool_calls"][0]["function"]["name"] == "submit_ranking"
    assert len(example.calls) == 2


def test_failed_muse_call_is_recorded_with_its_error(store):
    script = Script([httpx.Response(503, text="down")])
    with pytest.raises(MetaReasoningError):
        _client(script).converse(_conversation("design"))
    [example] = list(store.iter_all())
    assert example.feature == "task_design" and example.answer is None and "503" in example.error
    assert example.messages == script.bodies()[0]["messages"]


def test_the_api_key_and_other_secrets_are_never_stored(store, monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", API_KEY)
    monkeypatch.setenv("NIMBOTICS_S3_SECRET_ACCESS_KEY", "s3-secret-value-abcdef")
    leaky = Conversation(system=f"key {API_KEY}", user="also s3-secret-value-abcdef and Bearer abc.def-123",
                         tools=[], run_tool=lambda _n, _a: {}, submit_tool="", final_instruction="JSON",
                         schema_name="p", schema={"type": "object"}, kind="scout", max_rounds=0)
    script = Script([httpx.Response(200, json=_completion({"role": "assistant", "content": f"{{\"k\": \"{API_KEY}\"}}"}))])
    _client(script).converse(leaky)
    assert script.requests[0].headers["authorization"] == f"Bearer {API_KEY}"  # sent to Meta, never stored
    [example] = list(store.iter_all())
    stored = json.dumps(example.model_dump(mode="json"))
    assert API_KEY not in stored and "s3-secret-value-abcdef" not in stored and "abc.def-123" not in stored
    assert REDACTED in stored


def test_offline_planner_is_recorded_as_offline_with_the_muse_prompt(store):
    proposal = OfflinePlanner().propose_strategies(_context())
    [example] = list(store.iter_all())
    assert example.source == "offline" and example.model_id is None and example.feature == "transfer_planner"
    assert example.messages[0]["role"] == "system" and json.loads(example.messages[1]["content"])["candidates"]
    assert json.loads(example.answer["content"])["ranking"] == list(proposal.ranking)


def test_fallback_offline_answer_is_flagged(store):
    from app.services.imagination import _propose

    failing = MetaMuseProvider(API_KEY, "muse-spark-1.3",
                               transport=httpx.MockTransport(lambda r: httpx.Response(500, text="no")))
    with training_scope(run_id="run_x", visibility="public"):
        _propose(failing, _context())
    muse, offline = sorted(store.iter_all(), key=lambda e: e.source)
    assert muse.source == "muse" and muse.error and muse.fallback is False
    assert offline.source == "offline" and offline.fallback is True
    assert muse.run_id == offline.run_id == "run_x"


@pytest.mark.parametrize("value", ["off", "OFF", "0", "false", "no"])
def test_log_can_be_turned_off(store, monkeypatch, value):
    monkeypatch.setenv(training_log.TRAINING_LOG_ENV, value)
    script = Script([httpx.Response(200, json=_completion({"role": "assistant", "content": "{}"}))])
    _client(script).converse(_conversation())
    OfflinePlanner().propose_strategies(_context())
    assert store.count() == 0 and not training_log.enabled()


def test_unconfigured_log_records_nothing():
    previous = training_log.current_store()
    training_log.configure(None)
    try:
        assert _example(None) is None
    finally:
        training_log.configure(previous)


def test_a_broken_store_never_breaks_the_caller(store, monkeypatch):
    def boom(_example):
        raise RuntimeError("disk full")

    monkeypatch.setattr(store, "add", boom)
    script = Script([httpx.Response(200, json=_completion({"role": "assistant", "content": '{"a": 1}'}))])
    answer, _ = _client(script).converse(_conversation())
    assert answer == {"a": 1}


def test_unscoped_calls_count_as_private(store):
    OfflinePlanner().propose_strategies(_context())
    [example] = list(store.iter_all())
    assert example.visibility == "private"


def test_failed_tool_round_keeps_messages_as_sent(store):
    """The answer that broke the call is stored once, as the answer, not also inside the messages."""
    bad = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "check_candidate", "arguments": "not json"}}]}
    script = Script([httpx.Response(200, json=_completion(bad))])
    with pytest.raises(MetaReasoningError):
        MetaMuseProvider(API_KEY, "muse-spark-1.3", transport=httpx.MockTransport(script)).propose_strategies(
            _context())
    [example] = list(store.iter_all())
    assert example.messages == script.bodies()[0]["messages"] and example.answer == bad and example.error


def test_offline_planner_skips_the_log_when_off_and_survives_a_broken_prompt(store, monkeypatch):
    def broken(*_a):
        raise TypeError("cannot serialize")

    monkeypatch.setattr("app.services.reasoning.offline.propose_message", broken)
    proposal = OfflinePlanner().propose_strategies(_context())  # log on: the prompt fails, the planner does not
    assert proposal.ranking and store.count() == 0
    monkeypatch.setenv(training_log.TRAINING_LOG_ENV, "off")
    called = []
    monkeypatch.setattr("app.services.reasoning.offline.propose_message", lambda c: called.append(c) or "{}")
    OfflinePlanner().propose_strategies(_context())
    assert called == [] and store.count() == 0  # log off: the prompt is not even built


# ------------------------------------------------------------------------------------------------------ outcomes


def test_example_without_a_run_has_no_stored_outcome(store, registry):
    outcome = outcome_for(_example(store), registry)
    assert outcome.status == "no_stored_outcome" and outcome.run is None and outcome.simulation_verified is False


def test_example_whose_run_is_missing_says_so(store, registry):
    outcome = outcome_for(_example(store, run_id="run_gone"), registry)
    assert outcome.status == "no_stored_outcome" and not outcome.simulation_verified


def test_running_run_is_pending(store, registry):
    registry.save_run(_run("run_live", status="simulating"))
    outcome = outcome_for(_example(store, run_id="run_live"), registry)
    assert outcome.status == "pending" and not outcome.simulation_verified


def test_failed_run_outcome_keeps_error_and_collisions(store, registry):
    registry.save_run(_run("run_bad", status="failed", endpoint_error_m=0.04, collision_count=3, error="hit"))
    outcome = outcome_for(_example(store, run_id="run_bad"), registry)
    assert outcome.status == "stored" and outcome.run.succeeded is False
    assert outcome.run.endpoint_error_m == 0.04 and outcome.run.collision_count == 3 and outcome.run.error == "hit"
    assert outcome.skill is None and outcome.simulation_verified is False


def test_succeeded_run_with_validated_skill_is_simulation_verified(store, registry):
    registry.save_run(_run("run_ok", endpoint_error_m=0.0006, collision_count=0))
    registry.save_skill(_skill_for("run_ok", "sk_ok"))
    outcome = outcome_for(_example(store, run_id="run_ok"), registry)
    assert outcome.run.succeeded and outcome.skill.validated_in_sim and outcome.skill.verifier_status is None
    assert outcome.simulation_verified is True


def test_succeeded_run_without_a_saved_skill_is_not_called_verified(store, registry):
    registry.save_run(_run("run_unsaved"))
    outcome = outcome_for(_example(store, run_id="run_unsaved"), registry)
    assert outcome.status == "stored" and outcome.skill is None and outcome.simulation_verified is False


def test_verifier_verdicts_join_later(store, registry):
    registry.save_run(_run("run_v"))
    registry.save_skill(_skill_for("run_v", "sk_v"))
    registry.save_run(_run("run_r"))
    registry.save_skill(_skill_for("run_r", "sk_r"))
    good, bad = _example(store, run_id="run_v"), _example(store, run_id="run_r")
    for skill_id, status in (("sk_v", "verified"), ("sk_r", "refuted")):
        apply_verdict(registry, registry.get_skill(skill_id),
                      Verification(status=status, reason="re-run", checked_at=NOW, simulator="mujoco"))
    verified, refuted = outcome_for(good, registry), outcome_for(bad, registry)
    assert verified.skill.verifier_status == "verified" and verified.simulation_verified is True
    assert refuted.skill.verifier_status == "refuted" and refuted.simulation_verified is False
    assert is_public(bad, refuted) is False  # a refuted skill leaves the public Library, and so does its example


# ------------------------------------------------------------------------------------------------------- privacy


def test_private_examples_are_never_public(store, registry):
    registry.save_run(_run("run_p", visibility="private"))
    private_call = _example(store, visibility="private")
    public_call_private_run = _example(store, run_id="run_p", visibility="public")
    assert not is_public(private_call, outcome_for(private_call, registry))
    assert not is_public(public_call_private_run, outcome_for(public_call_private_run, registry))


def test_hiding_a_run_or_skill_later_hides_the_example(store, registry):
    registry.save_run(_run("run_h"))
    registry.save_skill(_skill_for("run_h", "sk_h"))
    example = _example(store, run_id="run_h")
    assert is_public(example, outcome_for(example, registry))
    registry.set_skill_visibility("sk_h", "private")
    assert not is_public(example, outcome_for(example, registry))


# -------------------------------------------------------------------------------------------------------- export


def _read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def _seed_for_export(store, registry):
    registry.save_run(_run("run_ok"))
    registry.save_skill(_skill_for("run_ok", "sk_ok"))
    registry.save_run(_run("run_bad", status="failed", collision_count=2))
    registry.save_run(_run("run_mine", visibility="private"))
    return {
        "verified": _example(store, run_id="run_ok"),
        "failed": _example(store, run_id="run_bad"),
        "no_run": _example(store),
        "private": _example(store, visibility="private"),
        "private_run": _example(store, run_id="run_mine"),
        "offline": _example(store, run_id="run_ok", source="offline"),
        "no_answer": _example(store, run_id="run_ok", answer=False),
        "failed_call": _failed_example(store, run_id="run_ok"),
    }


def _failed_example(store, run_id: str):
    with training_scope(run_id=run_id, visibility="public"):
        return record(kind="propose", source="muse", model_id="muse-spark-1.3",
                      messages=[{"role": "user", "content": "u"}],
                      answer={"role": "assistant", "content": "not json"}, error="answer is not JSON")


def test_export_writes_chat_jsonl_public_muse_only_by_default(store, registry, tmp_path):
    made = _seed_for_export(store, registry)
    out = tmp_path / "out" / "train.jsonl"
    summary = export(store, registry, out, ExportOptions())
    lines, meta = _read(out), _read(meta_path(out))
    assert summary.written == len(lines) == len(meta) == 3
    assert {m["example_id"] for m in meta} == {made[k].example_id for k in ("verified", "failed", "no_run")}
    assert summary.skipped == {"not_public": 2, "offline": 1, "no_answer": 1, "failed_call": 1}
    for line in lines:
        assert set(line) == {"messages"}
        assert [m["role"] for m in line["messages"]] == ["system", "user", "assistant"]
    no_run = next(m for m in meta if m["example_id"] == made["no_run"].example_id)
    assert no_run["outcome"]["status"] == "no_stored_outcome" and no_run["outcome"]["simulation_verified"] is False
    failed = next(m for m in meta if m["example_id"] == made["failed"].example_id)
    assert failed["outcome"]["run"]["collision_count"] == 2 and failed["source"] == "muse"


def test_export_verified_only_and_include_offline(store, registry, tmp_path):
    made = _seed_for_export(store, registry)
    out = tmp_path / "verified.jsonl"
    summary = export(store, registry, out, ExportOptions(verified_only=True, include_offline=True))
    meta = _read(meta_path(out))
    assert {m["example_id"] for m in meta} == {made["verified"].example_id, made["offline"].example_id}
    assert all(m["outcome"]["simulation_verified"] for m in meta)
    assert {m["source"] for m in meta} == {"muse", "offline"}
    assert summary.skipped["not_simulation_verified"] == 2


def test_export_drops_provider_extras_and_keeps_tools(store, registry, tmp_path):
    script = Script([httpx.Response(200, json=_completion(_tool_call(
        "submit_ranking", {"ranking": list(IDS), "rationale": "r"})))])
    with training_scope(visibility="public"):
        MetaMuseProvider(API_KEY, "muse-spark-1.3", transport=httpx.MockTransport(script)).propose_strategies(
            _context())
    out = tmp_path / "t.jsonl"
    export(store, registry, out, ExportOptions())
    [line] = _read(out)
    assert line["tools"] and line["messages"][-1]["tool_calls"][0]["function"]["name"] == "submit_ranking"
    assert all(set(m) <= {"role", "content", "tool_calls", "tool_call_id"} for m in line["messages"])


def test_export_cli_writes_files(store, registry, tmp_path, capsys):
    _seed_for_export(store, registry)
    out = tmp_path / "cli.jsonl"
    db = str(registry.engine.url.database)
    assert export_main(["--out", str(out), "--database", db, "--verified-only"]) == 0
    assert len(_read(out)) == 1 and meta_path(out).exists()
    assert "Wrote 1 examples" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------- through the real API


def _wait(client, run_id, timeout=120.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.2)
    raise TimeoutError(run_id)


def test_transfer_run_examples_join_to_the_run(monkeypatch):
    from app.main import create_app

    def scripted(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_completion(_tool_call(
            "submit_ranking", {"ranking": ["over@0.12", "over@0.08"], "rationale": "prefer wider clearance"})))

    monkeypatch.setattr("app.api.transfers.meta_available", lambda: True)
    monkeypatch.setattr("app.services.transfer.get_provider", lambda mode: MetaMuseProvider(
        API_KEY, "muse-spark-1.3", transport=httpx.MockTransport(scripted)))
    with TestClient(create_app()) as client:
        store = training_log.current_store()
        found = client.post("/api/runs/discover", json={"robot_id": "panda_01", "scene_seed": 7})
        source = client.post("/api/skills", json={"run_id": _wait(client, found.json()["run_id"])["run_id"]}).json()
        r = client.post("/api/transfers", json={"source_skill_id": source["skill_id"], "reasoning_mode": "meta"})
        run = _wait(client, r.json()["run_id"])
        client.post("/api/skills", json={"run_id": run["run_id"]})
        registry = client.app.state.registry
        examples = [e for e in store.iter_all() if e.run_id == run["run_id"]]
        assert examples and all(e.source == "muse" and e.feature == "transfer_planner" for e in examples)
        assert all(e.visibility == run["visibility"] for e in examples)
        outcome = outcome_for(examples[0], registry)
        assert outcome.status == "stored" and outcome.run.run_id == run["run_id"]
        assert outcome.simulation_verified is (run["status"] == "succeeded")
