"""What goes into an installed engine: its dependencies, its data files, and text read the same on every computer."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
SOURCE_FOLDERS = ("app", "scripts", "tests", "ur_bridge")
TEXT_CALLS = ("read_text", "write_text")


def _pyproject() -> dict:
    return tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))


def _python_sources(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*.py") if "data" not in p.relative_to(BACKEND).parts and ".venv" not in p.parts]


def _text_calls_without_encoding(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bare = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in TEXT_CALLS
                and not any(k.arg == "encoding" for k in node.keywords)):
            bare.append(f"{path.relative_to(BACKEND)}:{node.lineno}")
    return bare


def test_scipy_is_gone_because_nothing_imports_it():
    assert not [d for d in _pyproject()["project"]["dependencies"] if d.lower().startswith("scipy")]
    users = [str(p) for folder in SOURCE_FOLDERS for p in _python_sources(BACKEND / folder)
             if p.name != "test_packaging.py" and "scipy" in p.read_text(encoding="utf-8")]
    assert users == []


def test_pytest_stays_below_the_version_that_breaks_monkeypatch_on_app_state():
    dev = _pyproject()["project"]["optional-dependencies"]["dev"]
    assert any(d.startswith("pytest") and "<9.2" in d for d in dev)


def test_the_wheel_keeps_the_dataset_and_manifest_but_never_the_data_folder():
    tool = _pyproject()["tool"]["setuptools"]
    assert tool["package-data"]["app"] == ["data/real/*.json", "model_manifest.json"]
    assert "app.data*" in tool["packages"]["find"]["exclude"]
    assert any((APP / "data" / "real").glob("*.json"))  # the glob above still finds the real-robot dataset


def test_app_text_files_name_their_encoding():
    """Windows defaults to a code page, and droid_100.json holds non-ASCII bytes."""
    assert [call for path in _python_sources(APP) for call in _text_calls_without_encoding(path)] == []
