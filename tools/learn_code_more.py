"""Второй загрузчик знаний по программированию (21.12.2026, просьба хозяина: «100 тысяч знаний по программированию»).

Источники — только настоящая документация с этого Мака, ничего не выдумано моделью:
  1. описания (docstring) модулей, классов и функций из файлов установленных библиотек Python — читаются разбором
     текста (ast), библиотеки НЕ импортируются и не запускаются;
  2. справка man по функциям C и системным вызовам macOS (разделы 2 и 3 из SDK Xcode).
Кладётся как kind="code", без векторов — как tools/learn_code.py. Дубли отсекает журнал хэшей в базе, запуск можно повторять.

  venv/bin/python tools/learn_code_more.py --plan                  — посчитать, базу не трогать
  venv/bin/python tools/learn_code_more.py --code-target 100000    — лить, пока знаний kind="code" не станет 100 000
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
import learn_code as L  # noqa: E402

TODAY = dt.date.today().isoformat()
SDK = "/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/usr/share/man"
PER_PKG = 6000     # не больше стольких знаний с одной библиотеки — чтобы одна большая не забила всё
PER_FILE = 40
MIN_DOC = 120
SKIP_DIR = {"tests", "test", "testing", "_vendor", "vendor", "vendored", "__pycache__", "examples", "benchmarks", "_internal", "pip", "setuptools",
            "pkg_resources", "_distutils_hack", "wheel", "distutils"}


def _args(node) -> str:
    try:
        s = ast.unparse(node.args)
    except Exception:  # noqa: BLE001
        s = "…"
    return s if len(s) <= 160 else s[:157] + "…"


def file_items(path: Path, mod: str, pkg: str):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    head = f"Python, библиотека {pkg}"
    d = L.clean(ast.get_docstring(tree, clean=False) or "")
    if len(d) >= MIN_DOC:
        yield f"pysrc:{mod}", mod, L.cut(f"{head}, модуль {mod} — что это: {d}")

    def walk(body, prefix, depth):
        for n in body:
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or n.name.startswith("_"):
                continue
            qual = f"{prefix}.{n.name}"
            d = L.clean(ast.get_docstring(n, clean=False) or "")
            if len(d) >= MIN_DOC:
                if isinstance(n, ast.ClassDef):
                    yield f"pysrc:{qual}", qual, L.cut(f"{head}, класс {qual} — {d}")
                else:
                    kind = "метод" if depth else "функция"
                    yield f"pysrc:{qual}", qual, L.cut(f"{head}, {kind} {qual}({_args(n)}) — {d}")
            if isinstance(n, ast.ClassDef) and depth < 2:
                yield from walk(n.body, qual, depth + 1)

    yield from walk(tree.body, mod, 0)


def src_items():
    for sp in site.getsitepackages():
        base = Path(sp)
        for top in sorted(base.iterdir()):
            if top.name.startswith(("_", ".")) or top.name.endswith((".dist-info", ".egg-info", ".pth", ".so")) or top.name in SKIP_DIR:
                continue
            files = [top] if top.suffix == ".py" else sorted(top.rglob("*.py")) if top.is_dir() else []
            pkg, n = top.stem, 0
            for f in files:
                rel = f.relative_to(base)
                if any(p in SKIP_DIR or p.startswith(("_", "test_")) for p in rel.parts[:-1]) or rel.name.startswith(("test_", "conftest")):
                    continue
                mod = ".".join(rel.with_suffix("").parts)
                mod = mod[:-9] if mod.endswith(".__init__") else mod
                k = 0
                for item in file_items(f, mod, pkg):
                    yield item
                    n += 1
                    k += 1
                    if k >= PER_FILE:
                        break
                if n >= PER_PKG:
                    break


def man_items():
    L.MAN_DIRS = [d for d in (f"{SDK}/man3", f"{SDK}/man2") if os.path.isdir(d)]
    for source, title, text in L.man_items():
        yield source.replace("man:", "man3:", 1), title, text.replace("Команда терминала", "Функция C / системный интерфейс", 1)


def run(target: int, plan: bool) -> None:
    import brain
    brain.embed = lambda texts: None

    def code() -> int:
        return brain.stats().get("code", {}).get("chunks", 0)

    have = code()
    print(f"знаний по программированию сейчас: {have}, цель: {target}", flush=True)
    for label, gen, origin in (("библиотеки Python (описания из файлов)", src_items, f"python-src {TODAY}"),
                               ("функции C и системные вызовы (man 2, 3)", man_items, f"man3-macos {TODAY}")):
        seen = added = 0
        for source, title, text in gen():
            seen += 1
            if plan:
                continue
            if have >= target:
                break
            n = brain.add("code", source, title, text, origin=origin)
            added += n
            have += n
            if seen % 5000 == 0:
                have = code()
                print(f"  {label}: просмотрено {seen}, добавлено {added}, знаний по программированию {have}", flush=True)
        print(f"{label}: найдено {seen}, добавлено {added}", flush=True)
    print(f"готово: знаний по программированию {code()}, всего {sum(v['chunks'] for v in brain.stats().values())}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-target", type=int, default=100000)
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args()
    run(a.code_target, a.plan)
