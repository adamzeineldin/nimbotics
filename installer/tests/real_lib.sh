# Shared helpers for the real-install tests (installer audit T3 to T7). Sourced by bash scripts, never run.
# Every install here is real: uv, Python, PyPI packages and robot models are downloaded for real. Only the release
# itself (scripts, lock, wheel) comes from a TEST render in a local folder (file:// addresses).
#
# Callers set: REL (a test-render release folder), WORK (a new scratch folder) and HOME_DIR (the fake HOME to use).

readonly TESTS_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
readonly REPO_DIR=$(cd "$TESTS_DIR/../.." && pwd -P)
readonly PINNED="$REPO_DIR/backend/tests/pinned_models.py"
readonly CLEAN_PATH=/usr/bin:/bin:/usr/sbin:/sbin
readonly ENGINE_WAIT_S=180
readonly STOP_WAIT_S=10

results=()

record() { # case result detail
    results+=("$1|$2|$3")
    printf '%-46s %-6s %s\n' "$1" "$2" "$3"
}

print_results() {
    printf '\n%-46s %-6s %s\n' CASE RESULT DETAIL
    local row
    for row in "${results[@]}"; do
        IFS='|' read -r name outcome detail <<<"$row"
        printf '%-46s %-6s %s\n' "$name" "$outcome" "$detail"
    done
}

rel_version() { sed -n "s/^    nb_version='\(.*\)'$/\1/p" "$1/install.sh"; }

nb_home_of() { printf '%s/.nimbotics' "$1"; }

venv_python() { # home version
    printf '%s/engine/versions/%s/bin/python' "$(nb_home_of "$1")" "$2"
}

# Runs `curl file://<rel>/install.sh | sh -s -- <args>` the way a person would, under env -i with only HOME and a
# plain PATH plus whatever extra NAME=value words the caller passes after --. Output goes to $log.
pipe_install() { # rel home log [install args...] [-- extra env...]
    local rel=$1 home=$2 log=$3
    shift 3
    local args=() extra=()
    while [ $# -gt 0 ] && [ "$1" != -- ]; do args+=("$1"); shift; done
    [ $# -eq 0 ] || { shift; extra=("$@"); }
    # ${a[@]+"${a[@]}"}: macOS bash 3.2 calls an empty array unbound under set -u.
    env -i HOME="$home" PATH="$CLEAN_PATH" ${extra[@]+"${extra[@]}"} /bin/sh -c \
        'curl --proto "=https,file" -fsSL "file://$0/install.sh" | sh -s -- "$@"' "$rel" ${args[@]+"${args[@]}"} \
        >"$log" 2>&1 </dev/null
}

start_engine() { # home port log [NAME=value...]: starts the installed launcher in the background, sets engine_pid
    local home=$1 port=$2 log=$3
    shift 3
    env -i HOME="$home" PATH="$CLEAN_PATH" "$@" \
        "$(nb_home_of "$home")/bin/nimbotics-engine" --port "$port" \
        >"$log" 2>&1 </dev/null &
    engine_pid=$!
}

stop_engine() { # pid: Ctrl+C, then waits; sets stop_code (or "hung") and stop_s. Not in a subshell: it must wait.
    local pid=$1 start waited=0
    start=$(python3 -I -c 'import time; print(time.monotonic())')
    if ! kill -INT "$pid" 2>/dev/null; then stop_code=gone; stop_s=0; return; fi
    while kill -0 "$pid" 2>/dev/null && [ "$waited" -lt $((STOP_WAIT_S * 10)) ]; do sleep 0.1; waited=$((waited + 1)); done
    if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid"; wait "$pid" 2>/dev/null; stop_code=hung; stop_s=$STOP_WAIT_S; return
    fi
    wait "$pid"; stop_code=$?
    stop_s=$(python3 -I -c 'import sys, time; print(round(time.monotonic() - float(sys.argv[1]), 1))' "$start")
}

probe() { # home version port [probe args...]: prints the probe's JSON; exit 0 when it passed
    local home=$1 version=$2 port=$3
    shift 3
    env -i HOME="$home" PATH="$CLEAN_PATH" "$(venv_python "$home" "$version")" -I "$TESTS_DIR/engine_probe.py" \
        --port "$port" --home "$(nb_home_of "$home")" --pinned "$PINNED" --wait "$ENGINE_WAIT_S" "$@"
}

json_field() { # json dotted.path
    python3 -I -c 'import json, sys
value = json.loads(sys.argv[1])
for part in sys.argv[2].split("."):
    value = value.get(part) if isinstance(value, dict) else None
print("" if value is None else value)' "$1" "$2"
}

free_port() { # a TCP port nothing listens on right now
    python3 -I -c 'import socket
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'
}

listening() { # port: true when something listens on it
    lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

dev_data_fingerprint() { # the owner's dev data, which no test may touch
    printf '%s %s' "$(stat -f %m "$REPO_DIR/backend/app/data/nimbotics.db")" \
        "$(find "$REPO_DIR/backend/app/data/artifacts/runs" -mindepth 1 -maxdepth 1 | wc -l | tr -d ' ')"
}
