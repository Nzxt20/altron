#!/bin/sh
# Запуск Альтрона.
#   ./altron.sh             — разговор текстом в терминале
#   ./altron.sh --server    — только окно чата http://127.0.0.1:7777
#   ./altron.sh --voice     — голос в этом терминале
#   ./altron.sh --service   — всё сразу и навсегда: окно чата + слух 24/7 (так его запускает автозапуск)
#   ./altron.sh --status    — что работает
#   ./altron.sh --uninstall — убрать автозапуск и остановить (файлы и память не трогает)
cd "$(dirname "$0")" || exit 1
DIR=$(pwd -P)
[ -f .altron.env ] && . ./.altron.env          # порт и папка флагов (пишет install.sh)
PORT=${ALTRON_PORT:-7777}
APP_DIR=${ALTRON_APP_DIR:-"$HOME/Library/Application Support/Altron"}
LABEL=${ALTRON_LABEL:-local.altron.home}
PY="$DIR/venv/bin/python"
export ALTRON_PORT="$PORT" ALTRON_APP_DIR="$APP_DIR"
mkdir -p logs "$APP_DIR"
[ -e config/config.yaml ] || { mkdir -p config; cp -Rn config.example/ config/; }

up() { /usr/bin/curl -s -m 3 -o /dev/null "http://127.0.0.1:$PORT/api/status"; }
log() { echo "$(date '+%F %T') $*" >> logs/service.log; }

start_ollama() {
  OLLAMA=$(command -v ollama || echo /Applications/Ollama.app/Contents/Resources/ollama)
  if [ -x "$OLLAMA" ] && ! /usr/bin/curl -s -m 2 http://127.0.0.1:11434/api/version >/dev/null; then
    [ -n "$ALTRON_OLLAMA" ] && export OLLAMA_MODELS="$ALTRON_OLLAMA/models"
    OLLAMA_HOST=127.0.0.1:11434 nohup "$OLLAMA" serve >> logs/ollama-serve.log 2>&1 &
    sleep 2
  fi
}

start_server() {   # окно чата; уже отвечает — не трогаем
  up && return 0
  nohup "$PY" -u core/server.py >> logs/ui.log 2>&1 &
  i=0; while [ $i -lt 60 ] && ! up; do sleep 1; i=$((i+1)); done
  up
}

case "$1" in
  --server) start_ollama; exec "$PY" core/server.py ;;
  --status)
    if up; then echo "окно чата: работает → http://127.0.0.1:$PORT"; else echo "окно чата: не отвечает"; fi
    if pgrep -f "$PY -u .*core/listen.py" >/dev/null; then echo "слух: слушает 24/7"
    elif pgrep -f "$PY -u .*core/greeter.py" >/dev/null; then echo "слух: микрофон выключен кнопкой"
    else echo "слух: не запущен"; fi
    if tail -40 logs/listen.log 2>/dev/null | grep -q "ТИШИНА"; then
      echo "  ВНИМАНИЕ: микрофон молчит — Системные настройки → Конфиденциальность → Микрофон → включите «Альтрон»"; fi
    [ -d cache/hf/hub ] || echo "  ВНИМАНИЕ: нет моделей распознавания речи — запустите ./install.sh ещё раз"
    if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then echo "автозапуск: включён ($LABEL)"; else echo "автозапуск: нет"; fi
    exit 0 ;;
  --uninstall)
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
    rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
    pkill -f "$DIR/altron.sh --service" 2>/dev/null
    pkill -f "$PY -u" 2>/dev/null
    rm -rf "$APP_DIR/service.lock"
    echo "Автозапуск убран, Альтрон остановлен. Папка $DIR и память остались."
    exit 0 ;;
  --service) ;;
  *) start_ollama; exec "$PY" core/altron.py "$@" ;;
esac

# ---------- служба: один экземпляр ----------
LOCK="$APP_DIR/service.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  old=$(cat "$LOCK/pid" 2>/dev/null)
  # живой ли хозяин замка: после перезагрузки тот же PID может достаться чужой программе — сверяем имя
  if [ -n "$old" ] && ps -o command= -p "$old" 2>/dev/null | grep -q "altron.sh --service"; then exit 0; fi
  rm -rf "$LOCK"; mkdir "$LOCK" || exit 0
