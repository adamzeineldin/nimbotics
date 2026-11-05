"""`make verify`: re-run public skills that engines shared, and tell the Library what held up (DECISIONS.md D108).

Runs on any computer with the robot models. It reads only public data, stores nothing, and needs the Library's
NIMBOTICS_VERIFIER_KEY in the environment to post verdicts.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence

import httpx

from app.engine_cli import HOSTED_ONLY

DEFAULT_LIMIT = 20
DEFAULT_LIBRARY = "https://nimbotics.net"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verify", description=__doc__.splitlines()[0])
    parser.add_argument("--library", default=os.environ.get("NIMBOTICS_LIBRARY_URL") or DEFAULT_LIBRARY)
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"skills per run (default {DEFAULT_LIMIT})")
    args = parser.parse_args(argv)
    key = os.environ.get("NIMBOTICS_VERIFIER_KEY")
    if not key:
        print("Set NIMBOTICS_VERIFIER_KEY to the Library's verifier key.", file=sys.stderr)
        return 2
    # Must happen before `app` settings load: a verifier never touches the hosted database, bucket or sign-in.
    os.environ.update({name: "" for name in HOSTED_ONLY})
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    from app.services.jobs import SimulationWorker
    from app.services.library_link import new_client
    from app.services.verifier import verify_pending

    try:
        client = new_client(args.library)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    worker = SimulationWorker()
    try:
        summary = verify_pending(client, key, worker, args.limit)
    except httpx.HTTPError as exc:
        print(f"Could not reach the Library at {args.library}: {exc}", file=sys.stderr)
        return 1
    finally:
        worker.shutdown()
        client.close()
    print(f"Verified {summary.verified}, refuted {summary.refuted}, inconclusive {summary.inconclusive}, "
          f"failed to post {summary.failed}.")
    return 1 if summary.failed else 0


if __name__ == "__main__":
    sys.exit(main())
