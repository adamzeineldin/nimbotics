"""Daily caps kept in the Library's database, next to its registry (DECISIONS.md D119).

A count in memory starts again at zero whenever the server restarts, which on Cloud Run is after every quiet spell,
and each running copy keeps its own. One conditional UPDATE per take keeps the cap exact across copies.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, Integer, String, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class CountsBase(DeclarativeBase):
    pass


class DailyCountRow(CountsBase):
    __tablename__ = "daily_counts"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class DailyCounts:
    def __init__(self, engine: Engine) -> None:
        CountsBase.metadata.create_all(engine)
        self._session = sessionmaker(engine, expire_on_commit=False)

    def take(self, key: str, limit: int, day: date | None = None) -> bool:
        """Count one use of `key` today if fewer than `limit` were counted; False once the cap is reached."""
        if limit <= 0:
            return False
        day = day or datetime.now(UTC).date()
        if self._increment_below(key, limit, day):
            return True
        try:
            with self._session.begin() as s:
                s.add(DailyCountRow(key=key, day=day, count=1))
            return True
        except IntegrityError:
            # The row exists (it was full, or another copy made it a moment ago): try the counted update once more.
            return self._increment_below(key, limit, day)

    def _increment_below(self, key: str, limit: int, day: date) -> bool:
        with self._session.begin() as s:
            result = s.execute(
                update(DailyCountRow)
                .where(DailyCountRow.key == key, DailyCountRow.day == day, DailyCountRow.count < limit)
                .values(count=DailyCountRow.count + 1)
            )
            return result.rowcount == 1
