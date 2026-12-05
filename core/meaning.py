"""Переводилка смысла: любая фраза → нормальная русская команда + маршрут (01.12).

Раньше: ~55 регулярок ловили слова где попало («otkroy eto» → «Об этом Mac», «открой рот» → «Не нашёл
приложение», «ywe lute sdelay moy portfolio» → отказ чата), транслит/узбекский/кривой голос шли отдельными
кусками (router, to_russian, is_task) — до трёх вызовов мозга подряд.

Теперь один шаг перед цепочкой:
  • точная короткая команда кириллицей («громче», «открой телеграм», «статус выкладки», «напомни через…»)
    → сразу старая цепочка, без LLM (0 мс);
  • чистый разговор кириллицей без слов-команд → сразу беседа (0 мс);
  • всё остальное (транслит, опечатки, узбекский, длинные/составные фразы, «открой <непонятно что>»)
    → ОДИН вызов мозга (кэш + 4 последние реплики), ответ: {ru, kind: skill|agent|chat, command}:
      skill — регулярки навыков применяются к нормализованной короткой команде;
      agent — действие на Mac, которого нет среди навыков (код, сайт, папки проекта, установка, «это/его»);
      chat  — вопрос, мнение, шутка, жалоба, шум распознавания.
  • нет сети/мозг молчит → старая цепочка (как было).
Голос ждёт мозг не дольше ~1,8 с. Кэш — memory/meaning_cache.json (неделя).

Проверка без сети: core/meaning_cases.py (реальные фразы хозяина) + запись ответов мозга в
core/meaning_fixture.json:  venv/bin/python core/meaning.py --live   (живой прогон, пишет фикстуру)
                             venv/bin/python core/meaning.py          (по фикстуре, без сети)
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "memory" / "meaning_cache.json"
FIXTURE = Path(__file__).resolve().parent / "meaning_fixture.json"
_lock = threading.Lock()
_mem: dict[str, list] = {}
_TEST = [False]   # проверка: не писать боевой кэш
ASK = None   # заглушка мозга для тестов: fn(sys, user, timeout) -> dict | None

KINDS = ("skill", "agent", "chat")
DEICTIC = re.compile(r"\b(это|его|её|ее|их|эту|этот|то|eto|ego|yego|etu|etot|teto|ещё|еще|ywe|awe|yesho|eshe)\b", re.I)
# Слова дел, которых нет в router.TRIGGERS: фраза с ними — не «чистый разговор», её решает мозг.
ACT = re.compile(r"анализ|аналитик|отч[её]т|доложи|статус|проверь|исправ|почин|запуст|устан|скач|сайт|портфол|локал|хост|репоз|гитхаб|github|проект|шрифт|дизайн|"
                 r"переделай|улучш|доложи|реши\b|создай|добавь|поменяй|измени|перейди|зайди|подними|опусти|поставь", re.I)
# слова-дела латиницей: русский транслит, узбекский, английский. Нет ни одного — это не команда (стенд 02.12).
LATCMD = re.compile(r"\b(otk|okr|okra|zakr|vkl|vikl|vykl|otkl|sdel|zdel|sdelay|zapus|ostan|napom|grom|tish|potish|yark|svet|tem|"
                    r"postav|nayd|naid|poish|pokaj|pokaz|ustan|skach|skac|sozd|udal|otprav|napi|ochist|pochist|vilo|vklad|"
                    r"zagruz|viklad|sverni|svern|pereklu|perekl|perei|zaidi|zayd|day\b|dai\b|daj\b|skaj|skoly?ko|chto u|cto u|chto na|"
                    r"cto na|pogod|status|analiz|kurs|isprav|pochin|uluch|pereday|proveri|prover|zapis|sohran|kopir|vstav|nazhm|najm|"
                    r"napech|vay|blut|zvuk|muz|ekran|skrin|sekund|taymer|budil|lokal|local|host|sayt|sait|"
                    r"papk|fayl|fail|kod\b|terminal|github|gith|repo|portfol|eto\b|ego\b|teto|ywe|awe|"
                    r"och\b|ochib|yop|qil|ber\b|ko'?rsat|qo'?y|top\b|yoz|eslat|o'?chir|yoq\b|baland|past\b|"
                    r"open|close|turn (on|off)|find|search|install|remind|volume|"
                    r"brightness|screenshot|mac\b|mak\b|macbook|makbuk|"
                    r"pasayt|kamayt|oshir|ovoz|zaryad|batar|pamyat)", re.I)   # 04.12 night (стенд): «ovozni pasaytir», «zaryad batarei»
OPEN = re.compile(r"^(открой|зайди в|зайди на)\s+(.+?)[.!]*$", re.I)


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", text.lower(), flags=re.U)).strip()


def _load() -> dict:
    if not _mem:
        try:
            _mem.update(json.loads(CACHE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return _mem


def _save() -> None:
    if _TEST[0]:
        return
    try:
        items = dict(list(_mem.items())[-1000:])
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE)
    except OSError:
        pass


def _ver() -> str:
    """Версия правил (подсказка + каталог): поменяли — старые решения кэша не верим (01.12: «как там MacBook?» → беседа из кэша)."""
    import hashlib
    import intents
    return hashlib.sha1((SYS + "|".join(c for c, _ in intents.CATALOG)).encode()).hexdigest()[:8]


def _known_open(name: str) -> bool:
    """«открой <name>» — это известное приложение/сайт? Тогда регулярка не ошибётся."""
    import apps
    n = name.lower().strip(" .!?")
    if n in apps.SITES or n in apps.APPS or re.search(r"\.(com|ru|uz|org|net|io|ai|app|me)\b", n) or n.startswith("http"):
        return True
    if len(n.split()) > 2:
        return False
    name = apps.APPS.get(n, n)   # без mdfind (он бывает 10 с): только папки программ
    return any((Path(b) / f"{name}.app").exists() for b in ("/Applications", "/System/Applications",
                                                            str(Path.home() / "Applications")))


_EX: set = set()


def _exact() -> set:
    if not _EX:
        import intents
        _EX.update(intents.norm(c) for c, _ in intents.CATALOG if "{" not in c)
    return _EX


OPEN_APP = re.compile(r"^(?:открой|запусти|open|otkroy|otkroi|zapusti)\s+(?:приложение\s+|программу\s+)?([\w .+-]{2,30}?)[.!]*$", re.I)
_APP_RU = {"терминал": "Terminal", "terminal": "Terminal", "спотифай": "Spotify", "спотифи": "Spotify", "хром": "Google Chrome",
           "сафари": "Safari", "телеграм": "Telegram", "калькулятор": "Calculator", "заметки": "Notes", "финдер": "Finder"}


def open_app(text: str) -> str | None:
    """04.12 night (стенд): «открой Spotify», «запусти терминал», «otkroy spotify» уходили тяжёлому агенту.
    Если такая программа установлена — готовая команда «открой <Имя>» (навык делает open -a), без мозга."""
    m = OPEN_APP.match(text.strip())
    if not m:
        return None
    name = m.group(1).strip()
    app = _APP_RU.get(name.lower(), name)
    if app == name and not re.fullmatch(r"[A-Za-z][\w .+-]*", name):
        return None   # кириллица без словаря — пусть решают обычные правила
    import os
    for d in ("/Applications", "/System/Applications", "/System/Applications/Utilities", os.path.expanduser("~/Applications")):
        try:
            for f in os.listdir(d):
                if f.lower() == app.lower() + ".app":
                    return f"открой {f[:-4]}"
        except OSError:
            pass
    return None


def fast(text: str, state: dict | None = None) -> str | None:
    """Решение без мозга: 'chain' (точная команда → регулярки), 'chat' (чистый разговор) или None (спросить мозг)."""
    import intents
    import router
    t = text.strip()
    if not t:
        return "chain"
    if state and (state.get("pending") or state.get("install_pending") or state.get("_choice") or state.get("_form")):
        return "chain"   # ждём «да/нет», номер варианта или поле формы
    if t.startswith(("$", "/Users/", "~/", "http://", "https://")):
        return "chain"
    import task_agent
    if re.match(r"^(переименуй|удали)\s+(это|его|её|ее)\b", t, flags=re.I):   # 03.12: «переименуй его/удали это» — на последний объект
        try:
            import dialog_tools
            if dialog_tools.has_last():
                return "chain"
        except Exception:  # noqa: BLE001
            pass
    if task_agent.DEICTIC_CMD.search(t):
        return "agent"   # «открой это», «otkroy eto», «isprav ego» — про то, о чём говорили
    try:
        import jx   # 02.12: команды новых модулей ядра (расход моделей, цели, фон, характер…) — в цепочку, не в беседу
        if jx.claims(t):
            return "chain"
    except Exception:  # noqa: BLE001
        pass
    if intents.latin(t) and not LATCMD.search(t) and len(t) < 200:
        return "chat"    # 02.12: латиница без единого слова-дела (шум голоса, «kak ti», узбекская болтовня) — сразу беседа, без мозга 2–4 с
    if intents.latin(t):
        return None      # транслит / узбекский / английский — всегда через мозг (раньше to_russian, тоже мозг)
    if router.compound(t):
        return None      # «открой хром, зайди в ютуб» — целиком
    p = intents.norm(t)
    words = len(p.split())
    m = OPEN.match(p)
    if m and words <= 4:
        return "chain" if _known_open(m.group(2)) else None   # «открой рот» / «открой портфолио» — мозгу
    import apple_pim
    if apple_pim.match(t) or router.REMIND.search(t) or router.HARD.search(t):
        return "chain"
    if re.search(r"(сделай|поставь|создай|добавь)\s+(мне\s+)?напоминани", t, re.I):
        return "chain"
    if re.match(r"^(напечатай|набери|введи текст|нажми|громкость|яркость)\b", p):
        return "chain"   # 01.12: «напечатай привет как дела» уходило в беседу (нет слова-триггера)
    if p in _exact():
        return "chain"   # слово в слово команда из каталога («как там мак», «сколько видео в папке»)
    if words <= 3 and not DEICTIC.search(p):
        return "chain"   # «громче», «статус выкладки», «что у конкурентов»
    if not router.TRIGGERS.search(t) and not ACT.search(t):
        return "chat"    # вопрос/разговор без единого слова-команды: регулярки его не поймают
    return None


SYS = (
    "Ты понимаешь фразы хозяина голосового помощника Альтрон на Mac. Фраза бывает транслитом с опечатками "
    "(ywe lute sdelay = ещё лучше сделай, okra/otkroy = открой, teto/eto = это, viloji = выложи), по-узбекски, по-английски или криво распознанным голосом.\n"
    "ru — фраза обычным русским кириллицей (имена, пути, ссылки не меняй).\n"
    "kind: skill — простая команда из каталога ниже (открыть программу/сайт/чат/локальный хост, громкость, яркость, музыка, "
    "напоминание, выкладка видео на свой канал, отчёт по каналу, поиск); "
    "agent — действие на компьютере без готовой команды: создать/изменить/запустить/исправить/улучшить файлы, код, сайт, "
    "портфолио, проект, открыть папку проекта или свой сайт, установить/скачать что угодно (плагин, программу, репозиторий), терминал, «это/его» про прошлое; "
    "«придумай/сочини/напиши» название, идею, текст, стих, совет — chat (ответить словами), не agent.\n"
    "Отчёт/анализ/состояние Mac, «доложи о системе», «какие процессы идут» — skill «как там мак».\n"
    "«светлую/тёмную» (тема, режим) — это тема оформления: «включи светлую тему»/«включи тёмную тему», НЕ яркость (ярче/темнее — только про экран/яркость).\n"
    "chat — вопрос, совет, объяснение, погода, шутка, ругань, жалоба, переносный смысл («открой рот»), бессвязный шум.\n"
    "command — для skill: если фраза уже понятная русская команда — сама фраза дословно (не подменяй похожей: «закрой» ≠ «спрячь»); "
    "иначе короткая команда в форме каталога с параметрами; несколько действий — список commands; иначе \"\".\n"
    "Только JSON, kind первым: {\"kind\":\"skill|agent|chat\",\"command\":\"…\",\"commands\":[],\"ru\":\"…\"}\nКаталог: ")


def _context(n: int = 4) -> str:
    try:
        import task_agent
        h = task_agent._hist(n)
    except Exception:  # noqa: BLE001
        h = []
    return "\n".join(("Хозяин: " if m.get("role") == "user" else "Альтрон: ") + re.sub(r"\s+", " ", m.get("content", ""))[:200]
                     for m in h)


def _ask(sys_: str, user: str, timeout: float):
    if ASK is not None:
        return ASK(sys_, user, timeout)
    import netwatch
    if netwatch.is_offline():
        return None
    return _race(sys_, user, timeout)


_HTTP: dict = {}
_WARM_T = [0.0]


def warm() -> None:
    """06.12: пока хозяин говорит — открыть соединения понимания (Anthropic, Groq) заранее; не чаще раза в 30 с, фоном."""
    if time.time() - _WARM_T[0] < 30:
        return
    _WARM_T[0] = time.time()

    def go():
        import httpx
        if "c" not in _HTTP:
            _HTTP["c"] = httpx.Client(limits=httpx.Limits(keepalive_expiry=90))
        for u in ("https://api.anthropic.com/", "https://api.groq.com/"):
            try:
                _HTTP["c"].head(u, timeout=4)
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=go, daemon=True).start()


def _one(prov, sys_: str, user: str, timeout: float):
    import httpx
    import intents
    url, key, model, extra = prov
    try:
        if "c" not in _HTTP:   # 06.12: одно тёплое соединение (keep-alive) вместо нового TLS на каждую фразу: −0,3–0,6 с
            _HTTP["c"] = httpx.Client(limits=httpx.Limits(keepalive_expiry=90))
        r = _HTTP["c"].post(url, timeout=httpx.Timeout(timeout, connect=min(timeout, 1.5)),
                       headers={"Authorization": "Bearer " + key.read_text().strip()},
                       json={"model": model, **({} if "anthropic" in url else {"response_format": {"type": "json_object"}}),
                             **extra, "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": user}]})
        if r.status_code in (401, 402, 403, 404, 429):
            _OFFM[model] = time.time() + (3600 if ("insufficient_quota" in r.text or "credit" in r.text)
                                          else 600 if "per day" in r.text or "TPD" in r.text else 60)
            return None
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"] or ""
        a, b = txt.find("{"), txt.rfind("}")
        return json.loads(txt[a:b + 1] if a >= 0 and b > a else txt)
    except Exception:  # noqa: BLE001
        return None


HEDGE = 1.0   # через сколько секунд без ответа звать второй мозг параллельно (Sonnet ~1,2–1,7 с, Haiku ~1,3 с)


_OFFM: dict[str, float] = {}   # модель → до какого времени не трогать (лимит / нет ключа)


def _provs():
    import intents
    g = "https://api.groq.com/openai/v1/chat/completions"
    ex = {"temperature": 0, "max_tokens": 250, "reasoning_effort": "low"}
    gem = [p for p in intents.FALLBACK if "gemini" in p[2]]
    rest = [p for p in intents.FALLBACK if "gemini" not in p[2] and "gpt-5" not in p[2]]
    # 01.12 замер tools/meaning_models.py (188 фраз хозяина): Sonnet 5.5 86% / 1,2 с, Haiku 77%, Gemini lite — лимит бесплатного.
    # Понимание — сначала самая точная быстрая облачная (Sonnet); Groq — запасной (его лимит нужен живому голосу).
    son = (intents.API / "Anthropic" / "api_key.txt")
    first = [("https://api.anthropic.com/v1/chat/completions", son, "claude-sonnet-5-5", {"max_tokens": 400})] if son.exists() else []
    hai = [x for x in rest if "haiku" in x[2]]
    return first + hai + [(g, intents.KEY, "openai/gpt-oss-20b", ex)] + gem + [x for x in rest if x not in hai]


def _race(sys_: str, user: str, timeout: float):
    """Groq 20b (~0,4 с) → лимит — Groq 120b → Gemini/Haiku. Нет ответа за 0,7 с — параллельно следующий. Первый побеждает."""
    now = time.time()
    provs = [p for p in _provs() if _OFFM.get(p[2], 0) <= now and p[1].exists()][:4]
    if not provs:
        return None
    end = now + timeout
    box: list = []
    done = threading.Event()
    left = [0]

    def go(p):
        d = _one(p, sys_, user, max(0.3, end - time.time()))
        with _lock:
            left[0] -= 1
            if isinstance(d, dict) and not box:
                box.append(d)
            if box or left[0] <= 0:
                done.set()

    for i, p in enumerate(provs):
        with _lock:
            left[0] += 1
            if not box:
                done.clear()
        threading.Thread(target=go, args=(p,), daemon=True).start()
        wait = HEDGE if i == 0 else (end - time.time()) / 2
        if done.wait(max(0.0, min(wait, end - time.time()))) and box:
            return box[0]
        if time.time() >= end:
            break
    done.wait(max(0.0, end - time.time()))
    return box[0] if box else None


def _parse(data, text: str) -> dict | None:
    if not isinstance(data, dict) or data.get("kind") not in KINDS:
        return None
    ru = str(data.get("ru") or "").strip() or text.strip()
    cmd = str(data.get("command") or "").strip()
    many = [str(x).strip() for x in (data.get("commands") or []) if str(x).strip() and "{" not in str(x)]
    if len(many) > 1:
        cmd = " ;; ".join(many[:4])
    kind = data["kind"]
    if kind == "skill" and ("{" in cmd or cmd.lower() == "none"):
        cmd = ""
    if kind == "skill" and not cmd:
        cmd = ru
    return {"kind": kind, "ru": ru, "cmd": cmd if kind == "skill" else ""}


def _embed_route(t: str) -> str | None:
    """Эмбеддинг-интент (или составная команда из таких частей) с правилом «уверенность × вред». None — решит мозг."""
    try:
        import agent_kit
        import intent_embed
        if DEICTIC.search(_key(t)):
            return None   # «это/его» — зависит от разговора
        parts = agent_kit.split_compound(t)
        if len(parts) > 4:
            return None
        hits = [intent_embed.decide(p) for p in parts]
        if not all(hits):
            return None
        return " ;; ".join(h["cmd"] for h in hits)
    except Exception:  # noqa: BLE001
        return None


def understand(text: str, state: dict | None = None, timeout: float = 4.0, force: bool = False) -> dict:
    """→ {"kind": chain|chat|skill|agent, "ru", "cmd", "via": fast|cache|llm|offline, "ms"}."""
    t0 = time.time()
    t = text.strip()
    res = {"kind": "chain", "ru": t, "cmd": "", "via": "fast"}
    app = None if force or (state and state.get("pending")) else open_app(t)
    if app:
        res.update(kind="skill", ru=app, cmd=app, how="app", ms=int((time.time() - t0) * 1000))
        return res
    f = None if force else fast(t, state)
    if f in ("chain", "chat") and not (state and (state.get("pending") or state.get("install_pending"))) \
            and not t.startswith(("$", "/", "~", "http")):
        import intents
        if intents.norm(t) not in _exact():
            cmd = _embed_route(t)   # «сделай погромче», «убавь звук и следующая песня» — регулярки/беседа их не поймут
            if cmd:
                res.update(kind="skill", cmd=cmd, via="fast", how="embed", ms=int((time.time() - t0) * 1000))
                return res
    if f:
        res["kind"] = f
        res["ms"] = int((time.time() - t0) * 1000)
        return res
    k = _key(t)
    short = len(k.split()) <= 2 or bool(DEICTIC.search(k))   # зависит от разговора — не кэшировать
    if not short:
        with _lock:
            hit = _load().get(k)
        if hit and time.time() - hit[3] < 7 * 86400 and (len(hit) > 4 and hit[4] == _ver()):
            res.update(kind=hit[0], ru=hit[1], cmd=hit[2], via="cache", ms=int((time.time() - t0) * 1000))
            return res
    fastpath = _embed_route(t)   # 02.12 (Priler): типовая команда другими словами — без мозга, < 0,3 с
    if fastpath:
        res.update(kind="skill", ru=t, cmd=fastpath, via="embed", ms=int((time.time() - t0) * 1000))
        return res
    import intents
    catalog = "; ".join(c for c, _ in intents.CATALOG)
    ctx = _context() if short else ""
    import agent_kit
    data = _ask(agent_kit.prompt("meaning", SYS) + catalog, (f"Разговор:\n{ctx}\n\n" if ctx else "") + f"Фраза: {t}", timeout)
    p = _parse(data, t)
    if not p:
        res.update(via="offline", ms=int((time.time() - t0) * 1000))
        return res
    if p["kind"] == "skill" and " ;; " not in p["cmd"]:
        import intents
        m = OPEN.match(intents.norm(p["cmd"]))
        if m and intents.norm(p["cmd"]) not in _exact() and not _known_open(m.group(2)) \
                and not re.search(r"папк|загрузк|рабоч|документ|ютуб|youtube|чат|хост|дашборд", m.group(2), re.I):
            p.update(kind="agent", cmd="")   # «открой портфолио-алтрон»: не программа и не сайт — это проект, агенту
    res.update(p, via="llm", ms=int((time.time() - t0) * 1000))
    if p["kind"] == "skill" and p["cmd"] and " ;; " not in p["cmd"] and not short and not _TEST[0]:
        try:   # мозг понял как команду каталога — запомнить формулировку: в следующий раз без мозга
            import intent_embed
            intent_embed.learn(t, p["cmd"])
        except Exception:  # noqa: BLE001
            pass
    if not short:
        with _lock:
            _load()[k] = [p["kind"], p["ru"], p["cmd"], int(time.time()), _ver()]
            _save()
    return res


def forget(text: str) -> None:
    with _lock:
        if _load().pop(_key(text), None) is not None:
            _save()


# ---------- проверка на реальных фразах ----------
def check(live: bool = False, verbose: bool = True) -> tuple[int, int, list]:
    """Прогон core/meaning_cases.py. live — настоящий мозг (и запись фикстуры), иначе — по фикстуре, без сети."""
    global ASK
    from meaning_cases import CASES
    fx = {}
    try:
        fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    old_ask, old_mem = ASK, dict(_mem)
    cur = {}

    def stub(sys_, user, timeout):
        if live:
            import intents
            d = _race(sys_, user, timeout)
            if isinstance(d, dict):
                fx[cur["k"]] = d
            return d
        return fx.get(cur["k"])

    ASK = stub
    _TEST[0] = True
    _mem.clear()
    _mem["__off__"] = ["chain", "", "", 0]   # не читать боевой кэш
    ok, fails, rows = 0, [], []
    try:
        for phrase, want in CASES:
            cur["k"] = _key(phrase)
            if live and rows and rows[-1][4] == "llm":
                time.sleep(2)   # живой прогон: темп человека, а не 50 запросов в минуту (у Gemini лимит в минуту)
            import intents   # латиница приходит только текстом (ждём до 4 с), кириллица может быть голосом (1,8 с)
            r = understand(phrase, {}, timeout=(4.0 if intents.latin(phrase) else 1.8) if live else 4.0)
            got = "skill" if r["kind"] == "chain" else r["kind"]
            good = got in want.split("|")
            ok += good
            rows.append((phrase, want, got, r.get("cmd") or "", r["via"], r.get("ms", 0)))
            if not good:
                fails.append(rows[-1])
    finally:
        ASK = old_ask
        _TEST[0] = False
        _mem.clear()
        _mem.update(old_mem)
    if live:
        FIXTURE.write_text(json.dumps(fx, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        for ph, want, got, cmd, via, ms in rows:
            mark = "✅" if got in want.split("|") else "❌"
            print(f"{mark} {ph[:60]:60} {want:12} → {got:5} {via:7} {ms:5} мс  {cmd[:40]}")
        llm = [r[5] for r in rows if r[4] == "llm"]
        print(f"\nИтог: {ok}/{len(CASES)} ({100 * ok // len(CASES)}%)"
              + (f"; мозг: {len(llm)} вызовов, медиана {sorted(llm)[len(llm) // 2]} мс, макс {max(llm)} мс" if llm else ""))
    return ok, len(CASES), fails


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    check(live="--live" in sys.argv)
