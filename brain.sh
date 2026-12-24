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
pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 &); sleep 3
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
say "Готово: мозг altron-14b установлен и включён. Перезапустите Альтрона (./altron.sh --restart или откройте приложение заново)."
