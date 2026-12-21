"""Память о кодовой базе: граф проекта по AST, сводки по папкам, документация репозитория в контекст агента.

«изучи код проекта ~/Altron-code/portfolio» (или «изучи код альтрона») →
  • Python — через ast: функции, классы, импорты, вызовы (кто кого зовёт); JS/TS — регэкспами (function/class/import/export);
  • README/docs/*.md, CLAUDE.md, AGENTS.md — в долгую память как документы проекта;
  • граф memory/code/<проект>.json, многоуровневые сводки: файл → папка → проект (memory/code/<проект>.md);
  • символы — в долгую память (kind «code»), ищутся обычным поиском.
«где в проекте portfolio функция build» / «кто вызывает функцию X в проекте Y» — ответ по графу.
«что за проект portfolio» — сводка. Агенту (task_agent) — context(path) с README и картой.
"""
from __future__ import annotations

import ast
import datetime as dt
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "code"
SKIP = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", ".next", "cache", ".cache", "videos"}
LEARN = re.compile(r"^(?:изучи|проиндексируй|разбери)\s+код\s+(?:проекта\s+)?(?P<p>.+)$", re.I)
WHERE = re.compile(r"^где\s+в\s+проекте\s+(?P<proj>\S+)\s+(?:функция|класс|метод)?\s*(?P<s>\w+)\??$", re.I)
CALLERS = re.compile(r"^кто вызывает\s+(?:функцию\s+)?(?P<s>\w+)(?:\s+в\s+проекте\s+(?P<proj>\S+))?\??$", re.I)
ABOUT = re.compile(r"^(?:что за проект|расскажи про проект|карта проекта)\s+(?P<proj>\S+)\??$", re.I)
DOCS = ("README.md", "README", "CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md")


def _files(root: Path, limit: int = 1500) -> list[Path]:
    out = []
    for p in root.rglob("*"):
        if any(x in SKIP or x.startswith(".") and x not in (".",) for x in p.relative_to(root).parts[:-1]):
            continue
        if p.is_file() and p.suffix in (".py", ".js", ".ts", ".tsx", ".jsx", ".md") and p.stat().st_size < 600_000:
            out.append(p)
        if len(out) >= limit:
            break
    return out


def _py(p: Path, rel: str) -> dict:
    try:
        tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return {"symbols": [], "imports": [], "calls": {}}
    syms, imps, calls = [], [], defaultdict(set)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            imps += [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
    for n in tree.body:
        nodes = [n] + ([x for x in n.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))] if isinstance(n, ast.ClassDef) else [])
        for x in nodes:
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(x, ast.ClassDef) else "def"
                doc = (ast.get_docstring(x) or "").split("\n")[0][:120]
                syms.append({"name": x.name, "kind": kind, "line": x.lineno, "doc": doc})
                if kind == "def":
                    for c in ast.walk(x):
                        if isinstance(c, ast.Call):
                            f = c.func
                            nm = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                            if nm:
                                calls[x.name].add(nm)
    return {"symbols": syms, "imports": sorted(set(i for i in imps if i)), "calls": {k: sorted(v) for k, v in calls.items()}}


def _js(p: Path) -> dict:
    txt = p.read_text(encoding="utf-8", errors="ignore")
    syms = []
    for i, line in enumerate(txt.splitlines(), 1):
        m = re.match(r"\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(function|class|const|let)\s+(\w+)\s*(?:=\s*(?:async\s*)?\(|\(|\{|extends|=\s*\w*\s*=>)?", line)
        if m and (m.group(1) in ("function", "class") or "=>" in line or "function" in line):
            syms.append({"name": m.group(2), "kind": "class" if m.group(1) == "class" else "def", "line": i, "doc": ""})
    imps = re.findall(r"""(?:import .*? from|require\()\s*['"]([^'"]+)['"]""", txt)
    return {"symbols": syms[:300], "imports": sorted(set(imps)), "calls": {}}


