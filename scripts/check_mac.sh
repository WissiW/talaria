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
"$APP" --selftest --agenda "${FR[@]}"
"$APP" --selftest --session "$ROOT/talaria/app/Tests/fake_brain.py" "${FR[@]}"
# The capsule's sphere and Talaria's cursor are drawn with Metal: on a Mac with no GPU (GitHub's Intel ones), their
# pictures are left to a real Mac.
if [ -z "${TALARIA_NO_GPU:-}" ]; then
  "$APP" --selftest --capsule "${FR[@]}"
  "$APP" --selftest --top "${FR[@]}"
  "$APP" --selftest --mark "$(mktemp -d)" "${FR[@]}"
fi
