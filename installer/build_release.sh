#!/usr/bin/env bash
# Builds an engine release from a clean export of this repository, never from the synced working folder, whose
# "x 2.py" sync copies and dev data must not ship (installer audit B11). It publishes and pushes nothing.
#
#   installer/build_release.sh --out <new folder outside the repo> [--worktree] [--test-render] [--base URL]
#
#   --out DIR      where the release is written; it must be new or empty, and outside this repository.
#   --worktree     export the working tree (tracked files as they are now, plus untracked files git does not
#                  ignore) instead of the HEAD commit. For testing uncommitted work only; never publish it.
#   --test-render  point the scripts and the lock at file://<out> and let curl read file:// ('=https,file'), so a
#                  local test install can use the folder. check_release.py then runs in test mode. Never publish it.
#   --base URL     the release address; default
#                  https://github.com/adamzeineldin/nimbotics/releases/download/engine-v<version>
#
# Writes install.sh, install.ps1, uninstall.sh, uninstall.ps1, engine-<version>.lock, the wheel and SHA256SUMS, then
# runs check_release.py on them. The lock is uv.lock exported with every hash (the same versions the tests ran
# against), plus one line naming the wheel at the release address with its SHA-256.
set -euo pipefail

readonly DEFAULT_BASE_PREFIX="https://github.com/adamzeineldin/nimbotics/releases/download/engine-v"
readonly PYTHON_FOR_BUILD=3.13
readonly PROJECT=nimbotics-backend
readonly EXPORTED=(backend installer)
readonly SCRIPTS=(install.sh install.ps1 uninstall.sh uninstall.ps1)

die() { printf 'build_release: %s\n' "$*" >&2; exit 1; }
say() { printf '%s\n' "$*"; }

parse_args() {
    out="" worktree=no test_render=no base=""
    while [ $# -gt 0 ]; do
        case "$1" in
            --out) [ $# -ge 2 ] || die "--out needs a folder"; out=$2; shift 2 ;;
            --worktree) worktree=yes; shift ;;
            --test-render) test_render=yes; shift ;;
            --base) [ $# -ge 2 ] || die "--base needs an address"; base=$2; shift 2 ;;
            -h | --help) sed -n '2,20p' "$0"; exit 0 ;;
            *) die "unknown option $1 (see --help)" ;;
        esac
    done
    [ -n "$out" ] || die "--out is required (see --help)"
    [ "$test_render" = no ] || [ -z "$base" ] || die "--test-render sets its own file:// address; leave out --base"
}

check_paths() {
    repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
    local parent
    parent=$(cd "$(dirname "$out")" 2>/dev/null && pwd -P) || die "the folder that should hold $out does not exist"
    out="$parent/$(basename "$out")"
    case "$out/" in
        "$(cd "$repo" && pwd -P)/"*) die "--out must be outside the repository ($out is inside it)" ;;
    esac
    mkdir -p "$out"
    [ -z "$(ls -A "$out")" ] || die "--out must be a new or empty folder ($out is not empty)"
    work=$(mktemp -d "${TMPDIR:-/tmp}/nimbotics-release.XXXXXX")
    trap 'rm -rf "$work"' EXIT
    case "$work/" in
        "$(cd "$repo" && pwd -P)/"*) die "the temporary folder $work is inside the repository; set TMPDIR elsewhere" ;;
    esac
    mkdir "$work/src" "$work/dist"
}

export_head() {
    git -C "$repo" cat-file -e HEAD:installer/install.sh.in 2>/dev/null \
        || die "installer/ is not in the HEAD commit yet. Commit it, or use --worktree for a test build."
    git -C "$repo" archive --format=tar HEAD -- "${EXPORTED[@]}" | tar -xf - -C "$work/src"
    source_label="HEAD $(git -C "$repo" rev-parse --short HEAD)"
}

export_worktree() {
    # Tracked files as they are now plus untracked files git does not ignore; deleted tracked files are skipped.
    (cd "$repo" && git ls-files -z -c -o --exclude-standard -- "${EXPORTED[@]}") |
        while IFS= read -r -d '' path; do
            if [ -e "$repo/$path" ] || [ -L "$repo/$path" ]; then printf '%s\0' "$path"; fi
        done |
        (cd "$repo" && tar --null -T - -cf -) | tar -xf - -C "$work/src"
    source_label="working tree on HEAD $(git -C "$repo" rev-parse --short HEAD) (uncommitted work included: TEST ONLY)"
}

