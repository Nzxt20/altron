"""Альтрон сам пишет себе код-инструменты (03.12.2026, круг 3: fid 559; по OpenClaw skill-creator, EricTechPro).

«сделай себе инструмент: <что он делает>» → мозг пишет одну функцию run(**args) на чистом Python + JSON-схему
→ проверка кода (ast: только безопасные модули, без сети/файлов/процессов/eval) → пробный запуск в песочнице
sandbox-exec (без сети, 20 с) → показываю итог → включаю ТОЛЬКО после «да» (risk high).
Включённые инструменты лежат в plugins/forge/<имя>.py и вызываются тоже в песочнице:
«мои инструменты», «инструмент <имя> <аргументы JSON или текст>», «выключи инструмент <имя>».
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORGE = ROOT / "plugins" / "forge"
STAGE = ROOT / "cache" / "forge-stage"
SAFE_MODULES = {"math", "re", "json", "datetime", "statistics", "decimal", "fractions", "itertools", "collections",
                "random", "string", "textwrap", "unicodedata", "calendar", "hashlib", "base64", "functools", "operator"}
BANNED_CALLS = {"eval", "exec", "compile", "open", "__import__", "input", "globals", "locals", "vars", "getattr",
                "setattr", "delattr", "breakpoint", "exit", "quit"}
ASK = None   # подмена мозга в тестах


def lint(code: str) -> list[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"синтаксис: {e.msg} (строка {e.lineno})"]
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name.split(".")[0] for a in n.names] if isinstance(n, ast.Import) else [(n.module or "").split(".")[0]]
            bad += [f"модуль {m} не разрешён" for m in mods if m not in SAFE_MODULES]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BANNED_CALLS:
            bad.append(f"вызов {n.func.id} запрещён")
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            bad.append(f"служебный атрибут {n.attr} запрещён")
    if not any(isinstance(n, ast.FunctionDef) and n.name == "run" for n in tree.body):
        bad.append("нет функции run(**args)")
    return sorted(set(bad))


def _llm(desc: str) -> str:
    msgs = [{"role": "system", "content": "Напиши инструмент на чистом Python 3: одна функция run(**args) -> str, "
             "только модули " + ", ".join(sorted(SAFE_MODULES)) + "; без файлов, сети, процессов, eval. "
             "В начале файла строка: SCHEMA = {JSON-схема аргументов}. Короткие ответы по-русски. "
             "В конце: if __name__ == '__main__': print(run(**SAMPLE)) и SAMPLE = {пример аргументов}. Только код."},
            {"role": "user", "content": desc}]
    if ASK:
        return ASK(msgs)
    import model_router
    return model_router.ask("код " + desc, msgs, max_tokens=1500, background=False)[0]


def _code(text: str) -> str:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text or "", re.S)
    return (m.group(1) if m else text or "").strip() + "\n"


def _slug(desc: str) -> str:
    w = re.findall(r"[a-zа-яё0-9]+", desc.lower())[:3]
    tr = str.maketrans("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", "abvgdeejziiklmnoprstufhccss_y_eua")
    return ("_".join(w).translate(tr) or "tool")[:30] + f"_{int(time.time()) % 10000}"


def sandbox_run(path: Path, args: dict | None = None, timeout: int = 20) -> tuple[bool, str]:
    """Запуск в sandbox-exec без сети (профиль coder.py). Аргументы — JSON в stdin."""
    if os.environ.get("ALTRON_SELFTEST"):
        return True, "(тест: не запускал)"
    import coder
    py = coder._python()
    if not py:
        return False, "нет Python 3.12+ для песочницы"
    work = coder.CODE_DIR / ".forge"
    work.mkdir(parents=True, exist_ok=True)
    dst = work / path.name
    dst.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    runner = work / "_run.py"
    runner.write_text(f"import json,sys\nsys.path.insert(0,'.')\nimport {path.stem} as T\n"
                      "a=json.loads(sys.stdin.read() or 'null')\nprint(T.run(**(a if a is not None else getattr(T,'SAMPLE',{}))))\n",
                      encoding="utf-8")
    prof = coder.CODE_DIR / ".tmp" / "sandbox.sb"
    prof.parent.mkdir(parents=True, exist_ok=True)
    prof.write_text(coder._profile(py), encoding="utf-8")
    env = {"HOME": str(coder.CODE_DIR), "PATH": "/usr/bin:/bin", "TMPDIR": str(coder.CODE_DIR / ".tmp"), "LANG": "ru_RU.UTF-8"}
    try:
        r = subprocess.run(["/usr/bin/sandbox-exec", "-f", str(prof), py, "-I", runner.name], cwd=work, env=env,
                           input=json.dumps(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"не уложился в {timeout} с"
    out = (r.stdout + r.stderr).strip()
    return r.returncode == 0, out[-800:]


def forge(desc: str, state: dict) -> str:
    code = _code(_llm(desc))
    bad = lint(code)
    if bad:
        return "Код инструмента не прошёл проверку: " + "; ".join(bad[:5]) + ". Опишите задачу проще."
    name = _slug(desc)
    STAGE.mkdir(parents=True, exist_ok=True)
    p = STAGE / f"{name}.py"
    p.write_text(f'"""{desc[:200]}"""\n' + code, encoding="utf-8")
    ok, out = sandbox_run(p, None)
    if not ok:
        return f"Пробный запуск не прошёл: {out[-200:]}"

    def enable() -> str:
        FORGE.mkdir(parents=True, exist_ok=True)
        (FORGE / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            import altron as A
            A.log("forge_enabled", tool=name)
        except Exception:  # noqa: BLE001
            pass
        return f"Инструмент {name} включён. Скажите «инструмент {name} …»."
    import guard
    return guard.ask(state, f"включить новый код-инструмент {name} (пробный запуск: {out[:120]})", enable,
                     key=f"forge:{name}", risk="high")


def listing() -> list[str]:
    return sorted(p.stem for p in FORGE.glob("*.py")) if FORGE.is_dir() else []


def call(name: str, raw: str) -> str:
    p = FORGE / f"{name}.py"
    if not p.exists():
        return f"Инструмента {name} нет. Скажите «мои инструменты»."
    bad = lint(p.read_text(encoding="utf-8").split('"""', 2)[-1])
    if bad:
        return "Инструмент изменён и не проходит проверку — не запускаю: " + "; ".join(bad[:3])
    raw = raw.strip()
    try:
        args = json.loads(raw) if raw.startswith("{") else ({"text": raw} if raw else None)
    except ValueError:
        args = {"text": raw}
    ok, out = sandbox_run(p, args)
    return out if ok else f"Не вышло: {out[-200:]}"


