#!/usr/bin/env bash
# Installer audit T4: real installs in Linux containers, each through the real `curl ... | sh` pipe, as a normal
# user (uid 1000), with real downloads of uv, Python, the PyPI packages and the robot models. Only the release itself
# comes from a test-render folder, mounted read-only at the same path so its file:// addresses work.
#
#   installer/tests/real_install_linux.sh <test release folder> <new scratch folder> <case>...
#
# Cases, each <kind>:<name>:<image>:<tag>[:<platform>], e.g. gl:bookworm:debian:bookworm-slim:linux/amd64
#   gl         first without OpenGL: the install must stop with the exact package command and no traceback, and
#              leave no launcher; then with those packages: a real discover run must succeed with a real mp4.
#              /tmp is a 32 MB noexec tmpfs throughout.
#   musl       must refuse at once (no glibc), before writing anything.
#   smalldisk  HOME on a 300 MB tmpfs: must stop with the free-space message.
# Every container is removed at the end, whatever happens.
set -uo pipefail
REL=$(cd "$1" && pwd -P)
WORK=$2
shift 2
. "$(dirname "$0")/real_lib.sh"
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd -P)

readonly C_HOME=/home/t
readonly C_USER=1000:1000
readonly DEBIAN_GL="libegl1 libgl1"
readonly FEDORA_GL="mesa-libEGL mesa-libGL mesa-dri-drivers"
readonly LINUX_RUN_TIMEOUT_S=2400
containers=()
trap 'for c in "${containers[@]}"; do docker rm -f "$c" >/dev/null 2>&1; done' EXIT

start_container() { # name image platform [docker run args...]
    local name=nbt-$1 image=$2 platform=$3
    shift 3
    docker rm -f "$name" >/dev/null 2>&1
    containers+=("$name")
    docker run -d --name "$name" ${platform:+--platform "$platform"} \
        -v "$REL:$REL:ro" -v "$TESTS_DIR:/nbtests:ro" -v "$PINNED:/nbpinned/pinned_models.py:ro" \
        "$@" "$image" sleep infinity >/dev/null
}

as_root() { docker exec "nbt-$1" sh -c "$2"; }

as_user() { # name command
    docker exec -u "$C_USER" -e HOME="$C_HOME" -w "$C_HOME" "nbt-$1" sh -c "$2"
}

pipe_cmd() { printf 'curl --proto "=https,file" -fsSL "file://%s/install.sh" | sh -s -- --no-start' "$REL"; }

prepare() { # name: curl, certificates and the user's home, as a person would have them
    as_root "$1" "mkdir -p $C_HOME && chown $C_USER $C_HOME
        if command -v apt-get >/dev/null; then
            apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends curl ca-certificates >/dev/null
        elif command -v dnf >/dev/null; then
            command -v curl >/dev/null || dnf install -y -q curl
        elif command -v apk >/dev/null; then
            apk add -q curl
        fi"
}

gl_packages() { # name: the packages the engine's own message names for this distribution
    if as_root "$1" "command -v apt-get" >/dev/null; then
        as_root "$1" "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $DEBIAN_GL >/dev/null"
    else
        as_root "$1" "dnf install -y -q $FEDORA_GL >/dev/null"
    fi
}

