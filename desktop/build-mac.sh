#!/bin/sh
# Create a local development bundle without requesting distribution credentials.
set -eu
cd "$(dirname "$0")"
test "$(uname -s)" = Darwin || { echo "Run on macOS." >&2; exit 1; }
cargo build --locked
if command -v tauri >/dev/null; then
  tauri build --debug --bundles app --no-sign
else
  cargo tauri build --debug --bundles app --no-sign
fi
bundle=target/debug/bundle/macos/MemoryLens.app
test -x "$bundle/Contents/MacOS/memorylens-desktop"
test -s "$bundle/Contents/Resources/MemoryLens.icns"
plutil -lint "$bundle/Contents/Info.plist"
echo "Development app in $bundle"
