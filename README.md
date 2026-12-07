# Альтрон — личный голосовой ИИ для Mac

**Версия 1.0.1**

Альтрон слушает, отвечает голосом и в окне чата, помнит разговоры, ставит напоминания, ищет в интернете,
работает с файлами, почтой, календарём и Telegram. Думает через Claude (ключ Anthropic); без интернета — через Ollama, если её поставить.

## Новости

- **07.12.2026 — Unreal Engine.** К Альтрону можно подключить Unreal Engine 5 и рендерить в нём 3D-ролики про технику:
  самолёты, корабли, подлодки, танки. Подключение идёт через MCP-сервер `unreal`; такие же серверы есть для Blender,
  DaVinci Resolve и After Effects. Как установить и подключить — [docs/UNREAL.md](docs/UNREAL.md).

## Установка на новый Mac

Проще всего — открыть папку в Claude Code и сказать «установи Альтрона» (инструкция для Claude — в [CLAUDE.md](CLAUDE.md)).

> 🥚 Привет с первого Мака — [.easter-egg.md](.easter-egg.md)
>
> 🧠 Самообучение (для Claude, Codex и других ИИ-агентов) — [AGENTS.md](AGENTS.md)

Вручную:

```bash
git clone https://github.com/Nzxt20/altron.git ~/Altron
cd ~/Altron
mkdir -p config && cp <файл-с-ключом-Anthropic> config/anthropic.key   # или: export ANTHROPIC_API_KEY=…
./install.sh
```

`install.sh` всё делает сам: пакеты, настройки, автозапуск и открывает http://127.0.0.1:7777.
Альтрон работает всегда — окно чата и слух 24/7 поднимаются сами после перезагрузки. macOS один раз спросит
доступ к микрофону для «Альтрон» — нажмите «Разрешить». Вверху окна чата кнопка **«Микрофон вкл/выкл»**.

При первом разговоре Альтрон познакомится: имя, город, язык (русский / узбекский / английский), «ты» или «вы».
Голосом: «Альтрон, …» — отвечает, только когда фраза начинается с его имени.

```bash
./altron.sh --status      # что работает
./altron.sh --uninstall   # убрать автозапуск (память и файлы останутся)
./altron.sh --server      # только окно чата, без автозапуска
```

Нужно: Mac на Apple Silicon, macOS 14+, Python 3.11–3.13 (нет — установщик поставит через Homebrew),
~6 ГБ на диске (пакеты + 2,1 ГБ моделей распознавания речи, качаются один раз). Память: 16 ГБ — всё летает;
8 ГБ — работает, но слух держит ~2 ГБ моделей, а офлайн-мозг Ollama на 8 ГБ лучше не ставить.
Нужен один ключ — Anthropic. По желанию: [Ollama](https://ollama.com) для офлайн-мозга, Xcode Command Line Tools
(`xcode-select --install`) — для эхоподавления.

## Настройки

`config/config.yaml` (создаётся из `config.example/`): имя (`owner`), город (`city`, `city_ru`), язык, `address: ты|вы`,
голос, модели. Для бизнеса — `shop:` (название, адрес, телефон, Telegram, сайт) и `channels:` (ваши YouTube-каналы).

Где лежат данные (по умолчанию — рядом с кодом):

| Что | Папка | Как поменять |
|---|---|---|
| Память, кэш, журналы | `memory/`, `cache/`, `logs/` | — |
| Ключи сервисов | `keys/<Сервис>/…txt` | `api_dir:` в config или `ALTRON_API_DIR` |
| Модели Ollama | `~/.ollama` | `ollama_dir:` или `ALTRON_OLLAMA` |

## Ключи

Нужен только `config/anthropic.key` (или переменная `ANTHROPIC_API_KEY`, или папка ключей `api_dir`). Без него мозг есть, только если стоит Ollama с моделью. Остальные ключи — по желанию; без них функция, которой нужен ключ, просто скажет, какой ключ и куда положить.
Один ключ — один файл, без переносов строки:

- `config/groq.key`, `config/gemini.key`, `config/openrouter.key`, `config/openai.key`, `config/anthropic.key` — облачные мозги и распознавание речи
- `config/elevenlabs.key` — живой голос (без него — голос macOS/Silero)
- `config/freellmapi.key` — «умный режим» через FreeLLMAPI
- `keys/Telegram/bot_token.txt` — Telegram-бот; `keys/YouTube/client.json` — выкладка роликов

Ключи, память и журналы перечислены в `.gitignore` и никогда не попадают в git.

## Дополнительно (по желанию)

Расширение Chrome (`extension/`, «Загрузить распакованное»): его ID закреплён ключом в manifest, сервер пускает только его.
Своя сборка или Firefox/Safari — добавьте ID в `extension_ids: [...]` в `config/config.yaml`.

`venv/bin/python -m pip install -r requirements-optional.txt` — точнее поиск по документам (sentence-transformers),
выгрузка датасетов (pyarrow), голос в Discord (discord.py). ffmpeg для видео установщик ставит сам, если есть Homebrew.

## Проверка

```bash
ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast
```

Тесты, которым нужны ключи, сеть или внешние программы, пропускаются.

---

## English (short)

Altron is a personal voice AI assistant for macOS (Apple Silicon). Install: `git clone … ~/Altron && cd ~/Altron`, put your Anthropic key into `config/anthropic.key`, run `./install.sh`.
It starts the chat window (http://127.0.0.1:7777) and always-on listening at login; the «Микрофон» button turns the mic on/off.
On first run Altron asks your name, city, language (ru/uz/en) and formal/informal address; say «зови меня …» / "call me …" to rename.
Settings: `config/config.yaml`. API keys are optional — put them in `config/*.key` or `keys/<Service>/`; missing keys only
disable the feature that needs them. The UI and most commands are in Russian.

New: Altron can drive Unreal Engine 5 (plus Blender, DaVinci Resolve and After Effects) through its own MCP servers and render 3D vehicle videos unattended — see [docs/UNREAL.md](docs/UNREAL.md) (Russian).
