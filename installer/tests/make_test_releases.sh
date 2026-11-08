#!/usr/bin/env bash
# Builds two TEST releases (file:// addresses) of the working tree, an old one and a newer one, for the real-install
# tests (installer audit T3 to T7). It pushes, publishes and commits nothing in this repository.
#
#   installer/tests/make_test_releases.sh <new folder outside the repo> [newer version, default 0.1.1]
#
# The working tree (tracked files as they are now, plus untracked files git does not ignore) is copied into a fresh
# clone with no remote and committed there, so build_release.sh exports it from HEAD as it would a real release. The
# newer release is the same code with only the version raised (pyproject.toml and the lock's own entry).
# Writes <out>/rel-<version>/ for both versions and <out>/clone/.
set -euo pipefail

readonly GIT_ID=(-c user.name=release-test -c user.email=release-test@localhost -c commit.gpgsign=false)

die() { printf 'make_test_releases: %s\n' "$*" >&2; exit 1; }

[ $# -ge 1 ] || die "usage: $0 <new folder outside the repo> [newer version]"
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
out=$1
newer=${2:-0.1.1}
mkdir -p "$out"
out=$(cd "$out" && pwd -P)
case "$out/" in "$(cd "$repo" && pwd -P)/"*) die "the folder must be outside the repository" ;; esac
[ -z "$(ls -A "$out")" ] || die "$out must be new or empty"

clone="$out/clone"
git clone --quiet --no-hardlinks "$repo" "$clone"
git -C "$clone" remote remove origin # nothing here can ever be pushed
(cd "$repo" && git ls-files -z -c -o --exclude-standard) |
    while IFS= read -r -d '' path; do
        if [ -e "$repo/$path" ] || [ -L "$repo/$path" ]; then printf '%s\0' "$path"; fi
    done |
    (cd "$repo" && tar --null -T - -cf -) | tar -xf - -C "$clone"
git -C "$clone" add -A
git "${GIT_ID[@]}" -C "$clone" commit --quiet --allow-empty -m "test: working tree for a test release"

old=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$clone/backend/pyproject.toml" | head -n 1)
[ -n "$old" ] || die "no version in backend/pyproject.toml"
[ "$old" != "$newer" ] || die "the newer version must differ from $old"
"$clone/installer/build_release.sh" --out "$out/rel-$old" --test-render

sed -i.bak "s/^version = \"$old\"$/version = \"$newer\"/" "$clone/backend/pyproject.toml"
rm "$clone/backend/pyproject.toml.bak"
(cd "$clone/backend" && env -u UV_INDEX_URL uv lock --no-config --quiet)
git -C "$clone" add -A
git "${GIT_ID[@]}" -C "$clone" commit --quiet -m "test: version $newer"
"$clone/installer/build_release.sh" --out "$out/rel-$newer" --test-render
printf 'Test releases: %s and %s\n' "$out/rel-$old" "$out/rel-$newer"
