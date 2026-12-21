# Записка от r3-bugs для r3-honest (`core/server.py`)

## 1. Снятая модель в меню моделей чата
`core/server.py:478` — `OPENAI_MODELS = ["gpt-6-luna", "gpt-5-mini"]`.
OpenAI снял `gpt-5-mini`: ответ 404 `model_not_found` (проверено 21.12 одним запросом).
Если хозяин выберет её в меню — каждый ответ чата упадёт.
Правка: `OPENAI_MODELS = ["gpt-6-luna", "gpt-5.4-mini"]`. Новая модель отвечает (проверено),
но `reasoning_effort` у неё только `none/low/medium/high/xhigh` — `minimal` даёт 400. Если где-то в server.py
для openai шлётся `minimal`, заменить на `none`.

## 2. Диктовка в окне чата: модель «слова/языка» не скачана
`core/server.py` ≈1123–1133, функция `recognize` (запасной путь, когда `voice_asr.recognize` упал).
`whisper_wake: mlx-community/whisper-base-mlx` из config.yaml нет ни в `cache/hf`, ни в `~/.cache/huggingface`,
а `HF_HUB_OFFLINE=1` → `whisper_mlx_error` «Cannot find an appropriate cached snapshot folder» (2 раза 21.12, 00:10 и 00:11),
дальше уходит в CPU faster-whisper (медленнее в разы).
Правка: для определения языка брать уже скачанную модель, если base нет:
`wake = A.CFG.get("whisper_wake", ...)` → если папки `cache/hf/hub/models--` + `wake.replace("/", "--")` нет,
`wake = A.CFG.get("whisper_mlx", "mlx-community/whisper-small-mlx")` (small есть в `cache/hf`).
Ключи `asr_*`/voice_asr не трогать.

## от bug-hunt (21.12 ~01:40)
- (сделано самим bug-hunt после сужения задачи: guard.py теперь в моей зоне)

- r3-robust (срок 21.12, 11435): сейчас `brain.url` = 11434, на второй Мак из `core/` никто не ходит. Если `brain.url` переключат на `127.0.0.1:11435`, откат на 11434 за 2 с есть только в `voice_brain` (`VB._ollama_base()`: проверка `/api/version` за 1,5 с, кэш 30 с). Без отката: `server.py:547,661` — замените на `voice_brain._ollama_base()`.

## От fix-live-2112 (`core/task_agent.py`)
- 12:26:48 ослышка «Порезагружи, альтрон, навлённые альтрон загружи, потом продолжай» (= «перезагрузи Альтрон, обновлённого загрузи») ушла в `task_agent` (папка Altron-code), агент взял чужой flask-демо и вслух сказал: «Следующая команда опасная, после чужого текста (web): cd не в белом списке; (lsof не в белом списке; curl…», затем прочитал bash-код.
- Код вслух теперь глушит голос (`voice.clean` → `codey`), но вопрос об опасной команде надо говорить коротко: «Команда с риском, подтвердить?», а список «не в белом списке» — только на экран.

## От fix-live-2112: «Тирпиц» из мини-чата молча потерялся (`core/server.py`, просьба ux-2)
- 10:29:19 и 10:32:27 `heard` пришли из `/api/transcribe` (мини-чат, не listen.py): «Расскажи о корабле Beeswark/Tirpitz» → `meaning route=chat` → `model_fallback gemini 429` → дальше ни `llm`, ни ответа. Первый запрос висел ~4,5 мин (следующая запись `search_slow` по нему только в 10:33:55, ответ haiku в 10:34:20 — видимо, повтор окна после рестарта).
- 10:32:53 `greeter_start`+`notify_start`+`ui_start` разом = перезапуск сервера (через 34 с после `code_saved` live_tools/netwatch/voice_brain) — висящий /api/chat пропал без ответа.
- Нужно: (1) у /api/chat общий предел ~12 с — не дождались мозга → «Модели сейчас заняты, повторю через минуту» и повтор в фоне; (2) при старте сервера ответить на незавершённые rid «Связь прервалась до ответа — спросите ещё раз» (как `_rid_replay`), чтобы чёлка не висела на «Слушаю».
