"""Знания по программированию в память Альтрона (20.12.2026, просьба хозяина: «50 тысяч знаний по программированию»).

Только настоящие источники, ничего не выдумано моделью:
  1. Python: описания модулей, функций, классов и методов стандартной библиотеки и установленных библиотек (их собственная документация);
  2. команды терминала macOS, git, компиляторы — страницы man с этого Мака;
  3. Википедия (ru): языки, алгоритмы, структуры данных, базы данных, веб, сети, ОС — через функции tools/learn_wiki.py.
Одно знание = один кусок до ~1100 знаков с понятной шапкой («Python, модуль json: json.dumps(…) — …»).
Кладётся как kind="code", БЕЗ векторов (поиск по словам), как и в learn_wiki.py.

  venv/bin/python tools/learn_code.py --plan            — сколько знаний даст каждый источник, базу не трогать
  venv/bin/python tools/learn_code.py --target 50000    — лить, пока всего знаний в памяти не станет 50 000
  venv/bin/python tools/learn_code.py --check           — находятся ли знания по вопросам о коде
Убрать всё залитое: sqlite DELETE FROM docs WHERE kind='code' (и строки ledger с kind='code').
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib
import inspect
import json
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
STATE = ROOT / "cache" / "learn_code.json"
TODAY = dt.date.today().isoformat()
LIMIT = 1100

SKIP_MODS = {"antigravity", "this", "idlelib", "tkinter", "turtle", "turtledemo", "test", "lib2to3", "__hello__", "__phello__",
             "ensurepip", "pydoc_data", "_pyrepl", "__main__", "sitecustomize", "usercustomize", "nturl2path", "msvcrt", "winreg",
             "winsound", "_winapi", "msilib", "nt", "_overlapped", "encodings"}
LIBS = ["numpy", "httpx", "fastapi", "pydantic", "starlette", "yaml", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFilter", "requests", "pytest",
        "sqlite3", "uvicorn", "jinja2", "click", "rich", "aiohttp", "bs4", "lxml.etree", "pandas", "scipy.stats", "scipy.optimize",
        "numpy.linalg", "numpy.random", "numpy.fft", "matplotlib.pyplot", "sklearn.linear_model", "sklearn.cluster", "torch", "torch.nn",
        "torch.nn.functional", "torch.optim", "anyio", "websockets", "dateutil.parser", "tqdm", "psutil", "markdown", "docx", "openpyxl"]
MAN_DIRS = ["/usr/share/man/man1", "/opt/homebrew/share/man/man1", "/Applications/Xcode.app/Contents/Developer/usr/share/man/man1",
            "/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/share/man/man1",
            "/usr/share/man/man5", "/usr/share/man/man7"]
WIKI = [
    ("языки программирования", ["язык программирования", "Python язык", "JavaScript", "TypeScript", "Swift язык программирования", "Rust язык",
                                "Go язык программирования", "Kotlin", "Java язык", "C++ язык", "Си язык программирования", "C Sharp", "Ruby язык",
                                "PHP", "SQL язык", "Bash командная оболочка", "Haskell", "Lisp", "ассемблер", "компилятор", "интерпретатор",
                                "incategory:Языки_программирования_по_алфавиту", "incategory:Концепции_языков_программирования"]),
    ("алгоритмы и структуры данных", ["алгоритм сортировки", "двоичный поиск", "хеш-таблица", "двоичное дерево поиска", "граф алгоритм поиск",
                                      "динамическое программирование", "жадный алгоритм", "рекурсия программирование", "сложность алгоритма",
                                      "связный список", "куча структура данных", "стек очередь структура данных", "алгоритм Дейкстры",
                                      "incategory:Алгоритмы_сортировки", "incategory:Структуры_данных", "incategory:Алгоритмы_на_графах",
                                      "incategory:Алгоритмы_поиска", "incategory:Криптографические_алгоритмы"]),
    ("разработка", ["объектно-ориентированное программирование", "функциональное программирование", "шаблон проектирования", "рефакторинг",
                    "модульное тестирование", "отладка программ", "система управления версиями Git", "непрерывная интеграция", "код-ревью",
                    "исключение программирование", "многопоточность", "асинхронное программирование", "сборка мусора", "указатель программирование",
                    "тип данных", "регулярное выражение", "incategory:Шаблоны_проектирования", "incategory:Парадигмы_программирования",
                    "incategory:Тестирование_программного_обеспечения", "incategory:Системы_управления_версиями",
                    "incategory:Инструменты_для_разработки_программного_обеспечения", "incategory:Библиотеки_программ"]),
    ("веб и сети", ["HTML", "CSS", "HTTP протокол", "REST API", "JSON", "WebSocket", "DOM объектная модель", "React библиотека", "Node.js",
                    "веб-сервер nginx", "TCP IP", "DNS", "TLS шифрование", "OAuth", "cookie HTTP", "фреймворк веб-приложений Django",
                    "incategory:Веб-программирование", "incategory:Протоколы_прикладного_уровня", "incategory:Веб-фреймворки",
                    "incategory:Библиотеки_JavaScript", "incategory:Форматы_данных"]),
    ("базы данных и системы", ["реляционная база данных", "PostgreSQL", "SQLite", "MySQL", "индекс база данных", "транзакция ACID", "NoSQL",
                               "Redis", "MongoDB", "операционная система ядро", "процесс поток операционная система", "виртуальная память",
                               "файловая система", "Docker контейнер", "Kubernetes", "Linux", "Unix утилита", "API интерфейс программирования",
                               "incategory:Реляционные_СУБД", "incategory:Утилиты_Unix", "incategory:Технологии_в_операционных_системах"]),
    ("ИИ и данные", ["машинное обучение", "нейронная сеть", "глубокое обучение", "градиентный спуск", "трансформер архитектура нейросети",
                     "большая языковая модель", "обработка естественного языка", "компьютерное зрение", "обучение с подкреплением",
                     "incategory:Машинное_обучение", "incategory:Искусственные_нейронные_сети", "incategory:Анализ_данных"]),
]


def clean(doc: str) -> str:
    if not isinstance(doc, str):
        return ""
    doc = inspect.cleandoc(doc)
    doc = re.sub(r"\n{3,}", "\n\n", doc)
    return doc.strip()


def cut(text: str) -> str:
    if len(text) <= LIMIT:
        return text
    c = text.rfind("\n\n", 300, LIMIT)
    c = c if c > 0 else text.rfind(". ", 300, LIMIT) + 1
    return text[:c if c > 300 else LIMIT].rstrip()


def sig(obj) -> str:
    try:
        return str(inspect.signature(obj))
    except (TypeError, ValueError):
        return "(…)"


# ---------- 1. Python: документация модулей ----------
def python_items(modname: str, lib: bool = False):
    """(source, title, text) для модуля, его функций, классов и методов."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            mod = importlib.import_module(modname)
    except BaseException:  # noqa: BLE001 — нет модуля / не для macOS
        return
    head = "Python, библиотека" if lib else "Python, стандартный модуль"
    d = clean(getattr(mod, "__doc__", "") or "")
    if len(d) >= 80:
        yield f"python:{modname}", modname, cut(f"{head} {modname} — что это: {d}")
    names = getattr(mod, "__all__", None) or [n for n in dir(mod) if not n.startswith("_")]
    for name in list(names)[:400]:
        try:
            obj = getattr(mod, name)
        except Exception:  # noqa: BLE001
            continue
        home = getattr(obj, "__module__", None) or ""
        if inspect.ismodule(obj) or (home and home.split(".")[0] != modname.split(".")[0] and not modname.startswith(home.split(".")[0])):
            continue
        full = f"{modname}.{name}"
        if inspect.isclass(obj):
            d = clean(obj.__doc__ or "")
            if len(d) >= 60:
                yield f"python:{full}", full, cut(f"{head} {modname}, класс {full}{sig(obj)} — {d}")
            for mn, m in list(vars(obj).items())[:80]:
                if mn.startswith("_"):
                    continue
                f = m.__func__ if isinstance(m, (classmethod, staticmethod)) else m.fget if isinstance(m, property) else m
                d = clean(getattr(f, "__doc__", "") or "")
                if len(d) >= 60 and callable(f):
                    yield f"python:{full}.{mn}", f"{full}.{mn}", cut(f"{head} {modname}, метод {full}.{mn}{sig(f)} — {d}")
        elif callable(obj):
            d = clean(getattr(obj, "__doc__", "") or "")
            if len(d) >= 60:
                yield f"python:{full}", full, cut(f"{head} {modname}, функция {full}{sig(obj)} — {d}")


