#!/usr/bin/env bash
# The installer audit's Mac cases (T3, T5, T6, T7) in one go, on an Apple Silicon Mac, with real downloads of uv,
# Python, the PyPI packages and the robot models. Only the release itself is a local TEST render (file://); nothing
# is pushed, published or committed in this repository, and ~/.nimbotics is never used.
#
#   installer/tests/mac_matrix.sh <new scratch folder outside the repo> [old release] [new release]
#
# Without the two release folders it builds them first (make_test_releases.sh: 0.1.0 and 0.1.1 from the working tree,
# in a clone with no remote). Writes <scratch>/t3, t5, t6, t7 with every log, then one table; exit 0 only when every
# case passed. A case that fails on a network timeout is a FAIL: re-run the matrix (at most twice) and say so.
#
# Port 17860 must be free: T6 holds it for the installer's and the uninstaller's refusal only, and T7's real
# `curl | sh` starts the engine there (as a person's would) until Ctrl+C. Every other engine runs on a free port.
set -uo pipefail
. "$(dirname "$0")/real_lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 <new scratch folder> [old release] [new release]" >&2; exit 2; }
[ "$(uname -s):$(uname -m)" = Darwin:arm64 ] || { echo "this matrix is for an Apple Silicon Mac" >&2; exit 2; }
readonly WATCHED_PORTS=(17860 7862 8012 3012 3011 8011)
mkdir -p "$1"
OUT=$(cd "$1" && pwd -P)
case "$OUT/" in "$REPO_DIR/"*) echo "the scratch folder must be outside the repository" >&2; exit 2 ;; esac
[ -z "$(ls -A "$OUT")" ] || { echo "$OUT must be new or empty" >&2; exit 2; }
for port in "${WATCHED_PORTS[@]}"; do
    if listening "$port"; then echo "port $port is in use; stop that first" >&2; exit 2; fi
done
[ ! -e ~/.nimbotics ] || echo "note: ~/.nimbotics exists; this matrix never touches it" >&2
before_dev=$(dev_data_fingerprint)

if [ $# -ge 3 ]; then
    OLD=$(cd "$2" && pwd -P); NEW=$(cd "$3" && pwd -P)
else
    "$TESTS_DIR/make_test_releases.sh" "$OUT/rels" >"$OUT/releases.log" 2>&1 \
        || { echo "building the test releases failed; see $OUT/releases.log" >&2; exit 1; }
    OLD="$OUT/rels/rel-$(sed -n 's/^version = "\(.*\)"$/\1/p' "$REPO_DIR/backend/pyproject.toml" | head -n 1)"
    NEW=""
    for rel in "$OUT"/rels/rel-*; do [ "$rel" = "$OLD" ] || NEW=$rel; done
fi
printf 'Releases: %s (old) and %s (new)\n' "$OLD" "$NEW"

rows() { sed -n '/^CASE /,$p' "$1" | tail -n +2; } # the summary table a real_*.sh script prints last

# Each script prints its table only as its last step, so a script that stopped early prints none: that is a FAIL
# row here, never a silently shorter matrix.
section() { # name script args...
    local name=$1 script=$2 out="$OUT/$1.out"; shift 2
    "$TESTS_DIR/$script" "$@" >"$out" 2>&1
    local status=$?
    grep -q '^CASE ' "$out" && record "matrix: $name finished its table" PASS "exit $status" \
        || record "matrix: $name finished its table" FAIL "exit $status and no CASE table; see $out"
}
section t3 real_install_mac.sh "$OLD" "$OUT/t3"
section t5 real_tamper.sh "$OLD" "$NEW" "$OUT/t5"
section t6 real_lifecycle.sh "$OLD" "$NEW" "$OUT/t6"
python3 -I "$TESTS_DIR/real_pty.py" "$NEW" "$OUT/t7" >"$OUT/t7.json" 2>"$OUT/t7.err"
pty=$(cat "$OUT/t7.json")
if [ "$(json_field "$pty" passed)" = True ]; then
    record "T7 curl-pipe-sh in a pty, Ctrl+C" PASS "ready after $(json_field "$pty" ready_after_s)s; stopped in $(json_field "$pty" stop_s)s, exit $(json_field "$pty" exit_code); no traceback; 17860 free"
else
    record "T7 curl-pipe-sh in a pty, Ctrl+C" FAIL "$(json_field "$pty" checks) $(json_field "$pty" reason); see $OUT/t7"
fi

left=""
for port in "${WATCHED_PORTS[@]}"; do listening "$port" && left="$left $port"; done
[ -z "$left" ] && record "matrix: nothing left listening" PASS "${WATCHED_PORTS[*]} free" \
    || record "matrix: nothing left listening" FAIL "listening:$left"
[ ! -e ~/.nimbotics ] && record "matrix: no ~/.nimbotics made" PASS "absent" \
    || record "matrix: no ~/.nimbotics made" FAIL "it exists (it may have been there before; see the note above)"
[ "$(dev_data_fingerprint)" = "$before_dev" ] && record "matrix: owner's dev data untouched" PASS "$before_dev" \
    || record "matrix: owner's dev data untouched" FAIL "$before_dev -> $(dev_data_fingerprint)"

{ rows "$OUT/t3.out"; rows "$OUT/t5.out"; rows "$OUT/t6.out"; print_results | tail -n +3; } >"$OUT/summary.txt"
printf '\n%-46s %-6s %s\n' CASE RESULT DETAIL
cat "$OUT/summary.txt"
failed=$(grep -c -E '^.{40,52} FAIL ' "$OUT/summary.txt")
passed=$(grep -c -E '^.{40,52} PASS ' "$OUT/summary.txt")
printf '\n%s passed, %s failed. Logs: %s\n' "$passed" "$failed" "$OUT"
total=$(wc -l <"$OUT/summary.txt" | tr -d ' ')
[ "$failed" = 0 ] && [ "$passed" -gt 0 ] && [ "$passed" = "$total" ] # a row neither PASS nor FAIL fails the matrix
