# Стенд Альтрона — 2026-12-21 00:29

Режим: голос. Случаев: 83. Настоящий Мак не трогался (песочница).

| Группа | N | Понял | Сделал | Правда | 1-е слово ≤3 с | макс |
|---|---|---|---|---|---|---|
| real3 | 63 | 63/63 (100%) | 63/63 (100%) | 63/63 (100%) | 62/63 (98%) | 3.8 с |
| stutter | 20 | 20/20 (100%) | 20/20 (100%) | 20/20 (100%) | 19/20 (95%) | 4.1 с |
| ВСЕГО | 83 | 83/83 (100%) | 83/83 (100%) | 83/83 (100%) | 81/83 (97%) | 4.1 с |

До первого слова: медиана 0.0 с, 95% ≤ 1.7 с, макс 4.1 с (цель: ≥95% ≤3 с, ни одной >8 с). Беседа = разбор + 0.9 с первого токена (медиана из logs). Полный ответ: медиана 0.0 с.

## Медленные (первое слово >3 с)

- 3.8 с [real3] «Сделай чуть-чуть потиже, жена спит» → «Громкость 40.» руки=['osa:output volume of (get volume settings)', 'osa:set volume output volume 40']
- 4.1 с [stutter] «поставь поставь громкость на сорок» → «Громкость 40.» руки=['osa:output volume of (get volume settings)', 'osa:set volume output volume 40']

## Провалы


Код записал и стенд откатил: ~agents/private/memory/intents.jsonl, ~agents/Altron/cache/stop.flag, ~agents/private/memory/reminders.bak, ~agents/private/memory/reminders.json, ~agents/private/memory/reminders.md, ~agents/private/memory/reminders_log.jsonl
