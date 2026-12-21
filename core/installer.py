"""Агент-установщик: «установи из GitHub …» — найти, показать план, спросить «да» и поставить самому.

Поток: поиск (gh) → топ-3 → выбор → план по файлам репозитория → «Установить? да/нет» → шаги в подпроцессе
(песочница macOS: запись только в папку репозитория, ключи и память Альтрона не читаются) → реестр
memory/installed.json. Команды: «что установлено», «удали <имя>» (в Корзину, после «да»).
Правила: только github.com, без sudo, чужие install.sh не запускаются без отдельного «да», «всегда да» нет.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOS = ROOT.parent / "repos"
ACTIVE = ROOT / "plugins" / "active"          # отсюда core/agents.py берёт внешние навыки и агентов
REGISTRY = ROOT / "memory" / "installed.json"
HOME = Path.home()
BIN = [str(HOME / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
REPO_URL = re.compile(r"github\.com[/:]([A-Za-z0-9_.-]{1,100})/([A-Za-z0-9_.-]{1,100})", re.I)
REPO_REF = re.compile(r"(?<![\w./-])([A-Za-z0-9_.-]{2,100})/([A-Za-z0-9_.-]{2,100})(?![\w/-])")
OTHER_URL = re.compile(r"https?://(?!(?:www\.)?github\.com)[^\s]+", re.I)
INSTALL = re.compile(r"\b(установ\w*|поставь|скачай|install\w*|ustanov\w*|postav\w*|skachai|skachay)\b", re.I)
SOURCE = re.compile(r"github|git\s*hub|гитхаб|гитхуб|гитхаба|репозитор|\bрепо\b|скилл|скил\b|навык|агент|бот[а-я]*\b|"
                    r"плагин|skill|skil|agent|plugin|plagin|repo|repaz|navik|navyk|расширени", re.I)
# 21.12 nb-sec (#64): отрицание или «потом» в ответе — это НЕ «да» («давай не будем», «ок подожди»), как skills.NEG (#44)
_NEG_W = (r"нет|не|ни|нельзя|отмен\w*|стоп|стой|позже|попозже|потом|подожд\w*|погод\w*|передумал\w*|нафиг|рано|"
          r"yo.?q|emas|keyin|kutib|to.?xta\w*|net|ne|no|not|stop|later|wait|don.?t")
NEG = re.compile(rf"(?<!\w)({_NEG_W})(?!\w)|^да[, ]+ну\b", re.I)
YES = re.compile(rf"^(?!.*(?<!\w)({_NEG_W})(?!\w))(?!да[, ]+ну\b)(да|давай|ок|окей|ok|okay|yes|da|устанавливай|установи|ставь|запускай|удаляй)\b", re.I)
NO = re.compile(r"^(нет|не надо|не нужно|отмена|отмени|стоп|net|no)\b", re.I)
WORDS = {"ютуб": "youtube", "ютюб": "youtube", "аудит": "audit", "аудита": "audit", "скилл": "skill",
         "скил": "skill", "навык": "skill", "агент": "agent", "агента": "agent", "агентов": "agents",
         "бот": "bot", "бота": "bot", "инстаграм": "instagram", "телеграм": "telegram", "тикток": "tiktok",
         "аналитика": "analytics", "аналитику": "analytics", "шортс": "shorts", "субтитры": "subtitles",
         "сео": "seo", "монтаж": "editing", "голос": "voice", "почта": "email", "почту": "email"}
DROP = set("из с со на в для себя мне нам этот эту это этих эти его ее их пожалуйста альтрон altron github гитхаб гитхуб "
           "гитхаба git hub репозиторий репозитория репо repo repository и а же ну сам сама".split())
SECRET = re.compile(r"\b([A-Z][A-Z0-9]*_(?:API_KEY|KEY|TOKEN|SECRET|PASSWORD|CLIENT_ID|CLIENT_SECRET))\b")
_BUF: list[str] = []
_LOCK = threading.Lock()


# ---------- вывод по ходу установки (server.py забирает через drain и шлёт в чат) ----------
def emit(line: str) -> None:
    with _LOCK:
        if len(_BUF) < 400:
            _BUF.append(line.rstrip() + "\n\n")


def drain() -> str:
    with _LOCK:
        out = "".join(_BUF)
        _BUF.clear()
    return out


# ---------- GitHub (только чтение, через gh) ----------
def _tool(name: str) -> str | None:
    return shutil.which(name, path=os.pathsep.join(BIN))


def _gh(args: list[str], timeout: int = 25) -> str:
    gh = _tool("gh")
    if not gh:
        raise RuntimeError("нет программы gh (GitHub CLI)")
    p = subprocess.run([gh, *args], capture_output=True, text=True, timeout=timeout, check=False)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[:300])
    return p.stdout


def repo_in(text: str) -> str | None:
    m = REPO_URL.search(text)
    if not m and not OTHER_URL.search(text):
        m = REPO_REF.search(text)
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}" if m else None


def query_of(text: str) -> str:
    low = re.sub(r"[^\w\s-]", " ", text.lower().replace("ё", "е"))
    out = []
    for w in low.split():
        if INSTALL.fullmatch(w) or w in DROP:
            continue
        w = WORDS.get(w, w)
        if w not in out:
            out.append(w)
    return " ".join(out)[:120]


def search(query: str, limit: int = 3) -> list[dict]:
    """Лучшие совпадения GitHub + самые звёздные; выше те, где больше слов запроса и больше звёзд."""
    fields = "fullName,description,stargazersCount,updatedAt,license,url,isArchived,language"
    words = query.split()
    tries = [words] + ([[w for w in words if w not in ("bot", "skill", "agent", "agents")]] if len(words) > 2 else [])
    for ws in tries:
        if not ws:
            continue
        seen: dict[str, dict] = {}
        for extra in ([], ["--sort", "stars"]):
            try:
                rows = json.loads(_gh(["search", "repos", " ".join(ws), "--limit", "20", "--json", fields, *extra]) or "[]")
            except RuntimeError:
                if not seen and extra:
                    raise
                rows = []
            for r in rows:
                if not r.get("isArchived"):
                    seen.setdefault(r["fullName"], r)

        def score(r: dict) -> tuple:
            hay = f"{r['fullName']} {r.get('description') or ''}".lower()
            return (sum(w in hay for w in ws), r.get("stargazersCount", 0))
        if seen:
            return sorted(seen.values(), key=score, reverse=True)[:limit]
    return []


def inspect(repo: str) -> dict:
    """Метаданные и список файлов репозитория — без скачивания кода."""
    meta = json.loads(_gh(["api", f"repos/{repo}"]))
    tree = json.loads(_gh(["api", f"repos/{repo}/git/trees/{meta['default_branch']}?recursive=1"]))
    paths = [x["path"] for x in tree.get("tree", []) if x.get("type") == "blob"]

    def raw(path: str, cap: int = 6000) -> str:
        try:
            return _gh(["api", f"repos/{repo}/contents/{path}", "-H", "Accept: application/vnd.github.raw"])[:cap]
        except Exception:  # noqa: BLE001
            return ""
    low = {p.lower(): p for p in paths}
    readme = next((low[n] for n in ("readme.md", "readme.rst", "readme.txt", "readme") if n in low), None)
    info = {"repo": meta["full_name"], "url": meta["html_url"], "stars": meta.get("stargazers_count", 0),
            "license": ((meta.get("license") or {}).get("spdx_id") or "").replace("NOASSERTION", ""),
            "pushed": (meta.get("pushed_at") or "")[:10], "desc": (meta.get("description") or "").strip(),
            "size_mb": round(meta.get("size", 0) / 1024, 1), "archived": bool(meta.get("archived")),
            "skills": [p for p in paths if p.lower().endswith("skill.md")][:20],
            "agents": [p for p in paths if re.search(r"(^|/)agents/[^/]+\.md$", p, re.I)
                       and not p.lower().endswith("readme.md")][:30],
            "python": "requirements" if "requirements.txt" in low else "pyproject" if "pyproject.toml" in low else "",
            "node": ("bun" if ("bun.lock" in low or "bun.lockb" in low) else "npm") if "package.json" in low else "",
            "install_sh": low.get("install.sh"), "readme": raw(readme, 12000) if readme else ""}
    env = next((low[n] for n in (".env.example", ".env.sample", "env.example") if n in low), None)
    info["secrets"] = sorted(set(SECRET.findall((raw(env) if env else "") + info["readme"])))[:8]
    info["install_head"] = raw(info["install_sh"], 1500) if info["install_sh"] else ""
    return info


def warnings(i: dict) -> list[str]:
    w = []
    if i["stars"] < 50:
        w.append(f"мало звёзд ({i['stars']})")
    if not i["license"]:
        w.append("нет лицензии")
    try:
        if (dt.date.today() - dt.date.fromisoformat(i["pushed"])).days > 365:
            w.append(f"не обновлялся больше года (с {i['pushed']})")
    except ValueError:
        pass
    if i.get("archived"):
        w.append("репозиторий в архиве")
    return w


# ---------- план ----------
def slug_of(repo: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", repo.replace("/", "-"))[:120]


def make_plan(i: dict) -> list[dict]:
    dest = REPOS / slug_of(i["repo"])
    steps = [{"do": "clone", "say": f"Скачать код в `{dest}` (git clone --depth 1)"}]
    if i["python"]:
        steps.append({"do": "venv", "say": "Создать отдельное окружение Python (uv venv)"})
        steps.append({"do": "pip", "say": "Поставить зависимости Python: " +
                      ("uv pip install -r requirements.txt" if i["python"] == "requirements" else "uv pip install -e . (пакет выполнит свой код сборки — в песочнице без доступа к личным файлам)")})
    if i["node"]:
        steps.append({"do": "node", "say": "Поставить зависимости Node: " +
                      ("bun install --ignore-scripts" if i["node"] == "bun" else "npm install --ignore-scripts")})
    if i["skills"]:
        steps.append({"do": "skills", "say": f"Подключить навыки (SKILL.md, {len(i['skills'])} шт.) к Альтрону как справочный текст"})
    if i["agents"]:
        steps.append({"do": "agents", "say": f"Добавить агентов ({len(i['agents'])} шт.) в список агентов Альтрона"})
    steps.append({"do": "register", "say": "Записать в список установленного"})
    return steps


def plan_text(i: dict, steps: list[dict], agent: dict | None) -> str:
    lic = i["license"] or "нет"
    out = [f"**План установки [{i['repo']}]({i['url']})**",
           f"{i['desc'] or 'Описания нет.'}",
           f"★ {i['stars']} · лицензия: {lic} · обновлён: {i['pushed']} · размер: {i['size_mb']} МБ", ""]
    out += [f"{n}. {s['say']}" for n, s in enumerate(steps, 1)]
    w = warnings(i)
    if w:
        out += ["", "⚠️ Обратите внимание: " + "; ".join(w) + "."]
    if i["install_sh"]:
        out += ["", "В репозитории есть `install.sh` — сам его не запускаю. Начало файла:",
                "```\n" + "\n".join(i["install_head"].splitlines()[:8]) + "\n```",
                f"Если нужен — после установки скажите «запусти install.sh {i['repo'].split('/')[1]}», спрошу отдельно."]
    if i["secrets"]:
        out += ["", "Ему нужны ключи, их введёте сами (я ключи и пароли не ввожу): " + ", ".join(i["secrets"]) + "."]
    if agent:
        out += ["", f"Привяжу к агенту «{agent['name']}» (по названию этого чата)."]
    out += ["", "Всё ставится только в папку репозитория, без sudo; код установки идёт в песочнице без доступа к личным файлам и памяти. **Установить? да / нет**"]
    return "\n".join(out)


# ---------- выполнение ----------
def _profile(dest: Path) -> Path:
    deny = [ROOT / "config", ROOT / "memory", ROOT.parent / "API", ROOT.parent / "private", HOME / ".ssh",
            HOME / ".aws", HOME / ".config" / "gh", HOME / ".claude", HOME / "Library" / "Keychains",
            HOME / "Library" / "Application Support", HOME / "Documents", HOME / "Desktop"]
    rules = "\n".join(f'(deny file-read* (subpath "{p}"))' for p in deny)
    # 21.12 nb-sec (#61): setup.py/сборщик и скрипты пакетов — чужой код. Чтение содержимого ВСЕГО $HOME и диска Альтрона
    # запрещено (история оболочки, куки, журналы, переписка, соседние агенты); открыто: папка репозитория и сами uv/node/bun.
    vol = Path(os.path.realpath(ROOT.parent.parent))
    ok = [dest.resolve(), HOME / ".local" / "bin", HOME / ".local" / "opt", HOME / ".local" / "share" / "uv",
          Path(os.path.realpath(ROOT.parent / "bun"))]
    rules = (f'(deny file-read-data (subpath "{os.path.realpath(HOME)}") (subpath "{vol}"))\n'
             + "\n".join(f'(allow file-read-data (subpath "{p}"))' for p in ok) + "\n" + rules)   # allow той же операцией, что deny, иначе не перекрывает
    prof = dest / ".altron" / "sandbox.sb"
    prof.parent.mkdir(parents=True, exist_ok=True)
    prof.write_text('(version 1)\n(allow default)\n'
                    f'(deny file-write* (require-not (require-any (subpath "{dest.resolve()}") (subpath "/dev") '
                    '(subpath "/private/tmp") (subpath "/tmp") (subpath "/private/var/folders"))))\n' + rules + "\n",
                    encoding="utf-8")
    return prof


def run_step(argv: list[str], dest: Path, timeout: int, sandbox: bool = True) -> tuple[int, str]:
    """Одна команда (список аргументов, не строка shell) с чистым окружением и таймаутом."""
    if any(a == "sudo" or "\x00" in a for a in argv):
        raise ValueError("sudo запрещён")
    box = dest / ".altron"
    env = {"PATH": os.pathsep.join(BIN), "LANG": "en_US.UTF-8", "GIT_TERMINAL_PROMPT": "0", "CI": "1",
           "PYTHONIOENCODING": "utf-8", "PIP_NO_INPUT": "1", "npm_config_yes": "false"}
    cwd = dest
    if sandbox:
        for d in ("home", "tmp", "cache"):
            (box / d).mkdir(parents=True, exist_ok=True)
        env.update(HOME=str(box / "home"), TMPDIR=str(box / "tmp"), UV_CACHE_DIR=str(box / "cache" / "uv"),
                   npm_config_cache=str(box / "cache" / "npm"), BUN_INSTALL_CACHE_DIR=str(box / "cache" / "bun"))
        argv = ["/usr/bin/sandbox-exec", "-f", str(_profile(dest)), *argv]
    else:
        env["HOME"], cwd = str(HOME), dest.parent
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return 124, f"не уложился в {timeout} с"
    return p.returncode, ((p.stdout or "") + "\n" + (p.stderr or "")).strip()[-1500:]


def _front(body: str) -> dict:
    m = re.match(r"---\n(.*?)\n---", body, flags=re.S)
    return dict((k.strip(), v.strip().strip("'\"")) for k, v in
                (ln.split(":", 1) for ln in (m.group(1).splitlines() if m else []) if ":" in ln))


def _activate(src: Path, repo: str, kind: str, fallback: str) -> str | None:
    """SKILL.md / agents/*.md → plugins/active/*.md (текст, не код; agents.py читает его как справку)."""
    if src.is_symlink() or not src.is_file() or src.stat().st_size > 40_000:
        return None
    body = src.read_text(encoding="utf-8", errors="replace").replace("\x00", "")
    meta = _front(body)
    name = re.sub(r"[^\w .-]", "", meta.get("name") or fallback).strip()[:60] or fallback
    words = re.findall(r"[a-zа-я]{4,}", f"{name} {meta.get('description', '')}".lower())
    keys = " ".join(list(dict.fromkeys(words))[:14])
    ACTIVE.mkdir(parents=True, exist_ok=True)
    out = ACTIVE / f"{slug_of(repo)}--{re.sub(r'[^A-Za-z0-9_-]', '_', fallback)[:50]}.md"
    text = re.sub(r"^---\n.*?\n---\n?", "", body, flags=re.S)
    out.write_text(f"---\nname: {name}\nkeywords: {keys}\n---\nИсточник: https://github.com/{repo} ({kind}).\n\n"
                   f"{text[:38_000]}\n", encoding="utf-8")
    os.chmod(out, 0o600)
    return out.name


def execute(i: dict, steps: list[dict], agent_id: str | None = None) -> str:
    repo, dest = i["repo"], REPOS / slug_of(i["repo"])
    if dest.exists():
        return f"Папка `{dest}` уже есть — не перезаписываю. Скажите «что установлено» или «удали {dest.name}»."
    REPOS.mkdir(parents=True, exist_ok=True)
    uv, git = _tool("uv"), _tool("git")
    added: list[str] = []
    notes: list[str] = []
    commit = ""
    for n, s in enumerate(steps, 1):
        emit(f"**Шаг {n}/{len(steps)}.** {s['say']}…")
        code, out, do = 0, "", s["do"]
        if do == "clone":
            code, out = run_step([git, "-c", "core.hooksPath=/dev/null", "clone", "--depth", "1", "--no-recurse-submodules",
                                  f"https://github.com/{repo}.git", str(dest)], dest, 300, sandbox=False)
            if not code:
                commit = subprocess.run([git, "-C", str(dest), "rev-parse", "--short", "HEAD"],
                                        capture_output=True, text=True, check=False).stdout.strip()
                stop = _audit_stop(dest, repo)   # 02.12 jarvis-security: статический аудит до установки зависимостей
                if stop:
                    return stop
        elif do == "venv":
            code, out = run_step([uv, "venv", ".venv"], dest, 180) if uv else (1, "нет uv")
        elif do == "pip":
            tail = ["-r", "requirements.txt"] if (dest / "requirements.txt").is_file() else ["-e", "."]
            code, out = run_step([uv, "pip", "install", "--python", ".venv/bin/python", *tail], dest, 900)
        elif do == "node":
            tool = _tool("bun") if i["node"] == "bun" else _tool("npm")
            args = ["install", "--ignore-scripts"] if i["node"] == "bun" else ["install", "--ignore-scripts", "--no-audit", "--no-fund"]
            code, out = run_step([tool, *args], dest, 900) if tool else (1, "нет npm/bun")
        elif do in ("skills", "agents"):
            for rel in i[do]:
                p = dest / rel
                label = p.parent.name if do == "skills" and p.parent != dest else p.stem
                if _audit_risk(p) == "high":   # 02.12: инъекция/секреты в тексте навыка — не подключаю
                    notes.append(f"{rel}: не подключил — опасный текст")
                    continue
                made = _activate(p, repo, "навык" if do == "skills" else "агент", label or dest.name)
                if made:
                    added.append(made)
            out = f"подключено: {len(added)}"
        elif do == "register":
            _save_entry({"name": dest.name, "repo": repo, "url": i["url"], "commit": commit, "path": str(dest),
                         "license": i["license"], "active": added, "agent": agent_id,
                         "python": bool(i["python"]), "node": i["node"], "at": dt.datetime.now().isoformat(timespec="seconds")})
        if code:
            emit(f"✗ Не получилось (код {code}):\n```\n{out[-600:]}\n```")
            if do == "clone":
                return "Не смог скачать репозиторий. Ничего не установлено."
            notes.append(f"шаг «{s['say']}» не прошёл")
        else:
            emit("✓ готово" + (f" ({out.splitlines()[-1][:120]})" if out and do in ("pip", "node", "skills", "agents") else ""))
    return _summary(i, dest, commit, added, notes, agent_id)


def _summary(i: dict, dest: Path, commit: str, added: list[str], notes: list[str], agent_id: str | None) -> str:
    out = [f"**Установлено: {i['repo']}** (коммит {commit or '—'}) в `{dest}`."]
    if added:
        out.append(f"Подключено к Альтрону навыков/агентов: {len(added)}. Скажите «какие агенты» — они в списке.")
    run = []
    if i["python"]:
        run.append(f"`{dest}/.venv/bin/python …` (своё окружение Python)")
    if i["node"]:
        run.append(f"`cd {dest} && {'bun' if i['node'] == 'bun' else 'npm'} run …`")
    hints = [ln.strip() for block in re.findall(r"```(?:bash|sh|shell)?\n(.*?)```", i["readme"], flags=re.S)
             for ln in block.splitlines() if re.match(r"\s*(python3?|uv|npm|npx|bun|node)\s", ln)][:3]
    if run:
        out.append("Как запускать: " + "; ".join(run) + ".")
    if hints:
        out.append("Из README: " + "; ".join(f"`{h}`" for h in hints))
    if i["secrets"]:
        out.append("Нужно ввести самому (я не ввожу): " + ", ".join(i["secrets"]) + f" — в файл `{dest}/.env`.")
    if agent_id:
        out.append("Привязал к агенту этого чата.")
    if notes:
        out.append("⚠️ Не всё прошло: " + "; ".join(notes) + ".")
    out.append(f"Убрать: «удали {dest.name}».")
    return "\n\n".join(out)


# ---------- реестр ----------
def installed() -> list[dict]:
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_entry(e: dict) -> None:
    rows = [x for x in installed() if x.get("name") != e["name"]] + [e]
    REGISTRY.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def listing() -> str:
    rows = installed()
    if not rows:
        return "Из GitHub пока ничего не установлено. Скажите: «установи из GitHub …»."
    return "Установлено из GitHub:\n\n" + "\n".join(
        f"- **{x['name']}** — [{x['repo']}]({x['url']}), коммит {x.get('commit') or '—'}, {x['at'][:10]}"
        + (f", агент: {x['agent']}" if x.get("agent") else "") + f"\n  `{x['path']}`" for x in rows)


def remove(name: str) -> str:
    e = next((x for x in installed() if x["name"] == name), None)
    if not e:
        return "Такого нет в списке установленного."
    trash = HOME / ".Trash"
    stamp = time.strftime("%H%M%S")
    p = Path(e["path"])
    if p.is_dir() and p.resolve().parent == REPOS.resolve():
        shutil.move(str(p), str(trash / f"{p.name}-{stamp}"))
    for f in e.get("active") or []:
        a = ACTIVE / Path(f).name
        if a.is_file():
            shutil.move(str(a), str(trash / f"{a.stem}-{stamp}.md"))
    REGISTRY.write_text(json.dumps([x for x in installed() if x["name"] != name], ensure_ascii=False, indent=1),
                        encoding="utf-8")
    return f"Убрал «{name}» в Корзину (можно вернуть из Корзины)."


def context(agent_id: str | None) -> str:
    """Что установлено для агента — подсказка мозгу в чате этого агента."""
    rows = [x for x in installed() if agent_id and x.get("agent") == agent_id]
    return ("Для тебя из GitHub установлены инструменты: " + "; ".join(
        f"{x['repo']} в {x['path']}" for x in rows) + ". Упоминай их, когда они подходят к задаче.") if rows else ""


def chat_agent(title: str) -> dict | None:
    """Чат назван «YouTube агент» → агент из списка Альтрона."""
    if not re.search(r"агент|agent", title or "", re.I):
        return None
    import agents
    return agents.find(re.sub(r"агент\w*|agents?", " ", title, flags=re.I).strip() or title)


# ---------- вход из altron/skills ----------
def _ask(state: dict, kind: str, text: str, **data) -> str:
    state["install_pending"] = {"kind": kind, "at": time.time(), **data}
    return text


def _propose(repo: str, state: dict) -> str:
    try:
        i = inspect(repo)
    except Exception as e:  # noqa: BLE001
        return f"Не смог прочитать github.com/{repo}: {str(e)[:200]}"
    if i["size_mb"] > 500:
        return f"Репозиторий {repo} слишком большой ({i['size_mb']} МБ) — не ставлю."
    name = slug_of(i["repo"])
    if any(x["name"] == name for x in installed()):
        return f"«{name}» уже установлен. Посмотреть: «что установлено»."
    agent = chat_agent((state.get("chat_ctx") or {}).get("title", ""))
    steps = make_plan(i)
    return _ask(state, "install", plan_text(i, steps, agent), info=i, steps=steps, agent=agent["id"] if agent else None)


def _install_sh(name: str, state: dict) -> str:
    e = next((x for x in installed() if name.lower() in x["name"].lower()), None)
    sh = Path(e["path"]) / "install.sh" if e else None
    if not sh or not sh.is_file():
        return "Не нашёл install.sh у установленного с таким именем."
    body = sh.read_text(encoding="utf-8", errors="replace")
    if re.search(r"\bsudo\b", body):
        return "В этом install.sh есть sudo — не запускаю. Если нужно, запустите сами в Терминале."
    bad = [u for u in re.findall(r"https?://[^\s\"')]+", body) if not re.match(r"https?://([\w.-]+\.)?github(usercontent)?\.com/", u)]
    if bad and re.search(r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh", body):
        return f"install.sh скачивает и запускает код со стороннего сайта ({bad[0][:60]}) — не запускаю."
    return _ask(state, "script", f"**install.sh из {e['repo']}** ({len(body.splitlines())} строк), начало:\n```\n"
                + "\n".join(body.splitlines()[:15]) + "\n```\nЗапущу в песочнице: писать сможет только в папку репозитория. "
                "**Запустить? да / нет**", path=e["path"])


def command(text: str, state: dict) -> str | None:
    low = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!.\s]*", "", text.strip().lower()).strip(" .!?")
    pend = state.get("install_pending")
    if pend and time.time() - pend["at"] > 600:
        pend = state.pop("install_pending", None) and None
    if pend and (NO.match(low) or NEG.search(low)):
        state.pop("install_pending", None)
        return "Хорошо, отменил. Ничего не установлено." if pend["kind"] != "remove" else "Хорошо, не удаляю."
    if pend and YES.match(low) and len(low.split()) <= 3:
        state.pop("install_pending", None)
        drain()
        if pend["kind"] == "install":
            return execute(pend["info"], pend["steps"], pend.get("agent"))
        if pend["kind"] == "remove":
            return remove(pend["name"])
        emit("Запускаю install.sh в песочнице…")
        code, out = run_step(["/bin/bash", "install.sh"], Path(pend["path"]), 600)
        return ("install.sh выполнен." if not code else f"install.sh завершился с ошибкой (код {code}).") + f"\n```\n{out[-900:]}\n```"
    if re.fullmatch(r"(что|какие \w+)( у тебя| ты)? (установлен\w*|установил\w*)( из (github|гитхаб\w*))?|список установленн\w+", low):
        return listing()
    m = re.match(r"(удали|убери|снеси)\s+(.+)", low)
    if m:
        e = next((x for x in installed() if m.group(2).strip() in (x["name"].lower(), x["repo"].lower(), x["repo"].split("/")[1].lower())), None)
        if e:
            return _ask(state, "remove", f"Убрать «{e['name']}» ({e['path']}) в Корзину? **да / нет**", name=e["name"])
    m = re.match(r"запусти install\.sh\s+(\S+)", low)
    if m:
        return _install_sh(m.group(1), state)
    cands = state.get("install_candidates")
    if cands and time.time() - cands["at"] < 600:
        m = re.fullmatch(r"(?:установи |поставь |давай |номер |вариант )*(\d|перв\w+|втор\w+|трет\w+)(?: вариант| номер)?", low)
        if m:
            n = {"перв": 1, "втор": 2, "трет": 3}.get(m.group(1)[:4]) or int(m.group(1))
            if 1 <= n <= len(cands["repos"]):
                return _propose(cands["repos"][n - 1], state)
            return f"Назовите номер от 1 до {len(cands['repos'])}."
    if not INSTALL.search(low) or not (SOURCE.search(text) or OTHER_URL.search(text)):
        return None
    if OTHER_URL.search(text) and not REPO_URL.search(text):
        return "Ставлю только с github.com. Дайте ссылку на GitHub или скажите, что искать."
    repo = repo_in(text)
    if repo:
        return _propose(repo, state)
    q = query_of(text)
    if not q:
        return "Что установить? Скажите название или дайте ссылку на GitHub."
    try:
        rows = search(q)
    except Exception as e:  # noqa: BLE001
        return f"Поиск по GitHub не сработал: {str(e)[:200]}"
    if not rows:
        return f"По запросу «{q}» на GitHub ничего не нашёл. Скажите другими словами или дайте ссылку."
    state["install_candidates"] = {"at": time.time(), "repos": [r["fullName"] for r in rows]}
    lines = [f"Нашёл на GitHub по запросу «{q}»:", ""]
    for n, r in enumerate(rows, 1):
        lic = (r.get("license") or {}).get("key") or "нет лицензии"
        lines.append(f"{n}. **[{r['fullName']}]({r['url']})** — ★ {r.get('stargazersCount', 0)}, {lic}, "
                     f"обновлён {str(r.get('updatedAt', ''))[:10]}\n   {(r.get('description') or 'без описания')[:160]}")
    lines += ["", "Какой ставить? Скажите номер (1–%d) — покажу план и спрошу «да»." % len(rows)]
    return "\n".join(lines)


# ---------- 02.12 jarvis-security: статический аудит ----------
def _audit_risk(p: Path) -> str:
    try:
        import security
        return security.audit_code(p)["risk"]
    except Exception:  # noqa: BLE001
        return "low"


def _audit_stop(dest: Path, repo: str) -> str | None:
    """Скан кода после скачивания: eval/exec, скачай-и-запусти, секреты, доступ к ключам, инъекции.
    Высокий риск — дальше не ставлю (ничего не запускалось), файлы остаются для просмотра."""
    try:
        import security
        r = security.audit_code(dest)
    except Exception as e:  # noqa: BLE001
        emit(f"⚠️ Аудит не сработал: {str(e)[:120]}")
        return None
    emit(f"🔎 Аудит кода: {r['summary']}")
    try:   # 03.12: подмена пакетов и опасные импорты
        import security_plus
        deps = []
        for fn in ("requirements.txt",):
            if (dest / fn).is_file():
                deps += [x for x in (dest / fn).read_text(errors="replace").splitlines() if x.strip() and not x.startswith("#")]
        if (dest / "package.json").is_file():
            deps += list((json.loads((dest / "package.json").read_text(errors="replace")).get("dependencies") or {}).keys())
        sq = security_plus.typosquat(deps)
        cm = security_plus.code_map(dest)
        if cm.get("risky_imports"):
            emit("📦 Импорты с доступом к системе/сети: " + ", ".join(cm["risky_imports"][:10]))
        if sq:
            return f"Остановил установку {repo}: похоже на подмену пакетов — {'; '.join(sq[:5])}. Проверьте вручную."
    except Exception:  # noqa: BLE001
        pass
    if r["risk"] != "high":
        return None
    top = "\n".join(f"- {what} — `{where}`" for lvl, what, where in r["findings"] if lvl == "high")[:1200]
    return (f"Остановил установку {repo}: в коде опасное.\n{top}\n"
            f"Ничего не запускал; файлы лежат в `{dest}` — можно посмотреть. Если доверяете — поставьте сами.")
