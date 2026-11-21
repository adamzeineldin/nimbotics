#!/usr/bin/env bash
# Fetch every robot in the pinned MuJoCo Menagerie commit into backend/.model_zoo/menagerie, for the robot-reader
# tests (tests/test_model_zoo.py). These are test inputs only: the app never reads this folder, and the tests skip
# when it is absent. Only model folders are checked out, never the repository's own scripts or any .py file.
set -euo pipefail
COMMIT="f3b6013629c7b94f8ee93fd977b161fa8350f9bc"  # keep in sync with app/menagerie_pin.py
DEST="$(cd "$(dirname "$0")/.." && pwd)/.model_zoo/menagerie"
if [ ! -d "$DEST/.git" ]; then
  mkdir -p "$(dirname "$DEST")"
  git clone --filter=blob:none --no-checkout https://github.com/google-deepmind/mujoco_menagerie.git "$DEST"
fi
cd "$DEST"
git sparse-checkout init --no-cone
git sparse-checkout set '/*/' '!/.github/' '!/python/' '!/test/' '!/assets/' '!*.py'
git fetch --depth 1 origin "$COMMIT"
git checkout --quiet "$COMMIT"
echo "Menagerie test models pinned at $(git rev-parse HEAD)"
