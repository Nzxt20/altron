"""Манифест плагина Альтрона, хуки жизненного цикла, проверка коллизий имён (1478, 1479, 1493; 03.12.2026).

Файл plugins/<где-угодно>/<плагин>/altron-plugin.json:
  {"id": "my-plugin", "name": "Мой плагин", "version": "1.0.0", "categories": ["web", "notes"],
   "contracts": {"tools": ["my_tool"], "channels": ["slack-team"], "agents": ["my-role"], "skills": ["my-skill"]},
   "hooks": ["before_tool", "on_reply"]}                       # хуки — из LIFECYCLE (см. «хуки жизненного цикла»)
validate(manifest) → список замечаний; collisions(manifest) → пересечения имён с инструментами, агентами, навыками, MCP и
другими плагинами; derive(папка) → манифест «по шапке» для старых плагинов (altron-mcp.json / *.md).
Включение/выключение без перезапуска: memory/plugins_enabled.json; is_enabled(id) читают те, кто вызывает плагин;
fire(хук, **данные) отправляет событие plugin.<хук> через events.emit (только включённым плагинам, подписавшимся на хук).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "memory" / "plugins_enabled.json"
SCAN_DIRS = [ROOT / "plugins" / "installed", ROOT / "plugins" / "modules", ROOT / "plugins" / "channels"]
ID_RE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
CONTRACTS = ("tools", "channels", "agents", "skills")
LIFECYCLE = [
    "on_boot", "on_shutdown", "on_start", "on_stop", "on_install", "on_uninstall", "on_enable", "on_disable", "on_update",
    "on_config_change", "before_message", "after_message", "before_reply", "on_reply", "before_tool", "after_tool",
    "on_tool_error", "before_llm", "after_llm", "on_llm_error", "before_plan", "after_plan", "on_step", "on_confirm_ask",
    "on_confirm_yes", "on_confirm_no", "on_memory_write", "on_memory_read", "on_fact_added", "on_voice_wake", "on_voice_heard",
    "on_voice_spoken", "on_session_start", "on_session_end", "on_task_start", "on_task_done", "on_task_error",
    "on_schedule_tick", "on_webhook", "on_mcp_event", "on_skill_used", "on_agent_switch", "on_idle", "on_error"]


def load_state() -> dict:
    try:
        d = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def is_enabled(pid: str) -> bool:
    return load_state().get(pid, True) is not False


def set_enabled(pid: str, on: bool) -> None:
    d = load_state()
    d[pid] = bool(on)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_FILE)


def validate(m: dict) -> list[str]:
    iss = []
    if not isinstance(m, dict):
        return ["манифест — не объект JSON"]
    if not ID_RE.match(str(m.get("id", ""))):
        iss.append("id: латиница, цифры и дефис, 2–40 знаков, с буквы")
    if not str(m.get("name") or "").strip():
        iss.append("нет name")
    if not re.match(r"^\d+\.\d+(\.\d+)?$", str(m.get("version", ""))):
        iss.append("version вида 1.0 или 1.0.0")
    cats = m.get("categories")
    if not isinstance(cats, list) or not cats or not all(isinstance(c, str) and c for c in cats):
        iss.append("categories: непустой список слов")
    ct = m.get("contracts")
    if not isinstance(ct, dict) or not any(ct.get(k) for k in CONTRACTS):
        iss.append("contracts: нужен хотя бы один из " + "/".join(CONTRACTS))
    else:
        for k, v in ct.items():
            if k not in CONTRACTS:
                iss.append(f"contracts.{k}: неизвестный раздел")
            elif not isinstance(v, list) or not all(isinstance(x, str) and re.match(r"^[\w-]{1,48}$", x) for x in v):
                iss.append(f"contracts.{k}: список имён (буквы, цифры, _ и -)")
    bad = [h for h in (m.get("hooks") or []) if h not in LIFECYCLE]
    if bad:
        iss.append("неизвестные хуки: " + ", ".join(map(str, bad[:5])))
    return iss


def find_manifests() -> list[tuple[Path, dict]]:
    out = []
    for base in SCAN_DIRS:
        if not base.is_dir() or base.is_symlink():
            continue
        for p in sorted(base.glob("*/altron-plugin.json")):
            if p.is_symlink() or p.name.startswith("._"):
                continue
            try:
                out.append((p, json.loads(p.read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                out.append((p, {}))
    return out


def derive(folder: Path) -> dict:
    """Манифест «по шапке» для плагина без altron-plugin.json (altron-mcp.json или SKILL.md/*.md)."""
    pid = re.sub(r"[^a-z0-9-]+", "-", folder.name.lower()).strip("-")[:40] or "plugin"
    m = {"id": pid, "name": folder.name, "version": "0.1", "categories": ["misc"], "contracts": {}, "hooks": []}
    mcp = folder / "altron-mcp.json"
    if mcp.is_file():
        try:
            m["contracts"]["tools"] = [pid]
            m["categories"] = ["mcp"]
            m["name"] = str(json.loads(mcp.read_text(encoding="utf-8")).get("name") or folder.name)
        except (OSError, ValueError):
            pass
    for md in [folder / "SKILL.md", *sorted(folder.glob("*.md"))][:2]:
        if md.is_file():
            m["contracts"].setdefault("skills", []).append(pid)
            mm = re.search(r"^name:\s*(.+)$", md.read_text(encoding="utf-8", errors="ignore"), re.M)
            if mm:
                m["name"] = mm.group(1).strip()[:60]
            break
    return m


def _existing_names() -> dict[str, set[str]]:
    names: dict[str, set[str]] = {"tools": set(), "agents": set(), "skills": set(), "channels": set(), "mcp": set()}
    try:
        import tools
        names["tools"] = set(getattr(tools, "BY_NAME", {}) or {})
    except Exception:  # noqa: BLE001
        pass
    try:
        import agents
        names["agents"] = set(agents.load())
    except Exception:  # noqa: BLE001
        pass
    try:
        import skillbook
        for s in skillbook.sources():
            (names["mcp"] if s["kind"] == "MCP-сервер" else names["skills"]).add(s["name"])
    except Exception:  # noqa: BLE001
        pass
    return names


def collisions(m: dict, others: list[dict] | None = None, existing: dict | None = None) -> list[str]:
    """Пересечения имён манифеста m с уже существующим и с другими манифестами."""
    ex = existing if existing is not None else _existing_names()
    oth = others if others is not None else [x for _, x in find_manifests() if x.get("id") != m.get("id")]
    out = []
    ct = m.get("contracts") or {}
    for kind in CONTRACTS:
        for n in ct.get(kind) or []:
            if n in ex.get(kind, set()):
                out.append(f"{kind[:-1] if kind != 'agents' else 'агент'} «{n}» уже есть в Альтроне")
            if kind == "tools" and n in ex.get("mcp", set()):
                out.append(f"имя «{n}» совпадает с MCP-сервером")
            for o in oth:
                if n in ((o.get("contracts") or {}).get(kind) or []):
                    out.append(f"{kind} «{n}» уже занят плагином {o.get('id')}")
    for o in oth:
        if o.get("id") == m.get("id"):
            out.append(f"id «{m.get('id')}» уже занят другим плагином")
    return sorted(set(out))


def check_folder(folder: Path, existing: dict | None = None) -> str:
    mp = folder / "altron-plugin.json"
    if mp.is_file():
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except ValueError:
            return "altron-plugin.json не читается (не JSON)."
        iss = validate(m)
    elif folder.is_dir():
        m = derive(folder)
        iss = ["нет altron-plugin.json — сделан условный манифест по шапке"]
    else:
        return "Такой папки нет."
    col = collisions(m, existing=existing)
    if not iss and not col:
        return f"Манифест {m['id']} в порядке, конфликтов имён нет."
    return f"Плагин {m.get('id', '?')}: " + "; ".join(iss + col) + "."


def fire(hook: str, **data) -> int:
    """Событие жизненного цикла плагинам-подписчикам. Никогда не бросает."""
    if hook not in LIFECYCLE:
        return 0
    n = 0
    try:
        import events
        subs = [m for _, m in find_manifests() if hook in (m.get("hooks") or []) and is_enabled(str(m.get("id")))]
        if subs:
            n = events.emit(f"plugin.{hook}", plugins=[m["id"] for m in subs], **data)
    except Exception:  # noqa: BLE001
        pass
    return n


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip().lower().rstrip(".!?")
    if re.match(r"^хуки жизненного цикла( плагинов)?$|^какие точки жизненного цикла$", t):
        return f"Точек жизненного цикла {len(LIFECYCLE)}: " + ", ".join(LIFECYCLE) + "."
    m = re.match(r"^проверь манифест плагина (.+)$", t)
    if m:
        name = m.group(1).strip()
        for base in SCAN_DIRS:
            if (base / name).is_dir():
                return check_folder(base / name)
        p = Path(name).expanduser()
        return check_folder(p) if p.is_dir() and not p.is_symlink() else f"Не нашёл плагин «{name}» в plugins/."
    if re.match(r"^конфликты плагинов$|^проверь плагины на конфликты$", t):
        ms = [m for _, m in find_manifests()]
        bad = [f"{m.get('id', '?')}: {'; '.join(validate(m) + collisions(m, [o for o in ms if o is not m], {}))}" for m in ms
               if validate(m) or collisions(m, [o for o in ms if o is not m], {})]
        return f"Плагинов с манифестом: {len(ms)}. " + ("Замечаний нет." if not bad else "Замечания: " + " | ".join(bad))
    m = re.match(r"^(включи|выключи) плагин ([\w-]+)$", t)
    if m:
        import guard
        on, pid = m.group(1) == "включи", m.group(2)
        return guard.ask(state, f"{'включить' if on else 'выключить'} плагин {pid} (без перезапуска)", lambda: (set_enabled(pid, on), f"Плагин {pid} {'включён' if on else 'выключен'}.")[1],
                         key=f"plugin_toggle:{pid}:{on}", risk="medium")
    return None


def selftest() -> bool:
    import tempfile
    global STATE_FILE
    old = STATE_FILE
    with tempfile.TemporaryDirectory() as td:
        STATE_FILE = Path(td) / "e.json"
        try:
            good = {"id": "demo-one", "name": "Демо", "version": "1.0", "categories": ["web"],
                    "contracts": {"tools": ["demo_tool"]}, "hooks": ["before_tool"]}
            ok = validate(good) == [] and len(LIFECYCLE) >= 40 and len(set(LIFECYCLE)) == len(LIFECYCLE)
            ok = ok and len(validate({"id": "X", "version": "a", "hooks": ["nope"]})) >= 5
            other = {"id": "demo-two", "contracts": {"tools": ["demo_tool"], "agents": ["boss"]}}
            ex = {"tools": {"search"}, "agents": {"boss"}, "skills": set(), "mcp": {"demo_tool"}}
            col = collisions({"id": "demo-one", "contracts": {"tools": ["demo_tool", "search"]}}, [other], ex)
            ok = ok and len(col) == 3 and any("demo-two" in c for c in col) and any("MCP" in c for c in col)
            ok = ok and is_enabled("demo-one")
            st: dict = {}
            q = command("выключи плагин demo-one", st)
            ok = ok and "pending" in st and is_enabled("demo-one")
            st["pending"][1]()
            ok = ok and not is_enabled("demo-one") and "30" not in (command("хуки жизненного цикла", {}) or "")
            d = Path(td) / "pl"
            d.mkdir()
            (d / "SKILL.md").write_text("---\nname: Мой навык\n---\n", encoding="utf-8")
            ok = ok and derive(d)["contracts"].get("skills") and "условный" in check_folder(d, {})
            ok = ok and command("привет", {}) is None
        finally:
            STATE_FILE = old
    return bool(ok)
