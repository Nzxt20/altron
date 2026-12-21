"""Доктор: самодиагностика и ремонт по реестру проверок (как `openclaw doctor` / moltis doctor).

Каждая проверка: detect() → (ok, текст); repair() → текст (только безопасный ремонт: переиндексация,
починка файлов памяти из копии, перезапуск Ollama-сервиса нельзя — только подсказка).
«доктор» / «проверь себя» — отчёт; «почини себя» / «доктор почини» — отчёт + безопасный ремонт.
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
ASK = re.compile(r"^(доктор|проверь себя|самодиагностика|диагностика)\??$", re.I)
FIX = re.compile(r"^(почини себя|доктор,? почини|вылечи себя|исправь себя)", re.I)


def _json_files() -> list[Path]:
    return [MEM / n for n in ("goals.json", "standing.json", "lists.json", "entities.json", "tasks_sched.json", "heartbeat.json")]


def check_json():
    bad = []
    for p in _json_files():
        if p.exists():
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                bad.append(p.name)
    return not bad, "файлы памяти целы" if not bad else "битые файлы: " + ", ".join(bad)


def fix_json():
    out = []
    for p in _json_files():
        if p.exists():
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                shutil.copy2(p, p.with_suffix(".broken"))
                p.write_text("{}" if p.name in ("entities.json", "heartbeat.json", "lists.json") else "[]", encoding="utf-8")
                out.append(p.name)
    return "сбросил битые (копии .broken): " + ", ".join(out) if out else "нечего"


def check_facts():
    p = MEM / "owner" / "facts.jsonl"
    if not p.exists():
        return True, "фактов нет"
    bad = 0
    for l in p.read_text(encoding="utf-8").splitlines():
        try:
            json.loads(l) if l.strip() else None
        except ValueError:
            bad += 1
    return not bad, f"факты: битых строк {bad}" if bad else "факты в порядке"


def fix_facts():
    p = MEM / "owner" / "facts.jsonl"
    good = []
    for l in p.read_text(encoding="utf-8").splitlines():
        try:
            json.loads(l)
            good.append(l)
        except ValueError:
            pass
    shutil.copy2(p, p.with_suffix(".broken"))
    p.write_text("".join(x + "\n" for x in good), encoding="utf-8")
    return f"оставил {len(good)} целых строк"


def check_db():
    try:
        con = sqlite3.connect(MEM / "brain.db", timeout=10)
        ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        n = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        f = con.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
        con.close()
        return ok and n == f, f"база памяти: {n} кусков, индекс {f}" + ("" if ok else ", ОШИБКА целостности")
    except Exception as e:  # noqa: BLE001
        return False, f"база памяти: {e}"


def fix_db():
    con = sqlite3.connect(MEM / "brain.db", timeout=30)
    with con:
        con.execute("INSERT INTO docs_fts(docs_fts) VALUES('rebuild')")
    con.close()
    return "переиндексировал поиск"


def check_ollama():
    import httpx
    try:
        r = httpx.get("http://127.0.0.1:11434/api/tags", timeout=3)
        names = [m["name"] for m in r.json().get("models", [])]
        ok = any("nomic-embed" in n for n in names)
        return ok, "Ollama есть" + ("" if ok else ", но нет nomic-embed-text (поиск по смыслу выключен)")
    except Exception:  # noqa: BLE001
        return False, "Ollama не отвечает — поиск только по словам"


def check_disk():
    free = shutil.disk_usage(ROOT).free / 1e9
    return free > 5, f"на диске Altron свободно {free:.0f} ГБ"


def check_snap():
    snaps = sorted((ROOT / "cache" / "memory-snapshots").glob("*.zip"))
    return bool(snaps), f"снапшотов памяти: {len(snaps)}" + ("" if snaps else " (сделаю)")


def fix_snap():
    import memory_io
    return f"снапшот {memory_io.snapshot().name}"


def check_deps():
    """Зависимости установки: пакеты Python, ffmpeg, yt-dlp, git, node, whisper/распознавание."""
    import importlib.util
    miss = [m for m in ("httpx", "numpy", "yaml", "psutil", "pypdf", "trafilatura", "PIL", "Vision", "AppKit")
            if importlib.util.find_spec(m) is None]
    tools = {t: shutil.which(t) for t in ("ffmpeg", "yt-dlp", "git", "node", "gh")}
    miss += [t for t, p in tools.items() if not p]
    asr = any(importlib.util.find_spec(m) for m in ("mlx_whisper", "faster_whisper", "whisper", "groq"))
    if not asr:
        miss.append("распознавание речи (mlx_whisper/faster_whisper)")
    return not miss, "зависимости на месте" if not miss else "нет: " + ", ".join(miss)


def check_kb():
    """Здоровье базы знаний: битые [[ссылки]] и пустые страницы вики, документы, чьих файлов больше нет."""
    import re as _re
    probs = []
    try:
        import vault
        v = vault.folder()
        pages = {p.stem for p in v.rglob("*.md")}
        broken = {l for p in v.rglob("*.md") for l in _re.findall(r"\[\[([^\]|]+)", p.read_text(encoding="utf-8", errors="ignore"))
                  if l not in pages}
        empty = [p.name for p in (v / "wiki").glob("*.md") if len(p.read_text(encoding="utf-8")) < 120] if (v / "wiki").exists() else []
        if broken:
            probs.append(f"битых ссылок {len(broken)}")
        if empty:
            probs.append(f"пустых страниц {len(empty)}")
    except Exception:  # noqa: BLE001
        pass
    try:
        con = sqlite3.connect(MEM / "brain.db", timeout=10)
        srcs = [r[0] for r in con.execute("SELECT DISTINCT source FROM docs WHERE kind='doc'")]
        con.close()
        gone = [s for s in srcs if s.startswith("/") and not Path(s).exists()]
        if gone:
            probs.append(f"документов без файла {len(gone)}")
    except Exception:  # noqa: BLE001
        pass
    return not probs, "база знаний в порядке" if not probs else "база знаний: " + ", ".join(probs)


def fix_kb():
    con = sqlite3.connect(MEM / "brain.db", timeout=30)
    with con:
        srcs = [r[0] for r in con.execute("SELECT DISTINCT source FROM docs WHERE kind='doc'")]
        gone = [s for s in srcs if s.startswith("/") and not Path(s).exists()]
        for s in gone:
            con.execute("DELETE FROM docs WHERE kind='doc' AND source=?", (s,))
    con.close()
    try:
        import vault
        vault.sync()
    except Exception:  # noqa: BLE001
        pass
    return f"убрал {__import__('ru_plural').pl(len(gone), 'документ', 'документа', 'документов')} без файла, вики пересобрал"


CHECKS = [("файлы памяти", check_json, fix_json), ("факты", check_facts, fix_facts), ("база памяти", check_db, fix_db),
          ("Ollama", check_ollama, None), ("диск", check_disk, None), ("снапшоты", check_snap, fix_snap),
          ("зависимости", check_deps, None), ("база знаний", check_kb, fix_kb)]
LAST = ROOT / "cache" / "doctor_last.json"
REPAIRS = MEM / "repairs.jsonl"
SELF = re.compile(r"^(что ты (можешь|умеешь) здесь|где ты работаешь|опиши себя|какие у тебя права|твои права и возможности)\??$", re.I)
FIXES = re.compile(r"^(как (мы )?чинили|журнал починок|что ломалось)\s*(?P<q>.*?)\??$", re.I)


def repair_log(problem: str, fix: str, ok: bool, who: str = "doctor") -> None:
    """Память починок: каждая поломка и чем решили (видно в «как чинили …» и в playbook)."""
    REPAIRS.parent.mkdir(parents=True, exist_ok=True)
    with REPAIRS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "who": who,
                            "problem": problem[:300], "fix": fix[:300], "ok": ok}, ensure_ascii=False) + "\n")


def repairs(q: str = "", n: int = 10) -> str:
    try:
        rows = [json.loads(l) for l in REPAIRS.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        rows = []
    if q:
        rows = [r for r in rows if q.lower()[:6] in (r["problem"] + r["fix"]).lower()]
    return "\n".join(f"• {r['t'][:16]} {r['problem']} → {r['fix']} {'✅' if r['ok'] else '❌'}" for r in rows[-n:]) or "Поломок в журнале нет."


def run(repair: bool = False) -> str:
    out, now = [], {}
    try:
        prev = json.loads(LAST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prev = {}
    for name, det, fix in CHECKS:
        try:
            ok, txt = det()
        except Exception as e:  # noqa: BLE001
            ok, txt = False, f"{name}: проверка упала ({e})"
        now[name] = ok
        diff = "" if name not in prev or prev[name] == ok else (" (было ✅)" if not ok else " (починилось)")
        line = ("✅ " if ok else "⚠️ ") + txt + diff
        if not ok and repair and fix:
            try:
                res = fix()
                line += " → " + res
                repair_log(txt, res, True)
            except Exception as e:  # noqa: BLE001
                line += f" → ремонт не вышел: {e}"
                repair_log(txt, f"ремонт упал: {e}", False)
        out.append(line)
    LAST.parent.mkdir(parents=True, exist_ok=True)
    LAST.write_text(json.dumps(now), encoding="utf-8")
    return "\n".join(out)


def self_description() -> str:
    """Где Альтрон работает и с какими правами — честно, по факту."""
    import getpass
    import os
    import platform
    lines = [f"Работаю на {platform.node()} (macOS {platform.mac_ver()[0]}), пользователь {getpass.getuser()}.",
             f"Мой код и память: {ROOT} (диск Altron). Python: {os.sys.executable}."]
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
        keys = sorted(k for k in cfg if re.search(r"(^|_)(key|token|sid|secret)$", k, re.I) and isinstance(cfg.get(k), str) and len(cfg[k]) > 8)
        lines.append("Есть ключи (названия): " + (", ".join(keys) or "нет") + ".")
    except Exception:  # noqa: BLE001
        pass
    try:
        import subprocess
        ax = subprocess.run(["osascript", "-e", 'tell application "System Events" to UI elements enabled'],
                            capture_output=True, text=True, timeout=5).stdout.strip()
        lines.append("Управление интерфейсом (Accessibility): " + ("есть." if ax == "true" else "нет — клики по окнам не сработают."))
    except Exception:  # noqa: BLE001
        pass
    lines.append("Могу: терминал (опасное — после «да»), файлы в домашней папке, Календарь/Напоминания/Заметки/Почта через AppleScript, "
                 "интернет-поиск, свой браузер. Не могу без вас: пароли, покупки, отправку от вашего имени без «да».")
    try:
        import security
        lines.append("Правила безопасности: " + (security.handle("какие разрешения", "какие разрешения", {}) or "")[:300])
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines)


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if SELF.match(t):
        return self_description()
    m = FIXES.match(t)
    if m:
        return repairs(m.group("q") or "")
    if FIX.match(t):
        return run(repair=True)
    if ASK.match(t):
        return run()
    return None
