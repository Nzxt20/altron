"""Знания: курс по созданию агентов, обзор архитектуры проекта, каталог AI-инструментов (круг 3, 03.12.2026).

«курс по агентам» (урок на сегодня), «следующий урок агентов», «урок агентов 3», «обзор архитектуры проекта альтрона»,
«обзор архитектуры ~/папка», «каталог ai-инструментов», «сравни ai cursor и claude code», «какой ии для картинок».
Каталог: config/ai_tools.yaml (создаётся, если нет; правьте сами). Курс идёт по дням, прогресс в memory/course_agents.json.
"""
from __future__ import annotations

import ast
import importlib
import os
import re
import time
from pathlib import Path

import lifeutil as U

# ---------- 683 курс по агентам ----------
LESSONS = [
    ("Что такое агент", "agent_kit", "Агент = мозг + инструменты + цикл «подумал, сделал, проверил». Посмотрите agent_kit: общие заготовки для агентов."),
    ("Инструменты и схемы", "agent_kit", "Инструмент описывается схемой (имя, поля). Ответ мозга приводится к схеме: coerce_args. Мелкая ошибка в аргументах не ломает цикл."),
    ("Память и контекст", "memory_io", "Агенту нужна память: что делал, что знает о хозяине. Мало контекста лучше, чем много мусора: сжимайте."),
    ("Безопасность и подтверждения", "guard", "Опасное действие только после «да»: guard.ask. Чужой текст всегда в границах: security.wrap_external."),
    ("Несколько агентов и фон", "orchestra", "Задачи в фоне, команда ролей, очередь. Один агент делает, другой проверяет."),
    ("Планы и цели", "plans", "Большую цель режем на подцели с критерием готовности, раз в неделю напоминаем."),
    ("Проверка и самоулучшение", "self_improve", "Тест после каждой правки, откат при ошибке, уроки по прошлым ответам. Фабрика: повторяющееся превращаем в шаблон."),
]


def _course(low: str, text: str) -> str | None:
    d = U.load("course_agents.json", {"day": 0, "start": None})
    m = re.match(r"^урок\s+агентов\s+(\d)$", low)
    if re.match(r"^(?:курс\s+по\s+(?:агентам|созданию\s+агентов)|начни\s+курс\s+по\s+агентам|урок\s+агентов|что\s+по\s+курсу\s+агентов)$", low) or m or re.match(r"^следующий\s+урок\s+агентов$", low):
        if m:
            i = int(m.group(1)) - 1
        elif low.startswith("следующий"):
            i = min(d["day"] + 1, len(LESSONS) - 1) if d["start"] else 0
        else:
            i = d["day"] if d["start"] else 0
        if not 0 <= i < len(LESSONS):
            return f"В курсе уроков: {len(LESSONS)}. Скажите: урок агентов 1…{len(LESSONS)}."
        d["day"], d["start"] = i, d["start"] or time.time()
        U.save("course_agents.json", d)
        title, mod, body = LESSONS[i]
        doc = ""
        try:
            doc = (importlib.import_module(mod).__doc__ or "").strip().splitlines()[0]
        except Exception:  # noqa: BLE001
            pass
        return (f"Урок {i + 1} из {len(LESSONS)}: {title}. {body}" + (f" В коде: core/{mod}.py — {doc}" if doc else "")
                + (" Это последний урок." if i == len(LESSONS) - 1 else " Дальше: «следующий урок агентов»."))
    return None


# ---------- 717 обзор архитектуры ----------
SKIP = {".git", "venv", ".venv", "node_modules", "__pycache__", ".idea", "dist", "build", "memory", "cache", "logs"}


