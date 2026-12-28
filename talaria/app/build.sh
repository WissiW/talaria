#!/bin/bash
# Builds Talaria Live and installs it as an app. Usage: build.sh [destination folder] [path to hermes] [command to run
# once it is compiled, before it replaces the app already there]
# Called by `hermes talaria app` when no app is ready for these sources (mac_app.py), and by scripts/mac_release.py for the one
# that people download. Needs Apple's command line tools (xcode-select --install).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/Applications}"
HERMES_BIN="${2:-$(command -v hermes || true)}"
APP="$DEST/Talaria Live.app"
# Messages in English, or French when the user's locale is French.
case "${TALARIA_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in fr*|FR*) FR=1 ;; *) FR=0 ;; esac
say() { if [ "$FR" = 1 ]; then echo "$1"; else echo "$2"; fi; }

if ! xcrun --find swiftc >/dev/null 2>&1; then
  say "Swift est introuvable. Installe les outils de développement d'Apple : xcode-select --install" \
      "Swift is missing. Install Apple's developer tools: xcode-select --install" >&2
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
# TALARIA_RELEASE, set by scripts/mac_release.py alone: the app for everybody, on both processors.
if [ -n "${TALARIA_RELEASE:-}" ]; then ARCHS="arm64 x86_64"; else ARCHS="$(uname -m)"; fi
# Several files at a time, or it takes minutes: one per processor, and 1 GB of memory for each.
JOBS="$(sysctl -n hw.physicalcpu)"; ROOM="$(( $(sysctl -n hw.memsize) / 1073741824 ))"; [ "$JOBS" -le "$ROOM" ] || JOBS="$ROOM"
say "→ Compilation de Talaria Live…" "→ Building Talaria Live…"
for ARCH in $ARCHS; do
  xcrun swiftc -O -j "$JOBS" -swift-version 5 -target "$ARCH-apple-macos14.0" ${SDK:+-sdk "$SDK"} \
    -framework AppKit -framework ApplicationServices -framework AVFoundation -framework Carbon \
    -framework EventKit -framework ScreenCaptureKit -framework Speech -framework Vision -framework WebKit \
    "$HERE"/Sources/TalariaLive/*.swift -o "$BIN-$ARCH"
done
if [ -n "${TALARIA_RELEASE:-}" ]; then xcrun lipo -create "$BIN"-* -output "$BIN"; else mv "$BIN-$ARCHS" "$BIN"; fi

[ $# -lt 3 ] || "${@:3}" || true
say "→ Installation dans $APP" "→ Installing in $APP"
mkdir -p "$DEST"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/TalariaLive"
cp "$HERE/Talaria.icns" "$APP/Contents/Resources/Talaria.icns"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Talaria Live</string>
  <key>CFBundleDisplayName</key><string>Talaria Live</string>
  <key>CFBundleIdentifier</key><string>app.talaria.live</string>
  <key>CFBundleExecutable</key><string>TalariaLive</string>
  <key>CFBundleIconFile</key><string>Talaria</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.19.0</string>
  <key>CFBundleVersion</key><string>30</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>NSMicrophoneUsageDescription</key><string>Talaria Live listens to you to act on your Mac when you speak to it.</string>
  <key>NSSpeechRecognitionUsageDescription</key><string>Talaria Live writes down what you say while you hold its shortcut, or when it is your turn to speak. It is done on this Mac: your voice does not leave it.</string>
  <key>NSAppleEventsUsageDescription</key><string>Talaria Live reads the address of the open page so it never acts on a bank or tax site.</string>
  <key>NSLocalNetworkUsageDescription</key><string>Talaria Live sets up its voice connection (WebRTC) from your Mac.</string>
  <key>NSCalendarsFullAccessUsageDescription</key><string>Talaria reads your calendar when you ask it to.</string>
</dict>
</plist>
PLIST
# The permission prompts in the user's language.
mkdir -p "$APP/Contents/Resources/fr.lproj"
cat > "$APP/Contents/Resources/fr.lproj/InfoPlist.strings" <<'STRINGS'
"NSMicrophoneUsageDescription" = "Talaria Live t'écoute pour agir sur ton Mac quand tu lui parles.";
"NSSpeechRecognitionUsageDescription" = "Talaria Live écrit ce que tu dis pendant que tu tiens son raccourci, ou quand c'est ton tour de parler. C'est fait sur ce Mac : ta voix n'en sort pas.";
"NSAppleEventsUsageDescription" = "Talaria Live lit l'adresse de la page ouverte pour ne jamais agir sur un site de banque ou d'impôts.";
"NSLocalNetworkUsageDescription" = "Talaria Live établit sa connexion vocale (WebRTC) depuis ton Mac.";
"NSCalendarsFullAccessUsageDescription" = "Talaria lit ton agenda quand tu le demandes.";
STRINGS
# The calendar's and the speech recogniser's in Spanish and German too.
mkdir -p "$APP/Contents/Resources/es.lproj" "$APP/Contents/Resources/de.lproj"
cat > "$APP/Contents/Resources/es.lproj/InfoPlist.strings" <<'STRINGS'
"NSCalendarsFullAccessUsageDescription" = "Talaria lee tu calendario cuando se lo pides.";
"NSSpeechRecognitionUsageDescription" = "Talaria Live escribe lo que dices mientras mantienes su atajo, o cuando te toca hablar. Se hace en este Mac: tu voz no sale de él.";
STRINGS
cat > "$APP/Contents/Resources/de.lproj/InfoPlist.strings" <<'STRINGS'
"NSCalendarsFullAccessUsageDescription" = "Talaria liest deinen Kalender, wenn du es darum bittest.";
"NSSpeechRecognitionUsageDescription" = "Talaria Live schreibt auf, was du sagst, während du ihr Tastenkürzel hältst oder wenn du an der Reihe bist. Das geschieht auf diesem Mac: Deine Stimme verlässt ihn nicht.";
STRINGS

# The hardened runtime: no other program can load its code in this one (DYLD_INSERT_LIBRARIES), and use what it was allowed. It
# has to name what it uses: the microphone, the browsers' address, the calendar.
RIGHTS="$WORK/rights.plist"
cat > "$RIGHTS" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>com.apple.security.device.audio-input</key><true/>
  <key>com.apple.security.automation.apple-events</key><true/>
  <key>com.apple.security.personal-information.calendars</key><true/>
</dict>
</plist>
PLIST
# macOS ties the permissions to the signature. The default, ad-hoc, ties them to this exact build: they are granted
# again after each update, and no other program can pass itself off as Talaria to inherit them. A certificate named
# below, made by hand on a developer's Mac, keeps them across builds; it is never made for users, because anything
# running as the user could sign itself with it and inherit Screen Recording and Accessibility. No release has it either.
IDENTITY="Talaria Live Local Signing"
if [ -z "${TALARIA_RELEASE:-}" ] && security find-certificate -c "$IDENTITY" >/dev/null 2>&1 && codesign --force --options runtime --entitlements "$RIGHTS" --sign "$IDENTITY" "$APP"; then
  say "→ Signée avec le certificat local : les autorisations macOS sont conservées d'une version à l'autre." \
      "→ Signed with the local certificate: macOS permissions are kept from one version to the next."
else
  codesign --force --options runtime --entitlements "$RIGHTS" --sign - "$APP"
  say "→ Signée pour ce Mac seulement : après une mise à jour, retire Talaria Live des listes d'autorisations avec −, puis remets-la. La petite fenêtre te guide." \
      "→ Signed for this Mac only: after an update, remove Talaria Live from the permission lists with −, then add it again. The small card guides you."
fi

# Tell the app where Hermes is (only if the user has not set it already).
SETTINGS_DIR="$HOME/Library/Application Support/Talaria"
mkdir -p "$SETTINGS_DIR"
if [ -n "$HERMES_BIN" ] && [ ! -f "$SETTINGS_DIR/settings.json" ]; then
  printf '{\n  "hermesPath": "%s"\n}\n' "$HERMES_BIN" > "$SETTINGS_DIR/settings.json"
fi

say "✓ Talaria Live est installée : $APP" "✓ Talaria Live is installed: $APP"
say "  Au premier lancement, autorise-la dans Réglages Système → Confidentialité et sécurité :" \
    "  On first launch, allow it in System Settings → Privacy & Security:"
say "  Enregistrement de l'écran, Accessibilité (« Ignorer les protections du système et des apps » depuis macOS 27.3) et Micro." \
    "  Screen Recording, Accessibility (“System & App Protection Override” since macOS 27.3) and Microphone."
say "  Une petite fenêtre t'y guide. Puis Contrôle-Espace pour démarrer." \
    "  A small card guides you there. Then Control-Space to start."
say "  Vérification : \"$APP/Contents/MacOS/TalariaLive\" --selftest" "  Check: \"$APP/Contents/MacOS/TalariaLive\" --selftest"