def all_python():
    import builtins
    for name in dir(builtins):   # str.split, list.sort, dict.get…
        obj = getattr(builtins, name)
        if name.startswith("_"):
            continue
        d = clean(getattr(obj, "__doc__", "") or "")
        if len(d) >= 40:
            kind = "встроенный тип" if inspect.isclass(obj) else "встроенная функция"
            yield f"python:builtins.{name}", name, cut(f"Python, {kind} {name} — {d}")
        if inspect.isclass(obj) and not issubclass(obj, BaseException):
            for mn, m in vars(obj).items():
                d = clean(getattr(m, "__doc__", "") or "")
                if not mn.startswith("_") and len(d) >= 40:
                    yield f"python:builtins.{name}.{mn}", f"{name}.{mn}", cut(f"Python, метод {name}.{mn} — {d}")
    for modname in sorted(sys.stdlib_module_names):
        if modname.startswith("_") or modname in SKIP_MODS:
            continue
        try:
            yield from list(python_items(modname))
        except Exception:  # noqa: BLE001
            pass
        try:   # подмодули пакетов: os.path, urllib.parse, xml.etree.ElementTree, concurrent.futures…
            import pkgutil
            pkg = importlib.import_module(modname)
            for sub in pkgutil.iter_modules(getattr(pkg, "__path__", []) or []):
                if not sub.name.startswith("_") and sub.name not in ("tests", "test", "__main__"):
                    yield from list(python_items(f"{modname}.{sub.name}"))
        except BaseException:  # noqa: BLE001
            pass
    for lib in LIBS:
        try:
            yield from list(python_items(lib, lib=True))
        except Exception:  # noqa: BLE001
            pass


