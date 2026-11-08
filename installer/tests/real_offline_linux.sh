#!/usr/bin/env bash
# Installer audit T6, the offline part: an installed engine in a Linux container with its network removed
# (`docker network disconnect`, the same as --network none after the install). With its models present it must start
# and run a real discover with a video; with one default model deleted it must stop with a plain message and no
# traceback. The install before that is real, with real downloads.
#
#   installer/tests/real_offline_linux.sh <test release folder> <new scratch folder> [image, default debian:bookworm-slim]
set -uo pipefail
REL=$(cd "$1" && pwd -P)
WORK=$2
IMAGE=${3:-debian:bookworm-slim}
. "$(dirname "$0")/real_lib.sh"
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd -P)
readonly NAME=nbt-offline
readonly C_HOME=/home/t
readonly NB_C=$C_HOME/.nimbotics
readonly DELETED_MODEL=universal_robots_ur5e
readonly START_LIMIT_S=120
trap 'docker rm -f "$NAME" >/dev/null 2>&1' EXIT
VERSION=$(rel_version "$REL")

as_user() { docker exec -u 1000:1000 -e HOME="$C_HOME" -w "$C_HOME" "$NAME" sh -c "$1"; }

docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" -v "$REL:$REL:ro" -v "$TESTS_DIR:/nbtests:ro" \
    -v "$PINNED:/nbpinned/pinned_models.py:ro" "$IMAGE" sleep infinity >/dev/null
docker exec "$NAME" sh -c "mkdir -p $C_HOME && chown 1000:1000 $C_HOME && apt-get update -qq &&
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends curl ca-certificates libegl1 libgl1 >/dev/null" \
    >"$WORK/prepare.log" 2>&1
as_user "curl --proto '=https,file' -fsSL 'file://$REL/install.sh' | sh -s -- --no-start" >"$WORK/install.log" 2>&1
code=$?
[ $code = 0 ] && record "offline: install with network" PASS "exit 0" \
    || { record "offline: install with network" FAIL "exit $code; see $WORK/install.log"; print_results; exit 1; }

docker network disconnect bridge "$NAME"
as_user "curl -s --max-time 5 https://pypi.org >/dev/null" && record "offline: network really gone" FAIL "pypi.org answered" \
    || record "offline: network really gone" PASS "pypi.org unreachable"
docker exec -d -u 1000:1000 -e HOME="$C_HOME" -w "$C_HOME" "$NAME" sh -c "$NB_C/bin/nimbotics-engine >$C_HOME/engine.log 2>&1"
report=$(as_user "$NB_C/engine/versions/$VERSION/bin/python -I /nbtests/engine_probe.py --home $NB_C \
    --pinned /nbpinned/pinned_models.py --wait $ENGINE_WAIT_S")
printf '%s\n' "$report" >"$WORK/probe.json"
[ "$(json_field "$report" passed)" = True ] \
    && record "offline: starts with models present, discover+mp4" PASS "run $(json_field "$report" run.seconds)s; mp4 $(json_field "$report" video.frames) frames" \
    || record "offline: starts with models present, discover+mp4" FAIL "$(json_field "$report" reason)"
as_user "kill -INT \$(cat $NB_C/engine.lock); for i in \$(seq 1 100); do kill -0 \$(cat $NB_C/engine.lock) 2>/dev/null || exit 0; sleep 0.1; done; exit 1" \
    || record "offline: engine stopped" FAIL "still running 10 s after Ctrl+C"

as_user "rm -rf $NB_C/models/*/$DELETED_MODEL"
as_user "timeout $START_LIMIT_S $NB_C/bin/nimbotics-engine" >"$WORK/start-missing.log" 2>&1
code=$?
if [ $code != 0 ] && [ $code != 124 ] && grep -q "The engine needs the $DELETED_MODEL robot model and could not get it" \
    "$WORK/start-missing.log" && ! grep -q Traceback "$WORK/start-missing.log"; then
    record "offline: model deleted gives a plain message" PASS "exit $code: $(grep -m 1 'could not get it' "$WORK/start-missing.log" | cut -c1-110)"
else
    record "offline: model deleted gives a plain message" FAIL "exit $code; see $WORK/start-missing.log"
fi
docker exec "$NAME" cat "$C_HOME/engine.log" >"$WORK/engine.log" 2>&1
print_results
