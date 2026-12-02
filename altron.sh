#!/bin/sh
# Запуск Альтрона: ./altron.sh (текст в терминале), ./altron.sh --voice (голос), ./altron.sh --server (окно чата)
cd "$(dirname "$0")"
[ -e config ] || cp -R config.example config
OLLAMA=$(command -v ollama || echo /Applications/Ollama.app/Contents/Resources/ollama)
if [ -x "$OLLAMA" ] && ! curl -s http://127.0.0.1:11434/api/version >/dev/null; then
  [ -n "$ALTRON_OLLAMA" ] && export OLLAMA_MODELS="$ALTRON_OLLAMA/models"
  mkdir -p logs; OLLAMA_HOST=127.0.0.1:11434 nohup "$OLLAMA" serve >> logs/ollama-serve.log 2>&1 &
  sleep 2
fi
if [ "$1" = "--server" ]; then exec venv/bin/python core/server.py; fi
exec venv/bin/python core/altron.py "$@"
