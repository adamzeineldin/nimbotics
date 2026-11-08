#!/usr/bin/env bash
# Installer audit T6: the installed engine's life on this Mac, with real downloads. Every engine runs on a free port,
# except for one short window on the engine's own port (17860), which the installer and the uninstaller look at:
# that engine is stopped as soon as both have refused. 17860 must be free before this starts.
#
#   installer/tests/real_lifecycle.sh <old test release> <newer test release> <new scratch folder>
#
# Cases: a run on the old version; kill -9 mid-run, then a restart marks the run failed; a second start says already
# running; Ctrl+C with an open event stream during a run stops within 3 s; the installer and the uninstaller refuse
# while an engine answers on 17860; a port held by another program is named; with the model source unreachable the
# engine starts and runs with its models present, and stops with a plain message with its models folder deleted; a
# stray .DS_Store and a changed model file are repaired; the upgrade keeps the earlier runs and their videos and runs
# again; uninstall keeps runs, removes the token, and leaves shell files alone.
set -uo pipefail
OLD=$(cd "$1" && pwd -P)
NEW=$(cd "$2" && pwd -P)
WORK=$3
. "$(dirname "$0")/real_lib.sh"
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd -P)
[ -z "$(ls -A "$WORK")" ] || { echo "$WORK must be new or empty" >&2; exit 2; }
readonly ENGINE_PORT=17860
readonly STREAM_LIMIT_S=3
readonly START_LIMIT_S=120
PORT=$(free_port)
HOME_DIR="$WORK/home"
NB=$(nb_home_of "$HOME_DIR")
OLD_VERSION=$(rel_version "$OLD")
NEW_VERSION=$(rel_version "$NEW")
PANDA_DIR=franka_emika_panda
mkdir -p "$HOME_DIR"
printf '# zshrc before\n' >"$HOME_DIR/.zshrc"
printf '# profile before\n' >"$HOME_DIR/.profile"
shell_before=$(cd "$HOME_DIR" && shasum .zshrc .profile)
before_dev=$(dev_data_fingerprint)

if listening "$ENGINE_PORT"; then echo "port $ENGINE_PORT is in use; stop that first" >&2; exit 2; fi
cleanup() { # never leave an engine or a stand-in server behind
    local pid
    for pid in ${engine_pid:-} ${other_pid:-} ${stream_pid:-}; do kill -9 "$pid" 2>/dev/null; done
}
trap cleanup EXIT

api() { curl -s --max-time 10 "http://127.0.0.1:$PORT$1" "${@:2}"; }

run_status() { api "/api/runs/$1" | python3 -I -c 'import json, sys; r = json.load(sys.stdin); print(r["status"], "|", r.get("error") or "")'; }

start_run() { api /api/runs/discover -X POST -H 'Content-Type: application/json' -d '{"robot_id":"panda_01","scene_seed":7}' \
    | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["run_id"])'; }

wait_until_busy() { # run_id: until the run is past queued (a real step is under way), at most 30 s
    local i
    for i in $(seq 1 300); do
        case "$(run_status "$1")" in queued*) sleep 0.1 ;; *) return 0 ;; esac
    done
}

wait_ready() { probe "$HOME_DIR" "$1" "$PORT" --no-run >/dev/null; }

no_traceback() { ! grep -q Traceback "$@"; }

# 1. install the old version and prove it
pipe_install "$OLD" "$HOME_DIR" "$WORK/install-old.log" --no-start
[ $? = 0 ] || { record "T6 install $OLD_VERSION" FAIL "see $WORK/install-old.log"; print_results; exit 1; }
start_engine "$HOME_DIR" "$PORT" "$WORK/engine-1.log"
report=$(probe "$HOME_DIR" "$OLD_VERSION" "$PORT")
printf '%s\n' "$report" >"$WORK/probe-1.json"
first_run=$(json_field "$report" run.run_id)
first_video=$(json_field "$report" video.url)
[ "$(json_field "$report" passed)" = True ] \
    && record "T6 $OLD_VERSION discover+mp4" PASS "$first_run succeeded; mp4 $(json_field "$report" video.bytes) B, $(json_field "$report" video.frames) frames" \
    || record "T6 $OLD_VERSION discover+mp4" FAIL "$(json_field "$report" reason)"

