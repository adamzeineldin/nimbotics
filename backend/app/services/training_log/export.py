"""Write training examples as JSONL in the chat fine-tuning format (D119).

Each line is {"messages": [...]} (plus "tools" when the call offered tools), ending in the assistant's answer. A
sidecar `<name>.meta.jsonl` holds, line for line, where each example came from and its joined outcome, so the
training file itself carries only what a trainer reads. Public examples only; there is no switch to include private
work. Real Muse calls only unless offline-planner examples are asked for.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from app.models.training import ExampleOutcome, TrainingExample
from app.services.registry import Registry
from app.services.training_log.outcomes import is_public, outcome_for
from app.services.training_log.store import TrainingLogStore

_ASSISTANT_KEYS = ("role", "content", "tool_calls")
_TOOL_KEYS = ("role", "tool_call_id", "content")


@dataclass(frozen=True)
class ExportOptions:
    verified_only: bool = False
    include_offline: bool = False
    feature: str | None = None


@dataclass
class ExportSummary:
    written: int = 0
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1


def chat_message(message: dict) -> dict:
    """Only the fields the chat format defines; provider extras (reasoning text, refusals) are dropped."""
    role = message.get("role")
    keys = _ASSISTANT_KEYS if role == "assistant" else _TOOL_KEYS if role == "tool" else ("role", "content")
    out = {k: message[k] for k in keys if message.get(k) is not None}
    if role == "assistant" and "content" not in out:
        out["content"] = None
    return out


def chat_line(example: TrainingExample) -> dict:
    if example.answer is None:
        raise ValueError(f"example {example.example_id} has no answer to train on")
    line: dict = {"messages": [chat_message(m) for m in [*example.messages, {**example.answer, "role": "assistant"}]]}
    if example.tools:
        line["tools"] = example.tools
    return line


def meta_line(example: TrainingExample, outcome: ExampleOutcome) -> dict:
    return {"example_id": example.example_id, "created_at": example.created_at.isoformat(),
            "feature": example.feature, "kind": example.kind, "source": example.source, "fallback": example.fallback,
            "model_id": example.model_id, "latency_s": example.latency_s, "run_id": example.run_id,
            "outcome": outcome.model_dump(mode="json")}


def _skip_reason(example: TrainingExample, outcome: ExampleOutcome, options: ExportOptions) -> str | None:
    if not is_public(example, outcome):
        return "not_public"
    if example.source == "offline" and not options.include_offline:
        return "offline"
    if example.answer is None or not example.messages:
        return "no_answer"
    if example.error is not None:
        return "failed_call"  # an answer the feature rejected (bad JSON, too many tool rounds) is no target
    if options.verified_only and not outcome.simulation_verified:
        return "not_simulation_verified"
    return None


def selected(examples: Iterable[TrainingExample], registry: Registry, options: ExportOptions,
             summary: ExportSummary) -> Iterable[tuple[TrainingExample, ExampleOutcome]]:
    for example in examples:
        outcome = outcome_for(example, registry)
        reason = _skip_reason(example, outcome, options)
        if reason:
            summary.skip(reason)
            continue
        yield example, outcome


def meta_path(out: Path) -> Path:
    return out.with_name(out.stem + ".meta.jsonl")


def export(store: TrainingLogStore, registry: Registry, out: Path, options: ExportOptions) -> ExportSummary:
    """Write both files whole or not at all (temporary files, then renamed into place)."""
    summary = ExportSummary()
    out.parent.mkdir(parents=True, exist_ok=True)
    data_fd, data_tmp = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    meta_fd, meta_tmp = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    try:
        with os.fdopen(data_fd, "w", encoding="utf-8") as data, os.fdopen(meta_fd, "w", encoding="utf-8") as meta:
            for example, outcome in selected(store.iter_all(options.feature), registry, options, summary):
                data.write(json.dumps(chat_line(example), ensure_ascii=False) + "\n")
                meta.write(json.dumps(meta_line(example, outcome), ensure_ascii=False) + "\n")
                summary.written += 1
        os.replace(data_tmp, out)
        os.replace(meta_tmp, meta_path(out))
    except BaseException:
        for tmp in (data_tmp, meta_tmp):
            Path(tmp).unlink(missing_ok=True)
        raise
    return summary
