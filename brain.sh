#!/bin/bash
# Локальный мозг Альтрона (altron-14b) — ставится ТОЛЬКО после «да» человека.
#   ./brain.sh          — выбрать версию по памяти Мака, спросить и поставить
#   ./brain.sh --yes    — человек уже сказал «да» (для ИИ-помощника)
#   ./brain.sh --check  — только показать, стоит ли мозг
cd "$(dirname "$0")" || exit 1
say() { printf '%s\n' "$*"; }
RAM=$(( $(sysctl -n hw.memsize) / 1073741824 ))
FREE=$(df -g "$HOME" | awk 'NR==2{print $4}')
have() { command -v ollama >/dev/null && ollama list 2>/dev/null | grep -q '^altron-14b'; }

if [ "$1" = "--check" ]; then have && say "мозг altron-14b установлен" || say "мозг altron-14b НЕ установлен"; exit 0; fi
if have; then say "Мозг altron-14b уже установлен."; exit 0; fi
if [ "$RAM" -lt 16 ]; then say "На Маке ${RAM} ГБ памяти — локальный мозг не поместится, Альтрон работает с облачным мозгом."; exit 0; fi

if [ "$RAM" -ge 32 ]; then R=nzxt20/altron-14b-q8; Q=Q8_0; SZ="15,7"; else R=nzxt20/altron-14b; Q=Q4_K_M; SZ="11,6"; fi
NEED=$(( ${SZ%%,*} + 3 ))
if [ "${FREE:-0}" -lt "$NEED" ]; then say "Нужно ~${NEED} ГБ свободного места, сейчас ${FREE} ГБ — освободите место и запустите ./brain.sh снова."; exit 1; fi

if [ "$1" != "--yes" ]; then
  say "Установить локальный мозг Альтрона? altron-14b ($Q), 14,77 млрд параметров, около $SZ ГБ, работает без интернета."
  if [ -t 0 ]; then read -r -p "Ставить? [да/нет] " a; else say "Ответьте человеку и запустите ./brain.sh --yes только после его «да»."; exit 2; fi
  case "$a" in д*|Д*|y*|Y*|h*|H*) ;; *) say "Хорошо, без локального мозга. Поставить позже: ./brain.sh"; exit 0;; esac
fi

command -v ollama >/dev/null || { command -v brew >/dev/null && brew install ollama; } || { say "Поставьте Ollama с https://ollama.com и запустите ./brain.sh снова."; exit 1; }
pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 &); sleep 3
mkdir -p ~/altron-brain && cd ~/altron-brain || exit 1
curl -fL -C - -o "altron-14b-$Q.gguf" "https://huggingface.co/$R/resolve/main/altron-14b-$Q.gguf" || { say "Скачивание прервалось — запустите ./brain.sh снова, докачает."; exit 1; }
curl -fsSL -o Modelfile "https://huggingface.co/$R/resolve/main/Modelfile" || exit 1
ollama create altron-14b -f Modelfile || exit 1
cd - >/dev/null
C=config/config.yaml
if [ -f "$C" ]; then
  cp "$C" "$C.bak-brain"
  /usr/bin/sed -i '' -E '/^brain:/,/^[^ ]/ s/^(  model:).*/\1 altron-14b/' "$C"
  /usr/bin/sed -i '' -E 's/^offline_brain:.*/offline_brain: true/' "$C"
fi
say "Готово: мозг altron-14b установлен и включён. Перезапустите Альтрона (./altron.sh --restart или откройте приложение заново)."
