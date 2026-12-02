#!/bin/bash
# Установка Альтрона на Mac (Apple Silicon, macOS 14+). Ничего не удаляет; ключи не трогает.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)
echo "1/5 Python: $PY ($($PY --version 2>&1))"
[ -d venv ] || "$PY" -m venv venv
echo "2/5 Пакеты из requirements.txt (несколько минут)"
venv/bin/python -m pip install -q --upgrade pip
venv/bin/python -m pip install -q -r requirements.txt || echo "  часть пакетов не встала — смотрите вывод выше (Альтрон запустится и без них)"
echo "3/5 Настройки и папки"
if [ ! -e config ]; then cp -R config.example config; echo "  создана папка config/ из config.example/"; fi
mkdir -p keys memory cache logs inbox reports tasks exams
echo "4/5 Ollama (локальный мозг без интернета, по желанию)"
if command -v ollama >/dev/null || [ -x /Applications/Ollama.app/Contents/Resources/ollama ]; then
  echo "  есть. Модели: ollama pull qwen3:8b && ollama pull nomic-embed-text"
else
  echo "  нет — поставьте с https://ollama.com, если нужен офлайн-режим"
fi
echo "5/5 Маленькие помощники macOS (нужны Xcode Command Line Tools: xcode-select --install)"
if command -v swiftc >/dev/null; then
  swiftc -O core/aec/aec.swift -o core/aec/aec 2>/dev/null && echo "  эхоподавление: ok" || echo "  эхоподавление: пропущено"
  clang -fobjc-arc -framework Foundation -F/System/Library/PrivateFrameworks -framework CoreBrightness \
    core/kbd/kbd.m -o core/kbd/kbd 2>/dev/null && echo "  подсветка клавиатуры: ok" || echo "  подсветка клавиатуры: пропущено"
else
  echo "  swiftc нет — пропущено (не обязательно)"
fi
echo
echo "Готово. Ключи сервисов (по желанию) — см. README, раздел «Ключи»."
echo "Запуск окна чата:   ./altron.sh --server     → http://127.0.0.1:7777"
echo "Голосом:            ./altron.sh --voice"
echo "Самопроверка:       ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast"
