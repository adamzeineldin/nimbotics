"""Deterministic offline planner: the source-experience prior, no model calls."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable

from app.services.reasoning.base import (
    ReasoningCall,
    ReasoningContext,
    RolloutFeedback,
    StrategyProposal,
    validate_ranking,
)
from app.services.reasoning.meta_muse import SYSTEM_PROMPT, propose_message, revise_message
from app.services.training_log import record as record_example
from app.services.training_log import wanted as log_wanted

log = logging.getLogger(__name__)


def _logged(proposal: StrategyProposal, kind: str, user: Callable[[], str], latency_s: float) -> StrategyProposal:
    """Keep the answer as a training example, under the messages Muse would have been sent for the same input.

    Labelled source=offline: no model was called (D119). Built only when the log is on; never fails the planner."""
    if not log_wanted():
        return proposal
    try:
        record_example(
            kind=kind, source="offline", model_id=None,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user()}],
            answer={"role": "assistant",
                    "content": json.dumps({"ranking": list(proposal.ranking), "rationale": proposal.rationale})},
            latency_s=latency_s, calls=[{"kind": c.kind, "summary": c.summary} for c in proposal.calls],
        )
    except Exception as exc:  # noqa: BLE001 - the training log never changes the planner's answer
        log.warning("Training example for offline %s not recorded: %s", kind, type(exc).__name__)
    return proposal


class OfflinePlanner:
    name = "offline_deterministic"
    model_id = None
    max_revisions = 2

    def propose_strategies(self, context: ReasoningContext) -> StrategyProposal:
        t0 = time.perf_counter()
        proposal = self._propose(context)
        return _logged(proposal, "propose", lambda: propose_message(context), time.perf_counter() - t0)

    def revise_strategy(
        self, context: ReasoningContext, tried: list[RolloutFeedback], current: tuple[str, ...]
    ) -> StrategyProposal:
        t0 = time.perf_counter()
        proposal = self._revise(context, tried, current)
        return _logged(proposal, "revise", lambda: revise_message(tried, current), time.perf_counter() - t0)

    def _propose(self, context: ReasoningContext) -> StrategyProposal:
        ranking, notes = validate_ranking(context.offline_order, context)
        return StrategyProposal(
            ranking=ranking,
            rationale="Source-experience prior: capsule strategy, same route class, source-verified "
            "alternatives, then source failures.",
            provider=self.name,
            model_id=None,
            calls=(ReasoningCall(kind="propose", summary="offline prior order (no model call)"),),
            notes=notes,
        )

    def _revise(
        self, context: ReasoningContext, tried: list[RolloutFeedback], current: tuple[str, ...]
    ) -> StrategyProposal:
        """After a physics failure, push untried candidates of the failed route classes to the end."""
        failed_classes = {
            context.candidate(t.candidate_id).route_class
            for t in tried
            if t.outcome != "verified" and context.candidate(t.candidate_id)
        }
        tried_ids = {t.candidate_id for t in tried}
        rest = [c for c in current if c not in tried_ids]
        keep = [c for c in rest if context.candidate(c).route_class not in failed_classes]
        demoted = [c for c in rest if context.candidate(c).route_class in failed_classes]
        ranking, notes = validate_ranking([*[t.candidate_id for t in tried], *keep, *demoted], context)
        return StrategyProposal(
            ranking=ranking,
            rationale=f"Demoted route classes that failed in physics: {sorted(failed_classes)}",
            provider=self.name,
            model_id=None,
            calls=(ReasoningCall(kind="revise", summary=f"demoted {len(demoted)} candidates"),),
            notes=notes,
        )
