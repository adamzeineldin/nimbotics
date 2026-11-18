"""Join a training example to what happened next, from stored records only (D119).

The run the call fed (status, endpoint error, collisions) and the skill it saved, with the verifier's later verdict.
A missing record is reported as missing; no outcome is ever inferred.
"""

from __future__ import annotations

from app.models.run import TERMINAL_STATUSES, RunRecord
from app.models.skill import ExperienceCapsule
from app.models.training import ExampleOutcome, RunOutcome, SkillOutcome, TrainingExample
from app.services.registry import Registry

NO_OUTCOME = ExampleOutcome(status="no_stored_outcome")


def _run_outcome(run: RunRecord) -> RunOutcome:
    return RunOutcome(run_id=run.run_id, run_type=run.run_type, status=run.status,
                      succeeded=run.status == "succeeded", endpoint_error_m=run.endpoint_error_m,
                      collision_count=run.collision_count, error=run.error, visibility=run.visibility)


def _skill_outcome(skill: ExperienceCapsule) -> SkillOutcome:
    verdict = skill.verification
    return SkillOutcome(skill_id=skill.skill_id, validated_in_sim=skill.validation.success,
                        verifier_status=verdict.status if verdict else None,
                        verifier_reason=verdict.reason if verdict else None, visibility=skill.visibility)


def outcome_for(example: TrainingExample, registry: Registry) -> ExampleOutcome:
    if example.run_id is None:
        return NO_OUTCOME
    run = registry.get_run(example.run_id)
    if run is None:
        return NO_OUTCOME
    if run.status not in TERMINAL_STATUSES:
        return ExampleOutcome(status="pending", run=_run_outcome(run))
    capsule = registry.get_skill_by_run(run.run_id)
    skill = _skill_outcome(capsule) if capsule else None
    verified = bool(run.status == "succeeded" and skill and skill.validated_in_sim
                    and skill.verifier_status != "refuted")
    return ExampleOutcome(status="stored", run=_run_outcome(run), skill=skill, simulation_verified=verified)


def is_public(example: TrainingExample, outcome: ExampleOutcome) -> bool:
    """Public when recorded so and when the run and skill it fed are public now (an owner may have hidden them).

    A call whose run is gone (deleted by its owner) is not public either."""
    if example.run_id is not None and outcome.run is None:
        return False
    return example.visibility == "public" and all(
        part is None or part.visibility == "public" for part in (outcome.run, outcome.skill))
