"""Общий агент Альтрона (как Claude Code): любую просьбу-действие сам планирует, делает, проверяет и честно отчитывается.

Зачем: раньше каждую новую просьбу ловила своя регулярка/навык, а всё непойманное уходило в чат-мозг — он врал
«открываю localhost», ничего не делал или советовал команды. Теперь в altron.handle перед fallback-чатом:
  is_task(фраза) → да: run() — цикл с инструментами (shell_agent.loop), иначе обычный быстрый разговор.

is_task: 1) вопрос/просьба объяснить («как сделать…?», «почему…») — беседа;
         2) нет глагола-действия (сделай, запусти, исправь, улучши, установи, создай, напиши код… в т.ч. транслитом
            с опечатками — сначала intents.to_russian) — беседа;
         3) есть глагол — короткий вопрос мозгу «нужно действовать на компьютере или хватит текста?»
            (с последними репликами: «ещё лучше сделай», «исправь это»). Нет мозга — действие.
Инструменты: run (bash), read_file, write_file, background (сервер в фоне), open_url (Chrome), skill (готовые навыки).
Опасное (sudo, удаление, ключи, запись в код Альтрона) — отдельное «да» через shell_agent.danger; остальное — без вопросов.
В конце агент обязан проверить результат (curl/запуск/тест/ls) и писать только проверенное.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

import shell_agent as S

HOME = Path.home()
CODE = HOME / "Altron-code"
LOGS = CODE / ".logs"

# ---------- что это: задача или беседа ----------
ASK_START = re.compile(
    r"^(как|что|чем|почему|зачем|сколько|когда|где|кто|какой|какая|какие|какое|откуда|правда|расскажи|объясни|"
    r"подскажи|посоветуй|скажи|знаешь|kak|chto|4to|pochemu|zachem|skolko|kogda|gde|kto|kakoy|kakaya|kakie|rasskaji|"
    r"rasskazhi|obyasni|podskaji|posovetuy|skaji|skazhi|znaesh)\b", re.I)
POLITE = re.compile(r"^(?:(?:альтрон|altron|пожалуйста|pojaluysta|pozhaluysta|можешь|можете|мог бы|сможешь|mojesh|mozhesh|"
                    r"давай|davay|davai|ну|а|и|ещё|еще|ywe|yshe|eshe|esho|ещё раз|лучше|lute|luchshe|сам|sam|мне|mne|"
                    r"быстро|срочно|теперь|tepеr|teper|тогда|togda|plz|please)[\s,]+)+", re.I)
# Глаголы-действия (основы), кириллица и транслит. Это не «регулярка под случай», а общий признак «сделай что-то».
VERBS = re.compile(
    r"\b(с?дела|переделa|переде?ла|доде?ла|запуст|перезапуст|исправ|почин|пофикс|улучш|доработ|установ|постав|"
    r"созда|сгенерир|напиши|допиши|перепиши|добав|убер|удали|скача|загрузи|обнов|настро|подключ|проверь|протестир|"
    r"измени|поменя|замени|сохрани|переимен|перенес|скопир|конверт|сожми|собери|разверн|задеплой|оптимизир|"
    r"реализ|почист|откро|открой|okra|найди\s+и|сверстай|нарисуй\s+сайт|подними|останов|выключи\s+сервер|"
    r"sdela|s?delay|sdelai|peredela|dodela|zapust|perezapust|isprav|pochin|pofiks|uluch|dorabot|ustanov|postav|"
    r"sozda|sozdai|sozday|napi[sw]|dopi[sw]|perepi[sw]|dobav|uberi|udali|skacha|zagruzi|obnov|nastro|podkly|"
    r"prover|izmeni|pomen|zameni|sohrani|soxrani|pereimen|perenes|skopir|konvert|sobery?i|razvern|optimiz|"
    r"otkroy|otkroi|naydi\s+i|podnimi|ostanov)\w*", re.I)
TEXT_ONLY = re.compile(r"\b(стих|поэм|песн|шутк|анекдот|тост|поздравлен|историю|сказк|рассказ|письмо|пост\b|текст|"
                       r"перевод|переведи|резюме|список|план\b|идеи|совет|stix|shutk|anekdot|pozdrav|skazk|pismo|tekst)", re.I)
DEICTIC_CMD = re.compile(
    r"\b(открой|откро\w*|запусти\w*|покажи|исправь|почини|улучши|сделай|переделай|доделай|проверь|удали|закрой|останови|"
    r"otkro\w*|okra|okroy|zapust\w*|pokaj\w*|pokazh\w*|isprav\w*|pochin\w*|uluch\w*|s?dela[yi]\w*|peredela\w*|dodela\w*|"
    r"prover\w*|zakro\w*|ostanov\w*)\s+(?:\w+\s+)?(это|его|её|ее|их|эту|этот|то|eto|ego|yego|ix|etu|etot|teto|tot)\s*[.!?]*$", re.I)
LESSONS = Path(__file__).resolve().parent.parent / "memory" / "agent_lessons.jsonl"
IMPERATIVE = re.compile(r"^\w{2,}(й|и|ь|йте|ите|ai|ay|ui|uy|oy|oi|iy|ite)$", re.I)
CHATTY = re.compile(r"^(слушай|послушай|представь|угадай|прикинь|думаешь|знаешь|скажи|smotri|slushay|slushai|privet|"
                    r"spasibo|xorosho|horosho|ладно|ok|okey)$", re.I)
DEICTIC = re.compile(r"\b(это|его|её|ее|их|eto|ego|ix|tam|там|тот|этот|ту|lute|лучше|ещё|еще|ywe|eshe)\b", re.I)
CODEY = re.compile(r"сайт|страниц|код|скрипт|программ|проект|сервер|localhost|порт|файл|папк|репо|github|python|node|npm|"
                   r"sayt|kod|skript|program|proekt|server|fayl|papk|portfol|портфол|бот|bot|api|бага|ошибк|oshibk", re.I)


def _ru(text: str) -> str:
    import intents
    if intents.latin(text):
        try:
            return intents.to_russian(text) or text
        except Exception:  # noqa: BLE001
            return text
    return text


def _hist(n: int = 6) -> list[dict]:
    h = S._history()
    if not h:
        try:
            import altron as A
            h = A.recent_dialog(n)
        except Exception:  # noqa: BLE001
            h = []
    return h[-n:]


def heuristic(text: str, ru: str | None = None) -> str:
    """'chat' | 'task' | 'maybe' — без мозга."""
    raw = (text or "").strip()
    if not raw or len(raw) > 600 or raw.startswith("$"):
        return "chat"
    maybe = False
    for t in ([ru] if ru else []) + [raw]:
        t = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", t.strip(), flags=re.I)
        body = POLITE.sub("", t.lower()).strip()
        polite_q = bool(re.match(r"^(можешь|можете|сможешь|мог бы|mojesh|mozhesh)\b", t.lower()))
        if ASK_START.match(body) and not polite_q:
            return "chat"          # «как сделать сайт?» — объяснить, а не делать
        head = " ".join(body.split()[:5])
        if VERBS.search(head):
            if TEXT_ONLY.search(body) and not CODEY.search(body):
                return "maybe"     # «напиши стих» — скорее текстом, решит мозг
            return "task"
        if VERBS.search(body):
            maybe = True   # голосом: «…сделает классно, запустю в локальном хосте» — глагол не первым словом, решит мозг
        first = next((w for w in re.findall(r"[\wё'-]+", body) if len(w) >= 4), "")
        if IMPERATIVE.search(first) and not CHATTY.match(first):
            maybe = True   # «раздай», «сожми», «razdai» — повелительное наклонение: решит мозг (без новой регулярки на глагол)
    return "maybe" if maybe else "chat"


KIND_SYS = ("Голосовой помощник Альтрон на Mac хозяина. task — надо ДЕЙСТВОВАТЬ на компьютере: создать/изменить/запустить/"
            "исправить/улучшить/удалить/переименовать файлы, код, сайт, программу, установить, открыть, посчитать по файлам. chat — хватит "
            "ответа текстом (вопрос, совет, объяснение, шутка, стих, перевод). Транслит с опечатками: «ywe lute sdelay» = «ещё лучше сделай»; "
            "«это/его/ещё лучше» — про предыдущие реплики. Ответь ОДНИМ словом: task или chat.")


def _fast_kind(user: str) -> str | None:
    """04.12 night: task/chat за ~0,6–1 с: Claude Haiku через claude_fast (поток, без мышления), жёсткий таймаут 1,6 с."""
    try:
        import httpx
        import claude_fast
        got = ""
        for d in claude_fast.stream([{"role": "system", "content": KIND_SYS}, {"role": "user", "content": user}], max_tokens=5,
                                    timeout=httpx.Timeout(2.0, connect=0.8, read=1.6)):
            got += d.lower()
            if "task" in got or "chat" in got:
                break
        return "task" if "task" in got else "chat" if "chat" in got else None
    except Exception:  # noqa: BLE001 — нет ключа/лимит/сеть: старый путь
        return None


def is_task(text: str, use_llm: bool = True) -> bool:
    ru = _ru(text) if use_llm else None
    h = heuristic(text, ru)
    if h == "chat":
        return False
    if not use_llm:
        return h == "task"
    import intents
    ctx = "\n".join(("Хозяин: " if m.get("role") == "user" else "Альтрон: ") + re.sub(r"\s+", " ", m.get("content", ""))[:300]
                    for m in _hist(4))
    user = (f"Разговор:\n{ctx}\n\n" if ctx else "") + f"Сейчас: {text}" + (f" (= {ru})" if ru and ru != text else "")
    k = _fast_kind(user)   # 04.12 night: было 1–2,5 с до первого слова «Берусь…» — теперь Haiku без мышления, ≤1,5 с
    if k:
        return k == "task"
    data = intents._ask_json(
        "Ты решаешь, что нужно голосовому помощнику Альтрон на Mac хозяина. task — надо ДЕЙСТВОВАТЬ на компьютере: "
        "создать/изменить/запустить/исправить/улучшить файлы, код, сайт, программу, установить, открыть, проверить, "
        "найти и сделать. chat — достаточно ответить текстом (вопрос, совет, объяснение, шутка, стих, перевод). "
        "Хозяин пишет транслитом с опечатками («ywe lute sdelay» = «ещё лучше сделай»). «это/его/ещё лучше» — смотри "
        "предыдущие реплики. JSON: {\"kind\": \"task\"|\"chat\"}",
        user, 2.5)
    if isinstance(data, dict) and data.get("kind") in ("task", "chat"):
        return data["kind"] == "task"
    return h == "task"


# ---------- инструменты ----------
TOOLS = S.TOOLS + [
    {"type": "function", "function": {"name": "read_file", "description": "Прочитать текстовый файл (до 12 тыс. символов).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Создать или перезаписать файл целиком (папки создаются сами).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                    "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "background", "description": "Запустить долгую программу в фоне (сервер, бот) — "
     "она продолжит работать после конца задачи. Вернёт pid и файл лога. Потом проверь её через run (curl, tail лога).",
     "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["cmd"]}}},
    {"type": "function", "function": {"name": "open_url", "description": "Открыть адрес или файл в Chrome у хозяина.",
     "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "skill", "description": "Выполнить готовое умение Альтрона русской фразой-командой: "
     "«громкость 30», «открой телеграм», «найди на ютубе …», «напомни через 10 минут …», «сделай сайт-портфолио и запусти на "
     "localhost», «останови сайт», «как там мак». Вернёт ответ умения или «нет такого умения».",
     "parameters": {"type": "object", "properties": {"phrase": {"type": "string"}}, "required": ["phrase"]}}},
    # 03.12 (круг 3): think — бесплатный блокнот; python — постоянный REPL; analyze_long — длинный файл порциями; subtasks — граф подзадач
    {"type": "function", "function": {"name": "think", "description": "Блокнот для рассуждений: запиши план или разбор ошибки перед действием. "
     "Ничего не выполняет и не стоит шага.", "parameters": {"type": "object", "properties": {"thought": {"type": "string"}}, "required": ["thought"]}}},
    {"type": "function", "function": {"name": "python", "description": "Выполнить Python-код в постоянном REPL: переменные и импорты живут между вызовами. "
     "Вернёт print-вывод и значение последнего выражения.", "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}},
    {"type": "function", "function": {"name": "analyze_long", "description": "Ответить на вопрос по ОЧЕНЬ длинному файлу (лог, книга, выгрузка): читает порциями. "
     "mode=minions — порции читает локальная модель.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "question": {"type": "string"},
                                                                                                         "mode": {"type": "string", "enum": ["rlm", "minions"]}}, "required": ["path", "question"]}}},
    {"type": "function", "function": {"name": "subtasks", "description": "Список текстовых подзадач с зависимостями: [{id, task, after:[id]}]. Независимые идут параллельно, "
     "в task можно писать {result:N} — результат подзадачи N. Для чтения/анализа/текста, не для команд.",
     "parameters": {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "object"}}}, "required": ["steps"]}}},
]


def _path(p: str, cwd: str) -> str:
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(str(p or "").strip())))


def pseudo(name: str, a: dict) -> str:
    """Команда-эквивалент для проверки на опасность (shell_agent.danger)."""
    if name == "write_file":
        return f"cat > {a.get('path', '')}"
    if name == "read_file":
        return f"cat {a.get('path', '')}"
    if name == "background":
        return str(a.get("cmd", ""))
    if name == "python":
        import agent_ext
        return agent_ext.py_pseudo(str(a.get("code", "")))
    return ""


def untilde(cmd: str) -> str:
    """`ls "~/Library/x"` — в кавычках тильда не раскрывается: подставляем абсолютный путь."""
    return re.sub(r"([\"'])~(?=/|\1)", lambda m: m.group(1) + str(HOME), cmd or "")


def dispatch(sess: dict, name: str, a: dict) -> str:
    cwd = sess["sh"].cwd
    try:
        if name == "think":   # 03.12 (2051): блокнот — не действие, не шаг
            sess.setdefault("thoughts", []).append(str(a.get("thought", ""))[:1500])
            return '{"ok": true, "note": "записано, продолжай"}'
        if name == "python":
            import agent_ext
            S._emit("_Python:_ `" + S.clip(str(a.get("code", "")), 90).replace(chr(10), " ") + "`")
            return agent_ext.py_tool(sess, a, S.mask)
        if name == "analyze_long":
            import agent_ext
            return agent_ext.analyze_long(a, sess)
        if name == "subtasks":
            import agent_ext
            return agent_ext.subtasks_tool(a, sess)
        if name == "tool_params":   # 03.12 (999): шаг 2 иерархического выбора — полная схема инструмента
            import agent_kit as K0
            return json.dumps(K0.expand_tool(TOOLS, str(a.get("name", ""))) or {"error": "нет такого инструмента"}, ensure_ascii=False)
        if name == "run":
            return S._exec(sess, untilde(str(a.get("cmd", ""))))
        if name == "read_file":
            p = _path(a.get("path"), cwd)
            S._emit(f"_Читаю_ `{p}`")
            txt = Path(p).read_text(encoding="utf-8", errors="replace")
            return json.dumps({"path": p, "content": S.mask(S.clip(txt, 12000), sess["secrets"])}, ensure_ascii=False)
        if name == "write_file":
            p = _path(a.get("path"), cwd)
            Path(p).parent.mkdir(parents=True, exist_ok=True)
            body = str(a.get("content", ""))
            Path(p).write_text(body, encoding="utf-8")
            S._emit(f"_Записал_ `{p}` ({len(body)} символов)")
            sess["log"].append((f"write {p}", 0))
            return json.dumps({"ok": True, "path": p, "bytes": len(body.encode())}, ensure_ascii=False)
        if name == "background":
            LOGS.mkdir(parents=True, exist_ok=True)
            d = _path(a.get("cwd") or cwd, cwd)
            log = LOGS / f"bg-{int(time.time())}.log"
            env = {**os.environ, "PATH": S.PATH, "HOME": str(HOME)}
            pr = subprocess.Popen(["/bin/bash", "-lc", untilde(str(a.get("cmd", "")))], cwd=d, env=env, stdin=subprocess.DEVNULL,
                                  stdout=log.open("w"), stderr=subprocess.STDOUT, start_new_session=True)
            time.sleep(1.5)
            alive = pr.poll() is None
            S._emit(f"_В фоне:_ `{S.clip(str(a.get('cmd')), 100)}` → pid {pr.pid} ({'работает' if alive else 'сразу завершился'})")
            sess["log"].append((f"bg {a.get('cmd')}", 0 if alive else 1))
            tail = S.mask(log.read_text(errors="replace")[-1500:], sess["secrets"])
            return json.dumps({"pid": pr.pid, "alive": alive, "log": str(log), "log_tail": tail}, ensure_ascii=False)
        if name == "open_url":
            url = str(a.get("url", "")).strip()
            if url.startswith(("/", "~")):
                url = "file://" + _path(url, cwd)
            import apps
            ok = bool(apps.chrome(url))
            S._emit(f"_Открыл в Chrome:_ {url}" if ok else f"_Не смог открыть:_ {url}")
            return json.dumps({"ok": ok, "url": url}, ensure_ascii=False)
        if name == "skill":
            import altron as A
            phrase = str(a.get("phrase", "")).strip()
            probe: list = []
            saved = {k: A.STATE.get(k) for k in ("_routing", "_agent")}
            A.STATE["_routing"] = A.STATE["_agent"] = True
            try:
                r = A.handle(phrase, fallback=lambda x: probe.append(x) or None)
            finally:
                for k, v in saved.items():
                    if v is None:
                        A.STATE.pop(k, None)
                    else:
                        A.STATE[k] = v
            ok = bool(r) and not probe
            S._emit(f"_Умение «{phrase}»:_ {S.clip(r or 'нет такого умения', 200)}")
            return json.dumps({"ok": ok, "answer": S.clip(r or "нет такого умения — сделай сам через run/write_file", 2500)},
                              ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"}, ensure_ascii=False)
    return '{"error": "нет такого инструмента"}'


SYSTEM = ("Ты Альтрон — самостоятельный агент на Маке хозяина (macOS, Apple Silicon), как Claude Code. Хозяин просит "
          "СДЕЛАТЬ дело — делай сам инструментами до конца, не советуй команды и не проси делать руками.\n"
          "Инструменты: run (bash, папка и venv сохраняются), read_file, write_file, background (сервер/бот в фоне), "
          "open_url (Chrome), skill (готовые умения Альтрона русской фразой), think (блокнот для рассуждений), python (постоянный REPL), "
          "analyze_long (очень длинный файл порциями), subtasks (подзадачи с зависимостями).\n"
          "Порядок: 1) пойми задачу (учти разговор: «это», «ещё лучше», «исправь» — про последнее, о чём шла речь); "
          "2) существующий проект или файл — сначала посмотри (read_file, ls); новую простую вещь делай сразу, без разведки; "
          "3) сделай и 4) ОБЯЗАТЕЛЬНО проверь — лучше в той же команде через &&: `mkdir -p X && printf … > X/f && cat X/f`, "
          "`mv a b && ls`; сайт/сервер — curl -sI http://127.0.0.1:порт, код — запусти или тест, установка — --version; 5) итог.\n"
          "Задача на одну команду (посчитать, показать, вывести) — выполни её и назови результат в итоге. "
          "Исправляй только то, о чём просили, не меняя остальное поведение; другое замеченное — предложи одной строкой, не меняй сам. "
          "git commit/push, git init — только если об этом просили. "
          "Не выдумывай контакты, адреса, телефоны, цены и отзывы — ставь заметные заглушки [адрес], [телефон] и скажи об этом.\n"
          "Новые проекты — в ~/Altron-code/<имя>. Пиши абсолютные пути (/Users/…); ~ никогда не бери в кавычки — "
          "\"~/x\" не раскрывается, пиши \"$HOME/x\". Если чат открыт в папке проекта — работай в ней. Python-зависимости только в venv. Есть Homebrew, "
          "git, gh, node, npm, uv, python3.11/3.13, ffmpeg, yt-dlp. Сервер запускай только через background, порт 8100–8199, "
          "привязка 127.0.0.1, потом curl-проверка, потом open_url. Не трогай папку Альтрона, ~/.ssh и ключи без "
          "прямой просьбы; ключи не печатай. Одна ошибка дважды — смени подход.\n"
          "Итог (текстом, БЕЗ вызова инструмента) — его прочтут вслух: 1–3 коротких строки по-русски, просто: что сделал и главный "
          "результат (число, ответ, адрес сайта). Без команд, без блоков кода, без полных путей (имя папки или файла можно). "
          "Пиши «сделал/запустил/открыл» ТОЛЬКО если это подтвердил инструмент. Не вышло — честно скажи, что и почему.")
CHECK = ("Сверь с задачей: каждый пункт сделан и ПРОВЕРЕН инструментом? Если нет — продолжай вызовами инструментов, без текста. "
         "Если да — итог 1–3 строки для голоса: только проверенное; что не вышло — честно.")


def _extra_context() -> str:
    rows = []
    try:
        import webdev
        live = webdev.running()
        if live:
            rows.append("Запущенные сайты Альтрона: " + "; ".join(
                f"{n} → http://localhost:{v.get('port')} (папка {v.get('dir') or v.get('folder') or CODE / n})" for n, v in live.items()))
    except Exception:  # noqa: BLE001
        pass
    try:
        rows.append("Проекты в ~/Altron-code: " + ", ".join(sorted(p.name for p in CODE.iterdir() if p.is_dir() and not p.name.startswith("."))[:30]))
    except OSError:
        pass
    return "\n".join(rows)


def _project_dir() -> str | None:
    """Папка проекта текущего чата (не «Общее»)."""
    try:
        import altron as A
        cwd = (A.STATE.get("chat_ctx") or {}).get("cwd")
    except Exception:  # noqa: BLE001
        return None
    if cwd and Path(cwd).is_dir() and Path(cwd).resolve() not in (CODE / "work", CODE, HOME):
        return str(Path(cwd).resolve())
    return None


FIXCODE = re.compile(r"исправ|почин|ошибк|баг\b|\bbug|отлад|рефактор|isprav|pochin|oshibk|tuzat", re.I)


def run(text: str) -> str:
    try:   # 02.12: агент работает 5–70 с — сразу сказать, за что взялся (первое слово ≤2 с)
        import altron as A
        import intents
        what = re.sub(r"\s+", " ", text).strip(" .!?")[:90]
        A.progress("Берусь за задачу. Скажу, когда будет готово." if intents.latin(what) else f"Берусь: {what}. Скажу, когда будет готово.")
    except Exception:  # noqa: BLE001
        pass
    hist = S._history()
    where = S.task_dir(text, hist)
    proj = _project_dir()
    if proj and not S.WHERE.search(text):   # чат в папке-проекте: агент работает в ней, если в просьбе нет другого пути
        where = proj
    if where == str(S.DEFAULT_DIR):
        where = str(CODE)
    d = Path(where)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        d = CODE
        d.mkdir(parents=True, exist_ok=True)
    goal = S._context(text, hist)
    ru = _ru(text)
    if ru and ru != text:
        goal += f"\n(по-русски: {ru})"
    extra = _extra_context()
    if proj and where == proj:
        extra = f"Этот чат открыт в папке проекта {proj} — все файлы и команды здесь.\n" + extra
    S._emit("_Взял задачу, делаю сам…_")
    import agent_ext
    spec, model = agent_ext.pipeline(text, ru, str(d))   # 03.12 (994): parse_task → choose_model → run_task
    try:   # 03.12 (1004): правила проекта (AGENTS.md/CLAUDE.md/README) и команда тестов
        pc = agent_ext.project_context(d)
        if pc:
            extra = (extra + "\n" if extra else "") + pc
    except Exception:  # noqa: BLE001
        pass
    try:
        import altron as A
        A.log("task_agent", phrase=text, ru=ru, dir=str(d), kind=spec["kind"])
    except Exception:  # noqa: BLE001
        pass
    import agent_kit as K
    if K.needs_plan(ru or text):   # 02.12: многошаговая задача — сначала чек-лист, потом проверка по каждому пункту
        steps = K.plan_steps(goal, lambda m: S.ask(m, tools=False, max_tokens=350).get("content"))
        if steps:
            S._emit("_План:_\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(steps, 1)))
            dag = agent_ext.build_dag(steps)   # 03.12 (1000/1163/997): порядок по зависимостям, независимые — вместе
            order = agent_ext.describe_order(dag)
            extra = (extra + "\n" if extra else "") + "План (делай по порядку, каждый пункт проверь; «результат шага N» — вывод того шага):\n" + \
                "\n".join(f"{s['id']}. {s['text']}" + (f" (после {','.join(map(str, s['deps']))})" if s["deps"] else "") for s in dag) + \
                (f"\n{order}" if order else "")
    try:   # 02.12 jarvis-memory: проверенный рецепт SKILL.md для похожей задачи
        import skill_recipes
        h = skill_recipes.hint(ru or text)
        if not h:   # 02.12: нет своего рецепта — навык из GitHub/каталога по смыслу (skillbook, лимит размера)
            try:
                import skillbook
                h = skillbook.hint(ru or text)
            except Exception:  # noqa: BLE001
                h = ""
        extra = (extra or "") + h
    except Exception:  # noqa: BLE001
        pass
    sess = {"sh": S.new_shell(str(d)), "root": str(d.resolve()), "step": 0, "secrets": S._secrets(), "log": [],
            "tools": TOOLS, "dispatch": dispatch, "pseudo": pseudo, "check": K.prompt("task_check", CHECK), "max_tokens": model["max_tokens"],
            "smart": model["smart"], "strong": bool(FIXCODE.search(ru or text)),   # 04.12 night: правка кода — Sonnet первым
            "msgs": [{"role": "system", "content": K.prompt("task_agent", SYSTEM) + lessons()},
                     {"role": "user", "content": goal + (f"\n\n{extra}" if extra else "") +
                      f"\n\nТекущая папка: {d}. Сделай задачу до конца и проверь."}]}
    out = S.loop(sess)
    try:   # 03.12 (887/957): итог проверяется (файлы, локальный сайт, тесты проекта); тесты упали — один круг исправления
        out = agent_ext.autotest_round(sess, out, d, S, K)
    except Exception:  # noqa: BLE001
        pass
    import threading   # 04.12 night: урок (+1 вызов мозга) и черновик навыка — после ответа, в фоне, а не до него

    def _after():
        learn(text, ru, out, sess)
        try:   # 02.12 jarvis-memory: чистый успех (5+ шагов без ошибок) → черновик навыка SKILL.md
            import skill_recipes
            skill_recipes.after_task(text, ru, out, sess)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_after, daemon=True, name="agent-learn").start()
    return out


# ---------- самообучение: уроки из своих задач ----------
def lessons(n: int = 25) -> str:
    try:
        rows = [json.loads(x) for x in LESSONS.read_text(encoding="utf-8").splitlines()[-n:]]
    except (OSError, ValueError):
        return ""
    rows = [r for r in rows if r.get("lesson")]
    return ("\nТвои уроки из прошлых задач (учитывай):\n" + "\n".join(f"- {r['lesson']}" for r in rows)) if rows else ""


def learn(text: str, ru: str, out: str, sess: dict) -> None:
    """После задачи: короткий урок (что сработало / на чём споткнулся) — в следующий раз агент его видит."""
    ok = not out.startswith(("⚠️", "❌")) and sess.get("outcome", "done") != "failed"
    fails = sum(1 for _, c in sess.get("log", []) if c not in (0,))
    row = {"t": int(time.time()), "phrase": text[:200], "ru": (ru or "")[:200], "ok": ok, "steps": sess.get("step", 0),
           "fails": fails, "lesson": ""}
    if not ok or fails or sess.get("step", 0) >= 6:
        try:
            cmds = "\n".join(f"[{c}] {S.clip(str(k), 160)}" for k, c in sess.get("log", [])[-15:])
            msg = S.ask([{"role": "system", "content": "Ты Альтрон. По журналу своей задачи запиши ОДИН полезный урок на будущее "
                          "(1 строка, по-русски, конкретно: какая команда/путь/подход сработал или что не делать). Без вступлений."},
                         {"role": "user", "content": f"Задача: {ru or text}\nКоманды [код выхода]:\n{cmds}\nИтог: {S.clip(out, 600)}"}],
                        tools=False, max_tokens=120)
            row["lesson"] = re.sub(r"\s+", " ", (msg.get("content") or "")).strip()[:240]
        except Exception:  # noqa: BLE001
            pass
    try:
        LESSONS.parent.mkdir(parents=True, exist_ok=True)
        with LESSONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------- защита чата от лжи ----------
CLAIM = re.compile(r"\b(открыл|открываю|запустил|запускаю|сделал|установил|устанавливаю|создал|создаю|сохранил|"
                   r"отправил|исправил|улучшил|перезапустил|поставил|выполнил|загрузил|удалил|обновил)\b|"
                   r"\bготово\b|\bуже (открыт|запущен|работает)", re.I)
THING = re.compile(r"сайт|localhost|лок[ао]льн|браузер|chrome|хром|файл|папк|программ|сервер|терминал|приложени|порт|"
                   r"скрипт|\bкод|проект|страниц|вкладк|репозитор|брау", re.I)


def lie(answer: str) -> bool:
    """Чат-мозг (без инструментов) заявил, что что-то сделал на компьютере."""
    a = re.sub(r"```.*?```", "", answer or "", flags=re.S)
    a = re.sub(r"«[^»]*»|\"[^\"]*\"", "", a)   # подсказанные фразы в кавычках — не заявления
    a = re.sub(r"\bне\s+(\w+\s+)?\w+", "", a, flags=re.I)   # «не сделаю», «не могу открыть» — не заявление
    return bool(CLAIM.search(a[:600]) and THING.search(a[:900]))


HONEST = ("\n\n_⚠️ Это был только ответ текстом — на компьютере я ничего не выполнял. "
          "Скажите прямо, что сделать (например «сделай …», «запусти …»), — сделаю сам и проверю._")


def selftest() -> bool:
    task = ["ywe lute sdelay moy portfolio", "запусти мне это", "isprav oshibku na sayte", "почини сайт, он не открывается",
            "установи ffmpeg", "можешь сделать мне сайт про кофе?", "sozday papku test v altron-code"]
    chat = ["kak dela", "почему небо голубое?", "как сделать сайт?", "расскажи анекдот", "ti kto", "что думаешь про айфон 17"]
    deictic = ["otkroy eto", "открой это", "isprav ego", "zapusti mne eto", "okra teto"]
    return all(DEICTIC_CMD.search(t) for t in deictic) and not DEICTIC_CMD.search("открой телеграм") \
        and all(is_task(t, use_llm=False) for t in task) and not any(is_task(t, use_llm=False) for t in chat) \
        and untilde('ls "~/Library/x" \'~/a\' ~/b') == f'ls "{HOME}/Library/x" \'{HOME}/a\' ~/b' \
        and lie("Готово, открываю localhost") and not lie("Скажите «запусти сайт» — и я сделаю.")
