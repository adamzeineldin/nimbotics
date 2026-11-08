"""Check a built engine release before anyone could download it (installer audit B11, T10).

    python3 -I installer/check_release.py <release folder> [--mode release|test]

build_release.sh runs it on every build. It opens the wheel and the lock and reads the scripts, and refuses: anything
under app/data except the DROID dataset, a missing model manifest, sync-conflict copies ("x 2.py"), a requirement
without a hash or a lock option that changes where packages come from, a wheel or lock whose SHA-256 differs from the
one pinned where it is used, a placeholder left in a script, non-ASCII bytes or a byte order mark, a shell script with
a syntax error or extra top-level commands, and a SHA256SUMS that does not match. In release mode it also requires
https only (curl --proto exactly '=https', a github.com release address, no file:// anywhere); test mode allows the
file:// render used for a local test install. Standard library only, so it runs with any Python 3.11+.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

MODES = ("release", "test")
SUMS = "SHA256SUMS"
SHELL_SCRIPTS = ("install.sh", "uninstall.sh")
POWERSHELL_SCRIPTS = ("install.ps1", "uninstall.ps1")
SH_LAST_LINE = 'nb_main "$@" --end-of-script'
PS_LAST_LINE = {"install.ps1": "try { Install-NimboticsEngine }", "uninstall.ps1": "try { Uninstall-NimboticsEngine "}
DATA_PREFIX = "app/data/"
ALLOWED_DATA = frozenset({"app/data/real/droid_100.json"})
REQUIRED_IN_WHEEL = ("app/data/real/droid_100.json", "app/model_manifest.json", "app/engine_cli.py")
ENTRY_POINT = "nimbotics-engine = app.engine_cli:main"
PROJECT = "nimbotics-backend"
RELEASE_PROTO = "=https"
RELEASE_BASE_PREFIX = "https://github.com/"
PLACEHOLDER = re.compile(r"@@[A-Z0-9_]+@@")
# "name 2.py", "folder 3", "x 2" : what iCloud and other sync tools call a conflicting copy.
CONFLICT_COPY = re.compile(r" \d+(\.[^/]*)?$")
JUNK_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
SHA256 = r"([0-9a-f]{64})"
SH_PINS = {"version": r"^\s*nb_version='([^']*)'", "base": r"^\s*nb_base='([^']*)'",
           "lock_sha": rf"^\s*nb_lock_sha='{SHA256}'", "proto": r"^\s*nb_proto='([^']*)'"}
PS_PINS = {"version": r"^\s*Version = '([^']*)'", "base": r"^\s*Base = '([^']*)'",
           "lock_sha": rf"^\s*LockSha = '{SHA256}'"}
LOCK_OPTION = re.compile(r"^-")
LOCK_HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")
WHEEL_LINE = re.compile(rf"^{PROJECT} @ (\S+) --hash=sha256:{SHA256}$")
SH_SYNTAX_TIMEOUT_S = 10


@dataclass(frozen=True)
class Release:
    folder: Path
    mode: str
    wheel: Path | None
    lock: Path | None


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _one(folder: Path, pattern: str, what: str) -> tuple[Path | None, list[str]]:
    found = sorted(folder.glob(pattern))
    if len(found) == 1:
        return found[0], []
    return None, [f"expected exactly one {what} ({pattern}) in {folder}, found {len(found)}"]


# ------------------------------------------------------------------------------------------------- the wheel


def check_wheel_names(names: list[str]) -> list[str]:
    problems = [f"the wheel lacks {name}" for name in REQUIRED_IN_WHEEL if name not in names]
    problems += [f"the wheel holds {name}, but under app/data only the DROID dataset may ship (dev data, runs and "
                 "models must never)" for name in names if name.startswith(DATA_PREFIX) and name not in ALLOWED_DATA]
    for name in names:
        parts = name.split("/")
        if any(CONFLICT_COPY.search(part) for part in parts):
            problems.append(f"the wheel holds a sync-conflict copy: {name} (build from a clean export)")
        elif any(part in JUNK_NAMES for part in parts) or name.endswith(".pyc"):
            problems.append(f"the wheel holds a stray file: {name} (build from a clean export)")
    return problems


def check_wheel(wheel: Path) -> list[str]:
    try:
        with zipfile.ZipFile(wheel) as opened:
            names = opened.namelist()
            entry_points = [n for n in names if n.endswith(".dist-info/entry_points.txt")]
            entry_text = opened.read(entry_points[0]).decode("utf-8") if entry_points else ""
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError) as exc:
        return [f"the wheel {wheel.name} could not be read: {exc}"]
    problems = check_wheel_names(names)
    if ENTRY_POINT not in entry_text:
        problems.append(f"the wheel's entry points lack '{ENTRY_POINT}'")
    return problems


# ------------------------------------------------------------------------------------------------- the lock


def lock_requirements(text: str) -> list[str]:
    """Logical requirement lines: continuations joined, comments and blank lines dropped."""
    joined = re.sub(r"\\\n", " ", text)
    lines = (re.sub(r"\s+#.*$", "", line).strip() for line in joined.splitlines())
    return [" ".join(line.split()) for line in lines if line and not line.startswith("#")]


def check_lock(release: Release, base: str | None) -> list[str]:
    if release.lock is None or release.wheel is None:
        return []
    requirements = lock_requirements(release.lock.read_text(encoding="utf-8"))
    problems = [f"the lock has an option that changes where packages come from: {line}"
                for line in requirements if LOCK_OPTION.match(line)]
    problems += [f"the lock pins no hash for: {line}" for line in requirements
                 if not LOCK_OPTION.match(line) and not LOCK_HASH.search(line)]
    wheel_lines = [line for line in requirements if line.startswith(f"{PROJECT} ")]
    if len(wheel_lines) != 1:
        return [*problems, f"the lock must name {PROJECT} exactly once, found {len(wheel_lines)}"]
    match = WHEEL_LINE.match(wheel_lines[0])
    if match is None:
        return [*problems, f"the lock's {PROJECT} line is not '<name> @ <url> --hash=sha256:<hash>': {wheel_lines[0]}"]
    url, pinned = match.groups()
    if release.mode == "release" and not url.startswith(RELEASE_BASE_PREFIX):
        problems.append(f"the lock fetches the wheel from {url}; a release must use {RELEASE_BASE_PREFIX}")
    expected_url = f"{base}/{release.wheel.name}" if base else None
    if expected_url and url != expected_url:
        problems.append(f"the lock fetches the wheel from {url}, not from the release ({expected_url})")
    actual = sha256_of(release.wheel)
    if pinned != actual:
        problems.append(f"the lock pins hash {pinned} for {release.wheel.name}, but the wheel's hash is {actual}")
    return problems


# ------------------------------------------------------------------------------------------------- the scripts


def read_pins(text: str, patterns: dict[str, str]) -> dict[str, str]:
    found = {key: re.search(pattern, text, re.MULTILINE) for key, pattern in patterns.items()}
    return {key: match.group(1) for key, match in found.items() if match}


def check_text(name: str, data: bytes) -> list[str]:
    problems = []
    if data.startswith(b"\xef\xbb\xbf"):
        problems.append(f"{name} starts with a byte order mark")
    if any(byte > 127 for byte in data):
        problems.append(f"{name} is not plain ASCII")
    text = data.decode("utf-8", errors="replace")
    problems += [f"{name} still holds the placeholder {left}" for left in sorted(set(PLACEHOLDER.findall(text)))]
    return problems


def last_line(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-1].strip() if lines else ""


def check_shell_syntax(path: Path) -> list[str]:
    shell = shutil.which("sh")
    if shell is None:
        return [f"no sh found to check {path.name}'s syntax"]
    done = subprocess.run([shell, "-n", str(path)], capture_output=True, text=True, timeout=SH_SYNTAX_TIMEOUT_S)
    return [] if done.returncode == 0 else [f"{path.name} has a syntax error: {done.stderr.strip()}"]


def check_pins(name: str, pins: dict[str, str], release: Release, expected: dict[str, str]) -> list[str]:
    problems = []
    for key, want in expected.items():
        got = pins.get(key)
        if got is None:
            problems.append(f"{name} has no {key} pin")
        elif got != want:
            what = "the lock's hash" if key == "lock_sha" else f"the release's {key}"
            problems.append(f"{name} pins {key} {got}, but {what} is {want}")
    if release.mode == "release" and "base" in pins and not pins["base"].startswith(RELEASE_BASE_PREFIX):
        problems.append(f"{name} downloads from {pins['base']}; a release must use {RELEASE_BASE_PREFIX}")
    return problems


def check_scripts(release: Release, version: str | None) -> tuple[list[str], str | None]:
    """Problems, and the release base the install script names (the lock's wheel URL must sit under it)."""
    problems: list[str] = []
    lock_sha = sha256_of(release.lock) if release.lock else None
    sh_text = (release.folder / "install.sh").read_text(encoding="utf-8", errors="replace")
    base = read_pins(sh_text, SH_PINS).get("base")
    expected = {k: v for k, v in {"version": version, "lock_sha": lock_sha, "base": base}.items() if v}
    for name in (*SHELL_SCRIPTS, *POWERSHELL_SCRIPTS):
        path = release.folder / name
        if not path.is_file():
            problems.append(f"the release lacks {name}")
            continue
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        problems += check_text(name, data)
        if release.mode == "release" and "file://" in text:
            problems.append(f"{name} mentions file://, which only a test render may")
        if name in SHELL_SCRIPTS:
            problems += check_shell_syntax(path)
            if last_line(text) != SH_LAST_LINE:
                problems.append(f"{name}'s last line must be exactly '{SH_LAST_LINE}', so a cut-short download runs "
                                "nothing")
        elif not last_line(text).startswith(PS_LAST_LINE[name]):
            problems.append(f"{name}'s last line must start with '{PS_LAST_LINE[name]}'")
        if name.startswith("install."):
            patterns = SH_PINS if name.endswith(".sh") else PS_PINS
            problems += check_pins(name, read_pins(text, patterns), release, expected)
    proto = read_pins(sh_text, SH_PINS).get("proto")
    if release.mode == "release" and proto != RELEASE_PROTO:
        problems.append(f"install.sh downloads with curl --proto {proto!r}; a release must use exactly "
                        f"'{RELEASE_PROTO}'")
    return problems, base


# ------------------------------------------------------------------------------------------------- sums and all


def check_sums(folder: Path) -> list[str]:
    path = folder / SUMS
    if not path.is_file():
        return [f"the release lacks {SUMS}"]
    listed = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    files = {p.name for p in folder.iterdir() if p.is_file() and p.name != SUMS}
    problems = [f"{SUMS} does not list {name}" for name in sorted(files - set(listed))]
    problems += [f"{SUMS} lists {name}, which is not in the release" for name in sorted(set(listed) - files)]
    problems += [f"{SUMS} gives the wrong hash for {name}" for name in sorted(files & set(listed))
                 if sha256_of(folder / name) != listed[name]]
    return problems


def wheel_version(wheel: Path | None) -> str | None:
    parts = wheel.name.split("-") if wheel else []
    return parts[1] if len(parts) > 2 else None


def check_release(folder: Path, mode: str) -> list[str]:
    """Every problem found, worded for the person building the release. Empty means it may ship."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    wheel, wheel_problems = _one(folder, "*.whl", "wheel")
    lock, lock_problems = _one(folder, "engine-*.lock", "lock")
    release = Release(folder=folder, mode=mode, wheel=wheel, lock=lock)
    version = wheel_version(wheel)
    problems = [*wheel_problems, *lock_problems]
    if lock and version and lock.name != f"engine-{version}.lock":
        problems.append(f"the lock is named {lock.name}, but the wheel's version is {version}")
    if wheel:
        problems += check_wheel(wheel)
    if not (folder / "install.sh").is_file():
        return [*problems, "the release lacks install.sh"]
    script_problems, base = check_scripts(release, version)
    return [*problems, *script_problems, *check_lock(release, base), *check_sums(folder)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--mode", choices=MODES, default="release")
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        print(f"{args.folder} is not a folder.")
        return 1
    problems = check_release(args.folder, args.mode)
    if problems:
        print(f"Release check FAILED ({args.mode} mode), {len(problems)} problem(s):")
        print("\n".join(f"- {problem}" for problem in problems))
        return 1
    files = sorted(p.name for p in args.folder.iterdir() if p.is_file())
    print(f"Release check passed ({args.mode} mode): {', '.join(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
