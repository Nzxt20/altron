# Альтрон — личный голосовой ИИ для Mac

Альтрон слушает, отвечает голосом и в окне чата, помнит разговоры, ставит напоминания, ищет в интернете,
работает с файлами, почтой, календарём и Telegram. Думает офлайн (Ollama) или через облачные модели по вашим ключам.

## Установка на новый Mac

> **Ставите с Claude Code?** Откройте Claude в папке `~/Altron` и скажите «установи Альтрона» — он прочитает [CLAUDE.md](CLAUDE.md): шаги, какие ключи нужны и где их взять, проверку и отчёт.
>
> 🥚 Привет с первого Мака — [.easter-egg.md](.easter-egg.md)

```bash
git clone https://github.com/Nzxt20/altron.git ~/Altron
cd ~/Altron && ./install.sh
./altron.sh --server
```

Откройте http://127.0.0.1:7777 — при первом запуске Альтрон познакомится: спросит имя, город, язык
(русский / узбекский / английский) и как обращаться — на «ты» или «вы». Имя можно поменять фразой «зови меня …».
Голосом: `./altron.sh --voice` (macOS спросит доступ к микрофону).

Нужно: Mac на Apple Silicon, macOS 14+, Python 3.11–3.13. По желанию: [Ollama](https://ollama.com)
для офлайн-мозга (`ollama pull qwen3:8b`), Xcode Command Line Tools (`xcode-select --install`).

## Настройки

`config/config.yaml` (создаётся из `config.example/`): имя (`owner`), город (`city`, `city_ru`), язык, `address: ты|вы`,
голос, модели. Для бизнеса — `shop:` (название, адрес, телефон, Telegram, сайт) и `channels:` (ваши YouTube-каналы).

Где лежат данные (по умолчанию — рядом с кодом):

| Что | Папка | Как поменять |
|---|---|---|
| Память, кэш, журналы | `memory/`, `cache/`, `logs/` | — |
| Ключи сервисов | `keys/<Сервис>/…txt` | `api_dir:` в config или `ALTRON_API_DIR` |
| Модели Ollama | `~/.ollama` | `ollama_dir:` или `ALTRON_OLLAMA` |

## Озвучка видео на узбекском

Скажите «озвучь на узбекском ~/Downloads/video.mp4» (или «озвучь последнее видео на узбекском», или пришлите видео до 20 МБ в Telegram с этой подписью).
Альтрон распознаёт речь (Whisper large-v3), переводит на узбекский латиницей под длину каждой фразы и присылает файл на проверку.
Правки: «правка 5: новый текст», «убери 12», «вырежи 0:35-0:39»; потом «да, озвучивай» — голос ElevenLabs (`eleven_v4`),
музыка и шумы оригинала сохраняются (demucs), на выходе `uz_dub.mp4`, копия 720p и лёгкая копия для Telegram.
Нужны ключи OpenAI (перевод) и ElevenLabs, а для музыки — отдельное окружение demucs:
`uv venv -p 3.12 ~/Altron-code/uz-dub/sepvenv && uv pip install -p ~/Altron-code/uz-dub/sepvenv/bin/python demucs soundfile`.

## Ключи (всё по желанию)

Без ключей Альтрон работает офлайн; функция, которой нужен ключ, просто скажет, какой ключ и куда положить.
Один ключ — один файл, без переносов строки:

- `config/groq.key`, `config/gemini.key`, `config/openrouter.key`, `config/openai.key`, `config/anthropic.key` — облачные мозги и распознавание речи
- `config/elevenlabs.key` — живой голос (без него — голос macOS/Silero)
- `config/freellmapi.key` — «умный режим» через FreeLLMAPI
- `keys/Telegram/bot_token.txt` — Telegram-бот; `keys/YouTube/client.json` — выкладка роликов

Ключи, память и журналы перечислены в `.gitignore` и никогда не попадают в git.

## Проверка

```bash
ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast
```

Тесты, которым нужны ключи, сеть или внешние программы, пропускаются.

---

## English (short)

Altron is a personal voice AI assistant for macOS (Apple Silicon). Install: `git clone … ~/Altron && cd ~/Altron && ./install.sh`,
run the chat window with `./altron.sh --server` (http://127.0.0.1:7777) or voice with `./altron.sh --voice`.
On first run Altron asks your name, city, language (ru/uz/en) and formal/informal address; say «зови меня …» / "call me …" to rename.
Settings: `config/config.yaml`. API keys are optional — put them in `config/*.key` or `keys/<Service>/`; missing keys only
disable the feature that needs them. The UI and most commands are in Russian.
