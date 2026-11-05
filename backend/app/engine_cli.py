"""`nimbotics-engine`: run the simulation engine on this computer for the hosted site (DECISIONS.md D104).

The engine listens on 127.0.0.1 only and keeps its runs, files and robots under NIMBOTICS_HOME (~/.nimbotics).
It never uses the hosted Library's database, bucket or sign-in keys, even if a .env file names them.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

ENGINE_HOST = "127.0.0.1"
ENGINE_PORT = 7860
# Hosted-only settings an engine must not inherit (load_dotenv never overrides a variable already set, even to "").
HOSTED_ONLY = (
    "DATABASE_URL", "NIMBOTICS_S3_ENDPOINT", "NIMBOTICS_S3_BUCKET", "NIMBOTICS_S3_ACCESS_KEY_ID",
    "NIMBOTICS_S3_SECRET_ACCESS_KEY", "NIMBOTICS_S3_PUBLIC_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
    "GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET", "NIMBOTICS_SESSION_SECRET", "NIMBOTICS_PUBLIC_URL",
    "NIMBOTICS_APP_URL", "NIMBOTICS_WEB_DIR", "NIMBOTICS_MAX_PENDING_JOBS", "NIMBOTICS_VERIFIER_KEY",
)


def default_home(environ: Mapping[str, str]) -> Path:
    return Path(environ.get("NIMBOTICS_HOME") or Path.home() / ".nimbotics")


def engine_env(home: Path, environ: Mapping[str, str]) -> dict[str, str]:
    """Environment overrides for an engine process. Pure: returns a new dict, changes nothing."""
    blanked = {key: "" for key in HOSTED_ONLY}
    paths = {
        "NIMBOTICS_DB_PATH": str(home / "nimbotics.db"),
        "NIMBOTICS_ARTIFACT_DIR": str(home / "artifacts"),
        "NIMBOTICS_UPLOAD_DIR": str(home / "uploads"),
    }
    # A user who points the engine at their own copy of the models keeps it.
    menagerie = {"NIMBOTICS_MENAGERIE_DIR": environ["NIMBOTICS_MENAGERIE_DIR"]} \
        if environ.get("NIMBOTICS_MENAGERIE_DIR") else {}
    return {**blanked, **paths, **menagerie, "NIMBOTICS_MODE": "engine"}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nimbotics-engine", description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=ENGINE_PORT, help=f"port on {ENGINE_HOST} (default {ENGINE_PORT})")
    parser.add_argument("--home", type=Path, default=None, help="where runs and files are kept (default ~/.nimbotics)")
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")

    home = (args.home or default_home(os.environ)).expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    # Must happen before `app` is imported: app.config reads the environment at import time.
    os.environ.update(engine_env(home, os.environ))

    import uvicorn

    # The object, not "app.main:app": uvicorn resolves a string from the current folder, which may hold another `app`.
    from app.main import app

    print(f"Nimbotics engine on http://{ENGINE_HOST}:{args.port} (data in {home}). Press Ctrl+C to stop.")
    uvicorn.run(app, host=ENGINE_HOST, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
