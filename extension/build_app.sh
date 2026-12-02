#!/bin/zsh
# Сборка «Альтрон.app» (AppleScript-приложение, без подписи) и, по желанию, .dmg. Сам Альтрон не запускает.
#   extension/build_app.sh            → ~/Applications/Альтрон.app
#   extension/build_app.sh --dmg      → ещё ~/Desktop/Альтрон.dmg
# Приложение: стартует значок в менюбаре (core/menubar.py), если Альтрон уже запущен — открывает чат; иначе просит запустить altron.sh.
# Первый запуск: правый клик → «Открыть» (приложение без подписи, Gatekeeper спросит один раз).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${HOME}/Applications/Альтрон.app"
SRC="$(mktemp -d)/altron.applescript"
cat > "$SRC" <<AS
on run
  set code to (do shell script "curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:7777/api/ping || true")
  if code is not "200" then
    display notification "Альтрон не запущен: запустите altron.sh" with title "Альтрон"
    return
  end if
  do shell script "pgrep -f core/menubar.py >/dev/null || (cd $ROOT && nohup venv/bin/python core/menubar.py >/dev/null 2>&1 &)"
  open location "http://127.0.0.1:7777/"
end run
AS
mkdir -p "${HOME}/Applications"
osacompile -o "$OUT" "$SRC"
echo "готово: $OUT"
if [[ "$1" == "--dmg" ]]; then
  D="$(mktemp -d)"; cp -R "$OUT" "$D/"; ln -s /Applications "$D/Applications"
  hdiutil create -volname "Альтрон" -srcfolder "$D" -ov -format UDZO "${HOME}/Desktop/Альтрон.dmg" >/dev/null
  echo "готово: ${HOME}/Desktop/Альтрон.dmg"
fi
