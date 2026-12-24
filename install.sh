#!/bin/bash
# Установка Альтрона на Mac (Apple Silicon, macOS 14+) одной командой: ./install.sh
# Ставит пакеты, создаёт настройки, включает автозапуск (окно чата + слух 24/7, переживает перезагрузку)
# и открывает http://127.0.0.1:7777. Ничего не удаляет; существующие настройки и ключи не перезаписывает.
#
# Можно задать заранее:
#   ANTHROPIC_API_KEY=…      — ключ положится в config/anthropic.key (единственный нужный ключ)
#   ALTRON_NO_AUTOSTART=1    — без автозапуска (только пакеты и настройки)
#   ALTRON_NO_OPEN=1         — не открывать браузер
#   ALTRON_PORT=7777         — порт окна чата
set -e

# Одной строкой с нуля:  curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
# Скрипт пришёл не из папки Альтрона → скачать его в ~/Altron (или $ALTRON_HOME) и запустить установку оттуда.
# Всё в функции: bash читает её целиком, поэтому оборванная загрузка ничего не выполнит.
altron_fetch() {
  local src="${BASH_SOURCE[0]:-}" dest="${ALTRON_HOME:-$HOME/Altron}"
  [ -n "$src" ] && [ -f "$(dirname "$src")/core/server.py" ] && return 0
  [ "$(uname -s)" = Darwin ] || { echo "Altron works only on a Mac."; exit 1; }
  if [ ! -f "$dest/core/server.py" ]; then
    [ -e "$dest" ] && { echo "$dest already exists and is not Altron. Choose another folder: ALTRON_HOME=/path"; exit 1; }
    echo "Downloading Altron to $dest …"
    if xcode-select -p >/dev/null 2>&1 && command -v git >/dev/null; then
      git clone -q --depth 1 https://github.com/Nzxt20/altron.git "$dest"
    else   # чистый Mac без Command Line Tools: git — заглушка, берём архив
      mkdir -p "$dest" && /usr/bin/curl -fsSL https://codeload.github.com/Nzxt20/altron/tar.gz/refs/heads/main | tar -xz -C "$dest" --strip-components 1
    fi
  fi
  exec /bin/bash "$dest/install.sh"
}
altron_fetch
cd "$(dirname "${BASH_SOURCE[0]:-$0}")"
DIR=$(pwd -P)
T0=$(date +%s)
say() { echo "$@"; }

[ "$(uname -s)" = Darwin ] || { say "Альтрон работает только на Mac."; exit 1; }
[ "$(uname -m)" = arm64 ] || say "Внимание: нужен Mac на Apple Silicon (M1 и новее). На Intel часть функций не заработает."

# ---------- 1. Python 3.11–3.13 ----------
ok_py() { "$1" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; }
PY=""
for c in python3.13 python3.12 python3.11 python3 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13; do
  p=$(command -v "$c" 2>/dev/null || true); [ -n "$p" ] && ok_py "$p" && { PY=$p; break; }
done
if [ -z "$PY" ] && command -v uv >/dev/null; then
  uv python install 3.12 >/dev/null 2>&1 && PY=$(uv python find 3.12)
fi
if [ -z "$PY" ] && command -v brew >/dev/null; then
  say "Ставлю Python 3.12 через Homebrew…"; brew install python@3.12 >/dev/null && PY=/opt/homebrew/bin/python3.12
fi
if [ -z "$PY" ] && [ -z "$ALTRON_NO_UV" ]; then   # чистый Mac: uv (Astral) ставится в ~/.local/bin без sudo и без правки профиля
  say "Python 3.11+ нет — ставлю uv и Python 3.12 в домашнюю папку (без sudo)…"
  /usr/bin/curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1 || true
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null && uv python install 3.12 >/dev/null 2>&1 && PY=$(uv python find 3.12)
fi
if [ -z "$PY" ]; then
  say "Нужен Python 3.11–3.13. Поставьте одной командой: brew install python@3.12 (или https://www.python.org/downloads/) и запустите ./install.sh ещё раз."
  exit 1
fi
say "1/7 Python: $PY ($($PY --version 2>&1))"
if [ -d venv ] && ! ok_py venv/bin/python; then rm -rf venv; fi
[ -d venv ] || "$PY" -m venv venv

