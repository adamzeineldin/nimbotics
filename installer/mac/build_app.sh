#!/usr/bin/env bash
# Builds "Nimbotics Engine.app" and a .dmg holding it (DECISIONS.md D122). Publishes and uploads nothing.
#
#   installer/mac/build_app.sh --out <new folder outside the repo> [--worktree] [--skip-check]
#
#   --out DIR      where the app and the .dmg are written; new or empty, and outside this repository.
#   --worktree     build from the working tree (uncommitted work included) instead of the HEAD commit. Test only.
#   --skip-check   do not start the built engine to draw a robot (the check needs the robot models; see below).
#
# The app holds its own Python (uv's standalone CPython, the version the installer pins) with the engine and the
# exact packages of uv.lock installed into it, every one hash-checked. The packages come from the same wheel and lock
# as the one-line installer: installer/build_release.sh makes them, so the two cannot drift. Only the Library's cloud
# packages (boto3, psycopg), which an engine never imports, are left out. Everything is compiled to bytecode before
# signing, so the first start does not compile and nothing ever writes into the signed app.
#
# Signing is ad hoc (no Apple Developer ID yet): on another Mac the first open needs System Settings > Privacy &
# Security > Open Anyway. Robot models are not inside the app; the engine downloads them on first start (D109).
set -euo pipefail

readonly APP_NAME="Nimbotics Engine"
readonly BUNDLE_ID=net.nimbotics.engine
readonly EXECUTABLE=NimboticsEngine
readonly PYTHON_VERSION=3.13.18 # installer/install.sh.in nb_python
readonly MIN_MACOS=12.0         # frontend/lib/engineInstall.ts MIN_MACOS
readonly CLOUD_ONLY=(boto3 botocore s3transfer jmespath psycopg psycopg-binary)
readonly STDLIB_UNUSED=(test idlelib tkinter turtledemo ensurepip lib2to3 pydoc_data)

die() { printf 'build_app: %s\n' "$*" >&2; exit 1; }
say() { printf '%s\n' "$*"; }

parse_args() {
    out="" worktree=no check=yes
    while [ $# -gt 0 ]; do
        case "$1" in
            --out) [ $# -ge 2 ] || die "--out needs a folder"; out=$2; shift 2 ;;
            --worktree) worktree=yes; shift ;;
            --skip-check) check=no; shift ;;
            -h | --help) sed -n '2,18p' "$0"; exit 0 ;;
            *) die "unknown option $1 (see --help)" ;;
        esac
    done
    [ -n "$out" ] || die "--out is required (see --help)"
}

check_host() {
    [ "$(uname -s)" = Darwin ] || die "the Mac app is built on a Mac"
    [ "$(uname -m)" = arm64 ] || die "build on Apple silicon: MuJoCo has no Intel Mac build"
    local tool
    for tool in uv swiftc codesign hdiutil rsvg-convert iconutil npx; do
        command -v "$tool" >/dev/null 2>&1 || die "$tool is needed (rsvg-convert: brew install librsvg)"
    done
}

check_paths() {
    here=$(cd "$(dirname "$0")" && pwd -P)
    repo=$(git -C "$here" rev-parse --show-toplevel)
    local parent
    parent=$(cd "$(dirname "$out")" 2>/dev/null && pwd -P) || die "the folder that should hold $out does not exist"
    out="$parent/$(basename "$out")"
    case "$out/" in "$(cd "$repo" && pwd -P)/"*) die "--out must be outside the repository" ;; esac
    mkdir -p "$out"
    [ -z "$(ls -A "$out")" ] || die "--out must be a new or empty folder ($out is not empty)"
    work=$(mktemp -d "${TMPDIR:-/tmp}/nimbotics-app.XXXXXX")
    trap 'rm -rf "$work"' EXIT
}

clean_uv_env() {
    local name
    for name in $(env | sed -n 's/^\(UV_[A-Za-z0-9_]*\)=.*$/\1/p'); do unset "$name"; done
}

