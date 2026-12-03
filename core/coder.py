"""Навык «кодинг»: пишет, объясняет и чинит код; сохраняет и (после «да») запускает Python в песочнице.

Фразы: «напиши код/скрипт/функцию …», «объясни этот код …», «найди ошибку в …», «исправь код …»
       «сохрани в файл <имя>»  → ~/Altron-code/<имя>
       «запусти <имя>.py»      → спросит «Запустить?»; только после «да» — отдельный процесс,
                                 20 с, без сети, читать/писать только ~/Altron-code (macOS sandbox-exec)
Мозг: Groq qwen3.8-27b → gpt-oss-20b → OpenAI → Gemini → FreeLLMAPI auto → OpenRouter → Ollama qwen3:8b (open_brain "coder");
gpt-oss-120b не трогаем — это голос хозяина. Модель последнего ответа — STATE["last_model"]
(ответы gemini:/openrouter: не для обучения).
Подключение в altron.handle:  import coder;  r = coder.command(text);  if r: return r
Этот модуль НЕ импортирует altron/youtube_school (их импорт менял бы мозг основного процесса).
"""
from __future__ import annotations

import glob
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
CODE_DIR = Path.home() / "Altron-code"
TIMEOUT = 20
STATE: dict = {"history": [], "last": "", "pending": None, "pending_t": 0.0, "last_model": ""}

SYSTEM = (f"Ты Альтрон, личный ИИ хозяина по имени {CFG.get('owner', 'хозяин')} и опытный программист. Отвечай по-русски, по делу. "
          "НЕ рассуждай вслух и не перебирай варианты в ответе — сразу: одна фраза, что делает решение, затем код. "
          "Код всегда в одном блоке ```язык … ```. По умолчанию — Python 3 для macOS; стандартная библиотека, "
          "а если без библиотеки сложно (например, EXIF фото — Pillow) — используй её и напиши, как установить. "
          "Код рабочий и полный, с короткими комментариями по-русски. "
          "После кода — 2–4 пункта: как запустить и что важно. Если код что-то удаляет или перезаписывает — "
          "предупреди и по умолчанию делай безопасный «пробный» режим. Ищешь ошибку — назови её и дай исправленный код. "
          # 04.12 night: проверка запуском должна что-то показать, а оборванный код — не «чинить» выдумкой
          "Пишешь функцию или класс на Python — внизу добавь короткий пример вызова под if __name__ == \"__main__\": "
          "с print результата (без input(), без сети, без чтения чужих файлов), чтобы запуск сразу показал, что всё работает. "
          "Если присланный код оборван или непонятно, что он должен делать, — так и скажи и спроси; не придумывай недостающее.")

ASK = re.compile(r"(напиши|сделай|создай|набросай|сгенерируй)\s+(мне\s+)?(\w+\s+)?(код|скрипт|функци|программ|класс|бот|регулярк|sql)"
                 r"|объясни\s+(этот\s+|мне\s+)?код|что\s+делает\s+(этот\s+)?код|найди\s+ошибк|почини\s+(этот\s+)?код"
                 r"|исправь\s+(этот\s+)?(код|скрипт|ошибк)|```|kod\s+yoz|skript\s+yoz", re.I)
SAVE = re.compile(r"сохрани(?:\s+(?:это|его|код|скрипт))?\s+(?:в\s+файл|как|в)\s+[«\"']?([\w\-. ]+?)[»\"']?\s*$", re.I)
RUN = re.compile(r"(?:запусти|выполни)\s+(?:файл\s+|скрипт\s+|код\s+)?[«\"']?([\w\-.]+\.py)[»\"']?\s*$|"
                 r"(?:запусти|выполни)\s+(?:его|этот\s+(?:код|скрипт)|код|скрипт)\s*$", re.I)
YES = re.compile(r"^\s*(да|ага|давай|запускай|ha|xa|yes)[\s.!]*$", re.I)
NO = re.compile(r"^\s*(нет|не\s+надо|отмена|yo['ʻ’]?q|no)[\s.!]*$", re.I)