def scan_project(root: Path, max_files: int = 3000) -> dict:
    exts: dict[str, int] = {}
    mods: list[tuple[str, str, list[str]]] = []
    entries: list[str] = []
    n = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP and not d.startswith(".")]
        depth = Path(dp).relative_to(root).parts
        for f in fn:
            n += 1
            if n > max_files:
                break
            p = Path(dp) / f
            e = p.suffix.lower() or f
            exts[e] = exts.get(e, 0) + 1
            if f in ("package.json", "Makefile", "pyproject.toml", "Dockerfile", "main.py", "app.py", "index.js", "server.py", "__main__.py", "launch.sh") and len(depth) <= 1:
                entries.append(str(p.relative_to(root)))
            if e == ".py" and len(depth) <= 1:
                try:
                    src = p.read_text(encoding="utf-8", errors="replace")[:60000]
                    tree = ast.parse(src)
                    doc = (ast.get_docstring(tree) or "").strip().splitlines()
                    imps = sorted({(a.name if isinstance(node, ast.Import) else node.module or "").split(".")[0]
                                   for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for a in (node.names[:1] if isinstance(node, ast.Import) else [None]) if True} - {""})
                    if re.search(r"if\s+__name__\s*==\s*[\"']__main__[\"']", src):
                        entries.append(str(p.relative_to(root)) + " (запускается)")
                    mods.append((p.stem, doc[0][:90] if doc else "", imps))
                except (SyntaxError, ValueError, OSError):
                    pass
    names = {m[0] for m in mods}
    indeg: dict[str, int] = {}
    for _, _, imps in mods:
        for i in imps:
            if i in names:
                indeg[i] = indeg.get(i, 0) + 1
    return {"files": n, "exts": exts, "mods": mods, "entries": sorted(set(entries)), "core": sorted(indeg.items(), key=lambda kv: -kv[1])[:6]}


def overview(root: Path) -> str:
    s = scan_project(root)
    top = ", ".join(f"{k} {v}" for k, v in sorted(s["exts"].items(), key=lambda kv: -kv[1])[:5])
    out = [f"Проект {root.name}: файлов {s['files']} ({top})."]
    if s["entries"]:
        out.append("Входы: " + ", ".join(s["entries"][:6]) + ".")
    if s["core"]:
        out.append("Главные модули (их больше всего импортируют): " + ", ".join(f"{k} ({v})" for k, v in s["core"]) + ".")
    docs = [f"{n}: {d}" for n, d, _ in s["mods"] if d][:8]
    if docs:
        out.append("Модули: " + "; ".join(docs) + ".")
    elif s["mods"]:
        out.append("Python-модулей: " + str(len(s["mods"])) + ", описаний в начале файлов нет.")
    return " ".join(out)


def _arch(low: str, text: str) -> str | None:
    m = re.match(r"^(?:обзор|опиши|покажи)\s+архитектур\w*\s+(?:проекта\s+)?(.+)$", text.strip(), re.I)
    if not m:
        return None
    arg = m.group(1).strip().strip("«»\"'")
    if re.match(r"^альтрон\w*$", arg.lower()):
        p = U.ROOT
    else:
        p = Path(os.path.expanduser(arg))
        if not p.is_absolute():
            p = Path.home() / arg
    if not p.is_dir():
        return f"Папки {p} нет. Назовите полный путь или «альтрона»."
    return overview(p)


# ---------- 718 каталог AI ----------
DEFAULT_TOOLS = """# Каталог AI-инструментов Альтрона. Правьте сами: name, kind, best, pros, cons, free
- {name: ChatGPT, kind: чат, best: "общие вопросы, тексты, анализ файлов", pros: "универсален, много плагинов", cons: "платные лимиты, иногда выдумывает", free: частично}
- {name: Claude, kind: чат, best: "длинные тексты, код, аккуратный анализ", pros: "хорошо пишет и кодит, длинный контекст", cons: "лимиты на бесплатном", free: частично}
- {name: Gemini, kind: чат, best: "поиск Google, видео и картинки в вопросе", pros: "связка с сервисами Google", cons: "менее стабилен в длинных задачах", free: да}
- {name: Perplexity, kind: поиск, best: "ответы со ссылками на источники", pros: "быстро, источники видны", cons: "для творчества слабее", free: частично}
- {name: Cursor, kind: код, best: "правка проекта прямо в редакторе", pros: "видит весь проект", cons: "платный после пробы", free: частично}
- {name: Claude Code, kind: код, best: "агент в терминале: правит файлы и запускает тесты", pros: "делает задачу целиком", cons: "нужна подписка или ключ", free: нет}
- {name: NotebookLM, kind: конспекты, best: "вопросы по своим документам и подкаст-обзор", pros: "отвечает только по вашим файлам", cons: "ограничен загруженным", free: да}
- {name: Midjourney, kind: картинки, best: "красивые арт-картинки", pros: "высокое качество", cons: "платный, через Discord/веб", free: нет}
- {name: Stable Diffusion, kind: картинки, best: "картинки локально без подписки", pros: "бесплатно, свои модели", cons: "нужен мощный компьютер, возня с настройкой", free: да}
- {name: ElevenLabs, kind: голос, best: "озвучка и клонирование голоса", pros: "очень живой голос", cons: "лимит символов", free: частично}
- {name: Suno, kind: музыка, best: "песни по описанию", pros: "быстро делает целую песню", cons: "правила использования, лимиты", free: частично}
- {name: Runway, kind: видео, best: "генерация и правка коротких видео", pros: "много инструментов для видео", cons: "кредиты кончаются быстро", free: частично}
- {name: CapCut, kind: видео, best: "монтаж и субтитры для Shorts", pros: "удобно с телефона, авто-субтитры", cons: "часть функций платная", free: частично}
- {name: Whisper, kind: речь, best: "расшифровка аудио в текст", pros: "работает локально, бесплатно", cons: "нужна мощность Mac", free: да}
- {name: Ollama, kind: локальные модели, best: "запуск моделей на своём Mac", pros: "приватно, без оплаты", cons: "слабее облачных", free: да}
"""


