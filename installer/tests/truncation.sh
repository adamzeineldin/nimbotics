#!/bin/sh
# Feeds every cut-short copy of a script to each shell, the way `curl ... | sh` would if the download stopped early,
# and reports any copy that did something (installer audit test T5, first part).
#
#   installer/tests/truncation.sh <rendered install.sh or uninstall.sh> <shell>...
#   e.g. installer/tests/truncation.sh /tmp/release/install.sh dash bash zsh ksh
#
# Every external command the scripts use is replaced by a stub that records a hit, and the run's home and current
# folders are watched for new files, so a copy "did something" if it ran any command or wrote any file. The copy
# that lacks only the final newline is the whole script and is expected to run, so it is reported separately, as is
# the whole script (both prove the detection works). Slow by design: one shell start per byte.
set -u
script=$1
shift
work=$(mktemp -d "${TMPDIR:-/tmp}/truncation.XXXXXX")
trap 'rm -rf "$work"' EXIT
stubs=$work/stubs
mkdir -p "$stubs" "$work/home" "$work/cwd"
cat >"$work/hit" <<EOS
#!/bin/sh
echo "\${0##*/} \$*" >>"$work/hits"
EOS
chmod +x "$work/hit"
for command in curl tar mkdir rm rmdir mv cp ln uname mktemp id awk sed grep cut sort sha256sum shasum openssl env \
    chmod cat getconf sysctl sw_vers df ls touch dirname basename less head wc tr find; do
    cp "$work/hit" "$stubs/$command"
done
size=$(wc -c <"$script" | tr -d ' ')
full=$((size - 1)) # all but the final newline: the complete script

# Runs bytes 1..$2 of the script in shell $1; prints 1 when it did something, else 0.
did_something() {
    : >"$work/hits"
    head -c "$2" "$script" >"$work/prefix"
    (cd "$work/cwd" && HOME="$work/home" PATH="$stubs" "$1" <"$work/prefix" >/dev/null 2>&1)
    made=$(find "$work/home" "$work/cwd" -mindepth 1 | wc -l | tr -d ' ')
    rm -rf "${work:?}/home" "${work:?}/cwd"
    mkdir -p "$work/home" "$work/cwd"
    if [ -s "$work/hits" ] || [ "$made" != 0 ]; then echo 1; else echo 0; fi
}

for shell_name in "$@"; do
    shell_path=$(command -v "$shell_name" 2>/dev/null) || { echo "$shell_name: not installed, skipped"; continue; }
    bad=0
    first=none
    i=1
    while [ "$i" -lt "$full" ]; do
        if [ "$(did_something "$shell_path" "$i")" = 1 ]; then
            bad=$((bad + 1))
            [ "$first" != none ] || first=$i
        fi
        i=$((i + 1))
    done
    whole_minus_newline=$(did_something "$shell_path" "$full")
    whole=$(did_something "$shell_path" "$size")
    echo "$shell_name: $((full - 1)) cut-short copies of ${script##*/} ($size bytes): $bad did something" \
        "(first at byte $first). Controls that must act: without final newline=$whole_minus_newline," \
        "whole script=$whole."
done