case_gl() { # name image platform
    local name=$1 image=$2 platform=$3 log="$WORK/$1" start seconds
    mkdir -p "$log"
    start_container "$name" "$image" "$platform" --tmpfs /tmp:rw,noexec,nosuid,size=32m
    prepare "$name" >"$log/prepare.log" 2>&1 || { record "$name: prepare" FAIL "see $log/prepare.log"; return; }
    as_user "$name" "$(pipe_cmd)" >"$log/install-nogl.log" 2>&1
    local code=$?
    local fix=$DEBIAN_GL
    as_root "$name" "command -v apt-get" >/dev/null || fix=$FEDORA_GL
    if [ "$code" != 0 ] && grep -qF "$fix" "$log/install-nogl.log" && ! grep -q Traceback "$log/install-nogl.log" \
        && ! as_user "$name" "test -e $C_HOME/.nimbotics/bin/nimbotics-engine"; then
        record "$name: no OpenGL gives the package command" PASS "exit $code; names '$fix'; no traceback, no launcher"
    else
        record "$name: no OpenGL gives the package command" FAIL "exit $code; see $log/install-nogl.log"
    fi
    gl_packages "$name" >"$log/gl.log" 2>&1 || { record "$name: install GL packages" FAIL "see $log/gl.log"; return; }
    start=$(date +%s)
    as_user "$name" "$(pipe_cmd)" >"$log/install.log" 2>&1
    code=$?
    seconds=$(($(date +%s) - start))
    if [ "$code" = 0 ] && grep -q '^Check passed' "$log/install.log"; then
        record "$name: install with GL, 32 MB noexec /tmp" PASS "exit 0 in ${seconds}s"
    else
        record "$name: install with GL, 32 MB noexec /tmp" FAIL "exit $code in ${seconds}s; see $log/install.log"
        return
    fi
    docker exec -d -u "$C_USER" -e HOME="$C_HOME" -w "$C_HOME" "nbt-$name" \
        sh -c "$C_HOME/.nimbotics/bin/nimbotics-engine >$C_HOME/engine.log 2>&1"
    local version report
    version=$(rel_version "$REL")
    report=$(as_user "$name" "$C_HOME/.nimbotics/engine/versions/$version/bin/python -I /nbtests/engine_probe.py \
        --home $C_HOME/.nimbotics --pinned /nbpinned/pinned_models.py --wait $ENGINE_WAIT_S \
        --run-timeout $LINUX_RUN_TIMEOUT_S")
    printf '%s\n' "$report" >"$log/probe.json"
    docker exec "nbt-$name" cat "$C_HOME/engine.log" >"$log/engine.log" 2>&1
    if [ "$(json_field "$report" passed)" = True ]; then
        record "$name: discover run with mp4" PASS \
            "$(json_field "$report" health.capabilities.render.backend) ($(json_field "$report" health.capabilities.render.renderer)); run $(json_field "$report" run.seconds)s; mp4 $(json_field "$report" video.bytes) B, $(json_field "$report" video.frames) frames"
    else
        record "$name: discover run with mp4" FAIL "$(json_field "$report" reason)"
    fi
    as_user "$name" "du -sk $C_HOME/.nimbotics/engine/uv $C_HOME/.nimbotics/engine/python \
        $C_HOME/.nimbotics/engine/versions $C_HOME/.nimbotics/models" >"$log/sizes" 2>&1
}

case_musl() { # name image
    local name=$1 log="$WORK/$1"
    mkdir -p "$log"
    start_container "$name" "$2" ""
    prepare "$name" >"$log/prepare.log" 2>&1
    as_user "$name" "$(pipe_cmd)" >"$log/install.log" 2>&1
    local code=$?
    if [ "$code" != 0 ] && grep -q 'does not use glibc' "$log/install.log" \
        && ! as_user "$name" "test -e $C_HOME/.nimbotics"; then
        record "$name: musl refused at once" PASS "exit $code: $(head -n 1 "$log/install.log" | cut -c1-80)"
    else
        record "$name: musl refused at once" FAIL "exit $code; see $log/install.log"
    fi
}

case_smalldisk() { # name image
    local name=$1 log="$WORK/$1"
    mkdir -p "$log"
    start_container "$name" "$2" "" --mount "type=tmpfs,destination=$C_HOME,tmpfs-size=314572800"
    prepare "$name" >"$log/prepare.log" 2>&1
    as_user "$name" "$(pipe_cmd)" >"$log/install.log" 2>&1
    local code=$?
    if [ "$code" != 0 ] && grep -q 'the install needs about 1024 MB free' "$log/install.log" \
        && ! grep -q Traceback "$log/install.log"; then
        record "$name: small HOME disk refused" PASS "exit $code: $(grep -o 'the install needs.*' "$log/install.log" | cut -c1-90)"
    else
        record "$name: small HOME disk refused" FAIL "exit $code; see $log/install.log"
    fi
}

for spec in "$@"; do
    IFS=: read -r kind name image tag platform <<<"$spec"
    image="$image:$tag"
    case "$kind" in
        gl) case_gl "$name" "$image" "${platform:-}" ;;
        musl) case_musl "$name" "$image" ;;
        smalldisk) case_smalldisk "$name" "$image" ;;
        *) echo "unknown case $spec" >&2; exit 2 ;;
    esac
done
print_results
