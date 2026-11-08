"""The engine's rotating log at <home>/logs (app/engine_log.py, D110): useful for support, never a token or key."""

from __future__ import annotations

import json
import logging
import stat
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.engine_log import LOG_BACKUPS, LOG_MAX_BYTES, EngineLog, redact, setup_logging
from app.main import create_app

KEY = "sk-user-model-key-0123456789abcdef"
TOKEN = "nimb_" + "Q" * 43  # the shape services/auth/tokens.py makes


@pytest.fixture
def engine_log(tmp_path: Path) -> Iterator[EngineLog]:
    opened = setup_logging(tmp_path, {"MODEL_API_KEY": KEY, "NIMBOTICS_VERIFIER_KEY": ""})
    try:
        yield opened
    finally:
        opened.close()


def _text(opened: EngineLog) -> str:
    opened.flush()
    return opened.path.read_text(encoding="utf-8")


def test_the_log_lives_under_home_and_only_its_owner_can_read_the_folder(tmp_path: Path, engine_log: EngineLog):
    assert engine_log.path == tmp_path / "logs" / "engine.log"
    logging.getLogger("app.test").info("hello from the engine")
    assert "hello from the engine" in _text(engine_log)
    assert stat.S_IMODE(engine_log.path.parent.stat().st_mode) == 0o700


def test_the_log_rotates_at_a_fixed_size():
    assert LOG_MAX_BYTES == 5 * 1024 * 1024 and LOG_BACKUPS == 2


def test_tokens_and_keys_never_reach_the_log(engine_log: EngineLog):
    log = logging.getLogger("app.test")
    log.info("model key is %s", KEY)
    log.warning("token %s was refused", TOKEN)
    log.info("headers: Authorization: Bearer %s", "abc.def-ghi")
    log.info('saved %s', json.dumps({"token": "plain-token-value-xyz", "user_name": "alice"}))
    try:
        raise RuntimeError(f"Library said no to {TOKEN}")
    except RuntimeError:
        log.exception("connect failed")
    text = _text(engine_log)
    for secret in (KEY, TOKEN, "abc.def-ghi", "plain-token-value-xyz"):
        assert secret not in text
    assert text.count("[redacted]") >= 5 and "alice" in text and "connect failed" in text


def test_prefixed_query_values_headers_and_cookies_are_blanked():
    for line, secret in [
        ("GET /x?access_token=abcdef123456 200", "abcdef123456"),
        ("api_key=sk-abcdefghijk", "sk-abcdefghijk"),
        ("refresh-token=zyxwvu987654&next=1", "zyxwvu987654"),
        ("x-api-key: abcdefghijkl", "abcdefghijkl"),
        ("Cookie: nimbotics_session=abcdefghijklmnop", "abcdefghijklmnop"),
        ("set-cookie: nimbotics_session=qrstuvwxyz012345; Path=/", "qrstuvwxyz012345"),
    ]:
        assert secret not in redact(line, ()), line


def test_redaction_leaves_ordinary_words_alone():
    assert redact("Run run_20261107_1 succeeded in 3.2 s", ()) == "Run run_20261107_1 succeeded in 3.2 s"
    # Too short to be a secret: blanking "1" would wreck every message.
    assert redact("effects 1", ("1",)) == "effects 1"


def test_a_real_connect_on_an_engine_keeps_the_token_out_of_the_log(engine_log: EngineLog):
    def library(request: httpx.Request) -> httpx.Response:
        logging.getLogger("app.test.library").info("Library got %s", request.headers.get("authorization"))
        if request.headers.get("authorization") == f"Bearer {TOKEN}":
            return httpx.Response(200, json={"name": "alice"})
        return httpx.Response(401, json={"detail": f"unknown token {request.headers.get('authorization')}"})

    logging.getLogger("httpx").setLevel(logging.DEBUG)
    client = httpx.Client(base_url="http://127.0.0.1:9", transport=httpx.MockTransport(library))
    with TestClient(create_app(mode="engine", library_client=client), base_url="http://localhost") as engine:
        assert engine.put("/api/link/token", json={"token": TOKEN + "x"}).status_code == 400
        assert engine.put("/api/link/token", json={"token": TOKEN}).status_code == 200
        assert engine.delete("/api/link/token").status_code == 204
    logging.getLogger("httpx").setLevel(logging.NOTSET)
    text = _text(engine_log)
    assert "Library got" in text and TOKEN not in text and "QQQQQQQQ" not in text


def test_each_model_download_request_stays_out_of_the_terminal_but_reaches_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
):
    # A first start fetches about 200 files; one "HTTP Request" line each buried the progress lines in a real install.
    opened = setup_logging(tmp_path, {}, console=True)
    try:
        logging.getLogger("httpx").info("HTTP Request: GET https://example.invalid/a.obj \"HTTP/1.1 200 OK\"")
        logging.getLogger("httpx").warning("a transport warning")
        logging.getLogger("nimbotics.engine").info("Robot models ready")
        terminal = capsys.readouterr().err
        assert "HTTP Request" not in terminal
        assert "a transport warning" in terminal and "Robot models ready" in terminal
        assert "HTTP Request" in _text(opened)
    finally:
        opened.close()


def test_model_download_notes_stay_out_of_the_terminal_but_reach_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
):
    # The engine prints its own progress line per model; the fetcher's "Downloaded ..." record repeated it in the
    # installer's output as a raw log line. Its warnings (a damaged folder, junk files) still reach the terminal.
    opened = setup_logging(tmp_path, {}, console=True)
    try:
        logging.getLogger("app.services.model_fetch").info("Downloaded franka_emika_panda (66 files, Menagerie f3b6013)")
        logging.getLogger("app.services.model_fetch").warning("a damaged model folder")
        terminal = capsys.readouterr().err
        assert "Downloaded" not in terminal and "a damaged model folder" in terminal
        assert "Downloaded franka_emika_panda" in _text(opened)
    finally:
        opened.close()
