"""This engine's version and API level, for /api/health and `nimbotics-engine --version` (D110).

Standard library only, so engine_cli can answer --version before any settings load.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

DISTRIBUTION = "nimbotics-backend"
# Raised only when the engine's API changes in a way an older Lab cannot use; the site compares it with its own minimum.
ENGINE_API = 1
# A copy run from source with no installed metadata (the Docker image installs it, so this is rare).
UNKNOWN_VERSION = "0+unknown"


def engine_version() -> str:
    try:
        return version(DISTRIBUTION)
    except PackageNotFoundError:
        return UNKNOWN_VERSION
