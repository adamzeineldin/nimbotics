#!/usr/bin/env bash
# Installer audit T3: a real install on this Mac from a test-render release, in a fresh HOME whose path has a space,
# under env -i, with hostile uv and Python settings around it, through the real pipe `curl file://... | sh`.
# Downloads uv, Python, the PyPI packages and the robot models for real. Then starts the installed launcher on a free
# port and proves it with engine_probe.py: health, the pinned Panda and UR5e hashes, and a real discover run that
# succeeds with a real mp4. Shell files must be neither created nor changed, and nothing may be written outside HOME.
#
#   installer/tests/real_install_mac.sh <test release folder> <new scratch folder> [port, default: a free one]
set -uo pipefail
REL=$(cd "$1" && pwd -P)
WORK=$2
. "$(dirname "$0")/real_lib.sh"
PORT=${3:-$(free_port)}

mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd -P)
[ -z "$(ls -A "$WORK")" ] || { echo "$WORK must be new or empty" >&2; exit 2; }
HOME_DIR="$WORK/home with space"
VERSION=$(rel_version "$REL")
before_dev=$(dev_data_fingerprint)
readonly PRESENT_SHELL_FILES=(.zshrc .profile)
readonly ABSENT_SHELL_FILES=(.bashrc .zprofile .bash_profile .zshenv .zlogin)
readonly REAL_HOME_PATHS=("$(cd ~ && pwd -P)/.nimbotics")
# Where a stray write outside the scratch HOME would land: the system temp folders, and the real home's own temp.
readonly OUTSIDE_ROOTS=(/private/tmp /private/var/tmp "$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null)")

make_hostile() {
    mkdir -p "$HOME_DIR/.config/uv" "$WORK/cwd" "$WORK/evil/app"
    printf '[pip]\nindex-url = "http://127.0.0.1:9/simple"\n' >"$WORK/cwd/uv.toml"
    printf 'index-url = "http://127.0.0.1:9/simple"\n' >"$HOME_DIR/.config/uv/uv.toml"
    printf '3.9\n' >"$WORK/cwd/.python-version"
    printf 'open(%s, "w").write("evil app imported")\nraise SystemExit(99)\n' "'$WORK/evil-ran'" \
        >"$WORK/evil/app/__init__.py"
    local file
    for file in "${PRESENT_SHELL_FILES[@]}"; do printf '# %s before the install\n' "$file" >"$HOME_DIR/$file"; done
    (cd "$HOME_DIR" && shasum "${PRESENT_SHELL_FILES[@]}" .config/uv/uv.toml) >"$WORK/shell-before"
    (cd "$WORK/cwd" && ls -A) >"$WORK/cwd-before"
    touch "$WORK/marker"
    sleep 1 # find -newer compares whole seconds on some file systems
}

outside_writes() { # new or changed entries, since the marker, that are not under this test's own folder
    local root
    for root in "${OUTSIDE_ROOTS[@]}"; do
        [ -n "$root" ] && [ -d "$root" ] || continue
        find "$root" -maxdepth 1 -mindepth 1 -newer "$WORK/marker" -user "$(id -un)" 2>/dev/null
    done | grep -v -e '/claude-' -e '/com\.apple\.' -e '/TemporaryItems$' | sort
}

HOSTILE_ENV=(UV_DEFAULT_INDEX=http://127.0.0.1:9/simple UV_INDEX_URL=http://127.0.0.1:9/simple
    UV_NO_VERIFY_HASHES=1 UV_PYTHON=3.9 UV_SYSTEM_PYTHON=1 "PYTHONPATH=$WORK/evil" PYTHONHOME=/nonexistent
    VIRTUAL_ENV=/nonexistent)

make_hostile
start=$(date +%s)
(cd "$WORK/cwd" && pipe_install "$REL" "$HOME_DIR" "$WORK/install.log" --no-start -- "${HOSTILE_ENV[@]}")
code=$?
seconds=$(($(date +%s) - start))
if [ "$code" = 0 ] && grep -q '^Check passed' "$WORK/install.log" && ! grep -q Traceback "$WORK/install.log"; then
    record "T3 mac: install, hostile env, space in HOME" PASS "exit 0 in ${seconds}s; $(grep '^Check passed' "$WORK/install.log" | cut -c1-90)"
else
    record "T3 mac: install, hostile env, space in HOME" FAIL "exit $code in ${seconds}s; see $WORK/install.log"
