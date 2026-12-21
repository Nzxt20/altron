#!/bin/sh
# Собрать мини-приложение «Altron Bar.app» в ~/Applications: пилюля-пульт у верхнего края экрана (core/hud.py).
# Запуск из Spotlight/Launchpad/Finder. Без значка в Dock (LSUIElement). Повторный запуск ничего не дублирует.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Applications/Altron Bar.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/AltronBar" <<RUN
#!/bin/sh
# ждём внешний диск до 60 с (приложение могли открыть сразу после входа)
i=0; while [ ! -x "$ROOT/venv/bin/python" ] && [ \$i -lt 60 ]; do sleep 1; i=\$((i+1)); done
cd "$ROOT" || exit 1
# 20.12: не exec — иначе macOS привязывает процесс к оболочке приложения и не показывает значок в строке меню
# 20.12 ux3: сторож — если пилюля упала или её убили, поднимаем снова (кроме hud.stop(): файл /tmp/altron-hud/quit)
mkdir -p /tmp/altron-hud; rm -f /tmp/altron-hud/quit
[ -e /tmp/altron-hud/guard ] && kill -0 \$(cat /tmp/altron-hud/guard) 2>/dev/null && { touch /tmp/altron-hud/show; exit 0; }   # сторож уже есть — просто показать пилюлю
nohup sh -c 'echo \$\$ > /tmp/altron-hud/guard; while :; do "$ROOT/venv/bin/python" "$ROOT/core/hud.py" 2>>/tmp/altron-hud/crash.log; c=\$?; [ -e /tmp/altron-hud/quit ] && break; [ \$c -eq 0 ] && sleep 20 || sleep 2; done' >/dev/null 2>&1 &
RUN
chmod +x "$APP/Contents/MacOS/AltronBar"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Altron Bar</string>
  <key>CFBundleDisplayName</key><string>Altron Bar</string>
  <key>CFBundleIdentifier</key><string>uz.My Shop.altron.bar</string>
  <key>CFBundleExecutable</key><string>AltronBar</string>
  <key>CFBundleIconFile</key><string>AltronBar</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
</dict></plist>
PLIST
VER="$(cat "$(cd "$(dirname "$0")/.." && pwd)"/VERSION 2>/dev/null || echo 1.0)"; /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VER" -c "Add :CFBundleVersion string $VER" "$APP/Contents/Info.plist" 2>/dev/null || true
# значок из ui/icon-512.png
if [ -f "$ROOT/ui/icon-512.png" ]; then
  T="$(mktemp -d)/AltronBar.iconset"; mkdir -p "$T"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$ROOT/ui/icon-512.png" --out "$T/icon_${s}x${s}.png" >/dev/null
  done
  iconutil -c icns "$T" -o "$APP/Contents/Resources/AltronBar.icns" 2>/dev/null || true
fi
codesign --force -s - "$APP" >/dev/null 2>&1 || true
du -sh "$APP"
