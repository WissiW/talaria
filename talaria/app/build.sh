#!/bin/bash
# Builds Talaria Live and installs it as an app. Usage: build.sh [destination folder] [path to hermes]
# Called by `hermes talaria app`. Needs Apple's command line tools (xcode-select --install).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/Applications}"
HERMES_BIN="${2:-$(command -v hermes || true)}"
APP="$DEST/Talaria Live.app"

if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "Swift est introuvable. Installe les outils de développement d'Apple : xcode-select --install" >&2
  exit 1
fi
# Through xcrun, which hands the compiler the macOS SDK: called directly, the Command Line Tools'
# swiftc cannot find the standard library.
SDK="$(xcrun --sdk macosx --show-sdk-path 2>/dev/null || true)"

# Compiled with swiftc directly: `swift build` breaks on some Command Line Tools installs (its
# package manifest fails to link), and Talaria Live has no dependencies to resolve anyway.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
BIN="$WORK/TalariaLive"
ARCH="$(uname -m)"
echo "→ Compilation de Talaria Live…"
xcrun swiftc -O -swift-version 5 -target "$ARCH-apple-macos14.0" ${SDK:+-sdk "$SDK"} \
  -framework AppKit -framework ApplicationServices -framework AVFoundation -framework Carbon \
  -framework ScreenCaptureKit -framework WebKit \
  "$HERE"/Sources/TalariaLive/*.swift -o "$BIN"

echo "→ Installation dans $APP"
mkdir -p "$DEST"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/TalariaLive"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Talaria Live</string>
  <key>CFBundleDisplayName</key><string>Talaria Live</string>
  <key>CFBundleIdentifier</key><string>app.talaria.live</string>
  <key>CFBundleExecutable</key><string>TalariaLive</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.11.0</string>
  <key>CFBundleVersion</key><string>20</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Talaria Live t'écoute pour agir sur ton Mac quand tu lui parles.</string>
  <key>NSAppleEventsUsageDescription</key><string>Talaria Live lit l'adresse de la page ouverte pour ne jamais agir sur un site de banque ou d'impôts.</string>
  <key>NSLocalNetworkUsageDescription</key><string>Talaria Live établit sa connexion vocale (WebRTC) depuis ton Mac.</string>
</dict>
</plist>
PLIST

# macOS ties the permissions to the signature. With the local certificate they survive updates; without it
# (ad-hoc signature) they are tied to this exact build and must be granted again after each one.
IDENTITY="Talaria Live Local Signing"
if security find-certificate -c "$IDENTITY" >/dev/null 2>&1 && codesign --force --sign "$IDENTITY" "$APP"; then
  echo "→ Signée avec le certificat local : les autorisations macOS sont conservées d'une version à l'autre."
else
  codesign --force --sign - "$APP"
  echo "⚠ Signature provisoire : macOS redemandera les autorisations à chaque mise à jour." >&2
fi

# Tell the app where Hermes is (only if the user has not set it already).
SETTINGS_DIR="$HOME/Library/Application Support/Talaria"
mkdir -p "$SETTINGS_DIR"
if [ -n "$HERMES_BIN" ] && [ ! -f "$SETTINGS_DIR/settings.json" ]; then
  printf '{\n  "hermesPath": "%s"\n}\n' "$HERMES_BIN" > "$SETTINGS_DIR/settings.json"
fi

echo "✓ Talaria Live est installée : $APP"
echo "  Au premier lancement, autorise-la dans Réglages Système → Confidentialité et sécurité :"
echo "  Enregistrement de l'écran, Accessibilité et Micro. Puis Contrôle-Espace pour démarrer."
echo "  Vérification : \"$APP/Contents/MacOS/TalariaLive\" --selftest"