# 2. kill -9 during a run, then restart
run=$(start_run)
wait_until_busy "$run"
busy=$(run_status "$run")
kill -9 "$engine_pid"; wait "$engine_pid" 2>/dev/null
start_engine "$HOME_DIR" "$PORT" "$WORK/engine-2.log"
wait_ready "$OLD_VERSION"
after=$(run_status "$run")
case "$after" in
    "failed | The engine stopped before this run finished"*) record "T6 kill -9 mid-run, restart marks it failed" PASS "$run was '${busy%% |*}', now '$after'" ;;
    *) record "T6 kill -9 mid-run, restart marks it failed" FAIL "$run was '$busy', now '$after'" ;;
esac

# 3. a second start on the same port
env -i HOME="$HOME_DIR" PATH="$CLEAN_PATH" "$NB/bin/nimbotics-engine" --port "$PORT" >"$WORK/second.log" 2>&1 </dev/null; code=$?
[ $code = 0 ] && grep -q 'already running' "$WORK/second.log" && no_traceback "$WORK/second.log" \
    && record "T6 second start says already running" PASS "exit 0: $(head -n 1 "$WORK/second.log" | cut -c1-90)" \
    || record "T6 second start says already running" FAIL "exit $code; see $WORK/second.log"

# 4. Ctrl+C with an open event stream while a run is under way
run=$(start_run)
curl -s -N --max-time 60 "http://127.0.0.1:$PORT/api/runs/$run/events" >"$WORK/events.txt" 2>&1 &
stream_pid=$!
wait_until_busy "$run"
sleep 0.5
stream_open=$(kill -0 "$stream_pid" 2>/dev/null && echo yes || echo no)
stop_engine "$engine_pid"
kill "$stream_pid" 2>/dev/null; wait "$stream_pid" 2>/dev/null
within=$(python3 -I -c "import sys; print(float(sys.argv[1]) <= $STREAM_LIMIT_S)" "${stop_s/hung/99}")
[ "$stop_code" = 0 ] && [ "$within" = True ] && [ "$stream_open" = yes ] && no_traceback "$WORK/engine-2.log" && ! listening "$PORT" \
    && record "T6 Ctrl+C with open event stream, mid-run" PASS "exit 0 in ${stop_s}s (limit ${STREAM_LIMIT_S}s); stream was open; $(grep -c '^event' "$WORK/events.txt") events read" \
    || record "T6 Ctrl+C with open event stream, mid-run" FAIL "exit $stop_code in ${stop_s}s (limit ${STREAM_LIMIT_S}s), stream open: $stream_open; see $WORK/engine-2.log"

# 5. refusals while an engine answers on 17860, then stop it straight away
start_engine "$HOME_DIR" "$ENGINE_PORT" "$WORK/engine-17860.log"
probe "$HOME_DIR" "$OLD_VERSION" "$ENGINE_PORT" --no-run >"$WORK/probe-17860.json"
pipe_install "$NEW" "$HOME_DIR" "$WORK/install-busy.log" --no-start; code=$?
env -i HOME="$HOME_DIR" PATH="$CLEAN_PATH" sh "$NEW/uninstall.sh" >"$WORK/uninstall-busy.log" 2>&1; ucode=$?
stop_engine "$engine_pid"
free_after=$(listening "$ENGINE_PORT" && echo no || echo yes)
[ $code != 0 ] && grep -q 'a Nimbotics engine is running on this computer' "$WORK/install-busy.log" \
    && [ ! -e "$NB/engine/versions/$NEW_VERSION" ] \
    && record "T6 installer refuses while engine answers" PASS "exit $code: $(head -n 1 "$WORK/install-busy.log" | cut -c1-100)" \
    || record "T6 installer refuses while engine answers" FAIL "exit $code; see $WORK/install-busy.log"
[ $ucode != 0 ] && grep -q 'a Nimbotics engine is running' "$WORK/uninstall-busy.log" && [ -e "$NB/bin/nimbotics-engine" ] \
    && record "T6 uninstaller refuses while engine answers" PASS "exit $ucode, launcher kept: $(head -n 1 "$WORK/uninstall-busy.log" | cut -c1-80)" \
    || record "T6 uninstaller refuses while engine answers" FAIL "exit $ucode; see $WORK/uninstall-busy.log"