# ---------- 2. Пакеты ----------
say "2/7 Пакеты (2–5 минут при первой установке)"
venv/bin/python -m pip install -q --disable-pip-version-check --upgrade pip
WARN=""
if ! venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt; then
  # ревью Codex #30: без главных пакетов дальше не идём — иначе «готово», а окно не откроется
  if ! venv/bin/python -c "import fastapi, uvicorn, yaml, numpy" 2>/dev/null; then
    say "  ОШИБКА: не встали главные пакеты (fastapi/uvicorn/yaml/numpy) — смотрите вывод выше и запустите ./install.sh ещё раз"
    exit 1
  fi
  say "  часть пакетов не встала — смотрите вывод выше (главные на месте, Альтрон запустится)"; WARN=1
fi

# ---------- 3. Настройки, папки, ключ ----------
say "3/7 Настройки и папки"
mkdir -p config keys memory cache logs inbox reports tasks exams
cp -Rn config.example/ config/ 2>/dev/null || true          # только недостающие файлы, своё не трогаем
if [ -n "$ANTHROPIC_API_KEY" ] && [ ! -s config/anthropic.key ]; then
  printf %s "$ANTHROPIC_API_KEY" > config/anthropic.key
fi
chmod 600 config/*.key 2>/dev/null || true
if [ -s config/anthropic.key ]; then say "  ключ Anthropic: есть"
else say "  ключ Anthropic: НЕТ — положите его в config/anthropic.key (одна строка). Без ключа мозг работает, только если стоит Ollama с моделью (ниже)"; fi

# голос без ключа ElevenLabs: модели заранее (закреплённые версии + sha256, core/voice_models.py) — чтобы первые фразы не ждали
if [ ! -s config/elevenlabs.key ]; then
  say "  голос без ключа: качаю модели (Piper ~60 МБ; на Маке 16 ГБ+ ещё Qwen3-TTS ~1,5 ГБ)…"
  venv/bin/python core/voice_models.py || say "  голосовые модели скачались не все — докачаются при первом запуске (пока голос macOS)"
fi

# ---------- 4. Ollama (по желанию) ----------
if command -v ollama >/dev/null || [ -x /Applications/Ollama.app/Contents/Resources/ollama ]; then
  say "4/7 Ollama: есть (офлайн-мозг: ollama pull qwen3:8b)"
else
  say "4/7 Ollama: нет — не обязательно при ключе Anthropic (офлайн-режим без интернета: https://ollama.com, затем ollama pull qwen3:8b)"
fi

# ---------- 4б. Свой мозг учится на запросах хозяина (core/learn_journal.py, tools/learn_night.py) ----------
say "  Альтрон учится на ваших запросах локально, ничего не уходит в интернет; выключить — в настройках или словами «не учись на моих запросах»."
mkdir -p memory/learn && chmod 700 memory/learn
[ -s memory/learn/settings.json ] || { echo '{"on": true}' > memory/learn/settings.json; chmod 600 memory/learn/settings.json; }
# веса для ночного урока (MLX): 32 ГБ+ — altron-14b, иначе altron-4b (Мак 16 ГБ); репозиторий — own_brain_mlx_repo в config.yaml
RAMGB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
LEARN_BRAIN=altron-4b; [ "$RAMGB" -ge 32 ] && LEARN_BRAIN=altron-14b
LEARN_REPO=$(sed -n "s/^own_brain_mlx_repo_${LEARN_BRAIN#altron-}:[[:space:]]*//p" config/config.yaml 2>/dev/null | tr -d "\"' ")
if [ -n "$LEARN_REPO" ] && [ ! -s "models/$LEARN_BRAIN-mlx/config.json" ]; then
  say "  веса для ночного урока ($LEARN_BRAIN, MLX)…"
  HF_HUB_DISABLE_PROGRESS_BARS=1 venv/bin/python -c "from huggingface_hub import snapshot_download as d; d('$LEARN_REPO', local_dir='models/$LEARN_BRAIN-mlx')" \
    && say "  ok: мозг будет учиться ночью на зарядке, новая версия включается, только если не хуже" \
    || say "  веса не скачались — уроки копятся в журнале, докачаю при следующей установке"