clean_uv_env() {
    # The owner's uv settings must not change what is built or locked.
    local name
    for name in $(env | sed -n 's/^\(UV_[A-Za-z0-9_]*\)=.*$/\1/p'); do unset "$name"; done
}

build_wheel() {
    say "Building the wheel from $source_label..."
    SOURCE_DATE_EPOCH=$(git -C "$repo" log -1 --format=%ct HEAD)
    export SOURCE_DATE_EPOCH
    (cd "$work/src/backend" && uv build --no-config --wheel --python "$PYTHON_FOR_BUILD" --out-dir "$work/dist" .) \
        || die "uv build failed (see above)"
    local wheels=("$work/dist"/*.whl)
    if [ "${#wheels[@]}" -ne 1 ] || [ ! -f "${wheels[0]}" ]; then die "expected one wheel in $work/dist"; fi
    wheel=${wheels[0]}
    wheel_name=$(basename "$wheel")
    version=$(printf '%s' "$wheel_name" | cut -d- -f2)
}

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

choose_render() {
    if [ "$test_render" = yes ]; then
        base="file://$out"
        proto="=https,file"
        mode="test"
    else
        base=${base:-$DEFAULT_BASE_PREFIX$version}
        proto="=https"
        mode="release"
    fi
    # Values go into sed and into shell and PowerShell single quotes, so allow only plain address characters.
    [[ "$version" =~ ^[0-9]+(\.[0-9]+)*([a-z0-9.+-]*)$ ]] || die "unexpected version '$version'"
    [[ "$base" =~ ^(https://|file:///)[A-Za-z0-9._~:/@%+-]+$ ]] || die "the release address '$base' has characters it may not"
    base=${base%/}
}

write_lock() {
    say "Exporting the lock from uv.lock..."
    lock="$work/engine-$version.lock"
    (cd "$work/src/backend" && uv export --no-config --locked --no-dev --no-emit-project --no-header \
        --format requirements-txt -o "$lock") >/dev/null || die "uv export failed: is uv.lock up to date? (see above)"
    printf '%s @ %s/%s --hash=sha256:%s\n' "$PROJECT" "$base" "$wheel_name" "$(sha256 "$wheel")" >>"$lock"
    lock_sha=$(sha256 "$lock")
}

render_scripts() {
    local name source
    for name in "${SCRIPTS[@]}"; do
        source="$work/src/installer/$name"
        [ -f "$source.in" ] && source="$source.in"
        [ -f "$source" ] || die "missing installer/$(basename "$source")"
        sed -e "s|@@ENGINE_VERSION@@|$version|g" -e "s|@@RELEASE_BASE@@|$base|g" \
            -e "s|@@LOCK_SHA256@@|$lock_sha|g" -e "s|@@CURL_PROTO@@|$proto|g" "$source" >"$out/$name"
    done
}

write_release() {
    cp "$wheel" "$lock" "$out/"
    render_scripts
    chmod 644 "$out"/*
    (cd "$out" && for file in *; do printf '%s  %s\n' "$(sha256 "$file")" "$file"; done) >"$work/SHA256SUMS"
    mv "$work/SHA256SUMS" "$out/SHA256SUMS"
}

check() {
    say "Checking the release ($mode mode)..."
    uv run --no-config --no-project --python "$PYTHON_FOR_BUILD" python -I "$work/src/installer/check_release.py" \
        "$out" --mode "$mode"
}

main() {
    parse_args "$@"
    command -v uv >/dev/null 2>&1 || die "uv is needed to build a release"
    check_paths
    clean_uv_env
    if [ "$worktree" = yes ]; then export_worktree; else export_head; fi
    build_wheel
    choose_render
    write_lock
    write_release
    check
    say ""
    say "Release $version ($mode render) from $source_label written to $out:"
    (cd "$out" && ls -l)
    [ "$mode" = release ] || say "This is a TEST render (file:// addresses). Never publish it."
}

main "$@"