# ---------- мозг ----------
def llm(messages: list[dict], max_tokens: int = 4000) -> str:
    """Claude Haiku (claude_fast, без «мышления») → Groq qwen3.8-27b → gpt-oss-20b → Gemini → OpenRouter (цепочка "coder")."""
    try:   # 04.12 night: Haiku первым — ~1 с до первого слова, код аккуратнее; Groq не тратит лимит голоса
        import claude_fast
        t0, out = time.time(), ""
        for d in claude_fast.stream(messages, model="claude-haiku-5-5", max_tokens=max_tokens, timeout=45):
            out += d
            if time.time() - t0 > 60:
                break
        if out.strip():
            STATE["last_model"] = "claude-haiku-5-5"
            return out
    except Exception as e:  # noqa: BLE001
        _emit(f"_Claude не ответил ({type(e).__name__}) — пишу через запасной мозг…_")
    import open_brain
    try:
        try:
            out, model = open_brain.chat("coder", messages, max_tokens=max_tokens, temperature=0.2, timeout=90)
        except open_brain.Busy as e:
            if e.wait > 90:
                raise
            _emit(f"_Все мозги заняты — жду {e.wait:.0f} с…_")
            time.sleep(max(1.0, e.wait))
            out, model = open_brain.chat("coder", messages, max_tokens=max_tokens, temperature=0.2, timeout=90)
    except open_brain.Busy as e:
        STATE["last_model"] = ""
        return f"Не смог подумать над кодом: все модели заняты, даже локальная ({str(e)[:120]}). Проверьте, запущена ли Ollama."
    STATE["last_model"] = model  # ответы через gemini:/openrouter: — НЕ класть в обучение
    return out


def ask(text: str) -> str:
    msgs = [{"role": "system", "content": SYSTEM}] + STATE["history"][-4:] + [{"role": "user", "content": text}]
    ans = llm(msgs)
    if not ans.startswith("Не смог подумать"):
        STATE["history"] = (STATE["history"] + [{"role": "user", "content": text[:4000]},
                                                {"role": "assistant", "content": ans[:6000]}])[-4:]
        STATE["last"] = ans
    return ans


def code_blocks(text: str) -> list[tuple[str, str]]:
    found = [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"```([\w+-]*)\n(.*?)```", text, re.S)]
    if not found:  # ответ оборвался внутри блока кода
        m = re.search(r"```([\w+-]*)\n(.+)$", text, re.S)
        if m:
            found = [(m.group(1).lower(), m.group(2))]
    return found


def safe_name(name: str, lang: str = "python") -> str | None:
    name = name.strip().replace(" ", "_")
    if not re.fullmatch(r"[\w\-]+(\.[\w]+)?", name) or name.startswith("."):
        return None
    if "." not in name:
        name += {"python": ".py", "py": ".py", "javascript": ".js", "js": ".js", "bash": ".sh", "sh": ".sh",
                 "swift": ".swift", "sql": ".sql", "html": ".html"}.get(lang, ".txt")
    return name


def save(name: str) -> str:
    blocks = code_blocks(STATE["last"])
    if not blocks:
        return "Мне нечего сохранять: сначала попросите написать код."
    lang, code = blocks[0]
    fname = safe_name(name, lang)
    if not fname:
        return "Имя файла — только буквы, цифры, «-» и «_», например: rename_photos.py"
    CODE_DIR.mkdir(exist_ok=True)
    path = CODE_DIR / fname
    existed = path.exists()
    path.write_text(code, encoding="utf-8")
    STATE["last_file"] = fname
    return f"Сохранил в ~/Altron-code/{fname}" + (" (старый файл заменён)." if existed else ".") + \
        (" Скажите «запусти " + fname + "», если нужно выполнить." if fname.endswith(".py") else "")


# ---------- запуск в песочнице ----------
def _python() -> str | None:
    found = sorted(glob.glob(str(Path.home() / ".local/share/uv/python/cpython-3.1[2-9]*/bin/python3.1?")))
    return os.path.realpath(found[-1]) if found else None


def _profile(py: str) -> str:
    home, code = str(Path.home()), str(CODE_DIR)
    pyroot = str(Path(py).parent.parent)
    return f"""(version 1)
(allow default)
(deny network*)
(deny file-write* (require-not (require-any (subpath "{code}") (literal "/dev/null") (subpath "/dev/fd")
  (literal "/dev/tty") (literal "/dev/dtracehelper"))))
(deny file-read* (require-all (subpath "{home}") (require-not (require-any (subpath "{code}") (subpath "{pyroot}")))))
(deny file-read* (subpath "/Volumes"))
(deny process-exec*)
(allow process-exec* (literal "{py}"))
"""


def run(fname: str) -> str:
    path = CODE_DIR / fname
    py = _python()
    if not path.exists():
        return f"Нет файла ~/Altron-code/{fname}."
    if not py:
        return "Не нашёл Python 3.12+ для песочницы."
    (CODE_DIR / ".tmp").mkdir(parents=True, exist_ok=True)
    prof = CODE_DIR / ".tmp" / "sandbox.sb"
    prof.write_text(_profile(py), encoding="utf-8")
    env = {"HOME": str(CODE_DIR), "PATH": "/usr/bin:/bin", "TMPDIR": str(CODE_DIR / ".tmp"), "LANG": "ru_RU.UTF-8",
           "PYTHONIOENCODING": "utf-8"}
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/sandbox-exec", "-f", str(prof), py, "-I", path.name], cwd=CODE_DIR, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=TIMEOUT)
        status = f"код выхода {p.returncode}"
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        status = f"остановлен: дольше {TIMEOUT} с"
    out = (out or "").strip()
    if len(out) > 3000:
        out = out[:1500] + "\n…\n" + out[-1400:]
    return f"Запустил {fname} ({status}, {time.time() - t0:.1f} с):\n```\n{out or '(ничего не напечатал)'}\n```"