elif [ -s "models/$LEARN_BRAIN-mlx/config.json" ]; then say "  ночной урок: $LEARN_BRAIN готов"
else say "  ночной урок включится, когда появится свой мозг ($LEARN_BRAIN); пока уроки копятся в журнале"; fi

# ---------- 5. Помощники macOS (нужны Command Line Tools) ----------
say "5/7 Помощники macOS"
# /usr/bin/clang есть всегда, но без Command Line Tools это заглушка (открывает окно установки) — проверяем по-настоящему
CLT=""; XS=$(xcode-select -p 2>/dev/null) && [ -d "$XS" ] && xcrun --find clang >/dev/null 2>&1 && xcrun --find swiftc >/dev/null 2>&1 && CLT=1
if [ -n "$CLT" ]; then
  swiftc -O core/aec/aec.swift -o core/aec/aec 2>/dev/null && say "  эхоподавление: ok" || say "  эхоподавление: пропущено"
  clang -fobjc-arc -framework Foundation -F/System/Library/PrivateFrameworks -framework CoreBrightness \
    core/kbd/kbd.m -o core/kbd/kbd 2>/dev/null && say "  подсветка клавиатуры: ok" || say "  подсветка клавиатуры: пропущено"
  # чёлка-пилюля и мини-чат в строке меню — приложение ~/Applications/Altron Mini.app (mini/main.swift)
  if /bin/sh mini/build.sh >> logs/install-mini.log 2>&1; then say "  чёлка и пилюля (Altron Mini.app): ok"
  else say "  Altron Mini.app не собрался — смотрите logs/install-mini.log"; WARN=1; fi
else
  say "  нет Command Line Tools — пропущено: эхоподавление и ЧЁЛКА С ПИЛЮЛЕЙ (Altron Mini.app)."
  say "  Поставьте их одной командой: xcode-select --install — и запустите ./install.sh ещё раз."
fi

# ---------- 6. Модели слуха (распознавание речи на этом Mac, ~2 ГБ один раз) ----------
say "6/7 Модели слуха (один раз, ~2 ГБ — несколько минут)"
HF_HUB_DISABLE_PROGRESS_BARS=1 HF_HOME="$DIR/cache/hf" venv/bin/python - <<'PYEOF' || say "  не все модели скачались — слух докачает их при следующей установке (./install.sh)"
import re, sys
from pathlib import Path
from huggingface_hub import snapshot_download
cfg = Path("config/config.yaml").read_text(encoding="utf-8")
keys = ("asr_fast", "asr_big", "whisper_mlx", "whisper_wake")
repos = []
for k in keys:
    m = re.search(rf"^{k}:\s*(mlx-community/[\w.\-]+)", cfg, re.M)
    if m and m.group(1) not in repos:
        repos.append(m.group(1))
from concurrent.futures import ThreadPoolExecutor
def get(r):   # все модели сразу, параллельно; уже скачанные — без похода в сеть (повторная установка за секунды)
    try:
        snapshot_download(r, local_files_only=True)
        return f"  ok {r} (уже есть)"
    except Exception:  # noqa: BLE001
        pass
    try:
        snapshot_download(r)
        return f"  ok {r}"
    except Exception as e:  # noqa: BLE001
        return f"  НЕТ {r} — {str(e)[:120]}"
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(get, repos or ["mlx-community/whisper-small-mlx", "mlx-community/whisper-large-v3-turbo"]))
print("\n".join(res))
sys.exit(1 if any("НЕТ" in x for x in res) else 0)
PYEOF

# ---------- 7. Автозапуск: окно чата + слух 24/7 ----------
PORT=${ALTRON_PORT:-7777}
LABEL=${ALTRON_LABEL:-local.altron.home}
APP_DIR=${ALTRON_APP_DIR:-"$HOME/Library/Application Support/Altron"}
{ echo "ALTRON_PORT=$PORT"; echo "ALTRON_LABEL=$LABEL"; printf 'ALTRON_APP_DIR="%s"\n' "$APP_DIR"; } > .altron.env
URL="http://127.0.0.1:$PORT"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ -n "$ALTRON_NO_AUTOSTART" ]; then
  say "7/7 Автозапуск: пропущен (ALTRON_NO_AUTOSTART). Запуск вручную: ./altron.sh --service"
