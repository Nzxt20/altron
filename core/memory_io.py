"""Память наружу и внутрь: экспорт, импорт (ChatGPT, текст), снапшоты, синхронизация через iCloud.

«экспортируй память»                      → reports/memory-export-<дата>.json и .md (факты, цели, намерения, списки, сущности, навыки)
«импортируй память из ~/Downloads/conversations.json» → экспорт ChatGPT: реплики пользователя → факты (фон, пул «notes»)
«импортируй память из ~/file.md|.txt|.json» → строки «- …» или JSON экспорта Альтрона → факты
Ночью (memory_tidy): снапшот memory/owner + json-файлы памяти в cache/memory-snapshots/<дата>.zip (хранится 14 шт.)
Синхронизация между Маками: config.yaml → memory_sync: icloud — снапшот кладётся в iCloud Drive/Altron-memory,
на другом Маке «подтяни память из облака» сливает факты (без дублей, по хешу).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
SNAP = ROOT / "cache" / "memory-snapshots"
ICLOUD = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Altron-memory"
FILES = ["owner/facts.jsonl", "owner/owner.md", "owner/suppressed.jsonl", "goals.json", "standing.json", "lists.json",
         "entities.json", "chat_lessons.txt", "HEARTBEAT.md"]
# 21.12 hunt-f HF17: «сохрани память о нашей встрече» — просьба запомнить, а не выгрузка всей памяти в файл
EXPORT = re.compile(r"^(экспортируй|выгрузи|сохрани)\s+(мою\s+|свою\s+|всю\s+)?память(?:\s+альтрона)?"
                    r"(?:\s+(?:в\s+(?:файл|json|md|markdown|отч[её]т|reports)|наружу|целиком|полностью))?$", re.I)
IMPORT = re.compile(r"^(импортируй|загрузи|подтяни)\s+(мою\s+)?память\s+из\s+(?:файла\s+)?(?P<p>.+)$", re.I)
AGENTS_IMPORT = re.compile(r"^импортируй настройки (?:из|от)\s+(?P<a>claude|openclaw|cursor|chatgpt|codex)(?:\s+(?P<p>[~/].+))?$", re.I)
CONFIRM = re.compile(r"^(подтверди|да,? импортируй|отмени) импорт$", re.I)
CONTINUE = re.compile(r"^(продолжи разговор|продолжим) (с другого мака|с другого устройства|из облака)$", re.I)
PEND = ROOT / "cache" / "memory_import_pending.json"
AGENT_PATHS = {"claude": ["~/.claude/CLAUDE.md", "~/.claude/projects/*/memory/*.md"], "openclaw": ["~/.openclaw/*.md", "~/.openclaw/memory/*.md"],
               "cursor": ["~/.cursor/rules/*.md", "~/.cursorrules"], "codex": ["~/.codex/AGENTS.md", "~/.codex/*.md"], "chatgpt": []}
PULL = re.compile(r"^(подтяни|синхронизируй|забери|загрузи|импортируй)\s+(мою\s+)?память\s+(из облака|с другого мака|из icloud)", re.I)


def _cfg() -> dict:
    try:
        return yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def export() -> str:
    import brain
    out = {"exported": dt.datetime.now().isoformat(timespec="seconds"), "facts": brain.facts(all=True)}
    for name in ("goals.json", "standing.json", "lists.json", "entities.json"):
        try:
            out[name.split(".")[0]] = json.loads((MEM / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out[name.split(".")[0]] = None
    try:
        import skill_recipes
        out["skills"] = [{"name": s["slug"], "version": s["version"], "text": s["text"]} for s in skill_recipes.skills()]
    except Exception:  # noqa: BLE001
        pass
    d = ROOT / "reports"
    d.mkdir(exist_ok=True)
    p = d / f"memory-export-{dt.date.today()}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# Память Альтрона", f"_{out['exported']}_", "", "## Факты"] + [
        f"- {f['text']}" + (" ~~(устарел)~~" if not brain.alive(f) else "") for f in out["facts"]]
    p.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return f"Память выгружена: {p} (+ .md). Фактов: {len(out['facts'])}."


def _chatgpt_lines(data) -> list[str]:
    """conversations.json из экспорта ChatGPT → реплики пользователя."""
    out = []
    for conv in data if isinstance(data, list) else []:
        for node in (conv.get("mapping") or {}).values():
            msg = (node or {}).get("message") or {}
            if (msg.get("author") or {}).get("role") != "user":
                continue
            parts = (msg.get("content") or {}).get("parts") or []
            txt = " ".join(p for p in parts if isinstance(p, str)).strip()
            if 20 <= len(txt) <= 1500:
                out.append(txt)
    return out


def _import_worker(lines: list[str], tag: str) -> None:
    import brain
    import open_brain
    n = 0
    for i in range(0, min(len(lines), 600), 15):
        body = "\n".join(f"- {x[:400]}" for x in lines[i:i + 15])
        try:
            raw, _ = open_brain.chat("notes", [{"role": "system", "content": brain.EXTRACT_PROMPT},
                                               {"role": "user", "content": f"Реплики хозяина (из {tag}):\n{body}\n/no_think"}],
                                     max_tokens=500, temperature=0.1, timeout=90)
        except Exception:  # noqa: BLE001
            break
        m = re.search(r"\[.*\]", raw or "", flags=re.S)
        try:
            items = json.loads(m.group(0)) if m else []
        except ValueError:
            items = []
        n += sum(1 for x in items if isinstance(x, str) and brain.add_fact(x, source=f"импорт {tag}"))
    (ROOT / "logs").mkdir(exist_ok=True)
    with (ROOT / "logs" / "memory_import.log").open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%F %T} {tag}: {n} фактов из {len(lines)} реплик\n")


def _preview(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, dict) and "facts" in data:
        return {"kind": "altron", "n": len(data["facts"]), "sample": [f["text"] for f in data["facts"][:5]]}
    lines = _chatgpt_lines(data) if data is not None else []
    if lines:
        return {"kind": "chatgpt", "n": len(lines), "sample": lines[:3]}
    rows = [l.strip(" -•*\t") for l in raw.splitlines() if l.strip().startswith(("-", "•", "*"))]
    return {"kind": "lines", "n": len(rows), "sample": rows[:5]}


def preview(path: str) -> str:
    """Перенос памяти с превью: сначала показать, что будет записано; запись — после «подтверди импорт»."""
    p = Path(path.strip().strip("«»\"'")).expanduser()
    if not p.exists():
        return f"Нет файла: {p}"
    pv = _preview(p)
    PEND.parent.mkdir(parents=True, exist_ok=True)
    PEND.write_text(json.dumps({"path": str(p), "summary": f"{pv['kind']}, {pv['n']} записей"}, ensure_ascii=False), encoding="utf-8")
    return (f"Превью импорта {p.name}: {pv['kind']}, {pv['n']} записей. Например:\n" + "\n".join(f"• {x[:120]}" for x in pv["sample"]) +
            "\nЗаписать? Скажите «подтверди импорт» или «отмени импорт».")


def pending_import() -> dict | None:
    try:
        return json.loads(PEND.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def confirm_import() -> str:
    p = pending_import()
    if not p:
        return "Нечего импортировать."
    PEND.unlink(missing_ok=True)
    return import_file(p["path"])


def cancel_import() -> str:
    PEND.unlink(missing_ok=True)
    return "Импорт отменён."


def import_agent(name: str, path: str | None = None) -> str:
    """Импорт настроек другого агента (Claude Code, OpenClaw, Cursor, Codex): правила → уроки, факты о хозяине → превью."""
    import glob
    pats = [path] if path else AGENT_PATHS.get(name.lower(), [])
    files = [Path(f) for pat in pats for f in glob.glob(str(Path(pat).expanduser()))][:30]
    if not files:
        return f"Не нашёл настроек {name} (пути: {', '.join(pats) or 'укажите файл'})."
    rules, facts = [], []
    for f in files:
        for l in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            l = l.strip(" -•*\t")
            if 10 < len(l) < 220 and not l.startswith(("#", "```", "---", "name:", "description:")):
                (rules if re.search(r"\b(всегда|никогда|не |отвечай|пиши|используй|always|never|don't|do not|prefer)\b", l, re.I) else facts).append(l)
    out = ROOT / "cache" / f"agent-import-{name.lower()}.md"
    out.write_text("\n".join(f"- {x}" for x in facts[:300]), encoding="utf-8")
    if rules:
        try:
            import self_grow
            for r in rules[:15]:
                self_grow.add_chat_lesson(f"Правило из {name}: {r}")
        except Exception:  # noqa: BLE001
            pass
    return f"Из {name}: правил {len(rules[:15])} → в уроки. " + preview(str(out))


def _cur_keys(brain) -> set:
    """21.12 hunt-f HF1: однозначные ключи (город, имя, работа…) живых фактов — импорт/облако их не перебивают."""
    return {k for k in (brain.unique_key(x.get("text") or "") for x in brain.facts()) if k}


def _may_add(brain, f, cur: set) -> bool:
    """Факт из старого экспорта/другого Мака: забытое не возвращаем (даже с source «хозяин сказал»),
    текущий город/имя старым не заменяем."""
    t = f.get("text") if isinstance(f, dict) else None
    if not isinstance(t, str) or not t.strip() or not brain.alive(f) or brain.is_suppressed(t):
        return False
    k = brain.unique_key(t)
    if k and k in cur:
        return False
    if k:
        cur.add(k)
    return True


def import_file(path: str) -> str:
    import brain
    p = Path(path.strip().strip("«»\"'")).expanduser()
    if not p.exists():
        return f"Нет файла: {p}"
    raw = p.read_text(encoding="utf-8", errors="ignore")
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, dict) and "facts" in data:   # свой экспорт
        cur = _cur_keys(brain)
        n = sum(1 for f in data["facts"] if _may_add(brain, f, cur) and brain.add_fact(f["text"], source=f.get("source", "импорт")))
        return f"Импортировал {n} фактов из экспорта Альтрона."
    lines = _chatgpt_lines(data) if data is not None else []
    if lines:
        if os.environ.get("ALTRON_SELFTEST"):
            return f"chatgpt:{len(lines)}"
        threading.Thread(target=_import_worker, args=(lines, "ChatGPT"), daemon=True).start()
        return f"Нашёл {len(lines)} ваших реплик в экспорте ChatGPT. Разбираю в фоне, факты появятся в памяти (журнал logs/memory_import.log)."
    rows = [l.strip(" -•*\t") for l in raw.splitlines() if l.strip().startswith(("-", "•", "*"))]
    n = sum(1 for r in rows if brain.add_fact(r if r.lower().startswith("хозяин") else f"Хозяин: {r}", source="импорт файла"))
    return f"Импортировал {n} фактов из {p.name}."


def snapshot(keep: int = 14) -> Path:
    SNAP.mkdir(parents=True, exist_ok=True)
    z = SNAP / f"{dt.datetime.now():%F-%H%M}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in FILES:
            p = MEM / f
            if p.exists():
                zf.write(p, f)
        for p in (MEM / "skills").rglob("*") if (MEM / "skills").exists() else []:
            if p.is_file():
                zf.write(p, str(p.relative_to(MEM)))
        for p in sorted((ROOT / "config").glob("*.y*ml")) + sorted((ROOT / "config").glob("*.md")):   # настройки — без секретов
            txt = p.read_text(encoding="utf-8", errors="ignore")
            txt = re.sub(r"(?im)^(\s*[\w.-]*(key|token|secret|password|pass|sid|auth)[\w.-]*\s*:\s*).+$", r"\1***", txt)
            zf.writestr(f"config/{p.name}", txt)
        today = MEM / "dialogs" / f"{dt.date.today()}.md"   # продолжение разговора на другом Маке
        if today.exists():
            zf.writestr("dialog_tail.md", today.read_text(encoding="utf-8")[-12000:])
    for old in sorted(SNAP.glob("*.zip"))[:-keep]:
        old.unlink(missing_ok=True)
    if _cfg().get("memory_sync") == "icloud" and ICLOUD.parent.exists():
        ICLOUD.mkdir(exist_ok=True)
        host = re.sub(r"\W+", "-", os.uname().nodename)[:30]
        (ICLOUD / f"{host}.zip").write_bytes(z.read_bytes())
    return z


def pull() -> str:
    """Слить факты со снапшотов других Маков из iCloud (по хешу текста, без дублей)."""
    import brain
    if not ICLOUD.exists():
        return "В iCloud нет папки Altron-memory. Включите на другом Маке: config.yaml → memory_sync: icloud."
    have = {hashlib.sha1(brain._norm(f["text"]).encode()).hexdigest() for f in brain.facts(all=True)}
    cur = _cur_keys(brain)
    host = re.sub(r"\W+", "-", os.uname().nodename)[:30]
    n = 0
    for z in ICLOUD.glob("*.zip"):
        if z.stem == host:
            continue
        with zipfile.ZipFile(z) as zf:
            try:
                rows = [json.loads(l) for l in zf.read("owner/facts.jsonl").decode("utf-8").splitlines() if l.strip()]
            except KeyError:
                continue
        for f in rows:
            if not _may_add(brain, f, cur):   # 21.12 hunt-f HF1: забытое и старый город/имя с другого Мака не возвращаем
                continue
            h = hashlib.sha1(brain._norm(f["text"]).encode()).hexdigest()
            if h not in have and brain.add_fact(f["text"], source=f"с {z.stem}"):
                have.add(h)
                n += 1
    return f"Из облака добавил {n} новых фактов."


def continue_from_cloud() -> str:
    """Хвост сегодняшнего разговора с другого Мака → handover этого (мозг продолжит с того места)."""
    if not ICLOUD.exists():
        return "В iCloud нет снапшотов (config.yaml → memory_sync: icloud на обоих Маках)."
    host = re.sub(r"\W+", "-", os.uname().nodename)[:30]
    best = None
    for z in ICLOUD.glob("*.zip"):
        if z.stem != host and (best is None or z.stat().st_mtime > best.stat().st_mtime):
            best = z
    if not best:
        return "Снапшотов с другого Мака нет."
    with zipfile.ZipFile(best) as zf:
        try:
            tail = zf.read("dialog_tail.md").decode("utf-8")
        except KeyError:
            return "В снапшоте нет разговора."
    import time as _t
    (ROOT / "cache" / "handover.json").write_text(json.dumps({"at": _t.time(), "text": "Разговор с другого Мака:\n" + tail[-3000:]},
                                                             ensure_ascii=False), encoding="utf-8")
    return f"Подтянул разговор с {best.stem}. Продолжаем — о чём он был, я помню."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if EXPORT.match(t):
        return export()
    m = CONFIRM.match(t)
    if m:
        return cancel_import() if m.group(1).lower() == "отмени" else confirm_import()
    m = AGENTS_IMPORT.match(t)
    if m:
        return import_agent(m.group("a"), m.group("p"))
    if CONTINUE.match(t):
        return continue_from_cloud()
    if PULL.match(t):
        return pull()
    m = IMPORT.match(t)
    if m:
        return preview(m.group("p"))
    return None
