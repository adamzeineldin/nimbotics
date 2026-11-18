"""`make export-training-data`: write logged reasoning calls as chat fine-tuning JSONL (DECISIONS.md D119).

Reads this computer's registry database only and writes local files; nothing is uploaded. Public examples only.
An installed engine keeps its log in ~/.nimbotics/nimbotics.db (pass it with --database).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

DEFAULT_OUT = "training-data.jsonl"


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="export-training-data", description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(DEFAULT_OUT), help=f"JSONL file (default {DEFAULT_OUT})")
    parser.add_argument("--database", help="registry SQLite file or Postgres URL (default: this checkout's)")
    parser.add_argument("--verified-only", action="store_true",
                        help="keep only examples whose run saved a simulation-verified skill the verifier did not refute")
    parser.add_argument("--include-offline", action="store_true",
                        help="also write offline-planner examples (labelled source=offline in the .meta.jsonl file)")
    parser.add_argument("--feature", help="only this feature: transfer_planner, scout, task_design or librarian")
    return parser.parse_args(argv)


def _database(value: str) -> str | Path:
    """A Postgres URL stays a string; anything else is a SQLite file path."""
    return value if "://" in value else Path(value).expanduser()


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    from app.config import DATABASE
    from app.services.registry import NewerDataError, Registry
    from app.services.training_log.export import ExportOptions, export, meta_path
    from app.services.training_log.store import TrainingLogStore

    try:
        registry = Registry(_database(args.database) if args.database else DATABASE)
    except NewerDataError as exc:
        print(exc, file=sys.stderr)
        return 2
    options = ExportOptions(verified_only=args.verified_only, include_offline=args.include_offline,
                            feature=args.feature)
    try:
        summary = export(TrainingLogStore(registry.engine), registry, args.out, options)
    except OSError as exc:
        print(f"Could not write {args.out}: {exc}", file=sys.stderr)
        return 1
    skipped = ", ".join(f"{n} {reason.replace('_', ' ')}" for reason, n in sorted(summary.skipped.items()))
    print(f"Wrote {summary.written} examples to {args.out} (sources and outcomes in {meta_path(args.out)}). "
          f"Skipped: {skipped or 'none'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
