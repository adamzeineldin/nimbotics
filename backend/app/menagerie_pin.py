"""The pinned MuJoCo Menagerie commit, with no environment reads, so anything may import it before settings load.

engine_cli needs it to choose the model folder before app.config reads the environment. Also pinned in
scripts/fetch_models.sh and app/model_manifest.json; tests/test_model_manifest.py keeps the three in agreement.
"""

from __future__ import annotations

from pathlib import Path

MENAGERIE_COMMIT = "f3b6013629c7b94f8ee93fd977b161fa8350f9bc"
MANAGED_MODELS_FOLDER = "models"


def managed_models_dir(home: Path) -> Path:
    """Where an engine keeps the models it fetched itself. The commit in the path makes a pin bump a clean re-fetch."""
    return home / MANAGED_MODELS_FOLDER / MENAGERIE_COMMIT
