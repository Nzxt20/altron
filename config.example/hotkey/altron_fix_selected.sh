#!/bin/bash
# Запрос к локальному Альтрону: исправить выделенный текст (инструмент selected_text).
curl -s -m 60 -X POST http://127.0.0.1:7777/api/chat -H "Content-Type: application/json" -d '{"text":"исправь выделенное"}' >/dev/null
