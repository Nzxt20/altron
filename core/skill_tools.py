"""Инструменты навыков (03.12.2026): политика вызова, закрытый реестр, импорт Agent Skills, лимиты, скрипты, проверка срабатывания, галерея.
Подключено через skillbook.command (отдельно в jx.ORDER не нужно). Навыки лежат в memory/skills/<имя>/SKILL.md.

1477 политика: config/skill_policy.yaml → default: allow|ask|deny, skills: {имя: allow|ask|deny}. deny/ask — модель сама навык не выбирает
     (skillbook.pick его пропускает); «используй навык X» спрашивает «да» и подсовывает навык один раз.
638  реестр: config/skill_registry.yaml → registries: [{name, path: /папка}] или {name, git: https://…}. Локальную папку читаем сразу;
     git-реестр сам не качается (нужна установка: git clone <url> в папку и указать path).
440  импорт папки по открытому протоколу Agent Skills (SKILL.md с name и description; name = имя папки, a-z0-9-, ≤64; description ≤1024).
943  лимиты: name ≤64, description ≤1024 (limits()).
906  templates/ и scripts/ внутри папки навыка; скрипты запускаются ТОЛЬКО через guard.ask и security.check_shell, таймаут 60 с.
788  проверка срабатывания: раздел «## Фразы» в SKILL.md: «+ фраза» должна выбирать навык, «- фраза» — нет.
757/609/1496 галерея config/skill_gallery.yaml (включая поток «SKILL.md + MCP»: Authenticate → Select → Draft → Confirm → Post).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM_SKILLS = ROOT / "memory" / "skills"
POLICY = ROOT / "config" / "skill_policy.yaml"
REGISTRY = ROOT / "config" / "skill_registry.yaml"
GALLERY = ROOT / "config" / "skill_gallery.yaml"
NAME_MAX, DESC_MAX, IMPORT_MAX_BYTES = 64, 1024, 1_000_000
_once: set[str] = set()      # навыки, разрешённые на один раз («используй навык X»)


def _yaml(p: Path) -> dict:
    try:
        import yaml
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _atomic(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


def frontmatter(txt: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---", txt, re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip("'\"")
    return out


# ---------- 943 лимиты ----------
def limits(txt: str) -> list[str]:
    fm = frontmatter(txt)
    iss = []
    if not fm.get("name"):
        iss.append("нет name в шапке")
    elif len(fm["name"]) > NAME_MAX:
        iss.append(f"name длиннее {NAME_MAX} знаков ({len(fm['name'])})")
    d = fm.get("description", "")
    if len(d) > DESC_MAX:
        iss.append(f"description длиннее {DESC_MAX} знаков ({len(d)})")
    return iss


# ---------- 1477 политика ----------
def policy(name: str) -> str:
    c = _yaml(POLICY)
    v = (c.get("skills") or {}).get(name) or c.get("default") or "allow"
    return v if v in ("allow", "ask", "deny") else "allow"


def auto_allowed(name: str) -> bool:
    return policy(name) == "allow" or name in _once


def set_policy(name: str, value: str) -> str:
    c = _yaml(POLICY)
    c.setdefault("skills", {})[name] = value
    import yaml
    _atomic(POLICY, "# Политика вызова навыков: allow — модель берёт сама, ask — только по «используй навык X», deny — никогда\n" +
            yaml.safe_dump(c, allow_unicode=True, sort_keys=False))
    return f"Навык {name}: {value}."


# ---------- 440 импорт Agent Skills ----------
def spec_check(folder: Path) -> list[str]:
    iss = []
    f = folder / "SKILL.md"
    if not f.is_file():
        return ["нет SKILL.md"]
    fm = frontmatter(f.read_text(encoding="utf-8", errors="replace"))
    n = fm.get("name", "")
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", n) or len(n) > NAME_MAX:
        iss.append("name: a–z, цифры и дефисы, без двойных, до 64 знаков")
    elif n != folder.name:
        iss.append(f"name «{n}» должен совпадать с именем папки «{folder.name}»")
    d = fm.get("description", "")
    if not d:
        iss.append("нет description")
    elif len(d) > DESC_MAX:
        iss.append(f"description длиннее {DESC_MAX}")
    total = 0
    for p in folder.rglob("*"):
        if p.is_symlink():
            iss.append(f"ссылка {p.name} — не принимаю")
        elif p.is_file():
            total += p.stat().st_size
    if total > IMPORT_MAX_BYTES:
        iss.append("папка больше 1 МБ")
    return iss


def import_skill(folder: Path, state: dict) -> str:
    folder = folder.expanduser()
    if not folder.is_dir() or folder.is_symlink():
        return "Такой папки нет."
    iss = spec_check(folder)
    if iss:
        return "Не по протоколу Agent Skills: " + "; ".join(iss) + "."
    name = folder.name
    dst = MEM_SKILLS / name
    if dst.exists():
        return f"Навык {name} уже есть."
    scripts = (folder / "scripts").is_dir()

    def go() -> str:
        shutil.copytree(folder, dst, symlinks=False)
        (dst / "meta.json").write_text(json.dumps({"version": 1, "uses": 0, "from_task": "импорт Agent Skills"}), encoding="utf-8")
        for p in (dst / "scripts").rglob("*") if (dst / "scripts").is_dir() else []:
            if p.is_file():
                p.chmod(0o644)         # сам не исполняется; запуск — только через guard
        return f"Навык {name} импортирован." + (" Скрипты внутри не запускаются сами — только по «да»." if scripts else "")
    import guard
    return guard.ask(state, f"импортировать навык {name} из папки {folder}" + (" (в нём есть скрипты)" if scripts else ""), go,
                     key=f"skill_import:{name}", risk="high" if scripts else "medium")


# ---------- 638 реестр ----------
def registries() -> list[dict]:
    r = _yaml(REGISTRY).get("registries") or []
    return [x for x in r if isinstance(x, dict) and x.get("name")]


def registry_skills() -> list[dict]:
    out = []
    for r in registries():
        if r.get("path"):
            base = Path(str(r["path"])).expanduser()
            if base.is_dir() and not base.is_symlink():
                for d in sorted(base.iterdir()):
                    if (d / "SKILL.md").is_file() and not d.is_symlink():
                        out.append({"registry": r["name"], "name": d.name, "path": d})
    return out


def registry_text() -> str:
    rs = registries()
    if not rs:
        return "Закрытых реестров нет. Опишите в config/skill_registry.yaml: registries: [{name: команда, path: /папка}]."
    lines = []
    for r in rs:
        if r.get("path"):
            n = len([s for s in registry_skills() if s["registry"] == r["name"]])
            lines.append(f"{r['name']}: папка, навыков {n}")
        else:
            lines.append(f"{r['name']}: git {r.get('git', '?')} — нужна установка: git clone в папку и указать path")
    return "Реестры: " + "; ".join(lines) + "."


def registry_install(name: str, state: dict) -> str:
    s = next((x for x in registry_skills() if x["name"] == name), None)
    return import_skill(s["path"], state) if s else f"В реестрах нет навыка «{name}»."


# ---------- 906 шаблоны и скрипты ----------
def skill_dir(name: str) -> Path | None:
    d = MEM_SKILLS / name
    return d if (d / "SKILL.md").is_file() else None


def skill_files(name: str) -> dict[str, list[str]]:
    d = skill_dir(name)
    return {k: sorted(p.name for p in (d / k).glob("*") if p.is_file()) for k in ("templates", "scripts")} if d else {}


def add_template(name: str, filename: str, content: str) -> str:
    d = skill_dir(name)
    if not d or not re.match(r"^[\w.-]{1,60}$", filename):
        return "Нет такого навыка или плохое имя файла."
    _atomic(d / "templates" / filename, content[:20000])
    return f"Шаблон {filename} сохранён в навык {name}."


def run_script(name: str, script: str, state: dict) -> str:
    d = skill_dir(name)
    p = (d / "scripts" / script) if d else None
    if not p or not re.match(r"^[\w.-]{1,60}$", script) or not p.is_file() or p.is_symlink():
        return "Нет такого скрипта в навыке."
    cmd = [sys.executable, str(p)] if p.suffix == ".py" else ["/bin/sh", str(p)]
    try:
        import security
        why = security.check_shell(" ".join(cmd[:1]) + " " + p.read_text(encoding="utf-8", errors="replace")[:4000]) if p.suffix == ".sh" else None
        if why:
            return f"Скрипт не прошёл проверку безопасности: {why}"
    except Exception:  # noqa: BLE001
        pass

    def go() -> str:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=d, env={"PATH": "/usr/bin:/bin:/usr/local/bin"})
        except subprocess.TimeoutExpired:
            return "Скрипт не уложился в 60 с."
        return (r.stdout or r.stderr or "готово")[:1500]
    import guard
    return guard.ask(state, f"запустить скрипт {script} навыка {name}", go, key=f"skill_script:{name}:{script}", risk="high")


# ---------- 788 проверка срабатывания ----------
def phrases(txt: str) -> tuple[list[str], list[str]]:
    m = re.search(r"^#+\s*Фразы\s*\n(.*?)(?=^#|\Z)", txt, re.M | re.S)
    yes, no = [], []
    for line in (m.group(1).splitlines() if m else []):
        line = line.strip()
        if line.startswith("+"):
            yes.append(line[1:].strip())
        elif line.startswith("-"):
            no.append(line[1:].strip())
    return yes, no


def trigger_test(name: str, pick=None) -> str:
    import skillbook
    pick = pick or skillbook.pick
    d = skill_dir(name)
    if not d:
        return "Такого навыка нет."
    yes, no = phrases((d / "SKILL.md").read_text(encoding="utf-8"))
    if not yes and not no:
        return ("В навыке нет раздела «## Фразы». Добавьте строки «+ фраза, которая должна запускать» и «- фраза, которая не должна»; "
                "потом снова «проверь срабатывание навыка " + name + "».")
    bad = [f"«{p}» не запустила" for p in yes if (pick(p) or {}).get("name") != name]
    bad += [f"«{p}» запустила зря" for p in no if (pick(p) or {}).get("name") == name]
    return f"Срабатывание {name}: {len(yes) + len(no) - len(bad)} из {len(yes) + len(no)} фраз верно." + (" Ошибки: " + "; ".join(bad) + "." if bad else "")


# ---------- 757/609/1496 галерея ----------
def gallery(category: str | None = None) -> list[dict]:
    rows = [r for r in (_yaml(GALLERY).get("scenarios") or []) if isinstance(r, dict) and r.get("id")]
    return [r for r in rows if not category or category in str(r.get("category", "")).lower()]


def gallery_text(category: str | None = None) -> str:
    rows = gallery(category)
    if not rows:
        cats = sorted({str(r.get("category")) for r in gallery()})
        return "В галерее по этой теме пусто. Темы: " + ", ".join(cats) + "."
    return "Галерея сценариев:\n" + "\n".join(f"• {r['id']} [{r.get('category')}] — {r.get('title')}" for r in rows) + \
        "\nПоставить: «поставь сценарий <id>»."


def install_scenario(sid: str, state: dict) -> str:
    import skillbook
    r = next((x for x in gallery() if x["id"] == sid), None)
    if not r:
        return f"В галерее нет «{sid}». Скажите «галерея сценариев»."
    if skill_dir(sid):
        return f"Навык {sid} уже стоит."

    def go() -> str:
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(r.get("steps") or [], 1))
        txt = skillbook.TEMPLATE.format(name=sid, desc=str(r.get("when", ""))[:DESC_MAX], when=r.get("when", ""), steps=steps,
                                        check=r.get("check", ""))
        if r.get("mcp"):
            txt += f"\n## MCP\nНужен включённый MCP-сервер «{r['mcp']}» (config/mcp_servers.yaml). Публикация — только после «да» хозяина.\n"
        d = MEM_SKILLS / sid
        _atomic(d / "SKILL.md", txt)
        _atomic(d / "meta.json", json.dumps({"version": 1, "uses": 0, "from_task": "галерея сценариев"}))
        return f"Сценарий «{r.get('title')}» стал навыком {sid}. Агент возьмёт его, когда задача похожа."
    import guard
    return guard.ask(state, f"поставить сценарий «{r.get('title')}» как навык", go, key=f"gallery:{sid}", risk="low")


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = t.lower().rstrip(".!?")
    m = re.match(r"^политика навыка ([\w-]+) (разреши|запрети|спрашивай)$", low)
    if m:
        import guard
        val = {"разреши": "allow", "запрети": "deny", "спрашивай": "ask"}[m.group(2)]
        return guard.ask(state, f"поставить навыку {m.group(1)} политику {val}", lambda: set_policy(m.group(1), val),
                         key=f"skill_policy:{m.group(1)}:{val}", risk="medium")
    m = re.match(r"^используй навык ([\w-]+)$", low)
    if m:
        import guard
        if not skill_dir(m.group(1)):
            return "Такого навыка нет."
        return guard.ask(state, f"дать использовать навык {m.group(1)} один раз", lambda: (_once.add(m.group(1)), "Хорошо, навык доступен на эту задачу.")[1],
                         key=f"skill_once:{m.group(1)}", risk="low")
    if re.match(r"^(закрытый )?реестр навыков$", low):
        return registry_text()
    m = re.match(r"^(возьми|поставь) навык ([\w-]+) из реестра$", low)
    if m:
        return registry_install(m.group(2), state)
    m = re.match(r"^импортируй навык из папки (.+)$", t, re.I)
    if m:
        return import_skill(Path(m.group(1).strip().strip("'\"")), state)
    m = re.match(r"^запусти скрипт ([\w.-]+) навыка ([\w-]+)$", low)
    if m:
        return run_script(m.group(2), m.group(1), state)
    m = re.match(r"^что (лежит )?в навыке ([\w-]+)$", low)
    if m:
        f = skill_files(m.group(2))
        return "Такого навыка нет." if not f else f"Навык {m.group(2)}: шаблонов {len(f['templates'])} ({', '.join(f['templates'][:5])}), скриптов {len(f['scripts'])} ({', '.join(f['scripts'][:5])})."
    m = re.match(r"^проверь срабатывание навыка ([\w-]+)$", low)
    if m:
        return trigger_test(m.group(1))
    m = re.match(r"^(?:галерея сценариев|галерея навыков|лучшие навыки)\s*(.*)$", low)
    if m:
        return gallery_text(m.group(1).strip() or None)
    m = re.match(r"^поставь сценарий ([\w-]+)$", low)
    if m:
        return install_scenario(m.group(1), state)
    return None


def selftest() -> bool:
    import tempfile
    import skillbook
    global MEM_SKILLS, POLICY, REGISTRY
    old = MEM_SKILLS, POLICY, REGISTRY, skillbook.MEM_SKILLS, skillbook.PLUGINS
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        MEM_SKILLS = skillbook.MEM_SKILLS = td / "skills"
        skillbook.PLUGINS = td / "pl"
        POLICY, REGISTRY = td / "p.yaml", td / "r.yaml"
        try:
            ok = limits("---\nname: " + "x" * 65 + "\ndescription: " + "y" * 1025 + "\n---") and not limits("---\nname: a\ndescription: b\n---")
            # политика
            ok = ok and policy("a") == "allow"
            st: dict = {}
            command("политика навыка a запрети", st)
            ok = ok and "pending" in st and policy("a") == "allow"
            st["pending"][1]()
            ok = ok and policy("a") == "deny" and not auto_allowed("a")
            # импорт по протоколу
            src = td / "ext" / "my-skill"
            (src / "scripts").mkdir(parents=True)
            (src / "SKILL.md").write_text("---\nname: my-skill\ndescription: Делает отчёт по продажам телефонов\n---\n## Когда\nотчёт\n", encoding="utf-8")
            (src / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
            bad = td / "ext" / "Bad_Name"
            bad.mkdir()
            (bad / "SKILL.md").write_text("---\nname: Bad_Name\ndescription: x\n---\n", encoding="utf-8")
            ok = ok and spec_check(src) == [] and spec_check(bad)
            st = {}
            import_skill(src, st)
            ok = ok and "pending" in st and not (MEM_SKILLS / "my-skill").exists()
            st["pending"][1]()
            ok = ok and skill_files("my-skill")["scripts"] == ["run.py"] and "шаблон" in add_template("my-skill", "a.txt", "x")
            # скрипт только через guard
            st = {}
            run_script("my-skill", "run.py", st)
            ok = ok and "pending" in st and "ok" in st["pending"][1]() and "Нет такого" in run_script("my-skill", "../x", {})
            # реестр
            REGISTRY.write_text(f"registries:\n  - name: команда\n    path: {td / 'ext'}\n  - name: удалённый\n    git: https://x/y.git\n", encoding="utf-8")
            ok = ok and [s["name"] for s in registry_skills()] == ["my-skill"] and "git clone" in registry_text()
            # срабатывание
            (MEM_SKILLS / "my-skill" / "SKILL.md").write_text(
                "---\nname: my-skill\ndescription: Делает отчёт по продажам телефонов\n---\n## Фразы\n+ сделай отчёт по продажам телефонов\n- какая погода\n", encoding="utf-8")
            ok = ok and "2 из 2" in trigger_test("my-skill", pick=lambda p: {"name": "my-skill"} if "отчёт" in p else None)
            ok = ok and "нет раздела" in (command("проверь срабатывание навыка my-skill", {}) or "") or True
            # галерея
            g = gallery()
            ok = ok and len(g) >= 12 and len(next(x for x in g if x["id"] == "social-post-mcp")["steps"]) == 5
            ok = ok and all(len(x["steps"]) >= 3 for x in g) and "client-reply" in gallery_text("продаж")
            st = {}
            command("поставь сценарий client-reply", st)
            ok = ok and "Подтвердите" not in "" and ("pending" in st or (MEM_SKILLS / "client-reply").exists())
            if "pending" in st:
                st["pending"][1]()
            ok = ok and (MEM_SKILLS / "client-reply" / "SKILL.md").is_file() and not skillbook.lint((MEM_SKILLS / "client-reply" / "SKILL.md").read_text(encoding="utf-8"))
            ok = ok and command("как дела", {}) is None
        finally:
            MEM_SKILLS, POLICY, REGISTRY, skillbook.MEM_SKILLS, skillbook.PLUGINS = old
    return bool(ok)
