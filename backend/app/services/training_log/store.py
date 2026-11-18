"""Training examples in the registry's own database (SQLite file on an engine, Postgres on the Library).

Its own table and metadata, created next to the registry's on the same engine, like billing/store.py. Nothing here
ever leaves the machine: an engine's examples stay in its own SQLite file (D119).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, String, Text, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.models.training import TrainingExample

PAGE_SIZE = 500


class TrainingBase(DeclarativeBase):
    pass


class TrainingExampleRow(TrainingBase):
    __tablename__ = "training_examples"
    example_id: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    feature: Mapped[str] = mapped_column(String, index=True)
    kind: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String, index=True)
    fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    model_id: Mapped[str | None] = mapped_column(String, nullable=True)
    messages: Mapped[list] = mapped_column(JSON)
    tools: Mapped[list | None] = mapped_column(JSON, nullable=True)
    response_format: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    answer: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    latency_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    calls: Mapped[list] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    visibility: Mapped[str] = mapped_column(String, index=True, default="private")


def _aware(value: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything stored here is UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _example(row: TrainingExampleRow) -> TrainingExample:
    return TrainingExample(
        example_id=row.example_id, created_at=_aware(row.created_at), feature=row.feature, kind=row.kind,
        source=row.source, fallback=bool(row.fallback), model_id=row.model_id, messages=row.messages or [],
        tools=row.tools, response_format=row.response_format, answer=row.answer, latency_s=row.latency_s,
        calls=row.calls or [], error=row.error, run_id=row.run_id, owner_id=row.owner_id, visibility=row.visibility,
    )


class TrainingLogStore:
    def __init__(self, engine: Engine) -> None:
        TrainingBase.metadata.create_all(engine)
        self._session = sessionmaker(engine, expire_on_commit=False)

    def add(self, example: TrainingExample) -> TrainingExample:
        with self._session.begin() as s:
            s.add(TrainingExampleRow(**example.model_dump()))
        return example

    def get(self, example_id: str) -> TrainingExample | None:
        with self._session() as s:
            row = s.get(TrainingExampleRow, example_id)
            return _example(row) if row else None

    def iter_all(self, feature: str | None = None) -> Iterator[TrainingExample]:
        """Oldest first, a page at a time, so an export never holds the whole log in memory."""
        last: tuple[datetime, str] | None = None
        while True:
            stmt = select(TrainingExampleRow).order_by(TrainingExampleRow.created_at, TrainingExampleRow.example_id)
            if feature:
                stmt = stmt.where(TrainingExampleRow.feature == feature)
            if last is not None:
                stmt = stmt.where((TrainingExampleRow.created_at > last[0]) | (
                    (TrainingExampleRow.created_at == last[0]) & (TrainingExampleRow.example_id > last[1])))
            with self._session() as s:
                rows = list(s.scalars(stmt.limit(PAGE_SIZE)))
            if not rows:
                return
            yield from (_example(r) for r in rows)
            last = (rows[-1].created_at, rows[-1].example_id)

    def count(self) -> int:
        with self._session() as s:
            return int(s.scalar(select(func.count()).select_from(TrainingExampleRow)) or 0)
