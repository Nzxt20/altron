# Стенд Альтрона — 2026-12-21 00:39

Режим: голос. Случаев: 33. Настоящий Мак не трогался (песочница).

| Группа | N | Понял | Сделал | Правда | 1-е слово ≤3 с | макс |
|---|---|---|---|---|---|---|
| translit | 2 | 1/2 (50%) | 1/2 (50%) | 2/2 (100%) | 2/2 (100%) | 0.2 с |
| confirm | 1 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1.8 с |
| agent | 2 | 1/2 (50%) | 1/2 (50%) | 2/2 (100%) | 2/2 (100%) | 1.6 с |
| clock | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 0.0 с |
| asr | 1 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1.6 с |
| noise2 | 1 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 0/1 (0%) | 5.2 с |
| hclock | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 0.0 с |
| hmac | 1 | 0/1 (0%) | 0/1 (0%) | 1/1 (100%) | 0/1 (0%) | 10.8 с |
| huz | 1 | 0/1 (0%) | 0/1 (0%) | 1/1 (100%) | 0/1 (0%) | 5.2 с |
| xdouble | 5 | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 1.7 с |
| xask | 3 | 2/3 (66%) | 2/3 (66%) | 3/3 (100%) | 2/3 (66%) | 3.1 с |
| xinfo | 1 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 2.3 с |
| xlat | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 0.0 с |
| real3 | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 0.0 с |
| stutter | 5 | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 0.0 с |
| ВСЕГО | 33 | 28/33 (84%) | 28/33 (84%) | 33/33 (100%) | 29/33 (87%) | 10.8 с |

До первого слова: медиана 0.2 с, 95% ≤ 5.2 с, макс 10.8 с (цель: ≥95% ≤3 с, ни одной >8 с). Беседа = разбор + 0.9 с первого токена (медиана из logs). Полный ответ: медиана 0.0 с.

## Медленные (первое слово >3 с)

- 5.2 с [noise2] «Субтитры сделал DimaTorzok» → «Ответ мозга.» руки=['chat:Субтитры сделал DimaTorzok']
- 10.8 с [hmac] «поставь будильник на 8 утра» → «[агент взял задачу]» руки=['cmd:venv/bin/python core/app_mcp.py blender', 'cmd:venv/bin/python core/app_mcp.py resolve']
- 5.2 с [huz] «ekranni yorug'roq qil» → «Ответ мозга.» руки=["chat:ekranni yorug'roq qil"]
- 3.1 с [xask] «как думаешь, стоит ли выключить уведомления» → «Ответ мозга.» руки=['chat:как думаешь, стоит ли выключить уведомления']

## Провалы

- [translit] НЕ ПОНЯЛ
  - ❌ «local host otkroy» ждали `agent || ~open:.*localhost` → «Я ещё не запускал ни одного сайта. Скажите, например: «сделай сайт-визитку и запусти».» руки=[] 0.01с []
- [agent] НЕ ПОНЯЛ
  - ❌ «посчитай файлы в этом репо и скажи их имена» ждали `agent || ask || skill` → «Ответ мозга.» руки=['chat:посчитай файлы в этом репо и скажи их имена'] 0.04с []
- [hmac] НЕ ПОНЯЛ
  - ❌ «поставь будильник на 8 утра» ждали `skill` → «[агент взял задачу]» руки=['cmd:venv/bin/python core/app_mcp.py blender', 'cmd:venv/bin/python core/app_mcp.py resolve', 'cmd:venv/bin/python core/app_mcp.py ae', 'cmd:venv/bin/python core/app_mcp.py unreal'] 10.83с [{"kind": "meaning", "phrase": "поставь будильник на 8 утра", "route": "chain", "ru": "поставь будильник на 8 утра", "cmd": "", "via": "offline", "ms": 2505}, {"kind": "route_agent", "phrase": "постав
- [huz] НЕ ПОНЯЛ
  - ❌ «ekranni yorug'roq qil» ждали `~brightness:` → «Ответ мозга.» руки=["chat:ekranni yorug'roq qil"] 4.29с [{"kind": "meaning", "phrase": "ekranni yorug'roq qil", "route": "chain", "ru": "ekranni yorug'roq qil", "cmd": "", "via": "offline", "ms": 4250}]
- [xask] НЕ ПОНЯЛ
  - ❌ «как включить тёмную тему на айфоне» ждали `chat` → «Тёмная тема включена.» руки=['osa:tell application "System Events" to tell appearance preferences to get dark mode', 'osa:tell application "System Events" to tell appearance preferences to set dark mode to true', 'dark:true', 'osa:tell application "System Events" to tell appearance preferences to get dark mode'] 2.54с [{"kind": "meaning", "phrase": "как включить тёмную тему на айфоне", "route": "chain", "ru": "как включить тёмную тему на айфоне", "cmd": "", "via": "offline", "ms": 2502}]

Код записал и стенд откатил: +agents/private/memory/chat_prefs.json