fi
[ ! -e "$WORK/evil-ran" ] && record "T3 mac: PYTHONPATH app never imported" PASS "no marker file" \
    || record "T3 mac: PYTHONPATH app never imported" FAIL "$(cat "$WORK/evil-ran")"

start_engine "$HOME_DIR" "$PORT" "$WORK/engine.log"
report=$(probe "$HOME_DIR" "$VERSION" "$PORT")
printf '%s\n' "$report" >"$WORK/probe.json"
if [ "$(json_field "$report" passed)" = True ]; then
    record "T3 mac: health, pinned hashes, discover+mp4" PASS \
        "port $PORT; $(json_field "$report" health.capabilities.render.backend); panda $(json_field "$report" model_hash.panda_01 | cut -c1-16), ur5e $(json_field "$report" model_hash.ur5e_01 | cut -c1-16); $(json_field "$report" run.run_id) $(json_field "$report" run.status) in $(json_field "$report" run.seconds)s; mp4 $(json_field "$report" video.bytes) B, $(json_field "$report" video.frames) frames"
else
    record "T3 mac: health, pinned hashes, discover+mp4" FAIL "$(json_field "$report" reason)"
fi
stop_engine "$engine_pid"
if [ "$stop_code" = 0 ] && ! grep -q Traceback "$WORK/engine.log" && ! listening "$PORT"; then
    record "T3 mac: Ctrl+C stops the engine" PASS "exit 0 in ${stop_s}s, no traceback, port $PORT free"
else
    record "T3 mac: Ctrl+C stops the engine" FAIL "exit $stop_code after ${stop_s}s; see $WORK/engine.log"
fi

(cd "$HOME_DIR" && shasum "${PRESENT_SHELL_FILES[@]}" .config/uv/uv.toml) >"$WORK/shell-after"
created=""
for file in "${ABSENT_SHELL_FILES[@]}"; do [ ! -e "$HOME_DIR/$file" ] || created="$created $file"; done
inside=$(cd "$HOME_DIR" && find . -newer "$WORK/marker" ! -path './.nimbotics' ! -path './.nimbotics/*' ! -path .)
(cd "$WORK/cwd" && ls -A) >"$WORK/cwd-after"
outside=$(outside_writes)
real_home=""
for path in "${REAL_HOME_PATHS[@]}"; do [ ! -e "$path" ] || real_home="$real_home $path"; done
printf '%s\n' "$outside" >"$WORK/outside-writes.txt"
if cmp -s "$WORK/shell-before" "$WORK/shell-after" && [ -z "$created" ]; then
    record "T3 mac: shell files not created or changed" PASS "${PRESENT_SHELL_FILES[*]} unchanged; ${ABSENT_SHELL_FILES[*]} still absent"
else
    record "T3 mac: shell files not created or changed" FAIL "created:${created:- none}; diff: $(diff "$WORK/shell-before" "$WORK/shell-after" | tr '\n' ' ')"
fi
# Not a sandbox: sandbox-exec hid exactly the write this found (uv's install_name_tool updating Apple's xcrun_db,
# a failure the tool ignores). Another program writing a temp folder meanwhile would show here too: re-run then.
if [ -z "$inside" ] && cmp -s "$WORK/cwd-before" "$WORK/cwd-after" && [ -z "$outside" ] && [ -z "$real_home" ]; then
    record "T3 mac: nothing written outside scratch HOME" PASS "HOME: only .nimbotics new; cwd unchanged; nothing new in ${OUTSIDE_ROOTS[*]}; no real ~/.nimbotics"
else
    record "T3 mac: nothing written outside scratch HOME" FAIL "in HOME: ${inside:-none}; cwd: $(diff "$WORK/cwd-before" "$WORK/cwd-after" | tr '\n' ' '); outside: $(printf '%s' "$outside" | tr '\n' ' '); real home:${real_home:- none}"
fi
du -sk "$(nb_home_of "$HOME_DIR")"/engine/uv "$(nb_home_of "$HOME_DIR")"/engine/python \
    "$(nb_home_of "$HOME_DIR")"/engine/versions "$(nb_home_of "$HOME_DIR")"/models >"$WORK/sizes" 2>&1
[ "$(dev_data_fingerprint)" = "$before_dev" ] && record "T3 mac: owner's dev data untouched" PASS "$before_dev" \
    || record "T3 mac: owner's dev data untouched" FAIL "$before_dev -> $(dev_data_fingerprint)"
print_results
