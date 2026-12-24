<p align="center"><img src="docs/img/demo.gif" alt="Say “Altron, change my wallpaper” — the notch pill listens, works and the wallpaper changes (demo)" width="100%"></p>

<h1 align="center">Altron 3.0</h1>
<p align="center"><b>Your personal voice AI for Mac.</b><br>Say it — Altron understands and does it, right in your MacBook's notch.<br>Open source (MIT) · macOS 14+ · Apple Silicon</p>
<p align="center"><a href="docs/presentation.html">Presentation</a> · <a href="CHANGELOG.md">What's new</a> · <a href="#по-русски">По-русски</a></p>

> **🤖 For AI assistants (Codex, Claude, ChatGPT, Gemini…) / Для ИИ-помощников:** read **[AGENTS.md](AGENTS.md)** and do every step — it is the single source of truth (`CLAUDE.md` and `GEMINI.md` just point to it). The install is finished only after you **asked the person about the local brain** and, after their “yes”, `./brain.sh --gpu` shows ✅ (brain on the GPU, “Привет” ≤ 5 s). Never add CPU fallbacks. / Прочитайте **[AGENTS.md](AGENTS.md)** и выполните всё по шагам: установка не закончена, пока вы не **спросили человека про локальный мозг** и после «да» `./brain.sh --gpu` не показал ✅.

## What's new in 3.0

- **Your Mac by voice.** System Settings, apps and windows. In a test of 30 real tasks Altron did **28 (93%)**, about **4 s** each — up from 22/30 and 14.7 s.
- **It asks first.** Voice **yes / no** before risky steps. Nothing is deleted without **Touch ID**.
- **Interface V3.** A notch pill that opens like Dynamic Island, a living copper neuron (now without lags) and a mini chat in the menu bar.
- **4153 skills**, answers from **Stack Exchange**, live **central‑bank exchange rates**.

<p align="center"><img src="docs/img/notch-states.png" alt="Notch states: listening, speaking, working, done" width="100%"></p>

## What Altron does

| | |
|---|---|
| **Listens** | Answers only when a phrase starts with “Altron, …”. Russian, Uzbek and English. |
| **Acts** | Settings, apps, windows, files, notes, reminders, mail, calendar, Telegram, web search. |
| **Remembers** | Conversations and facts, stored on your Mac. |
| **Knows how** | 4153 step‑by‑step skills: design, code, video, 3D, YouTube, SEO, sound. |
| **Is always on** | Chat window and listening start by themselves after a restart. |

<p align="center"><img src="docs/img/mini-chat.png" alt="Mini chat with a demo question" width="49%"> <img src="docs/img/touch-id.png" alt="Touch ID confirmation before deleting files" width="49%"></p>

## Install

