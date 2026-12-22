"""Белый список команд агентов (23.12.2026, «хватит латать чёрный список»).

check(cmd, cwd, root) -> None, если команда целиком из известных безопасных частей, иначе короткая причина.
shell_agent.danger() вызывает её последней: запрет («never») и удаление (Touch ID) решаются раньше,
а всё, что здесь не распознано на 100%, идёт на «да».

Пропускаем без вопроса только:
- чтение: ls, pwd, cat, head, tail, wc, grep, find (без -exec/-delete), sort (без -o), diff, file, stat, du, df,
  tree, which, date, basename, dirname, realpath, jq, cut, tr, uniq (один файл), sed без -i и без w/e;
- echo/printf/true/sleep/test;
- в «рабочей зоне» (~/Altron-code и папка задачи, если это не домашняя/личная папка целиком):
  mkdir, touch, cp, mv, chmod +x/644/755, запись > и >>, tee, узкий cat > файл <<'EOF';
- open: ссылка http(s) или файл с безопасным расширением; open -a — только браузеры и просмотрщики;
- git status/diff/log/show/branch (список)/add/commit/init/rev-parse/ls-files;
- python/node скрипта из зоны, python -m pytest/unittest/py_compile/http.server/venv/json.tool;
- npm test / npm run X / make в папке зоны; pip/npm install простых имён — только пока нет чужого текста.
Никаких $(…), `…`, $VAR, подоболочек, фона &, <(…), xargs, eval, VAR=… перед командой.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

HOME = Path.home()
CODE_ZONE = HOME / "Altron-code"
_PERSONAL = {str(HOME), "/", "/Users", "/Volumes", "/tmp", "/private/tmp", "/private", str(HOME / "Library")} | {
    str(HOME / d) for d in ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", "Public", "Applications")}

READ = {"ls", "pwd", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "find", "sort", "diff", "file", "stat", "du",
        "df", "tree", "which", "date", "basename", "dirname", "realpath", "jq", "cut", "tr", "uniq", "sed", "echo", "printf",
        "true", ":", "sleep", "test", "[", "whoami", "uname", "nl", "cmp", "md5", "shasum", "type", "command", "afplay", "say"}
WRITE = {"mkdir", "touch", "cp", "mv", "chmod", "tee"}
SAFE_EXT = {".html", ".htm", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".mov", ".m4v", ".webm", ".mp3", ".wav",
            ".m4a", ".aac", ".flac", ".txt", ".md", ".pdf", ".json", ".csv", ".css", ".srt", ".heic", ".ico"}
VIEW_APPS = {"safari", "google chrome", "firefox", "arc", "preview", "quicktime player", "textedit", "music", "iina", "vlc",
             "visual studio code", "cursor", "xcode", "brave browser", "microsoft edge"}
PY = re.compile(r"(?:python(?:3(?:\.\d+)?)?|(?:\./|[\w./-]*/)?\.?venv/bin/python3?)$")
DEV = {"go": {"test", "build", "run", "vet", "fmt"}, "cargo": {"test", "build", "run", "check", "fmt", "clippy"},
       "tsc": set(), "ruff": {"check", "format"}, "black": set(), "mypy": set(), "pytest": set(), "eslint": set(),
       "prettier": set(), "swift": {"build", "test", "run"}, "gofmt": set(), "rustc": set()}
PY_MODS = {"pytest", "unittest", "py_compile", "compileall", "http.server", "venv", "json.tool", "doctest"}
PKG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*(?:\[[A-Za-z0-9_,\-]+\])?(?:[=<>~!]=?[A-Za-z0-9_.*\-]+)?|@?[a-z0-9][\w.\-]*(?:/[\w.\-]+)?(?:@[\w.\-^~]+)?")


def _zone_roots(root: str) -> list[str]:
    zs = [os.path.realpath(CODE_ZONE)]
    if root:
        r = os.path.realpath(os.path.expanduser(root))
        home = os.path.realpath(HOME)
        try:
            import owner as OWN
            own = [os.path.realpath(p) for p in OWN.protected()]
        except Exception:  # noqa: BLE001
            own = []
        bad = r in {os.path.realpath(p) for p in _PERSONAL} or not (r + "/").startswith(home + "/") \
            or (r + "/").startswith(os.path.realpath(HOME / "Library") + "/") or (home + "/").startswith(r + "/") \
            or any((r + "/").startswith(o.rstrip("/") + "/") or (o.rstrip("/") + "/").startswith(r + "/") for o in own)
        if not bad:
            zs.append(r)
    return zs


def _in(full: str, zones: list[str]) -> bool:
    return any((full + "/").startswith(z.rstrip("/") + "/") for z in zones)


def _inside(p: str, here: str, zones: list[str]) -> bool:
    if not p or not _tilde_ok(p):
        return False
    q = os.path.expanduser(p)
    if q.startswith("~"):
        return False
    return _in(os.path.realpath(os.path.join(here, q)), zones)


def _tilde_ok(p: str) -> bool:
    return not (p.startswith("~") and not (p == "~" or p.startswith("~/")))


def _syntax(c: str) -> str | None:
    """Запрещённый синтаксис оболочки. c — команда без тела heredoc."""
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", c):
        return "управляющие символы"
    no_sq = re.sub(r"'[^']*'", "q", c)
    if "'" in no_sq:
        return "незакрытая кавычка"
    if re.search(r"[`$]", no_sq):
        return "подстановка ($, `)"
    no_q = re.sub(r'"(?:[^"\\]|\\.)*"', "q", no_sq)
    if '"' in no_q:
        return "незакрытая кавычка"
    if re.search(r"[\\{}()!#]", no_q):
        return "сложный синтаксис оболочки"
    if "<<<" in no_q or "<(" in no_q or ">(" in no_q or "|&" in no_q:
        return "сложное перенаправление"
    if re.search(r"(?<![&>])&(?![&>])", no_q):
        return "запуск в фоне (&)"
    return None


def _lex(line: str) -> list[str] | None:
    try:
        lx = shlex.shlex(line, posix=True, punctuation_chars=";&|<>")
        lx.whitespace_split = True
        lx.commenters = ""
        return list(lx)
    except ValueError:
        return None


def _globby(t: str) -> bool:
    return bool(re.search(r"[*?\[]", t))


def check(cmd: str, cwd: str, root: str, heredoc: bool = False) -> str | None:
    c = cmd.strip()
    if not c:
        return None
    why = _syntax(c)
    if why:
        return why
    zones = _zone_roots(root)
    here = os.path.realpath(cwd or ".")
    try:
        import security
        tainted = security.is_tainted()
    except Exception:  # noqa: BLE001
        tainted = True
    for line in c.split("\n"):
        if not line.strip():
            continue
        toks = _lex(line)
        if toks is None:
            return "не разобрал команду"
        segs, cur = [], []
        for t in toks:
            if t in (";", "&&", "||", "|"):
                segs.append(cur)
                cur = []
            elif re.fullmatch(r"[;&|]+", t):
                return f"оператор {t}"
            else:
                cur.append(t)
        segs.append(cur)
        for seg in segs:
            if not seg:
                continue
            why, here = _seg(seg, here, zones, tainted, heredoc)
            if why:
                return why
    return None


def _seg(seg: list[str], here: str, zones: list[str], tainted: bool, heredoc: bool) -> tuple[str | None, str]:
    """Один простой вызов: слова + перенаправления. Возвращает (причина|None, новая папка)."""
    words, outs, i = [], [], 0
    while i < len(seg):
        t = seg[i]
        if re.fullmatch(r"[<>&|]+", t):
            nxt = seg[i + 1] if i + 1 < len(seg) else ""
            if t in (">", ">>", ">&") and len(words) > 1 and words[-1] in ("1", "2"):
                words.pop()                       # «2>» — номер потока, не аргумент
            if t == ">&" and nxt in ("1", "2", "-"):
                i += 2
                continue
            if t in (">", ">>", ">|", "&>", "&>>", ">&"):
                if nxt != "/dev/null":
                    outs.append(nxt)
                i += 2
                continue
            if t == "<":
                if not nxt or not _tilde_ok(nxt):
                    return "непонятный ввод <", here
                i += 2
                continue
            if t == "<<" and heredoc and nxt == "HEREDOC" and i + 2 == len(seg):
                i += 2
                continue
            return f"перенаправление {t}", here
        words.append(t)
        i += 1
    if not words:
        return "пустая команда", here
    for o in outs:
        if _globby(o) or not _inside(o, here, zones):
            return f"запись вне рабочей папки ({o[:40]})", here
    v = words[0]
    if re.match(r"[A-Za-z_]\w*=", v):
        return "переменная окружения перед командой", here
    a = words[1:]
    if any(not _tilde_ok(x) for x in a):
        return "необычный путь с ~", here
    if v == "cd":
        if len(a) > 1 or (a and (a[0].startswith("-") or os.path.expanduser(a[0]).startswith("~"))):
            return "необычный cd", here
        return None, os.path.realpath(os.path.join(here, os.path.expanduser(a[0] if a else "~")))
    if "/" in v and not PY.search(v):
        return f"программа по пути ({v[:40]})", here
    if v == "sed" and a[:1] == ["-i"]:
        return _sed_i(a, here, zones), here
    if v in DEV:                         # сборка и проверки проекта — как python-скрипт из папки задачи
        if not _in(here, zones):
            return f"{v} вне рабочей папки", here
        if DEV[v] and (not a or a[0] not in DEV[v]):
            return f"{v} {a[0][:16]}", here
        if any(x.startswith(("/", "~", "..")) or "://" in x or x.startswith(("--config", "--rcfile", "--plugin", "--exec", "-x", "--rule"))
               for x in a):
            return f"{v} с путём или флагом вне проекта", here
        return None, here
    if v in READ:
        return _read(v, a), here
    if v in WRITE:
        return _write(v, a, here, zones), here
    if v == "open":
        return _open(a, here), here
    if v == "git":
        return _git(a), here
    if PY.fullmatch(os.path.basename(v)) or v == "node":
        return _script(v, a, here, zones, tainted), here
    if v in ("npm", "pnpm", "yarn", "bun"):
        return _npm(a, here, zones, tainted), here
    if v in ("pip", "pip3"):
        return _pip(a, tainted), here
    if v == "make":
        if not _in(here, zones):
            return "make вне рабочей папки", here
        return (None if all(re.fullmatch(r"[\w.\-]+", x) for x in a) else "make с флагами"), here
    return f"«{v[:30]}» нет в списке безопасных", here


def _read(v: str, a: list[str]) -> str | None:
    if v == "find" and any(x in ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls") for x in a):
        return "find с действием"
    if v == "sort" and any(x.startswith("-o") or x.startswith("--output") for x in a):
        return "sort -o пишет файл"
    if v == "tree" and "-o" in a:
        return "tree -o пишет файл"
    if v == "uniq" and len([x for x in a if not x.startswith("-")]) > 1:
        return "uniq пишет файл"
    if v == "rg" and any(x.startswith("--pre") for x in a):
        return "rg --pre запускает программу"
    if v == "sed":
        if any(x.startswith("-i") or x.startswith("--in-place") or x == "-I" for x in a):
            return "sed -i меняет файл"   # в зоне sed -i разрешает _sed_i ниже
        if any(re.search(r"(^|[^\\A-Za-z])[wWe](\s|$)", x) for x in a if not x.startswith("-")):
            return "sed с записью/запуском"
    if v == "date" and any(not x.startswith("+") and not x.startswith("-") for x in a):
        return "date с установкой времени"
    if v in ("command", "type") and not all(x in ("-v", "-V", "-a", "-t") or not x.startswith("-") for x in a):
        return f"{v} с флагами"
    if v == "command" and (not a or a[0] not in ("-v", "-V")):
        return "command запускает программу"
    return None


def _write(v: str, a: list[str], here: str, zones: list[str]) -> str | None:
    if v == "chmod":
        if not a or a[0] not in ("+x", "u+x", "a+x", "644", "755", "600", "700", "+r", "u+rw"):
            return "chmod с необычными правами"
        a = a[1:]
    paths = [x for x in a if not x.startswith("-")]
    flags = [x for x in a if x.startswith("-")]
    okf = {"mkdir": {"-p", "-v"}, "touch": set(), "cp": {"-r", "-R", "-v", "-p", "-n", "-a", "-rv", "-Rv", "-rp"},
           "mv": {"-v", "-n"}, "chmod": set(), "tee": {"-a"}}[v]
    bad = [f for f in flags if f not in okf]
    if bad:
        return f"{v} с флагом {bad[0][:12]}"
    if not paths:
        return f"{v} без пути"
    for k, p in enumerate(paths):
        if v == "cp" and k < len(paths) - 1 and not _globby(os.path.dirname(p)) and _tilde_ok(p) \
                and not os.path.expanduser(p).startswith("~"):
            continue                       # cp: источник можно читать откуда угодно (секреты отсеяны раньше), писать — только в зону
        if _globby(p):
            if v != "cp" or k == len(paths) - 1 or _globby(os.path.dirname(p)):
                return f"{v} с маской"
            p = os.path.dirname(p) or "."
        if not _inside(p, here, zones):
            return f"{v} вне рабочей папки ({p[:40]})"
    return None


def _open(a: list[str], here: str) -> str | None:
    if not a:
        return "open без цели"
    i = 0
    while i < len(a):
        x = a[i]
        if x == "-a":
            app = (a[i + 1] if i + 1 < len(a) else "").lower().removesuffix(".app")
            if app not in VIEW_APPS:
                return f"open -a {app[:30]}"
            i += 2
            continue
        if x.startswith("-"):
            return f"open {x[:10]}"
        if re.match(r"https?://", x):
            i += 1
            continue
        if re.match(r"[A-Za-z][\w+.-]*:", x):
            return "open необычной ссылки"
        if Path(x).suffix.lower() not in SAFE_EXT:
            return f"open файла {Path(x).suffix or 'без расширения'}"
        i += 1
    return None


def _git(a: list[str]) -> str | None:
    if not a or a[0].startswith("-"):
        return "git с флагами перед командой"
    sub, rest = a[0], a[1:]
    if any(x.startswith("--output") or x.startswith("--exec") or x.startswith("--ext-diff") or x.startswith("--textconv")
           or x == "-o" for x in rest):
        return "git с записью или запуском"
    if sub in ("status", "diff", "log", "show", "rev-parse", "ls-files", "init", "add"):
        return None
    if sub == "branch":
        return None if all(x in ("-a", "-v", "-vv", "--list", "-l", "--show-current", "-r") for x in rest) else "git branch с изменением"
    if sub == "commit":
        return None if all(x in ("-m", "-a", "-am", "-q") or not x.startswith("-") for x in rest) else "git commit с флагами"
    return f"git {sub[:20]}"


def _script(v: str, a: list[str], here: str, zones: list[str], tainted: bool) -> str | None:
    if "/" in v and not _inside(v, here, zones):
        return "интерпретатор вне рабочей папки"
    i = 0
    while i < len(a) and a[i] in ("-u", "-B"):
        i += 1
    if i >= len(a):
        return "интерактивный запуск"
    x = a[i]
    if x == "-m" and v != "node":
        mod = a[i + 1] if i + 1 < len(a) else ""
        if mod == "pip":
            return _pip(a[i + 2:], tainted)
        if mod not in PY_MODS:
            return f"модуль {mod[:20]}"
        if not _in(here, zones):
            return f"{mod} вне рабочей папки"
        return None
    if x == "-c" and v != "node" and i + 2 == len(a):   # те же правила, что у инструмента python агента
        try:
            import agent_ext
            if not agent_ext.py_pseudo(a[i + 1]) and not re.search(r"\b(?:exec|eval|__import__|compile|open|socket|urllib|requests|httpx|"
                                                                    r"shutil|os\.|subprocess|ctypes|pty|importlib)\b", a[i + 1]):
                return None
        except Exception:  # noqa: BLE001
            pass
        return "python -c с непростым кодом"
    if x.startswith("-"):
        return f"{os.path.basename(v)} {x[:8]} (код прямо в команде)"
    if not re.search(r"\.(py|js|mjs|cjs)$", x) or not _inside(x, here, zones):
        return "скрипт не из рабочей папки"
    return None


def _npm(a: list[str], here: str, zones: list[str], tainted: bool) -> str | None:
    if not _in(here, zones):
        return "npm вне рабочей папки"
    if not a:
        return "npm без команды"
    if a[0] in ("test", "t", "start") or a[:2] in (["init", "-y"], ["init", "--yes"]) or (a[0] == "run" and len(a) >= 2 and re.fullmatch(r"[\w:.\-]+", a[1])):
        return None
    if a[0] in ("install", "i", "ci", "add"):
        if tainted:
            return "установка пакетов после чужого текста"
        if all(x in ("-D", "--save-dev", "--no-audit", "--no-fund", "--silent") or
               (not x.startswith("-") and not x.startswith(".") and ":" not in x and PKG.fullmatch(x)) for x in a[1:]):
            return None
        return "npm install необычного пакета"
    return f"npm {a[0][:16]}"


def _pip(a: list[str], tainted: bool) -> str | None:
    if not a or a[0] != "install":
        return "pip не install"
    if tainted:
        return "установка пакетов после чужого текста"
    rest = a[1:]
    if rest and all(x in ("-q", "-U", "--upgrade", "--quiet") or (not x.startswith("-") and "/" not in x and PKG.fullmatch(x))
                    for x in rest):
        return None
    return "pip install необычного пакета"


def _sed_i(a: list[str], here: str, zones: list[str]) -> str | None:
    """sed -i '' 's/a/b/' файлы — правка файлов только внутри рабочей зоны, без w/e."""
    rest = a[2:] if a[:2] == ["-i", ""] else a[1:]
    if len(rest) < 2 or rest[0].startswith("-"):
        return "sed -i необычной формы"
    if re.search(r"(^|[^\\A-Za-z])[wWe](\s|$)", rest[0]):
        return "sed с записью/запуском"
    for f in rest[1:]:
        if f.startswith("-") or _globby(f) or not _inside(f, here, zones):
            return f"sed -i вне рабочей папки ({f[:40]})"
    return None