# ---------- 2. страницы man ----------
def man_items():
    seen = set()
    for d in MAN_DIRS:
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            name = re.sub(r"\.(\d\w*)(\.gz)?$", "", f)
            if name in seen or not re.fullmatch(r"[\w.+\-]+", name) or name.startswith("."):
                continue
            seen.add(name)
            try:
                r = subprocess.run(["/bin/sh", "-c", 'man "$1" 2>/dev/null | col -bx', "sh", os.path.join(d, f)], capture_output=True, text=True,
                                   timeout=20, env={"PATH": "/usr/bin:/bin", "MANWIDTH": "160", "LANG": "en_US.UTF-8", "MANPAGER": "cat"})
            except Exception:  # noqa: BLE001
                continue
            text = r.stdout
            if len(text) < 300:
                continue
            section, n = "", 0
            buf = ""
            for line in text.split("\n"):
                if re.fullmatch(r"[A-Z][A-Z \-]{2,40}", line.strip()) and not line.startswith(" "):
                    if buf.strip():
                        for part in _man_parts(buf):
                            n += 1
                            yield f"man:{name}#{n}", name, cut(f"Команда терминала {name} (man, раздел {section.title() or 'Name'}): {part}")
                    section, buf = line.strip(), ""
                    if section in ("SEE ALSO", "HISTORY", "AUTHORS", "AUTHOR", "BUGS", "COPYRIGHT", "STANDARDS", "LEGACY DESCRIPTION", "REPORTING BUGS"):
                        section = "-"
                    continue
                if section != "-":
                    buf += line + "\n"
                if n >= 14:
                    break
            if buf.strip() and section != "-" and n < 14:
                for part in _man_parts(buf):
                    n += 1
                    yield f"man:{name}#{n}", name, cut(f"Команда терминала {name} (man, раздел {section.title() or 'Name'}): {part}")


def _man_parts(buf: str) -> list[str]:
    """Раздел man → куски по ~900 знаков по границам абзацев; мелочь отбрасывается."""
    paras = [re.sub(r"[ \t]+", " ", p).strip() for p in re.split(r"\n\s*\n", buf)]
    out, cur = [], ""
    for p in paras:
        if not p:
            continue
        if len(cur) + len(p) > 900 and len(cur) >= 150:
            out.append(cur)
            cur = ""
        cur = (cur + "\n" + p).strip()
    if len(cur) >= 100:
        out.append(cur)
    return [o for o in out if sum(c.isalpha() for c in o) > 0.5 * len(o)][:6]