def command(text: str, state: dict | None = None) -> str | None:
    state = state if state is not None else {}
    t = (text or "").strip().rstrip(" .!")
    m = re.match(r"^(сделай|напиши|создай) себе инструмент\s*[:—-]?\s*(.{5,})$", t, re.I)
    if m:
        try:
            return forge(m.group(2), state)
        except Exception as e:  # noqa: BLE001
            return f"Мозг сейчас не ответил ({str(e)[:60]}). Попробуйте позже."
    if re.match(r"^(мои|какие|список) (код-)?инструмент\w*$", t, re.I):
        ls = listing()
        return ("Мои инструменты: " + ", ".join(ls)) if ls else "Своих код-инструментов пока нет. Скажите «сделай себе инструмент: …»."
    m = re.match(r"^инструмент (\w+)\s*(.*)$", t, re.I)
    if m and m.group(1) in listing():
        return call(m.group(1), m.group(2))
    m = re.match(r"^(выключи|удали) инструмент (\w+)$", t, re.I)
    if m:
        p = FORGE / f"{m.group(2)}.py"
        if not p.exists():
            return "Такого инструмента нет."
        trash = ROOT / "cache" / "forge-trash"
        trash.mkdir(parents=True, exist_ok=True)
        p.rename(trash / f"{p.stem}-{int(time.time())}.py")
        return f"Инструмент {m.group(2)} выключен (копия в cache/forge-trash)."
    return None


def selftest() -> bool:
    import tempfile
    global FORGE, STAGE, ASK
    old = FORGE, STAGE, ASK
    d = Path(tempfile.mkdtemp())
    FORGE, STAGE = d / "forge", d / "stage"
    try:
        ok = lint("import os\ndef run(**a): return open('x').read()") != [] and \
            lint("import math\nSCHEMA={}\ndef run(**a):\n    return str(math.sqrt(a.get('x', 4)))\n") == []
        ok = ok and "__" in " ".join(lint("def run(**a): return ().__class__"))
        ASK = lambda m: "```python\nimport math\nSCHEMA={'type':'object'}\nSAMPLE={'x':9}\ndef run(**a):\n    return str(math.sqrt(a['x']))\n```"
        st: dict = {}
        q = command("сделай себе инструмент: корень из числа", st)
        ok = ok and "pending" in st and bool(q)
        st["pending"]["fn"]() if isinstance(st.get("pending"), dict) and callable(st["pending"].get("fn")) else None
        ok = ok and command("как дела", {}) is None
    finally:
        FORGE, STAGE, ASK = old
    return bool(ok)
