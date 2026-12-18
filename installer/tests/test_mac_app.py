"""The Mac app (installer/mac, DECISIONS.md D122) reads the engine's printed lines; keep the two in step.

Runs without building the app: it compares the Swift source with engine_cli's messages and the build's pins with the
installer's, so a reworded ready line or a new Python pin fails here instead of in a stuck menu-bar app.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from app import engine_cli  # noqa: E402

SWIFT = (REPO / "installer/mac/EngineApp.swift").read_text(encoding="utf-8")
BUILD = (REPO / "installer/mac/build_app.sh").read_text(encoding="utf-8")
INSTALL = (REPO / "installer/install.sh.in").read_text(encoding="utf-8")
ENGINE_CLI = (REPO / "backend/app/engine_cli.py").read_text(encoding="utf-8")


def swift_string(name: str) -> str:
    found = re.search(rf'static let {name} = (?:URL\(string: )?"([^"]*)"', SWIFT)
    assert found, f"{name} is missing from EngineApp.swift"
    return found.group(1)


def test_ready_line_matches_the_engine() -> None:
    ready = engine_cli.ready_message(engine_cli.ENGINE_PORT, Path("/tmp/home"), engine_cli.DEFAULT_SITE)
    assert ready.splitlines()[0].startswith(swift_string("readyPrefix"))


def test_already_running_line_matches_the_engine() -> None:
    assert f'"{swift_string("alreadyRunningPrefix")} http' in ENGINE_CLI


def test_progress_lines_the_app_shows_are_printed_by_the_engine() -> None:
    for prefix in ("Downloading the ", "OpenGL:", "Robot models ready"):
        assert f'hasPrefix("{prefix}")' in SWIFT
        assert f'"{prefix}' in ENGINE_CLI or f'f"{prefix}' in ENGINE_CLI


def test_the_lab_opens_from_the_apps_own_engine_not_a_website() -> None:
    # D125: the Lab lives in the app. Its window loads the pages the app's engine serves.
    assert swift_string("labURL") == f"http://{engine_cli.ENGINE_HOST}:{engine_cli.ENGINE_PORT}/lab"
    assert "nimbotics.net/lab" not in SWIFT


def test_the_app_hands_its_lab_pages_to_the_engine() -> None:
    config = (REPO / "backend/app/config.py").read_text(encoding="utf-8")
    assert 'env["NIMBOTICS_LAB_DIR"]' in SWIFT and '"NIMBOTICS_LAB_DIR"' in config
    folder = swift_string("labFolder")
    assert f'"$resources/{folder}"' in BUILD


def test_the_lab_pages_are_built_for_the_engines_address_and_the_library() -> None:
    assert f"NEXT_PUBLIC_ENGINE_BASE=http://{engine_cli.ENGINE_HOST}:{engine_cli.ENGINE_PORT}" in BUILD
    assert f"NEXT_PUBLIC_API_BASE={engine_cli.DEFAULT_SITE}" in BUILD
    assert "NEXT_OUTPUT=export" in BUILD


def test_the_lab_is_a_window_in_the_app() -> None:
    assert "import WebKit" in SWIFT and "WKWebView" in SWIFT
    assert "-framework WebKit" in BUILD or "import WebKit" in SWIFT


def test_app_python_is_the_installer_pin() -> None:
    pinned = re.search(r"nb_python=(\S+)", INSTALL)
    built = re.search(r"readonly PYTHON_VERSION=(\S+)", BUILD)
    assert pinned and built and pinned.group(1) == built.group(1)


def test_interrupted_exit_code_is_the_engines() -> None:
    assert f"status == {engine_cli.EXIT_INTERRUPTED}" in SWIFT
