"""Daily caps kept in the database (DECISIONS.md D119): on Cloud Run the server stops between visits, so a count kept
in memory would start again at zero after every quiet spell. The model-call cap protects MODEL_API_KEY's bill."""

from __future__ import annotations

import threading
from datetime import date

import pytest

from app.services.daily_counts import DailyCounts
from app.services.librarian import scout as scout_mod
from app.services.registry import Registry

DAY = date(2026, 11, 17)


@pytest.fixture
def counts(tmp_path) -> DailyCounts:
    return DailyCounts(Registry(tmp_path / "r.db").engine)


def test_takes_up_to_the_limit_then_refuses(counts):
    assert [counts.take("model_calls", 3, DAY) for _ in range(5)] == [True, True, True, False, False]


def test_each_day_and_each_key_counts_on_its_own(counts):
    assert counts.take("a", 1, DAY) and not counts.take("a", 1, DAY)
    assert counts.take("a", 1, date(2026, 11, 18))
    assert counts.take("b", 1, DAY)


def test_a_limit_of_zero_takes_nothing(counts):
    assert counts.take("a", 0, DAY) is False


def test_the_count_outlives_the_server(tmp_path):
    path = tmp_path / "r.db"
    assert DailyCounts(Registry(path).engine).take("model_calls", 1, DAY)
    # A new server process on the same database (Cloud Run after a cold start) sees the spent call.
    assert DailyCounts(Registry(path).engine).take("model_calls", 1, DAY) is False


def test_concurrent_takes_never_pass_the_limit(counts):
    results: list[bool] = []
    lock = threading.Lock()

    def take() -> None:
        ok = counts.take("model_calls", 5, DAY)
        with lock:
            results.append(ok)

    threads = [threading.Thread(target=take) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(True) == 5


def test_the_scout_budget_uses_the_database_when_given_one(tmp_path, monkeypatch):
    monkeypatch.setattr(scout_mod, "SCOUT_DAILY_MODEL_CALLS", 2)
    path = tmp_path / "r.db"
    previous = scout_mod.use_budget(DailyCounts(Registry(path).engine))
    try:
        assert scout_mod.reserve_model_call() and scout_mod.reserve_model_call()
        scout_mod._spent.clear()  # what a restart does to the in-memory count
        scout_mod.use_budget(DailyCounts(Registry(path).engine))
        assert scout_mod.reserve_model_call() is False
    finally:
        scout_mod.use_budget(previous)
