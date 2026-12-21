#!/bin/sh
# Собрать «Altron Mini.app» в ~/Applications (Swift + WKWebView, без Xcode-проекта).
set -e
cd "$(dirname "$0")"
APP="$HOME/Applications/Altron Mini.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -o "$APP/Contents/MacOS/AltronMini" main.swift -framework Cocoa -framework WebKit -framework Carbon
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Altron Mini</string>
  <key>CFBundleDisplayName</key><string>Altron Mini</string>
  <key>CFBundleIdentifier</key><string>uz.My Shop.altron.mini</string>
  <key>CFBundleExecutable</key><string>AltronMini</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Альтрон слушает ваш голос в мини-чате, когда вы нажимаете кнопку голоса.</string>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
VER="$(cat "$(cd "$(dirname "$0")/.." && pwd)"/VERSION 2>/dev/null || echo 1.0)"; /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VER" -c "Add :CFBundleVersion string $VER" "$APP/Contents/Info.plist" 2>/dev/null || true
# V3: постоянное правило подписи (по идентификатору, а не по хешу) — macOS помнит разрешение на диск между сборками
codesign --force -s - -r='designated => identifier "uz.My Shop.altron.mini"' "$APP" >/dev/null 2>&1 || codesign --force -s - "$APP" >/dev/null 2>&1 || true
du -sh "$APP"
