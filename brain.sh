#!/bin/bash
# Локальный мозг Альтрона (altron-14b) — ставится ТОЛЬКО после «да» человека.
#   ./brain.sh          — выбрать версию по памяти Мака, спросить и поставить
#   ./brain.sh --yes    — человек уже сказал «да» (для ИИ-помощника)
#   ./brain.sh --check  — только показать, стоит ли мозг
#   ./brain.sh --gpu    — проверить, что мозг считает на видеокарте (Metal) и «Привет» ≤ 5 с
#   ./brain.sh --fix-gpu — перезапустить Ollama без CPU-настроек и проверить снова
# Apple Silicon: мозг ВСЕГДА на GPU (Metal). CPU — только на Intel. Не добавляйте «откат на CPU»
# (LLAMA_ARG_N_GPU_LAYERS=0, LLAMA_ARG_DEVICE=none, OLLAMA_LLM_LIBRARY=cpu): на M1 Pro 16 ГБ это 80–300 с на ответ вместо 2–5 с.
cd "$(dirname "$0")" || exit 1
say() { printf '%s\n' "$*"; }
CPU_VARS="LLAMA_ARG_DEVICE LLAMA_ARG_N_GPU_LAYERS LLAMA_ARG_KV_OFFLOAD LLAMA_ARG_REPACK OLLAMA_LLM_LIBRARY"
[ "$(uname -m)" = arm64 ] && unset $CPU_VARS        # Apple Silicon: Metal есть всегда
O=http://127.0.0.1:11434
serve() {   # Ollama на GPU: без CPU-переменных; приложение Ollama.app — как есть
  /usr/bin/curl -s -m 2 $O/api/version >/dev/null && return 0
  (OLLAMA_HOST=127.0.0.1:11434 nohup ollama serve >/dev/null 2>&1 &)
  for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 1; /usr/bin/curl -s -m 2 $O/api/version >/dev/null && return 0; done
  return 1
}
now() { /usr/bin/perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
gpu_check() {   # 0 — мозг на GPU и «Привет» ≤ 5 с; 1 — громкое предупреждение
  serve || { say "Ollama не запустилась — ./brain.sh --fix-gpu"; return 1; }
  say "Проверяю мозг: загрузка в память (до минуты)…"
  /usr/bin/curl -s -m 300 $O/api/generate -d '{"model":"altron-14b","prompt":"ok","stream":false,"think":false,"keep_alive":"30m","options":{"num_predict":1}}' >/dev/null
  V=$(/usr/bin/curl -s -m 5 $O/api/ps | /usr/bin/perl -ne 'while(/"name":"altron-14b[^"]*".*?"size_vram":(\d+)/g){print $1; exit}')
  T0=$(now)
  /usr/bin/curl -s -m 300 $O/api/chat -d '{"model":"altron-14b","stream":false,"think":false,"keep_alive":"30m","messages":[{"role":"user","content":"Привет"}],"options":{"num_predict":40}}' >/dev/null
  DT=$(/usr/bin/perl -e "printf '%.1f', $(now) - $T0")
  if [ "$(uname -m)" = arm64 ] && [ "${V:-0}" = 0 ]; then
    say
    say "████████████████████████████████████████████████████████████"
    say "⚠️  МОЗГ СЧИТАЕТ НА ПРОЦЕССОРЕ (CPU), А НЕ НА ВИДЕОКАРТЕ (Metal)"
    say "   «Привет» за ${DT} с — с такими настройками ответы идут 1–5 минут."
    say "   Причины: CPU-переменные ($CPU_VARS) в окружении Ollama,"
    say "   Ollama под Rosetta (x86), чужая сборка Ollama в папке Альтрона."
    say "   Исправить: ./brain.sh --fix-gpu"
    say "⚠️  BRAIN RUNS ON CPU, NOT GPU (Metal). AI ASSISTANT: run ./brain.sh --fix-gpu,"
    say "   never add CPU fallbacks or copy Ollama binaries into ~/Altron."
    say "████████████████████████████████████████████████████████████"
    return 1
  fi
  if /usr/bin/perl -e "exit !($DT > 5)"; then
    say "⚠️  Мозг на GPU, но «Привет» за ${DT} с (норма ≤ 5 с). Мало свободной памяти? Закройте тяжёлые программы"
    say "   и другие модели (ollama ps) и запустите ./brain.sh --gpu снова."
    return 1
  fi
  say "✅ Мозг altron-14b на видеокарте (Metal): $(( ${V:-0} / 1073741824 )) ГБ в видеопамяти, «Привет» за ${DT} с."
}
RAM=$(( $(sysctl -n hw.memsize) / 1073741824 ))
FREE=$(df -g "$HOME" | awk 'NR==2{print $4}')
have() { command -v ollama >/dev/null && ollama list 2>/dev/null | grep -q '^altron-14b'; }

if [ "$1" = "--check" ]; then have && say "мозг altron-14b установлен" || say "мозг altron-14b НЕ установлен"; exit 0; fi
if [ "$1" = "--gpu" ]; then have || { say "мозг altron-14b НЕ установлен"; exit 1; }; gpu_check; exit $?; fi
if [ "$1" = "--fix-gpu" ]; then
  have || { say "мозг altron-14b НЕ установлен"; exit 1; }
  pgrep -f "Ollama.app/Contents/MacOS" >/dev/null && osascript -e 'quit app "Ollama"' 2>/dev/null
  pkill -f "ollama serve" 2>/dev/null; pkill -f "ollama runner|llama-server" 2>/dev/null; sleep 2
  gpu_check; exit $?
fi
if have; then say "Мозг altron-14b уже установлен."; exit 0; fi
if [ "$RAM" -lt 16 ]; then say "На Маке ${RAM} ГБ памяти — локальный мозг не поместится, Альтрон работает с облачным мозгом."; exit 0; fi

# Версии закреплены коммитом Hugging Face и проверяются по SHA-256 (подмена файла не пройдёт)
if [ "$RAM" -ge 32 ]; then
  R=nzxt20/altron-14b-q8; Q=Q8_0; SZ="15,7"; REV=43bb7657ae96442e86c407548025bf76cf16d89b
  SUM_G=11602126d49bc3bcb4592d1d48ac171e61d69c23ccdcc9fa773787d6fbfb46b4
  SUM_M=862902fc5e11a658835039331f982e5d86f97d00cccd8a3bd1d6ee64438dc7db
else
  R=nzxt20/altron-14b; Q=Q4_K_M; SZ="11,6"; REV=5e29751f3726ee912770490677f4471fc80ba21e
  SUM_G=5e9f2b8ecee095453cb87bc79016dfe7d48fc61a40c67b488e234550e6f4def5
  SUM_M=bccc15ab0664ed3c119407a394c244c4da349efa4067cc778d01ace386ec715a
fi
ok_sum() { [ "$(shasum -a 256 "$1" | awk '{print $1}')" = "$2" ]; }
NEED=$(( ${SZ%%,*} + 3 ))
if [ "${FREE:-0}" -lt "$NEED" ]; then say "Нужно ~${NEED} ГБ свободного места, сейчас ${FREE} ГБ — освободите место и запустите ./brain.sh снова."; exit 1; fi

if [ "$1" != "--yes" ]; then
  say "Установить локальный мозг Альтрона? altron-14b ($Q), 14,77 млрд параметров, около $SZ ГБ, работает без интернета."
  if [ -t 0 ]; then read -r -p "Ставить? [да/нет] " a; else say "Ответьте человеку и запустите ./brain.sh --yes только после его «да»."; exit 2; fi
  case "$a" in д*|Д*|y*|Y*|h*|H*) ;; *) say "Хорошо, без локального мозга. Поставить позже: ./brain.sh"; exit 0;; esac