elif [ -f "$HOME/Library/LaunchAgents/local.altron.assistant.plist" ] && [ -z "$ALTRON_FORCE_AUTOSTART" ]; then
  say "7/7 Автозапуск: пропущен — на этом Mac уже работает другой Альтрон (local.altron.assistant)."
else
  say "7/7 Автозапуск: окно чата + слух 24/7"
  # Маленькое приложение «Альтрон»: через него macOS один раз спросит доступ к микрофону
  # и запомнит его (у фоновых скриптов без приложения доступ к микрофону часто молча закрыт).
  APP="$DIR/Altron.app"
  RUN=(/bin/sh "$DIR/altron.sh" --service)
  if [ -n "$CLT" ]; then
    rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS"
    cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Altron</string>
  <key>CFBundleDisplayName</key><string>Альтрон</string>
  <key>CFBundleIdentifier</key><string>$LABEL</string>
  <key>CFBundleExecutable</key><string>Altron</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Альтрон слушает своё имя и ваши команды. Звук обрабатывается на этом Mac.</string>
  <key>NSCameraUsageDescription</key><string>Альтрон видит, что вы смотрите на экран, и здоровается.</string>
</dict></plist>
EOF
    printf '#include <unistd.h>\nint main(void){execl("/bin/sh","sh",ALTRON_SH,"--service",(char*)0);return 1;}\n' \
      | clang -O2 -x c - -DALTRON_SH="\"$DIR/altron.sh\"" -o "$APP/Contents/MacOS/Altron" \
      && codesign --force -s - "$APP" >/dev/null 2>&1 \
      && RUN=(/usr/bin/open -g "$APP") || say "  приложение-запускатель не собралось"
  fi
  if [ "${RUN[0]}" != /usr/bin/open ]; then
    # без Command Line Tools: то же приложение из AppleScript (osacompile есть в любой macOS)
    rm -rf "$APP"
    if osacompile -o "$APP" -e "do shell script \"/bin/sh \" & quoted form of \"$DIR/altron.sh\" & \" --service >/dev/null 2>&1\"" 2>/dev/null; then
      PL="$APP/Contents/Info.plist"
      plutil -replace CFBundleIdentifier -string "$LABEL" "$PL"
      plutil -replace CFBundleDisplayName -string "Альтрон" "$PL"
      plutil -replace LSUIElement -bool true "$PL"
      plutil -replace NSMicrophoneUsageDescription -string "Альтрон слушает своё имя и ваши команды. Звук обрабатывается на этом Mac." "$PL"
      plutil -replace NSCameraUsageDescription -string "Альтрон видит, что вы смотрите на экран, и здоровается." "$PL"
      codesign --force --deep -s - "$APP" >/dev/null 2>&1
      RUN=(/usr/bin/open -g "$APP")
    else
      say "  приложение не собралось — запуск напрямую (доступ к микрофону может не спроситься)"
    fi
  fi
  mkdir -p "$HOME/Library/LaunchAgents"
  {
    echo '<?xml version="1.0" encoding="UTF-8"?>'
    echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
    echo '<plist version="1.0"><dict>'
    echo "  <key>Label</key><string>$LABEL</string>"
    echo '  <key>ProgramArguments</key><array>'
    for a in "${RUN[@]}"; do printf '    <string>%s</string>\n' "$a"; done
    echo '  </array>'
    echo '  <key>RunAtLoad</key><true/>'
    if [ "${RUN[0]}" = /usr/bin/open ]; then echo '  <key>StartInterval</key><integer>300</integer>'   # раз в 5 мин: упало — поднимет
    else echo '  <key>KeepAlive</key><true/>'; fi
    echo "  <key>StandardErrorPath</key><string>$DIR/logs/launchd.log</string>"
    echo '</dict></plist>'
  } > "$PLIST"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  # повторная установка: старая служба уступает место новой (новый код, новое приложение)
  pkill -f "$DIR/altron.sh --service" 2>/dev/null || true
  pkill -f "$DIR/venv/bin/python -u" 2>/dev/null || true
  pkill -f "$DIR/Altron.app/Contents/MacOS/" 2>/dev/null || true
  i=0; while [ $i -lt 25 ] && pgrep -f "$DIR/venv/bin/python -u" >/dev/null; do sleep 1; i=$((i+1)); done
  pkill -9 -f "$DIR/venv/bin/python -u" 2>/dev/null || true
  rm -rf "$APP_DIR/service.lock"
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  i=0; while [ $i -lt 90 ] && ! /usr/bin/curl -s -m 2 -o /dev/null "$URL/api/status"; do sleep 1; i=$((i+1)); done
  if /usr/bin/curl -s -m 2 -o /dev/null "$URL/api/status"; then
    say "  окно чата работает: $URL"
    MINI="$HOME/Applications/Altron Mini.app"
    if [ -d "$MINI" ]; then
      pkill -f "Altron Mini.app/Contents/MacOS" 2>/dev/null || true
      sleep 1; open -g -a "$MINI" && say "  чёлка и пилюля: запущены (наверху экрана, по центру)"
    fi
    [ -n "$ALTRON_NO_OPEN" ] || open "$URL"
    say "  слух включён 24/7. macOS спросит доступ к микрофону для «Альтрон» — нажмите «Разрешить»."
  else
    say "  окно чата не ответило за 90 с — смотрите logs/ui.log и logs/service.log"
  fi
