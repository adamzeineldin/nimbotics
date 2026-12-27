from __future__ import annotations

from dataclasses import replace

import pytest

from app.services.eval_stats import exact_paired_p, wilson_interval
from app.services.evaluation import Row, paired_with_families


@pytest.mark.parametrize("k, n, lo, hi", [(10, 20, 0.2993, 0.7007), (17, 20, 0.6396, 0.9476), (10, 10, 0.7225, 1.0)])
def test_wilson_reference_values(k, n, lo, hi):
    assert wilson_interval(k, n) == pytest.approx([lo, hi], abs=1e-4)


def test_wilson_extremes_and_invalid_input():
    assert wilson_interval(0, 0) is None
    assert wilson_interval(0, 5)[0] == 0.0 and wilson_interval(0, 5)[1] > 0.4  # 0/5 is not proof of 0 %
    with pytest.raises(ValueError):
        wilson_interval(3, 2)


def test_exact_paired_p_matches_hand_computed_binomials():
    assert exact_paired_p(0, 7) == pytest.approx(2 / 2**7)
    assert exact_paired_p(9, 1) == exact_paired_p(1, 9) == pytest.approx(2 * (1 + 10) / 2**10)
    assert exact_paired_p(3, 3) == pytest.approx(1.0)


def test_all_ties_are_untestable_not_p_equals_one():
    assert exact_paired_p(0, 0) is None
    with pytest.raises(ValueError):
        exact_paired_p(-1, 2)


def _pair(family: str, seed: int, variant_evals: int, baseline_evals: int) -> list[Row]:
    base = Row(variant="baseline_no_sharing", family=family, seed=seed, scene_id=f"{family}_s{seed}", applicable=True,
               success=True, selected="x", kinematic_evaluations=baseline_evals, physics_rollouts=1,
               rollouts_to_first_success=1, endpoint_error_m=0.001, collisions_in_rollouts=0, sim_steps=1,
               wall_time_s=0.1, api_calls=0, source_skill=None, source_strategy=None, note="")
    return [base, replace(base, variant="agentnet_offline", kinematic_evaluations=variant_evals)]


def test_family_breakdown_exposes_opposite_effects_hidden_by_pooling():
    rows = [r for s in range(8) for r in _pair("helped", s, 1, 5) + _pair("hurt", s, 5, 1)]
    pr = paired_with_families(rows, "agentnet_offline")
    assert pr["effort_p"] == pytest.approx(1.0)
    assert pr["by_family"]["helped"]["effort_p"] == pr["by_family"]["hurt"]["effort_p"] == pytest.approx(2 / 2**8)
    assert pr["by_family"]["helped"]["fewer_kinematic_evals"] == pr["by_family"]["hurt"]["more_kinematic_evals"] == 8
    assert pr["success_p"] is None and len(pr["per_scene"]) == 16
