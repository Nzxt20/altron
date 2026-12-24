# Altron — instructions for AI assistants (ChatGPT, Claude, Codex, others)

A person wrote to you “install Altron” (or «установи Альтрона»). Follow these steps. Talk in the person's language, briefly.

> ⚠️ **The install is NOT finished until you have ASKED the person about Altron's local brain (step 4).** `install.sh` ends with a big “ШАГ 4 НЕ ВЫПОЛНЕН / AI ASSISTANT” block when the brain is missing — never skip it, never decide for the person. On “yes” run `cd ~/Altron && ./brain.sh --yes`; on “no” install nothing.
If you cannot run commands yourself (for example, ChatGPT in a browser), give the person each command one at a time and wait for the result.

**Rules:** never print API keys, never type them for the person; macOS permissions and keys are entered **by the person**.
Do nothing dangerous (delete, send, buy) without the person's “yes”.

## Installation (steps for the assistant)

### 1. Check the Mac
```bash
sw_vers -productVersion          # macOS 14 or newer
uname -m                         # arm64 = Apple Silicon (M1 and newer)
echo $(( $(sysctl -n hw.memsize) / 1073741824 )) GB RAM
df -h ~ | tail -1                # free space
```
Needed: Apple Silicon, macOS 14+, ~6 GB free (plus the brain, if the person wants it — see step 4).
Intel Mac or macOS older than 14 — tell the person Altron will not work there and stop.

### 2. Install
```bash
curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
```
5–15 minutes (packages and ~2 GB of speech models). Run it in the background if your tool limits time.
It installs into `~/Altron`, starts Altron and opens http://127.0.0.1:7777. Nothing outside `~/Altron` is deleted.

### 3. What the person does themselves
- **macOS permissions:** when macOS asks for the microphone (and later Accessibility / Screen Recording for Mac control) — the person clicks “Allow”. You do not change System Settings.
- **API keys (optional):** an Anthropic key gives the full cloud mode. The person puts it into `~/Altron/config/anthropic.key` themselves (one line, then `chmod 600 ~/Altron/config/anthropic.key`). Do not ask them to paste the key into the chat.

### 4. Ask about the local brain — required
After the install, **always ask** (in the person's language):

> «Установить и локальный мозг Альтрона? 14,77 млрд параметров, около 11,6 ГБ (Q4, для Mac 16 ГБ+) или около 15,7 ГБ (Q8, для Mac 32 ГБ+), работает без интернета.»
>
> “Also install Altron's local brain? 14.77 B parameters, about 11.6 GB (Q4, for a 16 GB+ Mac) or about 15.7 GB (Q8, for a 32 GB+ Mac), works without internet.”

Download **only after a clear “yes”**. On a Mac with 8 GB RAM do not offer it (it will not fit) — say Altron will use the cloud brain.
Check there is enough free disk space before downloading.

Models on Hugging Face — pick by the Mac's memory (step 1): **16 GB+ → Q4_K_M** from [`nzxt20/altron-14b`](https://huggingface.co/nzxt20/altron-14b) (`altron-14b-Q4_K_M.gguf` + `Modelfile`, 11.56 GB); **32 GB+ → Q8_0** from [`nzxt20/altron-14b-q8`](https://huggingface.co/nzxt20/altron-14b-q8) (`altron-14b-Q8_0.gguf` + `Modelfile`, 15.7 GB). Name the chosen version and size in the question — still download only after “yes”. Answers run through Ollama. The `mlx-4bit/` (8.3 GB) and `mlx-q8/` (15.7 GB) folders are for Altron's self-learning, not for answers — do not download them at install. If the link does not open, tell the person, Altron works without it (cloud brain), and skip this step.

On “yes” — one command does everything (picks Q4/Q8 by memory, checks disk, installs Ollama, downloads, creates `altron-14b`, switches `config.yaml`):
```bash
cd ~/Altron && ./brain.sh --yes        # check later: ./brain.sh --check
```
The same by hand:
```bash
command -v ollama || brew install ollama          # or the person installs the app from https://ollama.com
(pgrep -x ollama >/dev/null || ollama serve >/dev/null 2>&1 &)
mkdir -p ~/altron-brain && cd ~/altron-brain
# 16 GB RAM or more → Q4;  32 GB+ → Q8
R=nzxt20/altron-14b; Q=Q4_K_M         # 32 GB+:  R=nzxt20/altron-14b-q8; Q=Q8_0
curl -fL -C - -o altron-14b-$Q.gguf https://huggingface.co/$R/resolve/main/altron-14b-$Q.gguf
curl -fL -o Modelfile https://huggingface.co/$R/resolve/main/Modelfile
ollama create altron-14b -f Modelfile      # the Modelfile carries Altron's chat template
```
(Same with the Hugging Face CLI: `hf download $R altron-14b-$Q.gguf Modelfile --local-dir ~/altron-brain`.)
Then in `~/Altron/config/config.yaml`: in `brain:` set `model: altron-14b`, and set `offline_brain: true`.
Restart Altron to pick it up: `cd ~/Altron && ./install.sh` (fast the second time; your settings and memory are kept).

### 5. Check and tell the person
```bash
cd ~/Altron && ./altron.sh --status
ALTRON_SELFTEST=1 venv/bin/python core/selftest.py --fast     # “Passed N of N”
```
Tell the person: chat window http://127.0.0.1:7777; by voice — start with “Altron, …”; the microphone button is at the top of the chat.
If something is wrong: `tail -30 ~/Altron/logs/ui.log ~/Altron/logs/listen.log`; port busy — `ALTRON_PORT=7778 ./install.sh`.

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