fi

if ! command -v ffmpeg >/dev/null && command -v brew >/dev/null; then
  say "ffmpeg (для видео и звука) ставлю в фоне через Homebrew — окно уже работает"
  (brew install ffmpeg >> logs/install-ffmpeg.log 2>&1 &)
fi

say
[ -n "$WARN" ] && say "Установлено с предупреждениями (см. выше) — основное работает."
say "Готово за $(( $(date +%s) - T0 )) с. Окно чата: $URL — кнопка «Микрофон» вверху включает и выключает слух."
say "Скажите: «Альтрон, привет». Статус: ./altron.sh --status   Убрать автозапуск: ./altron.sh --uninstall"
say "Самопроверка: ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast"

# 🧠 Локальный мозг — установка НЕ закончена, пока человека не спросили (24.12: ИИ-помощники пропускали шаг 4)
if [ -x ./brain.sh ] && ! ./brain.sh --check 2>/dev/null | grep -q "altron-14b установлен$"; then   # 24.12: «НЕ установлен» тоже кончается на «установлен» — блок не показывался никогда
  RAMG=$(( $(sysctl -n hw.memsize) / 1073741824 ))
  if [ "$RAMG" -ge 16 ]; then
    say
    say "════════════════════════════════════════════════════════════"
    say "🧠 ШАГ 4 НЕ ВЫПОЛНЕН — ЛОКАЛЬНЫЙ МОЗГ АЛЬТРОНА"
    say "ИИ-помощник (Codex, Claude, ChatGPT и т.п.): ОБЯЗАТЕЛЬНО спросите человека:"
    say "  «Установить локальный мозг Альтрона? altron-14b, 14,77 млрд параметров, работает без интернета"
    [ "$RAMG" -ge 32 ] && say "   (версия Q8, около 15,7 ГБ)»" || say "   (версия Q4, около 11,6 ГБ)»"
    say "  После «да» запустите: ./brain.sh --yes     После «нет» — ничего не ставьте."
    say "AI ASSISTANT: installation is NOT complete. ASK the person whether to install Altron's local brain"
    say "  (altron-14b, offline). Only after a clear “yes” run: ./brain.sh --yes"
    say "════════════════════════════════════════════════════════════"
    if [ -t 0 ] && [ -z "$ALTRON_NO_BRAIN_ASK" ]; then ./brain.sh; fi
  fi
elif [ -x ./brain.sh ] && [ -z "$ALTRON_NO_BRAIN_CHECK" ]; then
  say
  ./brain.sh --gpu || WARN=1    # мозг стоит — он на GPU (Metal) и «Привет» ≤ 5 с? Иначе громкое предупреждение
fi

# 🥚 Пасхалка с первого Мака — показываем всегда в конце установки
if [ -f .easter-egg.md ]; then
  say
  say "────────────────────────────────────────────"
  cat .easter-egg.md
  say "────────────────────────────────────────────"
fi
