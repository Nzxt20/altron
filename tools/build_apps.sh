#!/bin/sh
# 22.12: собрать «Altron Bar.app» (пилюля) и «Altron Mini.app» (чёлка + мини-чат) в ~/Applications на любом Маке.
# Зовут install.sh и обновление (core/update_check.py). Mini собирается swiftc из Command Line Tools;
# их нет — Bar всё равно ставится, а Mini — после «xcode-select --install» и повторного запуска этого файла.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
sh "$ROOT/tools/build_bar.sh" >/dev/null && echo "  Altron Bar.app — готово" || echo "  Altron Bar.app не собрался"
if xcrun --find swiftc >/dev/null 2>&1 || command -v swiftc >/dev/null 2>&1; then
  if sh "$ROOT/mini/build.sh" >/dev/null 2>&1; then
    echo "  Altron Mini.app — готово"
  else
    echo "  Altron Mini.app не собрался: запустите вручную sh mini/build.sh и пришлите вывод"; exit 2
  fi
else
  echo "  Нет компилятора Swift (Command Line Tools). Без него нет чёлки и мини-чата."
  echo "  Поставьте: xcode-select --install   — затем: sh tools/build_apps.sh"
  exit 3
fi
