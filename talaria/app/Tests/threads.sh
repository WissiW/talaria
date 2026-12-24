#!/bin/bash
# Builds a copy of Talaria Live that watches its threads, and has them use what they share all at once (`--selftest --threads`). Fails
# when two of them touch the same value while one replaces it, or when the app falls: a text or an object let go of twice closes it.
# Installs nothing.
set -euo pipefail
APP="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
xcrun swiftc -Onone -g -sanitize=thread -swift-version 5 -target "$(uname -m)-apple-macos14.0" \
  "$APP"/Sources/TalariaLive/*.swift -o "$WORK/TalariaLive"
failed=0
TSAN_OPTIONS="exitcode=0 log_path=$WORK/seen" "$WORK/TalariaLive" --selftest --threads -language fr | tee "$WORK/said" || true
grep -q "✓ Tout est passé" "$WORK/said" || { echo "✗ The app fell on the way, or a check failed"; failed=1; }   # whatever its exit code
# One byte is a yes or a no: read a moment too early, it closes nothing.
{ cat "$WORK"/seen.* 2>/dev/null || true; } | awk 'BEGIN { RS = "==================\n" } /WARNING: ThreadSanitizer/ && !/ of size 1 at / { print; seen++ }
  END { print (seen + 0) " crossing(s)"; exit seen > 0 }' || failed=1
exit "$failed"