def _tools_file() -> Path:
    return U.cfg() / "ai_tools.yaml"


def tools() -> list[dict]:
    p = _tools_file()
    if not p.exists():
        U.write_text(p.name, DEFAULT_TOOLS, base=p.parent)
    try:
        import yaml
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or []
        return [x for x in d if isinstance(x, dict) and x.get("name")]
    except Exception:  # noqa: BLE001
        return []


def _ai(low: str, text: str) -> str | None:
    if re.match(r"^(?:каталог|список|обзор)\s+(?:ai|ии)[-\s]?(?:инструмент\w*|сервис\w*)$|^какие\s+есть\s+(?:ai|ии)[-\s]?инструменты$", low):
        rows = tools()
        by: dict[str, list[str]] = {}
        for t in rows:
            by.setdefault(str(t.get("kind")), []).append(str(t["name"]))
        return "AI-инструменты: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in by.items()) + ". Сравнить: «сравни ai Cursor и Claude Code»."
    m = re.match(r"^сравни\s+(?:ai|ии)[-\s]?\w*\s+(.+?)\s+и\s+(.+)$", low)
    if m:
        a = next((t for t in tools() if str(t["name"]).lower() == m.group(1).strip()), None)
        b = next((t for t in tools() if str(t["name"]).lower() == m.group(2).strip()), None)
        if not a or not b:
            return "Одного из них нет в каталоге (config/ai_tools.yaml). Скажите «каталог ai-инструментов»."
        f = lambda t: f"{t['name']} ({t.get('kind')}): лучше для — {t.get('best')}; плюс — {t.get('pros')}; минус — {t.get('cons')}; бесплатно: {t.get('free')}."
        return f(a) + "\n" + f(b)
    m = re.match(r"^какой\s+(?:ai|ии)\s+(?:для|под|чтобы)\s+(.+)$", low)
    if m:
        w = set(re.findall(r"\w{4,}", m.group(1)))
        score = []
        for t in tools():
            hay = f"{t.get('kind')} {t.get('best')} {t['name']}".lower()
            s = sum(1 for x in w if x[:5] in hay)
            if s:
                score.append((s, t))
        if not score:
            return "Подходящего в каталоге не нашёл. Скажите «каталог ai-инструментов»."
        score.sort(key=lambda x: -x[0])
        return "Подойдут: " + "; ".join(f"{t['name']} — {t.get('best')}" for _, t in score[:3]) + "."
    return None


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip()
    if not t:
        return None
    low = U.norm(t)
    for fn in (_course, _arch, _ai):
        r = fn(low, t)
        if r is not None:
            return r
    return None


def selftest() -> bool:
    import tempfile
    os.environ["ALTRON_SELFTEST"] = "1"
    old = U.MEMDIR, U.CFGDIR
    U.MEMDIR, U.CFGDIR = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    ok = True

    def chk(c, why=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL knowledge", why)
    try:
        chk(command("как дела") is None, "foreign")
        chk("Урок 1 из 7" in command("курс по агентам"), "course")
        chk("Урок 2" in command("следующий урок агентов"), "next")
        proj = Path(tempfile.mkdtemp())
        (proj / "main.py").write_text('"""Главный."""\nimport util\nif __name__ == "__main__":\n    pass\n')
        (proj / "util.py").write_text('"""Помощники."""\n')
        r = command(f"обзор архитектуры проекта {proj}")
        chk(r and "main.py" in r and "util (1)" in r, "arch " + str(r))
        chk("Cursor" in command("каталог ai-инструментов"), "cat")
        chk("Claude Code" in command("сравни ai cursor и claude code"), "cmp")
        chk("Midjourney" in command("какой ии для картинок"), "which")
    finally:
        U.MEMDIR, U.CFGDIR = old
    return ok
