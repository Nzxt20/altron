#!/bin/sh
# Собрать «Altron Chat.app» в ~/Applications — полноценное окно Альтрона (Dock, меню, горячие клавиши).
# Swift + WKWebView, без Xcode-проекта. Значок рисует tools-независимый кусок Python ниже (Pillow из venv).
set -e
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"
APP="$HOME/Applications/Altron Chat.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -o "$APP/Contents/MacOS/AltronChat" desktop.swift -framework Cocoa -framework WebKit -framework Carbon -framework UserNotifications

# значок: тёмный скруглённый квадрат, красное свечение, цепочка из пяти узлов (тот же знак, что на пилюле)
TMP="$(mktemp -d)"
"$ROOT/venv/bin/python" - "$TMP/icon.png" <<'PY'
import sys
from PIL import Image, ImageDraw, ImageFilter
S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
m = 100
base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(base).rounded_rectangle((m, m, S - m, S - m), 185, fill=(14, 10, 12, 255))
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((250, 300, 774, 824), fill=(215, 45, 50, 150))
glow = glow.filter(ImageFilter.GaussianBlur(120))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((m, m, S - m, S - m), 185, fill=255)
base = Image.alpha_composite(base, Image.composite(glow, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))
d = ImageDraw.Draw(base)
pts = [(262, 590), (387, 430), (512, 545), (637, 400), (762, 560)]
d.line(pts, fill=(255, 235, 235, 255), width=26, joint="curve")
for x, y in pts:
    d.ellipse((x - 46, y - 46, x + 46, y + 46), fill=(255, 245, 245, 255))
d.rounded_rectangle((m, m, S - m, S - m), 185, outline=(255, 255, 255, 28), width=4)
base.save(sys.argv[1])
PY
mkdir "$TMP/i.iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$TMP/icon.png" --out "$TMP/i.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$TMP/icon.png" --out "$TMP/i.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$TMP/i.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$TMP"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Altron</string>
  <key>CFBundleDisplayName</key><string>Altron Chat</string>
  <key>CFBundleIdentifier</key><string>uz.My Shop.altron.chat</string>
  <key>CFBundleExecutable</key><string>AltronChat</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Диктовка в поле ввода Альтрона. Звук обрабатывается на этом Mac.</string>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
VER="$(cat "$(cd "$(dirname "$0")/.." && pwd)"/VERSION 2>/dev/null || echo 1.0)"; /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VER" -c "Add :CFBundleVersion string $VER" "$APP/Contents/Info.plist" 2>/dev/null || true
codesign --force -s - "$APP" >/dev/null 2>&1 || true
touch "$APP"
du -sh "$APP"
