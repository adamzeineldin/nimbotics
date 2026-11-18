"""Record each reasoning-provider call as one training example (D119).

Callers say who asked and whose work it is with `training_scope(...)`; the Meta client and the offline planner call
`record(...)`. Recording never breaks the feature that asked: any failure here is logged and dropped. Set
NIMBOTICS_TRAINING_LOG=off to record nothing. Secrets are scrubbed before anything is stored, and nothing is uploaded.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from app.models.sharing import Visibility
from app.models.training import ExampleSource, TrainingExample
from app.services.training_log.store import TrainingLogStore

log = logging.getLogger(__name__)

TRAINING_LOG_ENV = "NIMBOTICS_TRAINING_LOG"
OFF_VALUES = frozenset({"off", "0", "false", "no"})
# One example's messages and answer, serialized. Larger ones keep their metadata but not their text.
MAX_EXAMPLE_CHARS = 1_000_000
REDACTED = "[redacted]"
# Environment variables whose values never reach the log, wherever they appear in a message.
_SECRET_NAME = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|DATABASE_URL)", re.IGNORECASE)
_MIN_SECRET_LEN = 8
_BEARER = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+")

FEATURE_BY_KIND: dict[str, str] = {
    "propose": "transfer_planner", "revise": "transfer_planner", "scout": "scout", "design": "task_design",
    "organize": "librarian",
}


@dataclass(frozen=True)
class Scope:
    """Who asked and whose work the call is about. Unknown work counts as private, so it is never exported."""

    feature: str | None = None
    run_id: str | None = None
    owner_id: str | None = None
    visibility: Visibility = "private"
    fallback: bool = False


_scope: ContextVar[Scope] = ContextVar("training_scope", default=Scope())
_store: TrainingLogStore | None = None


def enabled() -> bool:
    return os.environ.get(TRAINING_LOG_ENV, "on").strip().lower() not in OFF_VALUES


def wanted() -> bool:
    """True when a record() call would store something: worth building an example for."""
    return _store is not None and enabled()


def configure(store: TrainingLogStore | None) -> None:
    """Point the recorder at the registry's database (app startup), or None to stop recording."""
    global _store
    _store = store


def current_store() -> TrainingLogStore | None:
    return _store


@contextmanager
def training_scope(**fields: Any) -> Iterator[Scope]:
    """Nested scopes add to the outer one: `training_scope(fallback=True)` inside a run keeps the run id."""
    scope = replace(_scope.get(), **fields)
    token = _scope.set(scope)
    try:
        yield scope
    finally:
        _scope.reset(token)


def _secret_values(extra: Sequence[str | None]) -> list[str]:
    from_env = [v for k, v in os.environ.items() if _SECRET_NAME.search(k)]
    values = {v for v in (*from_env, *extra) if v and len(v) >= _MIN_SECRET_LEN}
    return sorted(values, key=len, reverse=True)


def redact(value: Any, secrets: Sequence[str]) -> Any:
    """A copy with every secret value and bearer token replaced; the input is not changed."""
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, REDACTED)
        return _BEARER.sub(f"Bearer {REDACTED}", value)
    if isinstance(value, dict):
        return {k: redact(v, secrets) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact(v, secrets) for v in value]
    return value


def record(
    *, kind: str, source: ExampleSource, model_id: str | None, messages: Sequence[dict],
    tools: Sequence[dict] | None = None, response_format: dict | None = None, answer: dict | None = None,
    latency_s: float | None = None, calls: Sequence[dict] = (), error: str | None = None,
    secrets: Sequence[str | None] = (),
) -> TrainingExample | None:
    """Store one example; None when the log is off, not configured, or the write failed."""
    store = _store
    if store is None or not enabled():
        return None
    try:
        return store.add(_build(kind, source, model_id, messages, tools, response_format, answer, latency_s,
                                calls, error, _secret_values(secrets)))
    except Exception as exc:  # noqa: BLE001 - the log must never break the feature that asked
        log.warning("Training example for %s not recorded: %s", kind, type(exc).__name__)
        return None


def _build(kind, source, model_id, messages, tools, response_format, answer, latency_s, calls, error,
           secrets) -> TrainingExample:  # noqa: ANN001 - private helper; types are on record()
    scope = _scope.get()
    body = redact({"messages": list(messages), "tools": list(tools) if tools else None,
                   "response_format": response_format, "answer": answer}, secrets)
    size = len(json.dumps(body, default=str))
    if size > MAX_EXAMPLE_CHARS:
        body = {"messages": [], "tools": None, "response_format": None, "answer": None}
        error = f"example too large to keep ({size} characters); {error or 'no error'}"
    return TrainingExample(
        example_id=uuid.uuid4().hex, created_at=datetime.now(UTC),
        feature=scope.feature or FEATURE_BY_KIND.get(kind, kind), kind=kind, source=source,
        fallback=scope.fallback, model_id=model_id, messages=body["messages"], tools=body["tools"],
        response_format=body["response_format"], answer=body["answer"], latency_s=latency_s,
        calls=redact(list(calls), secrets), error=redact(error, secrets) if error else None,
        run_id=scope.run_id, owner_id=scope.owner_id, visibility=scope.visibility,
    )