fi
echo $$ > "$LOCK/pid"
WATCH=""
trap '[ -n "$WATCH" ] && kill $WATCH 2>/dev/null; rm -rf "$LOCK"; exit 0' INT TERM
trap 'rm -rf "$LOCK"' EXIT

while [ ! -x "$PY" ]; do sleep 10; done      # папка на внешнем диске — ждём, пока подключат
log "служба: старт (порт $PORT)"
start_ollama
start_server || log "окно чата не поднялось за 60 с — смотрите logs/ui.log"

# сторож окна чата: 3 неудачи подряд (по 20 с) — перезапуск
( fails=0
  while true; do
    sleep 20
    if up; then fails=0
    elif ! pgrep -f "$PY -u core/server.py" >/dev/null; then
      log "окно чата не запущено (процесс завершён) — запуск"; start_server; fails=0; continue   # не ждать 3 проверки
    else fails=$((fails+1)); fi
    if [ $fails -ge 3 ]; then
      log "окно чата зависло (процесс жив, не отвечает 1 мин) — стек потоков в logs/ui.log, перезапуск"
      pkill -USR1 -f "$PY -u core/server.py"; sleep 1          # server.py пишет, где завис (faulthandler)
      pkill -f "$PY -u core/server.py"
      i=0; while [ $i -lt 25 ] && pgrep -f "$PY -u core/server.py" >/dev/null; do sleep 1; i=$((i+1)); done
      pkill -9 -f "$PY -u core/server.py"; sleep 1           # мягкая остановка ждёт ответы до 20 с — потом силой
      start_server; fails=0
    fi
  done ) &
WATCH=$!

# страховка кнопки: флаг и процесс разошлись дольше 3 с (кнопку нажали, пока слух загружался) — закрыть,
# цикл ниже сразу запустит нужное
( n=0
  while true; do
    sleep 1
    if { [ -f "$APP_DIR/mic_off" ] && pgrep -f "$PY -u .*core/listen.py" >/dev/null; } ||
       { [ ! -f "$APP_DIR/mic_off" ] && pgrep -f "$PY -u .*core/greeter.py" >/dev/null; }; then n=$((n+1)); else n=0; fi
    if [ $n -ge 3 ]; then
      log "кнопка микрофона: переключаю слух"
      : > "$APP_DIR/.mic_switch"          # метка: это мы закрыли слух, а не он упал (пауза не растёт)
      pkill -f "$PY -u .*core/(listen|greeter).py"; sleep 2
      pkill -9 -f "$PY -u .*core/(listen|greeter).py" 2>/dev/null; n=0   # слух не закрылся за 2 с — силой (приватность)
    fi
  done ) &
WATCH="$WATCH $!"

# слух 24/7. Кнопка «Микрофон» в окне чата ставит/убирает файл mic_off —
# listen.py и greeter.py сами меняются местами за ~1 с. Упал — поднимаем; падает часто — паузы растут до 2 мин.
pause=2
while true; do
  t0=$(date +%s)
  # 21.12 audit #36: журнал слуха > 10 МБ — в listen.log.1 (как rot в launch.sh)
  if [ -f logs/listen.log ] && [ "$(stat -f %z logs/listen.log 2>/dev/null || echo 0)" -gt 10485760 ]; then mv -f logs/listen.log logs/listen.log.1; fi
  if [ -f "$APP_DIR/mic_off" ]; then
    "$PY" -u core/greeter.py >> logs/listen.log 2>&1
  else
    "$PY" -u core/listen.py >> logs/listen.log 2>&1
  fi
  code=$?
  if [ $(( $(date +%s) - t0 )) -ge 120 ]; then pause=2                    # проработал 2+ мин — не «частые падения»
  elif [ $code -ne 0 ]; then pause=$(( pause * 2 )); [ $pause -gt 120 ] && pause=120; fi
  # код 137/143 сам по себе — это нехватка памяти (jetsam) или чужой kill: пауза растёт; наше переключение — сразу
  if [ $code -eq 0 ] || [ -f "$APP_DIR/.mic_switch" ]; then pause=2; rm -f "$APP_DIR/.mic_switch"; fi                                               # кнопка/смена режима — сразу
  log "слух вышел (код $code) — перезапуск через $pause с"
  sleep $pause
done