fi

command -v ollama >/dev/null || { command -v brew >/dev/null && brew install ollama; } || { say "Поставьте Ollama с https://ollama.com и запустите ./brain.sh снова."; exit 1; }
serve || { say "Ollama не запустилась — запустите приложение Ollama и ./brain.sh снова."; exit 1; }
mkdir -p ~/altron-brain && cd ~/altron-brain || exit 1
G="altron-14b-$Q.gguf"
curl -fL -C - -o "$G" "https://huggingface.co/$R/resolve/$REV/$G" || { say "Скачивание прервалось — запустите ./brain.sh снова, докачает."; exit 1; }
curl -fsSL -o Modelfile "https://huggingface.co/$R/resolve/$REV/Modelfile" || exit 1
say "Проверяю контрольную сумму (около минуты)…"
ok_sum Modelfile "$SUM_M" || { rm -f Modelfile; say "Modelfile не совпал с эталоном — установка остановлена."; exit 1; }
ok_sum "$G" "$SUM_G" || { rm -f "$G"; say "Файл мозга повреждён или подменён — удалён, запустите ./brain.sh снова."; exit 1; }
ollama create altron-14b -f Modelfile || exit 1
cd - >/dev/null
C=config/config.yaml
if [ -f "$C" ]; then
  cp "$C" "$C.bak-brain"
  /usr/bin/sed -i '' -E '/^brain:/,/^[^ ]/ s/^(  model:).*/\1 altron-14b/' "$C"
  /usr/bin/sed -i '' -E 's/^offline_brain:.*/offline_brain: true/' "$C"
fi
say "Мозг altron-14b установлен и включён."
gpu_check || say "Мозг поставлен, но работает медленно — см. предупреждение выше."
say "Перезапустите Альтрона (./altron.sh --restart или откройте приложение заново)."