# ---------- проверка в терминале: написал → запустил → исправил ----------
def _emit(line: str) -> None:
    try:
        import installer
        installer.emit(line)   # server.py показывает эти строки в чате по ходу работы
    except Exception:  # noqa: BLE001
        pass


def verify(ans: str, tries: int = 2) -> str:
    """Сохраняет Python-код ответа в ~/Altron-code/altron_check.py, запускает в терминале-песочнице, при ошибке чинит."""
    import terminal
    fname, r = "altron_check.py", None
    for attempt in range(tries + 1):
        py = [c for lang, c in code_blocks(ans) if lang in ("python", "py", "python3")]
        if not py:
            return ans
        CODE_DIR.mkdir(exist_ok=True)
        (CODE_DIR / fname).write_text(py[0], encoding="utf-8")
        STATE["last_file"] = fname
        _emit("_Проверяю код в терминале…_" if not attempt else f"_Запускаю исправленный код (попытка {attempt + 1})…_")
        r = terminal.check_python(fname)
        if r["kind"] != "error" or attempt == tries:
            break
        _emit("_Нашёл ошибку при запуске — исправляю…_")
        fixed = llm([{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": "Этот код при запуске дал ошибку. Исправь и верни полный исправленный код.\n"
                      f"```python\n{py[0][:6000]}\n```\nВывод терминала:\n```\n{r['out'][-1500:]}\n```"}])
        if not [1 for lang, _ in code_blocks(fixed) if lang in ("python", "py", "python3")]:
            break
        ans = fixed
        STATE["last"] = ans
        if STATE["history"]:
            STATE["history"][-1] = {"role": "assistant", "content": ans[:6000]}
    quiet = r["kind"] == "ok" and not (r.get("out") or "").strip()
    verdict = {"ok": ("✅ Проверил запуском: ошибок нет. Сам код ничего не печатает — функцию отдельно не вызывал."
                      if quiet else "✅ Проверил запуском: работает, вывод выше."),
               "timeout": "Код работал дольше 12 с — я его остановил; ошибок за это время не было.",
               "env": "В песочнице нет интернета, ваших папок и лишних библиотек, поэтому до конца проверить не смог.",
               "error": "⚠️ Ошибка осталась — смотрите вывод терминала."}[r["kind"]]
    return f"{ans}\n\n{r['text']}\n{verdict} Файл: ~/Altron-code/{fname}"


# ---------- вход из Альтрона ----------
def command(text: str) -> str | None:
    t = (text or "").strip()
    import terminal
    r = terminal.command(t)   # «$ ls», «в терминале: …»
    if r:
        return r
    if STATE["pending"] and time.time() - STATE["pending_t"] < 120:
        if YES.match(t):
            fname, STATE["pending"] = STATE["pending"], None
            return run(fname)
        if NO.match(t):
            STATE["pending"] = None
            return "Хорошо, не запускаю."
    m = SAVE.search(t)
    if m and STATE["last"]:
        return save(m.group(1))
    m = RUN.search(t)
    if m:
        fname = m.group(1) or STATE.get("last_file")
        if not fname:
            return "Сначала сохраните код: «сохрани в файл имя.py»."
        if not (CODE_DIR / fname).exists():
            return f"Нет файла ~/Altron-code/{fname}."
        STATE["pending"], STATE["pending_t"] = fname, time.time()
        return (f"Запустить ~/Altron-code/{fname}? Он будет работать до {TIMEOUT} с, без интернета и без доступа "
                "к вашим папкам — только ~/Altron-code. Скажите «да» или «нет».")
    if ASK.search(t):
        try:   # 02.12: код пишется 3–10 с — первое слово сразу
            import altron
            altron.progress("Пишу код, сейчас покажу.")
        except Exception:  # noqa: BLE001
            pass
        ans = ask(t)
        if ans.startswith("Не смог подумать") or re.search(r"объясни|что\s+делает", t, re.I):
            return ans
        return verify(ans)
    return None


def speakable(answer: str) -> str:
    """Для голоса: код не читать вслух."""
    blocks = code_blocks(answer)
    text = re.sub(r"```.*?```", " ", answer, flags=re.S)
    text = re.sub(r"[#*_`|>]", "", text).strip()
    if blocks:
        text = "Код готов, он в окне Альтрона. " + text[:400]
    return text


if __name__ == "__main__":
    import sys
    print(command(" ".join(sys.argv[1:]) or "напиши скрипт, который переименует фото по дате"))