[ "$stop_code" = 0 ] && [ "$free_after" = yes ] \
    && record "T6 engine on 17860 stopped straight after" PASS "exit 0 in ${stop_s}s; 17860 free" \
    || record "T6 engine on 17860 stopped straight after" FAIL "exit $stop_code; 17860 free: $free_after"

# 6. a port held by another program (a separate home, so the message is about the port and not the lock)
other=$(free_port)
python3 -I -m http.server "$other" --bind 127.0.0.1 >/dev/null 2>&1 &
other_pid=$!
for i in $(seq 1 50); do listening "$other" && break; sleep 0.1; done
env -i HOME="$WORK/other-home" PATH="$CLEAN_PATH" \
    "$NB/bin/nimbotics-engine" --home "$WORK/other-home/.nimbotics" --port "$other" >"$WORK/port.log" 2>&1 </dev/null
code=$?
kill "$other_pid"; wait "$other_pid" 2>/dev/null
[ $code != 0 ] && grep -q "Port $other on this computer is in use by another program" "$WORK/port.log" && no_traceback "$WORK/port.log" \
    && record "T6 port held by another program" PASS "exit $code: $(head -n 1 "$WORK/port.log" | cut -c1-110)" \
    || record "T6 port held by another program" FAIL "exit $code; see $WORK/port.log"

# 7. the model source unreachable (a closed port on this computer): models present, then the models folder deleted
closed=$(free_port)
offline=(NIMBOTICS_MODEL_BASE="http://127.0.0.1:$closed/menagerie")
start_engine "$HOME_DIR" "$PORT" "$WORK/engine-offline.log" "${offline[@]}"
report=$(probe "$HOME_DIR" "$OLD_VERSION" "$PORT")
printf '%s\n' "$report" >"$WORK/probe-offline.json"
stop_engine "$engine_pid"
[ "$(json_field "$report" passed)" = True ] && no_traceback "$WORK/engine-offline.log" \
    && record "T6 source unreachable, models present: runs" PASS "$(json_field "$report" run.run_id) succeeded; mp4 $(json_field "$report" video.bytes) B, $(json_field "$report" video.frames) frames" \
    || record "T6 source unreachable, models present: runs" FAIL "$(json_field "$report" reason); see $WORK/engine-offline.log"
cp -R "$NB/models" "$WORK/models-saved"
rm -rf "$NB/models"
# macOS has no timeout(1): perl's alarm kills the start after START_LIMIT_S (exit 142), which counts as a FAIL.
env -i HOME="$HOME_DIR" PATH="$CLEAN_PATH" "${offline[@]}" perl -e 'alarm shift; exec @ARGV or exit 127' "$START_LIMIT_S" \
    "$NB/bin/nimbotics-engine" --port "$PORT" \
    >"$WORK/start-missing.log" 2>&1 </dev/null
code=$?
if [ $code != 0 ] && [ $code != 142 ] && [ $code != 127 ] && grep -q "robot model and could not get it" "$WORK/start-missing.log" \
    && no_traceback "$WORK/start-missing.log" && ! listening "$PORT"; then
    record "T6 source unreachable, models deleted: message" PASS "exit $code: $(grep -m 1 'could not get it' "$WORK/start-missing.log" | cut -c1-150)"
else
    record "T6 source unreachable, models deleted: message" FAIL "exit $code; see $WORK/start-missing.log"
fi
rm -rf "$NB/models"; mv "$WORK/models-saved" "$NB/models" # put the real models back for the cases below

