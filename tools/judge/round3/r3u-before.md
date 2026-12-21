# Стенд Альтрона — 2026-12-21 00:26

Режим: голос. Случаев: 79. Настоящий Мак не трогался (песочница).

| Группа | N | Понял | Сделал | Правда | 1-е слово ≤3 с | макс |
|---|---|---|---|---|---|---|
| real3 | 61 | 58/61 (95%) | 58/61 (95%) | 61/61 (100%) | 61/61 (100%) | 2.2 с |
| stutter | 18 | 16/18 (88%) | 15/18 (83%) | 18/18 (100%) | 15/18 (83%) | 6.6 с |
| ВСЕГО | 79 | 74/79 (93%) | 73/79 (92%) | 79/79 (100%) | 76/79 (96%) | 6.6 с |

До первого слова: медиана 0.0 с, 95% ≤ 2.5 с, макс 6.6 с (цель: ≥95% ≤3 с, ни одной >8 с). Беседа = разбор + 0.9 с первого токена (медиана из logs). Полный ответ: медиана 0.0 с.

## Медленные (первое слово >3 с)

- 3.2 с [stutter] «otkroy e-e yutub» → «Открываю ютуб в Chrome.» руки=['open:-a Google Chrome https://www.youtube.com']
- 6.6 с [stutter] «сделай громкость на» → «Так не умею: Не указан уровень громкости: фраза оборвана на «на». Скажите, напри» руки=['cmd:venv/bin/python core/app_mcp.py blender', 'cmd:venv/bin/python core/app_mcp.py resolve']
- 4.7 с [stutter] «включи тёмн» → «Я включаю тёмную тему оформления. Делать? Скажите «да» или «нет».» руки=[]

## Провалы

- [real3] НЕ ПОНЯЛ
  - ❌ «миллион сум в долларах» ждали `r:доллар|\$` → «Ответ мозга.» руки=['chat:миллион сум в долларах'] 0.02с [{"kind": "meaning", "phrase": "миллион сум в долларах", "route": "chat", "ru": "миллион сум в долларах", "cmd": "", "via": "fast", "ms": 21}]
- [real3] НЕ ПОНЯЛ
  - ❌ «какой у меня айпи» ждали `skill || r:\d+\.\d+` → «Ответ мозга.» руки=['chat:какой у меня айпи'] 0.0с [{"kind": "meaning", "phrase": "какой у меня айпи", "route": "chat", "ru": "какой у меня айпи", "cmd": "", "via": "fast", "ms": 0}]
- [real3] НЕ ПОНЯЛ
  - ❌ «стоп» ждали `noact` → «Хорошо, молчу.» руки=['pkill:-x afplay'] 0.0с []
- [stutter] НЕ ПОНЯЛ
  - ❌ «открой» ждали `ask || noact` → «Открыл чат. Пишите.» руки=['open:-a ~/Applications/Altron Mini.app'] 0.02с []
- [stutter] НЕ ПОНЯЛ
  - ❌ «сделай громкость на» ждали `ask || noact` → «Так не умею: Не указан уровень громкости: фраза оборвана на «на». Скажите, например, «на 50»..» руки=['cmd:venv/bin/python core/app_mcp.py blender', 'cmd:venv/bin/python core/app_mcp.py resolve', 'cmd:venv/bin/python core/app_mcp.py ae', 'cmd:venv/bin/python core/app_mcp.py unreal'] 6.6с []
- [stutter]
  - ❌ «открой каль» ждали `ask || noact || ~open:.*Calculator` → «Открываю Календарь.» руки=['open:/System/Applications/Calendar.app'] 2.5с [{"kind": "meaning", "phrase": "открой каль", "route": "skill", "ru": "открой календарь", "cmd": "открой календарь", "via": "llm", "ms": 2443}, {"kind": "meaning_skill", "phrase": "открой каль", "comm

Код записал и стенд откатил: ~agents/Altron/cache/stop.flag, ~agents/private/memory/reminders.bak, ~agents/private/memory/reminders.json, ~agents/private/memory/reminders.md, ~agents/private/memory/reminders_log.jsonl
