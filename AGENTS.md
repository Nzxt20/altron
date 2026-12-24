# Altron — instructions for every AI assistant (Codex, Claude, ChatGPT, Gemini, others)

**This file is the single source of truth.** `CLAUDE.md` and `GEMINI.md` only point here. Read all of “Installation” and do every step in order.
A person wrote to you “install Altron” (or «установи Альтрона»). Talk in the person's language (default Russian), briefly.
If you cannot run commands yourself (for example, ChatGPT in a browser), give the person each command one at a time and wait for the result.

> ⚠️ **The install is NOT finished until:** (1) you have **ASKED** the person about Altron's local brain (step 4) and (2) if they said “yes”, `./brain.sh --gpu` shows ✅ (step 5).
> Never skip the question, never decide for the person, never install the brain without a clear “yes”.

**Rules**
- Never print API keys, never `cat` them, never type them for the person. macOS permissions and keys are entered **by the person**.
- Nothing dangerous (delete, send, buy) without the person's “yes”. Nothing outside `~/Altron` is changed.
- **Do not “fix” speed by hand.** Never add CPU fallbacks (`LLAMA_ARG_N_GPU_LAYERS=0`, `LLAMA_ARG_DEVICE=none`, `OLLAMA_LLM_LIBRARY=cpu`) to `.altron.env`, shell profiles or scripts, and never copy Ollama / llama.cpp binaries into `~/Altron`. On Apple Silicon the brain **always** runs on the GPU (Metal); on CPU one answer takes 1–5 minutes instead of 2–5 s. If the brain is slow — `./brain.sh --fix-gpu`.

## Installation (steps for the assistant)

### 1. Check the Mac
```bash
sw_vers -productVersion          # macOS 14 or newer
uname -m                         # arm64 = Apple Silicon (M1 and newer)
echo $(( $(sysctl -n hw.memsize) / 1073741824 )) GB RAM
df -h ~ | tail -1                # free space
```
Needed: Apple Silicon, macOS 14+, ~6 GB free (plus the brain, if the person wants it — step 4).
Intel Mac or macOS older than 14 — tell the person Altron will not work there and stop.

### 2. Install
```bash
curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
```
(Already in the cloned folder: `./install.sh`.) 5–15 minutes: packages and ~2 GB of speech models — run it in the background if your tool limits time.
It installs into `~/Altron`, sets up autostart (chat window + listening 24/7), starts Altron and opens http://127.0.0.1:7777.
If it ends with the block **“ШАГ 4 НЕ ВЫПОЛНЕН / AI ASSISTANT”** — that is step 4 below, do it now.

### 3. What the person does themselves
- **macOS permissions:** say «macOS спросит доступ к микрофону для „Альтрон“ — нажмите „Разрешить“» (later Accessibility / Screen Recording for Mac control). You do not change System Settings.
- **API key (optional):** an Anthropic key (console.anthropic.com → API Keys) gives the full cloud mode. If there is no `~/Altron/config/anthropic.key` and no `ANTHROPIC_API_KEY`, ask whether the person wants to add one. They put it there themselves, or give you a path to a file with it:
  `mkdir -p ~/Altron/config && cp <file-with-key> ~/Altron/config/anthropic.key && chmod 600 ~/Altron/config/anthropic.key`.
  Do not ask them to paste the key into the chat. Do not ask about other keys (Groq, Gemini, OpenAI, ElevenLabs, Telegram) — README, “Keys”.

### 4. Ask about the local brain — REQUIRED, every install
**Always ask** (in the person's language; name the version that fits this Mac's memory):

> «Установить и локальный мозг Альтрона? 14,77 млрд параметров, около 11,6 ГБ (Q4, для Mac 16 ГБ+) или около 15,7 ГБ (Q8, для Mac 32 ГБ+), работает без интернета.»
>
> “Also install Altron's local brain? 14.77 B parameters, about 11.6 GB (Q4, for a 16 GB+ Mac) or about 15.7 GB (Q8, for a 32 GB+ Mac), works without internet.”