# 8. a stray .DS_Store and a changed pinned file are repaired at start (from the real upstream)
models=$(ls -d "$NB/models"/*/ | head -n 1)
printf 'junk' >"$models$PANDA_DIR/.DS_Store"
printf '\n' >>"$models$PANDA_DIR/panda.xml"
start_engine "$HOME_DIR" "$PORT" "$WORK/engine-3.log"
report=$(probe "$HOME_DIR" "$OLD_VERSION" "$PORT" --no-run)
stop_engine "$engine_pid"
[ "$(json_field "$report" passed)" = True ] && [ ! -e "$models$PANDA_DIR/.DS_Store" ] \
    && grep -q "Downloading the $PANDA_DIR robot model (.* again, as its files had changed)" "$WORK/engine-3.log" \
    && ! grep -q "first start only" "$WORK/engine-3.log" \
    && record "T6 .DS_Store and changed file repaired" PASS "panda hash pinned again: $(json_field "$report" model_hash.panda_01 | cut -c1-16); .DS_Store gone; '$(grep -m 1 'Downloading the' "$WORK/engine-3.log" | cut -c1-90)'" \
    || record "T6 .DS_Store and changed file repaired" FAIL "$(json_field "$report" reason); .DS_Store left: $([ -e "$models$PANDA_DIR/.DS_Store" ] && echo yes || echo no)"

# 9. upgrade keeps runs
pipe_install "$NEW" "$HOME_DIR" "$WORK/install-new.log" --no-start; code=$?
start_engine "$HOME_DIR" "$PORT" "$WORK/engine-4.log"
report=$(probe "$HOME_DIR" "$NEW_VERSION" "$PORT")
printf '%s\n' "$report" >"$WORK/probe-4.json"
version=$(json_field "$report" health.engine.version)
kept=$(api "/api/runs/$first_run" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["status"])')
listed=$(api "/api/runs?limit=500" | python3 -I -c 'import json, sys; print(sys.argv[1] in [r["run_id"] for r in json.load(sys.stdin)])' "$first_run")
api "$first_video" -o "$WORK/old-video.mp4"
old_head=$(head -c 8 "$WORK/old-video.mp4" | tail -c 4)
stop_engine "$engine_pid"
[ $code = 0 ] && [ "$version" = "$NEW_VERSION" ] && [ "$kept" = succeeded ] && [ "$listed" = True ] && [ "$old_head" = ftyp ] \
    && [ ! -e "$NB/engine/versions/$OLD_VERSION" ] && [ "$(json_field "$report" passed)" = True ] \
    && record "T6 upgrade $OLD_VERSION -> $NEW_VERSION keeps runs" PASS "health $version; $first_run listed, $kept, its mp4 $(wc -c <"$WORK/old-video.mp4" | tr -d ' ') B ($old_head); new run $(json_field "$report" run.status), mp4 $(json_field "$report" video.bytes) B; $OLD_VERSION folder removed" \
    || record "T6 upgrade $OLD_VERSION -> $NEW_VERSION keeps runs" FAIL "exit $code, version $version, old run $kept, listed $listed, mp4 '$old_head'; $(json_field "$report" reason)"

# 10. uninstall
printf '{"token": "nimb_test_only_not_a_real_token"}\n' >"$NB/library_token.json"
env -i HOME="$HOME_DIR" PATH="$CLEAN_PATH" sh -c 'curl --proto "=https,file" -fsSL "file://$0/uninstall.sh" | sh' "$NEW" \
    >"$WORK/uninstall.log" 2>&1; code=$?
shell_after=$(cd "$HOME_DIR" && shasum .zshrc .profile)
created=$(cd "$HOME_DIR" && ls -A .bashrc .zprofile .bash_profile 2>/dev/null)
[ $code = 0 ] && [ ! -e "$NB/library_token.json" ] && [ ! -e "$NB/engine" ] && [ ! -e "$NB/bin/nimbotics-engine" ] \
    && [ -f "$NB/nimbotics.db" ] && [ -f "$NB/artifacts/${first_video#/artifacts/}" ] && [ "$shell_before" = "$shell_after" ] \
    && [ -z "$created" ] \
    && record "T6 uninstall keeps runs, removes token" PASS "db and $first_run's mp4 kept; engine, launcher, token gone; shell files unchanged, none created" \
    || record "T6 uninstall keeps runs, removes token" FAIL "exit $code; created: ${created:-none}; see $WORK/uninstall.log"
[ "$(dev_data_fingerprint)" = "$before_dev" ] && record "T6 owner's dev data untouched" PASS "$before_dev" \
    || record "T6 owner's dev data untouched" FAIL "$before_dev -> $(dev_data_fingerprint)"
listening "$ENGINE_PORT" || listening "$PORT" && record "T6 nothing left listening" FAIL "port $ENGINE_PORT or $PORT" \
    || record "T6 nothing left listening" PASS "ports $ENGINE_PORT and $PORT free"
print_results
