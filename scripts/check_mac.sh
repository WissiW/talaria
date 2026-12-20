#!/bin/bash
# Builds Talaria Live in a temporary folder and runs its offline self-tests. Installs nothing, costs nothing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
bash "$ROOT/talaria/app/build.sh" "$OUT"
APP="$OUT/Talaria Live.app/Contents/MacOS/TalariaLive"
"$APP" --selftest --routing
"$APP" --selftest --turns
"$APP" --selftest --session "$ROOT/talaria/app/Tests/fake_brain.py"
"$APP" --selftest --capsule
"$APP" --selftest --mark "$(mktemp -d)"
