#!/bin/sh
# Собрать «Altron Mini.app» в ~/Applications (Swift + WKWebView, без Xcode-проекта).
set -e
cd "$(dirname "$0")"
APP="$HOME/Applications/Altron Mini.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# 3.0.5: путь к папке Альтрона — тот, откуда собираем (в публичной копии в исходнике стоит заглушка)
ROOTDIR="$(cd .. && pwd -P)"; SRC="$(mktemp -d)/main.swift"
# ревью Codex #33: путь вставляем как строку Swift (\\ и " экранируются), без sed-подстановки; проверка — буквальная
LIT="$(ROOTDIR="$ROOTDIR" awk 'BEGIN{s=ENVIRON["ROOTDIR"]; gsub(/\\/,"\\\\",s); gsub(/"/,"\\\"",s); print "let ROOT = \"" s "\""}')"
LIT="$LIT" awk 'BEGIN{l=ENVIRON["LIT"]} /^let ROOT = "/{print l; n++; next} {print} END{exit n!=1}' main.swift > "$SRC" \
  || { echo "build.sh: не подставился ROOT"; exit 1; }
grep -qxF "$LIT" "$SRC" || { echo "build.sh: не подставился ROOT"; exit 1; }
swiftc -O -o "$APP/Contents/MacOS/AltronMini" "$SRC" -framework Cocoa -framework WebKit -framework Carbon
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Altron Mini</string>
  <key>CFBundleDisplayName</key><string>Altron Mini</string>
  <key>CFBundleIdentifier</key><string>app.altron.mini</string>
  <key>CFBundleExecutable</key><string>AltronMini</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Альтрон слушает ваш голос в мини-чате, когда вы нажимаете кнопку голоса.</string>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
VER="$(cat ../VERSION 2>/dev/null || echo 1.0)"; /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VER" -c "Add :CFBundleVersion string $VER" "$APP/Contents/Info.plist" >/dev/null 2>&1 \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VER" "$APP/Contents/Info.plist" \
  || { echo "build.sh: не записалась версия"; exit 1; }
# V3: постоянное правило подписи (по идентификатору, а не по хешу) — macOS помнит разрешение на диск между сборками
codesign --force -s - "$APP" >/dev/null 2>&1 || { echo "build.sh: подпись не удалась"; exit 1; }
# ревью Codex #30: успех — только если приложение целое: исполняемый файл, версия и подпись
[ -x "$APP/Contents/MacOS/AltronMini" ] || { echo "build.sh: нет исполняемого файла"; exit 1; }
[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist")" = "$VER" ] || { echo "build.sh: версия не та"; exit 1; }
codesign -v "$APP" >/dev/null 2>&1 || { echo "build.sh: подпись не проверилась"; exit 1; }
du -sh "$APP"