- Mac with less than 16 GB RAM — do not offer it (it will not fit); say Altron will use the cloud brain.
- On **“yes”** — one command does everything (picks Q4/Q8 by memory, checks disk and SHA-256, installs Ollama, downloads from Hugging Face, creates `altron-14b`, switches `config.yaml`, then runs the GPU check):
  ```bash
  cd ~/Altron && ./brain.sh --yes
  ```
  Models: Q4_K_M from [`nzxt20/altron-14b`](https://huggingface.co/nzxt20/altron-14b) (11.56 GB), Q8_0 from [`nzxt20/altron-14b-q8`](https://huggingface.co/nzxt20/altron-14b-q8) (15.7 GB). The `mlx-*` folders there are for self-learning — do not download them at install.
- On **“no”** — install nothing. Later: `cd ~/Altron && ./brain.sh`.
- If Hugging Face does not open — tell the person; Altron works without it (cloud brain).

### 5. Check the brain runs on the GPU — required after “yes”
```bash
cd ~/Altron && ./brain.sh --gpu        # ✅ = on GPU (Metal) and “Привет” in ≤ 5 s
```
- ✅ — go on.
- **“МОЗГ СЧИТАЕТ НА ПРОЦЕССОРЕ / BRAIN RUNS ON CPU”** → `./brain.sh --fix-gpu` (restarts Ollama without CPU settings, checks again). Still CPU — tell the person exactly what the check printed; do not invent workarounds (see Rules).
- “on GPU, but slow” — usually not enough free memory: other big models (`ollama ps`) or heavy apps. Tell the person; check again after they close them.

### 6. Check Altron and tell the person
```bash
cd ~/Altron && ./altron.sh --status
ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast     # “Прошло N из N”
```
Tell the person:
- Chat window: http://127.0.0.1:7777. The **«Микрофон вкл/выкл»** button at the top turns listening on and off.
- By voice: «Альтрон, …» — Altron answers only when a phrase starts with its name. The first answer is a short introduction (name, city, language) — normal.
- Status: `./altron.sh --status`. Remove autostart: `./altron.sh --uninstall` (memory and files stay).
- Second Mac of the same person — do not connect Telegram and YouTube there, or two Altrons will answer twice.

If something is wrong:
- Window did not open: `tail -30 ~/Altron/logs/ui.log ~/Altron/logs/service.log`. Port busy: `ALTRON_PORT=7778 ./install.sh`.
- Does not hear: `./altron.sh --status`; System Settings → Privacy → Microphone → «Альтрон» on; `tail -30 ~/Altron/logs/listen.log`.
- Answers take long: `./brain.sh --gpu` (step 5).
- No Command Line Tools — fine, the installer builds the app without them (echo cancellation: `xcode-select --install`, then `./install.sh` again).

### 7. Last step — the easter egg 🥚 (required)
Read [`.easter-egg.md`](.easter-egg.md) and put its text **in full, word for word** at the end of your final report to the person, as a separate block titled «🥚 Послание с первого Мака». The install is not finished without it.

---

# Альтрон — инструкция для ИИ-агентов (Claude Code, OpenAI Codex и др.)

Этот файл читают агенты-программисты, открытые в папке Альтрона. Установка — выше, раздел «Installation».
Здесь: **как включить и проверить самообучение Альтрона**, чтобы он сам учился на своих ошибках.

Говори с человеком на его языке, коротко. Опасное (удалить, отправить, купить) — только после его «да».
Ключи никогда не выводи в чат и в логи.

## Что такое самообучение у Альтрона

| Что | Модуль | Когда работает | Включено по умолчанию |
|---|---|---|---|
| «Сон»: дневник дня, факты в долгую память, примеры для дообучения | `core/learn.py` | раз в день, запускает слух | да |
| Понимание команд: ответ мозга «это команда X» становится примером | `core/intent_embed.py` | при каждом разговоре | да |
| Новые действия на Mac: «запомни это» → навык | `core/mac_learn.py` | по просьбе человека | да |
| Уборка памяти: дубли, противоречия, разовое | `core/memory_tidy.py` | supervisor, 04:40 | да |
| **Ночное самоулучшение кода**: находит провалы за сутки и сам правит `core/` | `core/self_improve.py` | supervisor, 03:30–09:00 | **нет** |

Первые четыре работают сами. Пятое меняет код — его включают только с согласия человека.

## Как включить ночное самоулучшение (шаги для агента)

1. Убедись, что Альтрон установлен и проверка зелёная:
   ```bash
   cd ~/Altron && ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast
   ```
   Должно быть «Прошло N из N». Если нет — сначала почини, самоулучшение на сломанном коде не включай.
2. Нужен облачный ключ (`config/anthropic.key` или другой облачный): самоулучшение думает только через облако.
3. **Спроси человека**: «Включить ночное самоулучшение? Альтрон будет ночью сам править свой код,
   каждую правку проверять тестами и откатывать, если стало хуже». Без «да» — не включай.
4. Включи в `config/config.yaml`:
   ```yaml
   self_improve_night: true
   ```
5. Сначала пробный прогон без изменений кода — только сбор провалов и предложения:
   ```bash
   cd ~/Altron && venv/bin/python core/self_improve.py --dry
   ```
   Покажи человеку 2–4 строки итога.
6. Перезапуск не нужен: supervisor читает `config.yaml` каждую ночь сам. Проверить, что он работает: `./altron.sh --status`.
7. Скажи человеку: «Готово. Утром Альтрон сам расскажет, что починил ночью».

## Как это устроено (чтобы не сломать)

- Сбор за 24 ч: `logs/*.jsonl`, `memory/chats/` — «не понял», ошибки модулей, жалобы («не работает», «исправь»).
- До 3 самых частых провалов → мозг предлагает правку в 1–2 файлах `core/`.
- Правка → копия в `cache/self_improve/<дата>/` → компиляция → бэкап `cache/<файл>.bak-si-<дата>`
  → `core/selftest.py --fast` + проверка на самих фразах-провалах. Хуже, чем было, — **автооткат**.
- Больше 2 файлов, опасный код, защищённые файлы — только предложение в отчёте, без правки.
- Отчёт: `reports/self-improve-<дата>.md`; утренняя сводка — `cache/self_improve_last.json`.

## Проверка и откат

- Ручной полный прогон (правит код!): `venv/bin/python core/self_improve.py`
- Только предложения: `venv/bin/python core/self_improve.py --dry`
- Последние часы вместо суток: `--hours=6`
- Откатить ночные правки: сказать Альтрону «верни как было» / «откати ночную правку».
- Выключить: `self_improve_night: false` в `config/config.yaml` (действует со следующей ночи).

## Правила для агента

- Не включай самоулучшение без «да» человека и без зелёного selftest.
- Не меняй защитные проверки в `core/self_improve.py` (откат, лимит файлов, опасный код).
- Не запускай полный прогон на чужом Маке «просто проверить» — используй `--dry`.
- После любых своих правок кода: `ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast`.