def learn(path: str) -> str:
    import brain
    p = Path(path.strip().strip("«»\"'")).expanduser()
    if path.strip().lower() in ("альтрона", "альтрон", "altron"):
        p = ROOT
    if not p.is_dir():
        return f"Нет такой папки: {p}"
    name = p.name
    graph = {"project": name, "path": str(p), "at": dt.datetime.now().isoformat(timespec="seconds"), "files": {}}
    dirs = defaultdict(list)
    n_doc = 0
    for f in _files(p):
        rel = str(f.relative_to(p))
        if f.suffix == ".md":
            if f.name in DOCS or rel.startswith("docs/"):
                n_doc += brain.add("doc", str(f), f"{name}: {rel}", f.read_text(encoding="utf-8", errors="ignore")[:60000])
            continue
        info = _py(f, rel) if f.suffix == ".py" else _js(f)
        graph["files"][rel] = info
        dirs[str(Path(rel).parent)].append((rel, info))
        if info["symbols"]:
            body = f"{name}/{rel}: " + "; ".join(f"{s['kind']} {s['name']} (стр. {s['line']}){' — ' + s['doc'] if s['doc'] else ''}"
                                                  for s in info["symbols"][:80])
            brain.add("code", f"{name}/{rel}", f"код {name}/{rel}", body)
    # многоуровневые сводки: папка → проект
    md = [f"# Проект {name}", f"Путь: {p}", f"Файлов кода: {len(graph['files'])}, документов: {n_doc} кусков", ""]
    for d, items in sorted(dirs.items()):
        syms = sum(len(i["symbols"]) for _, i in items)
        top = [s["name"] for _, i in items for s in i["symbols"] if s["kind"] == "class"][:6] or \
              [s["name"] for _, i in items for s in i["symbols"]][:6]
        md.append(f"## {d or '.'} — {len(items)} файлов, {syms} символов" + (f": {', '.join(top)}" if top else ""))
        for rel, i in items[:40]:
            md.append(f"- {rel}: " + ", ".join(s["name"] for s in i["symbols"][:10]))
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / f"{name}.json").write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    (DIR / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    brain.add("code", name, f"карта проекта {name}", "\n".join(md)[:20000])
    return f"Изучил код «{name}»: {__import__('ru_plural').pl(len(graph['files']), 'файл', 'файла', 'файлов')}, {sum(len(i['symbols']) for i in graph['files'].values())} функций/классов. Спросите «где в проекте {name} функция …»."


def _graph(proj: str | None) -> dict | None:
    if proj:
        p = DIR / f"{proj}.json"
        if not p.exists():
            cand = [x for x in DIR.glob("*.json") if proj.lower() in x.stem.lower()]
            p = cand[0] if cand else p
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    return None


def where(sym: str, proj: str | None) -> list[str]:
    gs = [_graph(proj)] if proj else [json.loads(p.read_text(encoding="utf-8")) for p in DIR.glob("*.json")]
    return [f"{g['project']}/{rel}:{s['line']} {s['kind']} {s['name']}" for g in gs if g for rel, i in g["files"].items()
            for s in i["symbols"] if s["name"].lower() == sym.lower()]


def callers(sym: str, proj: str | None) -> list[str]:
    gs = [_graph(proj)] if proj else [json.loads(p.read_text(encoding="utf-8")) for p in DIR.glob("*.json")]
    return [f"{g['project']}/{rel}: {fn}" for g in gs if g for rel, i in g["files"].items()
            for fn, cs in i.get("calls", {}).items() if sym in cs]


def context(path: str, limit: int = 3000) -> str:
    """Для агента: README + карта проекта (если изучен)."""
    p = Path(path).expanduser()
    out = []
    for d in DOCS:
        if (p / d).exists():
            out.append(f"[{d}]\n" + (p / d).read_text(encoding="utf-8", errors="ignore")[:1500])
            break
    m = DIR / f"{p.name}.md"
    if m.exists():
        out.append(m.read_text(encoding="utf-8")[:1500])
    return "\n\n".join(out)[:limit]


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = LEARN.match(t)
    if m:
        return learn(m.group("p"))
    m = WHERE.match(t)
    if m:
        r = where(m.group("s"), m.group("proj"))
        return "\n".join(r[:10]) if r else f"Не нашёл {m.group('s')} (проект изучен? «изучи код проекта …»)."
    m = CALLERS.match(t)
    if m:
        r = callers(m.group("s"), m.group("proj"))
        return ("Вызывают:\n" + "\n".join(r[:15])) if r else "Никто не вызывает (или проект не изучен)."
    m = ABOUT.match(t)
    if m:
        g = DIR / f"{m.group('proj')}.md"
        return g.read_text(encoding="utf-8")[:2500] if g.exists() else None
    return None
