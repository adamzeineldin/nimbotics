"""Shared helpers for the installer tests: a fake release folder and a way to run install.sh's functions."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

INSTALLER_DIR = Path(__file__).resolve().parent.parent
VERSION = "0.1.0"
RELEASE_BASE = f"https://github.com/adamzeineldin/nimbotics/releases/download/engine-v{VERSION}"
WHEEL_NAME = f"nimbotics_backend-{VERSION}-py3-none-any.whl"
LOCK_NAME = f"engine-{VERSION}.lock"
GOOD_WHEEL_FILES = {
    "app/__init__.py": b"",
    "app/engine_cli.py": b"print('engine')\n",
    "app/model_manifest.json": b"{}\n",
    "app/data/real/droid_100.json": b"[]\n",
    f"nimbotics_backend-{VERSION}.dist-info/METADATA": f"Name: nimbotics-backend\nVersion: {VERSION}\n".encode(),
    f"nimbotics_backend-{VERSION}.dist-info/entry_points.txt":
        b"[console_scripts]\nnimbotics-engine = app.engine_cli:main\n",
}
LOCK_BODY = (
    "absl-py==2.5.1 \\\n"
    "    --hash=sha256:286e71c82c1a38e75bbcf185f9b37d0305ad7786535107cb49bf4df9ff2e1f95 \\\n"
    "    --hash=sha256:721200f2f0e9960f2ca9dc3a2a706b201f5f75d812c158f059cbbe29eeafbdb8\n"
    "    # via mujoco\n"
    "tzdata==2026.6 ; sys_platform == 'win32' \\\n"
    "    --hash=sha256:117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101\n"
)
SCRIPTS = ("install.sh", "install.ps1", "uninstall.sh", "uninstall.ps1")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wheel_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as wheel:
        for name, data in files.items():
            wheel.writestr(name, data)
    return buffer.getvalue()


def render(template: str, *, base: str, lock_sha: str, proto: str = "=https") -> str:
    """The same substitutions build_release.sh makes with sed."""
    return (template.replace("@@ENGINE_VERSION@@", VERSION).replace("@@RELEASE_BASE@@", base)
            .replace("@@LOCK_SHA256@@", lock_sha).replace("@@CURL_PROTO@@", proto))


def write_release(folder: Path, *, wheel_files: dict[str, bytes] | None = None, base: str = RELEASE_BASE,
                  proto: str = "=https", lock_body: str = LOCK_BODY) -> Path:
    """A complete release as build_release.sh writes it, made from the real templates."""
    folder.mkdir(parents=True, exist_ok=True)
    wheel = wheel_bytes(GOOD_WHEEL_FILES if wheel_files is None else wheel_files)
    (folder / WHEEL_NAME).write_bytes(wheel)
    lock = f"{lock_body}nimbotics-backend @ {base}/{WHEEL_NAME} --hash=sha256:{sha256(wheel)}\n"
    (folder / LOCK_NAME).write_text(lock, encoding="utf-8")
    lock_sha = sha256(lock.encode())
    for name in SCRIPTS:
        source = INSTALLER_DIR / (f"{name}.in" if name.startswith("install.") else name)
        text = render(source.read_text(encoding="utf-8"), base=base, lock_sha=lock_sha, proto=proto)
        (folder / name).write_bytes(text.encode("utf-8"))
    write_sums(folder)
    return folder


def write_sums(folder: Path) -> None:
    lines = [f"{sha256(path.read_bytes())}  {path.name}\n" for path in sorted(folder.iterdir())
             if path.is_file() and path.name != "SHA256SUMS"]
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