# ---------- 3. Википедия ----------
def wiki_run(add, have, target: int) -> None:
    import urllib.parse

    import httpx
    import learn_wiki as W
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"queries": {}, "done": [], "added": 0}
    done = set(st["done"])
    with httpx.Client(headers=W.UA, timeout=40) as cl:
        for topic, queries in WIKI:
            for q in queries:
                deep = 3000 if q.startswith("incategory:") else 300
                off = st["queries"].get(f"ru:{q}", 0)
                while off is not None and off < deep and have() < target:
                    try:
                        batch, nxt = W.intros(cl, "ru", q, off)
                    except Exception as e:  # noqa: BLE001
                        print("  сеть:", str(e)[:80], flush=True)
                        break
                    for t, text in batch:
                        if f"ru:{t}" in done or len(text) < 250:
                            continue
                        url = "https://ru.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))
                        for p in W.paragraphs(t, text):
                            st["added"] += add(url, t, p, f"wikipedia-ru {TODAY} тема:программирование/{topic}")
                        done.add(f"ru:{t}")
                    off = nxt if batch else None
                    st["queries"][f"ru:{q}"] = off if off is not None else 10 ** 6
                    st["done"] = sorted(done)
                    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
                if have() >= target:
                    return
            print(f"  википедия «{topic}»: всего из Википедии {st['added']}", flush=True)


# ---------- запуск ----------
def run(target: int, plan: bool, no_wiki: bool) -> None:
    import brain
    brain.embed = lambda texts: None   # без векторов: только слова (как learn_wiki.py)
    state = {"n": 0, "total": sum(v["chunks"] for v in brain.stats().values())}

    def have() -> int:
        return state["total"]

    def add(source, title, text, origin) -> int:
        n = brain.add("code", source, title, text, origin=origin)
        state["n"] += n
        state["total"] += n
        return n

    print(f"знаний сейчас: {have()}, цель: {target}", flush=True)
    for label, gen, origin in (("Python (документация)", all_python, f"python-docs {TODAY}"), ("команды терминала (man)", man_items, f"man-macos {TODAY}")):
        before, seen = state["n"], 0
        for source, title, text in gen():
            seen += 1
            if plan:
                continue
            if have() >= target:
                break
            add(source, title, text, origin)
            if seen % 2000 == 0:
                state["total"] = sum(v["chunks"] for v in brain.stats().values())   # сосед тоже льёт — сверяем общий счёт
                print(f"  {label}: просмотрено {seen}, добавлено {state['n'] - before}, всего знаний {have()}", flush=True)
        print(f"{label}: найдено {seen}, добавлено {state['n'] - before}", flush=True)
    if not plan and not no_wiki and have() < target:
        wiki_run(add, have, target)
    code = brain.stats().get("code", {}).get("chunks", 0)
    print(f"готово: добавлено {state['n']}, знаний по программированию {code}, всего знаний {sum(v['chunks'] for v in brain.stats().values())}", flush=True)


def check() -> None:
    import time

    import brain
    qs = ["как в python разбить строку по разделителю split", "json.dumps ensure_ascii", "команда grep найти рекурсивно", "git rebase interactive",
          "быстрая сортировка сложность", "subprocess run timeout", "хеш-таблица коллизии", "tar распаковать архив", "asyncio gather",
          "numpy reshape массив", "re.sub регулярное выражение замена", "find удалить файлы старше", "pathlib Path glob", "HTTP код ответа 404"]
    ok = 0
    for q in qs:
        t0 = time.time()
        got = brain.quick(q, k=4)
        hit = [g for g in got if (g.get("kind") if isinstance(g, dict) else "") == "code"] if got and isinstance(got[0], dict) else got
        ok += bool(hit)
        first = (hit[0].get("text") if hit and isinstance(hit[0], dict) else str(hit[0]) if hit else "—")[:90].replace("\n", " ")
        print(f"{'✅' if hit else '❌'} {q[:44]:<44} {1000 * (time.time() - t0):>5.0f} мс  {first}")
    print(f"найдено {ok}/{len(qs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=50000)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-wiki", action="store_true")
    a = ap.parse_args()
    if a.check:
        check()
    else:
        run(a.target, a.plan, a.no_wiki)
