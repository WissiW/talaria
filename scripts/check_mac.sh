#!/bin/bash
# Builds Talaria Live in a temporary folder and runs its offline self-tests. Installs nothing, costs nothing.
# Usage: check_mac.sh [an app that is already built]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
[ $# -gt 0 ] || bash "$ROOT/talaria/app/build.sh" "$OUT"
APP="${1:-$OUT/Talaria Live.app}/Contents/MacOS/TalariaLive"
# The checks read the app's French words: French for this run only, whatever the Mac's language (nothing is saved).
FR=(-language fr)
# Each one runs, whatever the one before says.
BAD=0
check() { "$APP" --selftest "$@" "${FR[@]}" || BAD=1; }
check --routing
check --turns
check --agenda
check --session "$ROOT/talaria/app/Tests/fake_brain.py"
# The capsule's sphere and Talaria's cursor are drawn with Metal, and macOS reads a picture slowly and less well without it: on a
# Mac with no GPU (GitHub's Intel ones), these are left to a real Mac.
if [ -z "${TALARIA_NO_GPU:-}" ]; then
  check --capsule
  check --top
  check --mark "$(mktemp -d)"
fi
exit $BAD
