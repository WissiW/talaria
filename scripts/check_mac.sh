#!/bin/bash
# Builds Talaria Live in a temporary folder and runs its offline self-tests. Installs nothing, costs nothing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
bash "$ROOT/talaria/app/build.sh" "$OUT"
APP="$OUT/Talaria Live.app/Contents/MacOS/TalariaLive"
# The checks read the app's French words: French for this run only, whatever the Mac's language (nothing is saved).
FR=(-language fr)
"$APP" --selftest --routing "${FR[@]}"
"$APP" --selftest --turns "${FR[@]}"
"$APP" --selftest --session "$ROOT/talaria/app/Tests/fake_brain.py" "${FR[@]}"
"$APP" --selftest --capsule "${FR[@]}"
"$APP" --selftest --mark "$(mktemp -d)" "${FR[@]}"
