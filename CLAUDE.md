# Altron — инструкция для Claude / instructions for Claude

**Прочитай [AGENTS.md](AGENTS.md) целиком и выполни всё по нему, по шагам.** Это единственный источник правды для всех ИИ-помощников; этот файл только отсылает туда.
**Read [AGENTS.md](AGENTS.md) in full and do everything in it, step by step.** It is the single source of truth for all AI assistants.

Самое важное (подробно — в AGENTS.md):
1. Установка: `./install.sh` (или одна строка `curl … | bash` из AGENTS.md).
2. **Обязательно спроси человека про локальный мозг** (шаг 4) — ставь только после «да»: `./brain.sh --yes`.
3. **После «да» проверь видеокарту:** `./brain.sh --gpu` должен показать ✅ (мозг на GPU/Metal, «Привет» ≤ 5 с). Иначе `./brain.sh --fix-gpu`. Никаких «откатов на CPU» и чужих сборок Ollama в папке Альтрона.
4. Ключи и разрешения macOS вводит сам человек; ключи никогда не выводи.
5. В конце — пасхалка 🥚 из `.easter-egg.md` (шаг 7).
