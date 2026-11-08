"""The engine's log: the terminal plus a rotating file at <home>/logs/engine.log, with tokens and keys blanked (D110).

After a crash and a closed terminal the file is what a person can send for help, so it must never hold the Library
token (nimb_...), an Authorization header or a key from the environment. Blanking happens in the formatter, so it
also covers tracebacks, and no log record is changed for other handlers.

Standard library only: engine_cli sets this up before importing the app.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FOLDER = "logs"
LOG_FILE = "engine.log"
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 2  # engine.log plus two older files, about 15 MB at most
PRIVATE_FOLDER_MODE = 0o700
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
REDACTED = "[redacted]"
# A value shorter than this is not treated as a secret: blanking "1" or "on" would wreck every message.
MIN_SECRET_LENGTH = 8
# Environment values that are secrets wherever they appear (an engine blanks the hosted ones, but a .env may hold them).
SECRET_ENV_KEYS = (
    "MODEL_API_KEY", "NIMBOTICS_VERIFIER_KEY", "NIMBOTICS_SESSION_SECRET", "NIMBOTICS_S3_ACCESS_KEY_ID",
    "NIMBOTICS_S3_SECRET_ACCESS_KEY", "GOOGLE_CLIENT_SECRET", "GITHUB_CLIENT_SECRET", "DATABASE_URL",
)
# Shapes of a secret: a Library token (services/auth/tokens.py), a bearer header, a saved token file, a query value.
SECRET_PATTERNS = (
    (re.compile(r"nimb_[A-Za-z0-9_\-]+"), f"nimb_{REDACTED}"),
    (re.compile(r"(?i)(bearer\s+)\S+"), rf"\g<1>{REDACTED}"),
    (re.compile(r'(?i)("token"\s*:\s*")[^"]*(")'), rf"\g<1>{REDACTED}\g<2>"),
    # Any name ending in token, key or secret: token=, access_token=, api_key=, refresh-token= ...
    (re.compile(r"(?i)([\w-]*(?:token|key|secret)=)[^&\s]+"), rf"\g<1>{REDACTED}"),
    (re.compile(r"(?i)\b((?:x-)?api[-_]?key\s*:\s*)\S+"), rf"\g<1>{REDACTED}"),
    # A cookie header holds the session: blank the whole value, to the end of the line.
    (re.compile(r"(?i)\b((?:set-)?cookie\s*:\s*).+"), rf"\g<1>{REDACTED}"),
)
# Loggers (and their children) whose INFO lines go to the file only: a first start fetches about 200 model files, one
# request line each, and the engine prints its own progress line per model, so the fetcher's notes would repeat it.
FILE_ONLY_BELOW_WARNING = ("httpx", "httpcore", "app.services.model_fetch")


def redact(text: str, secrets: Iterable[str]) -> str:
    for secret in secrets:
        if len(secret) >= MIN_SECRET_LENGTH:
            text = text.replace(secret, REDACTED)
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__(LOG_FORMAT)
        self._secrets = tuple(sorted(set(secrets), key=len, reverse=True))

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record), self._secrets)


class TerminalFormatter(RedactingFormatter):
    """One line per record: a traceback goes to the file only, and the terminal says where to find it."""

    def format(self, record: logging.LogRecord) -> str:
        record.message = record.getMessage()  # what logging.Formatter.format sets too
        text = self.formatMessage(record)
        if record.exc_info and record.exc_info[0] is not None:
            text += f" ({record.exc_info[0].__name__}; the details are in the log file)"
        return redact(text, self._secrets)


@dataclass(frozen=True)
class EngineLog:
    path: Path
    handlers: tuple[logging.Handler, ...]
    previous_level: int

    def flush(self) -> None:
        for handler in self.handlers:
            handler.flush()

    def close(self) -> None:
        root = logging.getLogger()
        for handler in self.handlers:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(self.previous_level)


def _not_file_only(record: logging.LogRecord) -> bool:
    """A record logged with extra={"file_only": True} skips the terminal, which already printed its words, and so do
    the HTTP client's routine request lines."""
    if record.levelno < logging.WARNING and any(record.name == name or record.name.startswith(f"{name}.")
                                                for name in FILE_ONLY_BELOW_WARNING):
        return False
    return not getattr(record, "file_only", False)


def log_path(home: Path) -> Path:
    return home / LOG_FOLDER / LOG_FILE


def _secret_values(environ: Mapping[str, str]) -> list[str]:
    return [environ[key] for key in SECRET_ENV_KEYS if environ.get(key)]


def setup_logging(home: Path, environ: Mapping[str, str], *, console: bool = False) -> EngineLog:
    """Send the engine's log records to <home>/logs/engine.log (and the terminal when `console`). Raises OSError."""
    path = log_path(home)
    path.parent.mkdir(mode=PRIVATE_FOLDER_MODE, parents=True, exist_ok=True)
    path.parent.chmod(PRIVATE_FOLDER_MODE)
    secrets = _secret_values(environ)
    file_handler = RotatingFileHandler(path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")
    file_handler.setFormatter(RedactingFormatter(secrets))
    handlers: list[logging.Handler] = [file_handler]
    if console:
        terminal = logging.StreamHandler(sys.stderr)
        terminal.setFormatter(TerminalFormatter(secrets))
        terminal.addFilter(_not_file_only)
        handlers.append(terminal)
    root = logging.getLogger()
    previous_level = root.level
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(logging.INFO)
    return EngineLog(path=path, handlers=tuple(handlers), previous_level=previous_level)
