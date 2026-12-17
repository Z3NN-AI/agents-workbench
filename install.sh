#!/bin/bash
# Agents Workbench installer for macOS.
# Creates a Python virtual environment in this folder, installs the dependencies and
# builds "Agents Workbench.app" in ~/Applications pointing at this folder.
set -euo pipefail
cd "$(dirname "$0")"
DIR="$(pwd)"
# /Applications if we can write there (shows in Finder and Launchpad), otherwise ~/Applications.
APPS="/Applications"; [ -w "$APPS" ] || { APPS="$HOME/Applications"; mkdir -p "$APPS"; }
APP="$APPS/Agents Workbench.app"
OLD_APP="$APPS/oMLX Remote Chat.app"   # the app's first name
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' remote_chat.py)"

if [ "$(uname)" != "Darwin" ]; then echo "Agents Workbench only runs on macOS."; exit 1; fi
OS="$(sw_vers -productVersion)"
if [ "$(uname -m)" = "arm64" ] && [ "${OS%%.*}" -lt 14 ]; then   # MLX (voices and transcription) does not exist for older ones
  echo "On a Mac with Apple silicon, Agents Workbench needs macOS 14 or newer (this one has $OS)."; exit 1
fi

if command -v uv >/dev/null 2>&1; then
  echo "→ Creating the virtual environment with uv…"
  # Python 3.13: with the Mac's own one (3.9) or a very new one, some dependencies do not install
  .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null \
    || uv venv --quiet --allow-existing --python 3.13 .venv
  uv pip install --quiet --python .venv/bin/python -r requirements.txt
else
  PY="$(command -v python3 || true)"
  if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "Python 3.10 or newer is required (brew install python, or install uv)."; exit 1
  fi
  echo "→ Creating the virtual environment…"
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi

# Image Playground helper (Swift). Optional: without it the app works, just without create_image.
# (without the command line tools, swiftc is only a stub that opens a window asking to install them)
if xcode-select -p >/dev/null 2>&1 && command -v swiftc >/dev/null 2>&1; then
  echo "→ Building the image helper…"
  helper/build.sh >/dev/null 2>&1 && echo "  ✓ Image Playground helper ready" || echo "  (could not build the image helper; images will not be available)"
  helper/build_photos.sh >/dev/null 2>&1 && echo "  ✓ Photos helper ready" || echo "  (could not build the Photos helper; decide will not read the Photos app)"
else
  echo "  (no Swift compiler: install the Xcode command line tools with xcode-select --install to create images)"
fi

echo "→ Building ${APP}…"
rm -rf "$APP" "$OLD_APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp assets/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/MacOS/Agents Workbench" <<LAUNCH
#!/bin/sh
# If you move the Agents Workbench folder, run install.sh again.
exec "$DIR/.venv/bin/python" "$DIR/remote_chat.py"
LAUNCH
chmod +x "$APP/Contents/MacOS/Agents Workbench"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Agents Workbench</string>
  <key>CFBundleDisplayName</key><string>Agents Workbench</string>
  <key>CFBundleIdentifier</key><string>io.github.omlx-remote-chat</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>Agents Workbench</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>To dictate messages: what you say is turned into text on this Mac.</string>
</dict>
</plist>
PLIST
touch "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true

echo "✓ Installed in $APPS. Open “Agents Workbench” from there, Launchpad or Spotlight."
if ! PATH="$PATH:/opt/homebrew/bin:/usr/local/bin" command -v ffmpeg >/dev/null 2>&1; then
  echo "  Optional: dictation, videos and audiobooks need ffmpeg (with Homebrew: brew install ffmpeg)."
fi