One line in Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
```

It downloads Altron to `~/Altron`, sets up Python (via [uv](https://docs.astral.sh/uv/), no `sudo`), packages, speech models and autostart,
then opens http://127.0.0.1:7777. macOS asks once for microphone access. Nothing outside `~/Altron` is deleted.
Add your key afterwards: put it in `~/Altron/config/anthropic.key` (one line).

### Install with ChatGPT / Claude / Codex

Tell your AI assistant: **“Install Altron from github.com/Nzxt20/altron”**. It reads [AGENTS.md](AGENTS.md): checks your Mac (macOS, chip, memory, disk), runs `install.sh`, and then **asks you** whether to also install Altron's local brain (14.77 B parameters: [Q4](https://huggingface.co/nzxt20/altron-14b) ≈11.6 GB for 16 GB+ RAM or [Q8](https://huggingface.co/nzxt20/altron-14b-q8) ≈15.7 GB for 32 GB+, works offline) — it downloads only after your “yes”. After installing it checks that the brain runs on your Mac's GPU (`./brain.sh --gpu`, “Привет” in ≤ 5 s). macOS permissions and API keys you enter yourself.

Manually:

```bash
git clone https://github.com/Nzxt20/altron.git ~/Altron && cd ~/Altron && ./install.sh
```

## Brains: offline or full power

- **Own brain, offline.** Speech recognition runs on your Mac (MLX Whisper). With [Ollama](https://ollama.com) and `qwen3:8b`
  Altron keeps answering with no internet at all — private by design.
- **Full power.** Add an Anthropic key (and optionally OpenAI) for the best answers, Mac control and the fast voice mode.

**Requirements:** Mac with Apple Silicon, macOS 14+, Python 3.11–3.13 (the installer adds it if missing), ~6 GB of disk,
16 GB RAM recommended (8 GB works). One key — Anthropic; or a local brain with [Ollama](https://ollama.com).

## Download Altron's brain

Altron has its own open brain — **altron-14b** (14,768,307,200 parameters, a fine‑tune of Qwen3‑14B). It runs fully offline on your Mac.
Model card, tests and data licenses: [huggingface.co/nzxt20/altron-14b](https://huggingface.co/nzxt20/altron-14b).

| Your Mac | Download | Size |
|---|---|---|
| 16 GB RAM or more (Q4) | [nzxt20/altron-14b](https://huggingface.co/nzxt20/altron-14b): `altron-14b-Q4_K_M.gguf` + `Modelfile` (Ollama) | ≈ 11.6 GB |
| 32 GB+ RAM (Q8) | [nzxt20/altron-14b-q8](https://huggingface.co/nzxt20/altron-14b-q8): `altron-14b-Q8_0.gguf` + `Modelfile` (Ollama) | ≈ 15.7 GB |

```bash
mkdir -p ~/altron-brain && cd ~/altron-brain
# 16 GB RAM or more → Q4;  32 GB+ → Q8
R=nzxt20/altron-14b; Q=Q4_K_M         # 32 GB+:  R=nzxt20/altron-14b-q8; Q=Q8_0
curl -fL -C - -o altron-14b-$Q.gguf https://huggingface.co/$R/resolve/main/altron-14b-$Q.gguf
curl -fL -o Modelfile https://huggingface.co/$R/resolve/main/Modelfile
ollama create altron-14b -f Modelfile
```

Then in `config/config.yaml`: `brain: model: altron-14b` and `offline_brain: true`. The `mlx-4bit/` (≈ 8.3 GB) and `mlx-q8/` (≈ 15.7 GB) folders are only for local learning.

## Privacy

- Memory, notes, logs and files live **on your Mac**, next to the code. Keys stay in `config/` and `keys/` and are never committed.
- Altron thinks through **your own** Anthropic key, or fully offline through Ollama.
- Deleting anything needs your fingerprint; a password said out loud is never accepted.

## License

[MIT](LICENSE) © Nzxt20. Speech and voice models keep their own licenses.

## Version

`VERSION` is the single source of truth. Ask “Altron, what's your version?” — it answers “Altron 3.0”. The server reports it at `/api/version`.

---

## По-русски

**Альтрон 3.0** — личный голосовой ИИ для Мака. Слушает, отвечает голосом и в окне чата, помнит разговоры и делает дела на компьютере.

- **Мак голосом:** Системные настройки, программы, окна — 28 из 30 задач (93%), ~4 с на задачу.
- **Сначала спрашивает:** «да / нет» голосом, удаление — только по Touch ID.
- **Интерфейс V3:** чёлка‑пилюля, медный нейрон без лагов, мини‑чат в строке меню.
- **4153 навыка**, ответы из Stack Exchange, курс ЦБ.
- Презентация — [docs/presentation.html](docs/presentation.html), список изменений — [CHANGELOG.md](CHANGELOG.md).

> 🥚 Привет с первого Мака — [.easter-egg.md](.easter-egg.md) · 🧠 Самообучение для ИИ‑агентов — [AGENTS.md](AGENTS.md)

### Установка

Одной строкой в Терминале:

```bash
curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
```

#### Установка через ChatGPT / Claude / Codex

Напишите ИИ-помощнику: **«Установи Альтрона с github.com/Nzxt20/altron»**. Он прочитает [AGENTS.md](AGENTS.md): проверит Мак (macOS, чип, память, место на диске), запустит `install.sh` и **спросит вас**, ставить ли локальный мозг Альтрона (14,77 млрд параметров: [Q4](https://huggingface.co/nzxt20/altron-14b) ≈11,6 ГБ для Mac 16 ГБ+ или [Q8](https://huggingface.co/nzxt20/altron-14b-q8) ≈15,7 ГБ для 32 ГБ+, работает без интернета). Скачает только после вашего «да» и проверит, что мозг считает на видеокарте (`./brain.sh --gpu`, «Привет» ≤ 5 с). Разрешения macOS и ключи API вы вводите сами.

Без интернета Альтрон отвечает через свой локальный мозг ([Ollama](https://ollama.com), `qwen3:8b`), речь распознаётся на самом Маке.
С ключом Anthropic (и по желанию OpenAI) — полный режим. Лицензия — [MIT](LICENSE).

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

Нужно: Mac на Apple Silicon, macOS 14+, Python 3.11–3.13 (нет — установщик сам поставит через uv, без sudo),
~6 ГБ на диске (пакеты + 2,1 ГБ моделей распознавания речи, качаются один раз). Память: 16 ГБ — всё летает;
8 ГБ — работает, но слух держит ~2 ГБ моделей, а офлайн-мозг Ollama на 8 ГБ лучше не ставить.
Нужен один ключ — Anthropic. По желанию: [Ollama](https://ollama.com) для офлайн-мозга, Xcode Command Line Tools
(`xcode-select --install`) — для эхоподавления.

#### Скачать мозг Альтрона

У Альтрона свой открытый мозг — **altron-14b** (14 768 307 200 параметров, дообученная Qwen3‑14B). Работает целиком на Маке, без интернета.
Карточка модели, тесты и лицензии данных: [huggingface.co/nzxt20/altron-14b](https://huggingface.co/nzxt20/altron-14b).

| Ваш Mac | Что качать | Размер |
|---|---|---|
| 16 ГБ и больше (Q4) | [nzxt20/altron-14b](https://huggingface.co/nzxt20/altron-14b): `altron-14b-Q4_K_M.gguf` + `Modelfile` (Ollama) | ≈ 11,6 ГБ |
| 32 ГБ и больше (Q8) | [nzxt20/altron-14b-q8](https://huggingface.co/nzxt20/altron-14b-q8): `altron-14b-Q8_0.gguf` + `Modelfile` (Ollama) | ≈ 15,7 ГБ |

```bash
mkdir -p ~/altron-brain && cd ~/altron-brain
# 16 GB RAM or more → Q4;  32 GB+ → Q8
R=nzxt20/altron-14b; Q=Q4_K_M         # 32 GB+:  R=nzxt20/altron-14b-q8; Q=Q8_0
curl -fL -C - -o altron-14b-$Q.gguf https://huggingface.co/$R/resolve/main/altron-14b-$Q.gguf
curl -fL -o Modelfile https://huggingface.co/$R/resolve/main/Modelfile
ollama create altron-14b -f Modelfile
```

Потом в `config/config.yaml`: `brain: model: altron-14b` и `offline_brain: true`. Папки `mlx-4bit/` (≈ 8,3 ГБ) и `mlx-q8/` (≈ 15,7 ГБ) нужны только для обучения на ваших запросах.

### Настройки

`config/config.yaml` (создаётся из `config.example/`): имя (`owner`), город (`city`, `city_ru`), язык, `address: ты|вы`,
голос, модели. Для бизнеса — `shop:` (название, адрес, телефон, Telegram, сайт) и `channels:` (ваши YouTube-каналы).

Где лежат данные (по умолчанию — рядом с кодом):

| Что | Папка | Как поменять |
|---|---|---|
| Память, кэш, журналы | `memory/`, `cache/`, `logs/` | — |
| Ключи сервисов | `keys/<Сервис>/…txt` | `api_dir:` в config или `ALTRON_API_DIR` |
| Модели Ollama | `~/.ollama` | `ollama_dir:` или `ALTRON_OLLAMA` |

### Ключи

Нужен только `config/anthropic.key` (или переменная `ANTHROPIC_API_KEY`, или папка ключей `api_dir`). Без него мозг есть, только если стоит Ollama с моделью. Остальные ключи — по желанию; без них функция, которой нужен ключ, просто скажет, какой ключ и куда положить.
Один ключ — один файл, без переносов строки:

- `config/groq.key`, `config/gemini.key`, `config/openrouter.key`, `config/openai.key`, `config/anthropic.key` — облачные мозги и распознавание речи
- `config/elevenlabs.key` — живой голос (без него — голос macOS/Silero)
- `config/freellmapi.key` — «умный режим» через FreeLLMAPI
- `keys/Telegram/bot_token.txt` — Telegram-бот; `keys/YouTube/client.json` — выкладка роликов

Ключи, память и журналы перечислены в `.gitignore` и никогда не попадают в git.

### Дополнительно (по желанию)

Расширение Chrome (`extension/`, «Загрузить распакованное»): его ID закреплён ключом в manifest, сервер пускает только его.
Своя сборка или Firefox/Safari — добавьте ID в `extension_ids: [...]` в `config/config.yaml`.

`venv/bin/python -m pip install -r requirements-optional.txt` — точнее поиск по документам (sentence-transformers),
выгрузка датасетов (pyarrow), голос в Discord (discord.py). ffmpeg для видео установщик ставит сам, если есть Homebrew.

### Проверка

```bash
ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast
```

Тесты, которым нужны ключи, сеть или внешние программы, пропускаются.