make_release() {
    local flags=(--out "$work/release" --test-render)
    [ "$worktree" = no ] || flags+=(--worktree)
    "$repo/installer/build_release.sh" "${flags[@]}" >"$work/release.log" 2>&1 \
        || { cat "$work/release.log" >&2; die "installer/build_release.sh failed (see above)"; }
    lock=$(ls "$work/release"/engine-*.lock)
    version=$(basename "$lock" .lock)
    version=${version#engine-}
    say "Engine $version: wheel and lock built and checked."
}

app_paths() {
    app="$out/$APP_NAME.app"
    contents="$app/Contents"
    resources="$contents/Resources"
    py="$resources/python"
    mkdir -p "$contents/MacOS" "$resources"
}

install_python() {
    say "Installing Python $PYTHON_VERSION into the app..."
    uv python install --no-config --install-dir "$work/pythons" --no-bin "$PYTHON_VERSION" >/dev/null
    local found=("$work/pythons"/cpython-"$PYTHON_VERSION"-macos-aarch64-*)
    [ -d "${found[0]}" ] || die "uv did not install CPython $PYTHON_VERSION for macOS arm64"
    cp -R "${found[0]}" "$py"
    rm -f "$py"/lib/python3.13/EXTERNALLY-MANAGED
    local name
    for name in "${STDLIB_UNUSED[@]}"; do rm -rf "$py/lib/python3.13/$name"; done
    rm -rf "$py"/lib/tcl* "$py"/lib/tk* "$py"/lib/itcl* "$py"/lib/thread* "$py"/share
    "$py/bin/python3" -I -c 'import sys, ssl, sqlite3; assert sys.version.startswith("'"$PYTHON_VERSION"'")' \
        || die "the copied Python does not run"
}

install_engine() {
    say "Installing the engine and its locked packages..."
    uv pip install --no-config --python "$py/bin/python3" --break-system-packages --require-hashes --no-deps \
        --link-mode copy --no-cache --quiet -r "$lock" || die "uv pip install failed (see above)"
    uv pip uninstall --no-config --python "$py/bin/python3" --break-system-packages --quiet "${CLOUD_ONLY[@]}" \
        || die "could not remove the cloud-only packages"
    # Console scripts carry this build's absolute path in their first line; the app runs `python -m` instead.
    find "$py/bin" ! -type d ! -name 'python*' -delete
    find "$py" -name '__pycache__' -type d -prune -exec rm -rf {} +
    # unchecked-hash: the bytecode is used as it is, whatever the copied files' dates, and never rewritten.
    "$py/bin/python3" -I -m compileall -q -j 0 --invalidation-mode unchecked-hash "$py/lib" >/dev/null \
        || die "compiling to bytecode failed"
    "$py/bin/python3" -I -c 'import app.engine_cli, app.main' || die "the engine does not import in the app's Python"
}

# The Lab's pages go inside the app and its engine serves them (D125): the same static export the hosted image
# builds, pointed at this computer's engine for work and at the hosted Library for shared skills.
build_lab() {
    say "Building the Lab's pages into the app..."
    local web="$repo/frontend"
    [ -d "$web/node_modules" ] || die "frontend/node_modules is missing: run make setup first"
    if [ "$worktree" = no ] && [ -n "$(git -C "$repo" status --porcelain -- frontend)" ]; then
        die "frontend/ has uncommitted changes: commit them, or pass --worktree for a test build"
    fi
    rm -rf "$web/out"
    # A clean environment, like the self-check: the pages must not depend on who runs the build. (Run by a coding
    # agent, Next 16.4 stops an export build to recommend an upgrade and cannot be retried, as the export clears
    # the folder that remembers the stop.)
    (cd "$web" && env -i HOME="$HOME" PATH="$PATH" NEXT_OUTPUT=export NEXT_DIST_DIR=out NEXT_TELEMETRY_DISABLED=1 \
        NEXT_PUBLIC_API_BASE=https://nimbotics.net NEXT_PUBLIC_ENGINE_BASE=http://127.0.0.1:17860 \
        npx next build >"$work/lab.log" 2>&1) || { cat "$work/lab.log" >&2; die "building the Lab's pages failed (see above)"; }
    [ -f "$web/out/lab.html" ] || [ -f "$web/out/lab/index.html" ] || die "the build made no Lab page"
    cp -R "$web/out" "$resources/lab"
    rm -rf "$web/out"
    say "Lab pages: $(du -sh "$resources/lab" | cut -f1)."
}

build_launcher() {
    say "Building the menu-bar app..."
    swiftc -O -swift-version 6 -target "arm64-apple-macos$MIN_MACOS" -o "$contents/MacOS/$EXECUTABLE" \
        "$here/EngineApp.swift" || die "swiftc failed (see above)"
    sed -e "s|@@VERSION@@|$version|g" -e "s|@@BUNDLE_ID@@|$BUNDLE_ID|g" -e "s|@@EXECUTABLE@@|$EXECUTABLE|g" \
        -e "s|@@NAME@@|$APP_NAME|g" -e "s|@@MIN_MACOS@@|$MIN_MACOS|g" "$here/Info.plist.in" >"$contents/Info.plist"
    plutil -lint "$contents/Info.plist" >/dev/null || die "Info.plist is not valid"
}

build_icon() {
    local set="$work/AppIcon.iconset" size
    mkdir "$set"
    for size in 16 32 128 256 512; do
        rsvg-convert -w "$size" -h "$size" "$repo/frontend/app/icon.svg" -o "$set/icon_${size}x${size}.png"
        rsvg-convert -w $((size * 2)) -h $((size * 2)) "$repo/frontend/app/icon.svg" -o "$set/icon_${size}x${size}@2x.png"
    done
    iconutil -c icns "$set" -o "$resources/AppIcon.icns"
}

self_check() {
    [ "$check" = yes ] || { say "Self-check skipped (--skip-check)."; return; }
    say "Self-check: the app's own engine loads a robot and draws it..."
    local models="$repo/backend/app/data/menagerie"
    [ -d "$models/franka_emika_panda" ] || models="" # without the checkout's models the check downloads them
    # The flags the app uses (EngineApp.swift): -I ignores PYTHON* variables, so -B is what keeps bytecode out.
    env -i HOME="$HOME" PATH=/usr/bin:/bin NIMBOTICS_HOME="$work/check-home" \
        ${models:+NIMBOTICS_MENAGERIE_DIR="$models"} "$py/bin/python3" -I -B -u -m app.engine_cli --check \
        || die "the app's engine failed its self-check (see above)"
    find "$py" -name '__pycache__' -newer "$contents/Info.plist" -path '*app*' -print -quit | grep -q . \
        && die "the check wrote bytecode into the app"
    return 0
}

sign_app() {
    say "Signing (ad hoc)..."
    xattr -cr "$app"
    # Every Mach-O file inside (Python, its libraries, each package's .so) first, then the bundle that seals them.
    local count=0 file
    while IFS= read -r -d '' file; do
        if file -b "$file" | grep -q '^Mach-O'; then
            codesign --force --sign - --timestamp=none "$file" 2>/dev/null || die "codesign failed on $file"
            count=$((count + 1))
        fi
    done < <(find "$resources" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0)
    codesign --force --sign - --identifier "$BUNDLE_ID" --timestamp=none "$app" || die "codesign failed"
    codesign --verify --deep --strict "$app" || die "the signature does not verify"
    say "Signed $count binaries inside the app, then the app."
}

make_dmg() {
    say "Making the disk image..."
    local stage="$work/dmg"
    mkdir "$stage"
    cp -R "$app" "$stage/"
    ln -s /Applications "$stage/Applications"
    dmg="$out/Nimbotics-Engine-$version-mac-arm64.dmg"
    hdiutil create -quiet -volname "$APP_NAME" -srcfolder "$stage" -fs HFS+ -format ULFO -ov "$dmg" \
        || die "hdiutil failed"
    (cd "$out" && shasum -a 256 "$(basename "$dmg")" >"$(basename "$dmg").sha256")
}

main() {
    parse_args "$@"
    check_host
    check_paths
    clean_uv_env
    make_release
    app_paths
    install_python
    install_engine
    build_lab
    build_launcher
    build_icon
    self_check
    sign_app
    make_dmg
    say ""
    say "Built $APP_NAME $version:"
    say "  app: $app ($(du -sh "$app" | cut -f1))"
    say "  dmg: $dmg ($(du -sh "$dmg" | cut -f1))"
    [ "$worktree" = no ] || say "Built from the working tree (uncommitted work included): TEST ONLY, never publish it."
}

main "$@"
