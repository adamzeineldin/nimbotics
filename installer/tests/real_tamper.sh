#!/usr/bin/env bash
# Installer audit T5, second part: a wrong hash for the lock, the wheel, one dependency or uv must stop the install
# with the matching refusal and leave the version already installed working. Real downloads, on this Mac.
#
#   installer/tests/real_tamper.sh <old test release> <newer test release> <new scratch folder> [port, default: free]
#
# The old release is installed for real first. Each tampered copy of the newer release is then piped into sh; after
# each one the launcher must still name the old version and that engine must answer with the pinned hashes. The
# last check is a full discover run with a video on the old engine.
set -uo pipefail
OLD=$(cd "$1" && pwd -P)
NEW=$(cd "$2" && pwd -P)
WORK=$3
. "$(dirname "$0")/real_lib.sh"
PORT=${4:-$(free_port)}
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd -P)
[ -z "$(ls -A "$WORK")" ] || { echo "$WORK must be new or empty" >&2; exit 2; }
HOME_DIR="$WORK/home"
mkdir -p "$HOME_DIR"
OLD_VERSION=$(rel_version "$OLD")
NEW_VERSION=$(rel_version "$NEW")
NB=$(nb_home_of "$HOME_DIR")
readonly WRONG_SHA=0000000000000000000000000000000000000000000000000000000000000000
readonly TAMPERED_DEPENDENCY=six

sha() { shasum -a 256 "$1" | cut -d' ' -f1; }

retarget() { # copy the newer release to a new folder and point its scripts and lock at that folder
    local dst=$1 lock="$1/engine-$NEW_VERSION.lock"
    cp -R "$NEW" "$dst"
    sed -i '' "s|file://$NEW|file://$dst|g" "$dst/install.sh" "$lock"
    relock "$dst"
}

relock() { # rel: write the lock's current sha into install.sh, as build_release.sh would
    sed -i '' "s|^    nb_lock_sha='.*'$|    nb_lock_sha='$(sha "$1/engine-$NEW_VERSION.lock")'|" "$1/install.sh"
}

tamper_lock() { printf '# changed after the release was built\n' >>"$1/engine-$NEW_VERSION.lock"; }
tamper_wheel() { # a valid wheel with one extra module, as a swapped download would be: only its hash gives it away
    python3 -I - "$1/nimbotics_backend-$NEW_VERSION-py3-none-any.whl" <<'EOF2'
import shutil, sys, zipfile
path = sys.argv[1]
shutil.move(path, path + ".orig")
with zipfile.ZipFile(path + ".orig") as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
    for item in src.infolist():
        dst.writestr(item, src.read(item.filename))
    dst.writestr("app/planted.py", "raise SystemExit('a swapped wheel was installed')\n")
EOF2
    rm "$1/nimbotics_backend-$NEW_VERSION-py3-none-any.whl.orig"
}
tamper_dependency() { # every hash of one dependency is wrong, and the lock's own sha is right again
    python3 -I - "$1/engine-$NEW_VERSION.lock" "$TAMPERED_DEPENDENCY" "$WRONG_SHA" <<'EOF'
import re, sys
path, name, wrong = sys.argv[1:]
text = open(path).read()
block = re.compile(rf"^{re.escape(name)}==[^\n]*(?:\n\s+--hash=sha256:[0-9a-f]+[^\n]*)+", re.M)
match = block.search(text)
assert match, f"{name} not in the lock"
open(path, "w").write(text[:match.start()] + re.sub(r"sha256:[0-9a-f]+", f"sha256:{wrong}", match.group()) +
                      text[match.end():])
EOF
    relock "$1"
}
tamper_uv() { # a wrong pinned sha for uv; the installed uv is removed so the download really happens
    sed -i '' "s|^\(            nb_uv_sha=\)[0-9a-f]*\( ;;\)$|\1$WRONG_SHA\2|" "$1/install.sh"
    rm -rf "$NB/engine/uv"
}

old_still_works() { # case expected-words log code [uv's own words]
    local name=$1 words=$2 log=$3 code=$4 uv_words=${5:-}
    local launcher_version report check_code
    launcher_version=$(sed -n "s|^exec .*/versions/\([^/]*\)/bin/python.*|\1|p" "$NB/bin/nimbotics-engine")
    env -i HOME="$HOME_DIR" PATH="$CLEAN_PATH" "$NB/bin/nimbotics-engine" --check >"$WORK/check-$name.log" 2>&1 </dev/null
    check_code=$?
    start_engine "$HOME_DIR" "$PORT" "$WORK/engine-$name.log"
    report=$(probe "$HOME_DIR" "$OLD_VERSION" "$PORT" --no-run)
    stop_engine "$engine_pid"
    if [ "$code" != 0 ] && grep -qF "$words" "$log" && { [ -z "$uv_words" ] || grep -qiF "$uv_words" "$log"; } \
        && ! grep -q Traceback "$log" && [ "$launcher_version" = "$OLD_VERSION" ] \
        && [ ! -e "$NB/engine/versions/$NEW_VERSION" ] && [ "$check_code" = 0 ] && grep -q '^Check passed' "$WORK/check-$name.log" \
        && [ "$(json_field "$report" passed)" = True ]; then
        record "T5 wrong $name hash" PASS "exit $code: '$(grep -m 1 -F "$words" "$log" | cut -c1-110)'; launcher on $OLD_VERSION, --check exit 0, engine answers"
    else
        record "T5 wrong $name hash" FAIL "exit $code; launcher $launcher_version; --check $check_code; $(json_field "$report" reason); see $log"
    fi
}

pipe_install "$OLD" "$HOME_DIR" "$WORK/install-old.log" --no-start
code=$?
[ "$code" = 0 ] && record "T5 install $OLD_VERSION first" PASS "exit 0" \
    || { record "T5 install $OLD_VERSION first" FAIL "see $WORK/install-old.log"; print_results; exit 1; }

for name in lock wheel dependency uv; do
    retarget "$WORK/rel-$name"
    "tamper_$name" "$WORK/rel-$name"
    pipe_install "$WORK/rel-$name" "$HOME_DIR" "$WORK/install-$name.log" --no-start
    code=$?
    uv_words=""
    case "$name" in
        lock) words="checksum mismatch for file://$WORK/rel-lock/engine-$NEW_VERSION.lock" ;;
        uv) words="checksum mismatch for https://releases.astral.sh" ;;
        *) words="installing the engine's packages failed"; uv_words="hash mismatch" ;;
    esac
    old_still_works "$name" "$words" "$WORK/install-$name.log" "$code" "$uv_words"
done
grep -h -i -m 2 'hash' "$WORK/install-wheel.log" "$WORK/install-dependency.log" >"$WORK/uv-hash-lines.txt"

start_engine "$HOME_DIR" "$PORT" "$WORK/engine-final.log"
report=$(probe "$HOME_DIR" "$OLD_VERSION" "$PORT")
stop_engine "$engine_pid"
printf '%s\n' "$report" >"$WORK/probe-final.json"
[ "$(json_field "$report" passed)" = True ] \
    && record "T5 $OLD_VERSION still runs discover+mp4" PASS "$(json_field "$report" run.run_id) $(json_field "$report" run.status); mp4 $(json_field "$report" video.bytes) B, $(json_field "$report" video.frames) frames" \
    || record "T5 $OLD_VERSION still runs discover+mp4" FAIL "$(json_field "$report" reason)"
print_results
