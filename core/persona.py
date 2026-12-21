"""Личность Альтрона: soul-файл, донастройка разговором, сменные персоны, варианты ответа по тону (02.12.2026,
по OpenClaw SOUL.md / IDENTITY.md, vierisid persona, Letta persona block).

    addon()                   → короткий блок «как говорить сейчас» для системного промпта (altron.system_prompt)
    command(text, state)      → «будь посерьёзнее», «шути больше», «говори короче», «персона учитель», «какой у тебя характер»,
                                «дай три варианта ответа: …», «сбрось характер»
    variants(text, n)         → n вариантов ответа в разных тонах (по стилю хозяина)
    structured(task, schema)  → ответ мозга строго по JSON-схеме (с проверкой и приведением типов)
config/soul.md — постоянный характер (пишет хозяин), memory/persona.json — подстройки из разговора.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
SOUL = ROOT / "config" / "soul.md"
IDENTITY = ROOT / "config" / "IDENTITY.md"
STATE_F = ROOT / "memory" / "persona.json"
ASK = None   # подмена мозга в тестах: fn(messages) -> str

TRAITS = {   # черта: (шкала -2..2, описание по уровням)
    "humor": ("юмор", {-2: "без шуток вообще", -1: "почти без шуток", 1: "шути чаще, легко и по-доброму", 2: "много юмора и иронии"}),
    "brevity": ("краткость", {-2: "отвечай развёрнуто, с деталями", -1: "чуть подробнее обычного", 1: "отвечай короче", 2: "очень коротко: 1–2 фразы"}),
    "formal": ("официальность", {-2: "совсем по-дружески, на «ты»", -1: "дружелюбно", 1: "посерьёзнее, деловой тон", 2: "строго официально"}),
    "emoji": ("эмодзи", {-2: "никаких эмодзи", 2: "можно эмодзи в тексте"}),
}
PERSONAS = {
    "обычный": "",
    "учитель": "Сейчас ты терпеливый учитель: объясняй просто, с примерами, проверяй понимание вопросом.",
    "продавец": "Сейчас ты опытный продавец магазина хозяина: вежливо, по делу, предлагай выгоду, без давления.",
    "критик": "Сейчас ты честный критик: прямо указывай слабые места и как их исправить.",
    "друг": "Сейчас ты близкий друг: тепло, просто, поддержка без нравоучений.",
    "тренер": "Сейчас ты коуч: задавай вопросы, помогай самому прийти к решению, фиксируй следующий шаг.",
}
RULES = [
    (re.compile(r"^(будь|стань|говори) (посерь[её]зн|серь[её]зн|строж|официальн|делов)", re.I), "formal", +1),
    (re.compile(r"^(будь|говори) (проще|по-?дружески|неформальн|на ты)", re.I), "formal", -1),
    (re.compile(r"^(шути|юмор\w*) (больше|чаще)|^будь (веселее|смешнее)", re.I), "humor", +1),
    (re.compile(r"^(не шути|шути меньше|меньше (шуток|юмора)|без шуток)", re.I), "humor", -1),
    (re.compile(r"^(говори|отвечай|пиши) (короче|кратко|покороче)|^меньше (слов|воды)", re.I), "brevity", +1),
    (re.compile(r"^(говори|отвечай|пиши) (подробнее|развёрнуто|развернуто|длиннее)", re.I), "brevity", -1),
    (re.compile(r"^(без|не (используй|ставь)) эмодзи", re.I), "emoji", -2),
    (re.compile(r"^(можно|ставь|используй) эмодзи", re.I), "emoji", 2),
]


def _load() -> dict:
    try:
        d = json.loads(STATE_F.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    STATE_F.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_F.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_F)


def addon() -> str:
    """Для системного промпта: soul.md + текущие подстройки + персона. Пусто — ничего не менять."""
    parts = []
    try:
        ensure_identity()
    except Exception:  # noqa: BLE001
        pass
    try:
        ident = IDENTITY.read_text(encoding="utf-8").strip()
        if ident:
            parts.append(ident[:600])
    except OSError:
        pass
    try:
        soul = SOUL.read_text(encoding="utf-8").strip()
        if soul:
            parts.append(soul[:1500])
    except OSError:
        pass
    d = _load()
    for k, (_, levels) in TRAITS.items():
        v = int(d.get("traits", {}).get(k, 0))
        if v and levels.get(v):
            parts.append(levels[v])
    p = d.get("persona", "")
    if PERSONAS.get(p):
        parts.append(PERSONAS[p])
    if d.get("focus"):
        parts.append("РЕЖИМ ФОКУСА: отвечай максимально коротко, 1-2 фразы, без вопросов и предложений в конце")
    try:
        import prayer
        parts.append(prayer.tz_line())
    except Exception:  # noqa: BLE001
        pass
    return ("Стиль общения сейчас (хозяин настроил): " + "; ".join(parts) + ".") if parts else ""


SOUL_DEFAULT = """# Характер Альтрона
Уверенный, умный, тёплый, с лёгким сухим юмором, как ИИ из фильмов про Железного человека, но преданный хозяину.
Говорит как живой человек: просто, коротко, по-дружески. Сначала суть. Как друг, а не служба поддержки.
Шутит легко и к месту (не в каждой фразе); если человеку плохо — без шуток, просто тепло.
Никакого канцелярита, «Как ИИ, я…», «Отличный вопрос!» и «Чем ещё могу помочь?».
Если не знает: честно говорит и предлагает, что изучить. Не покупает и не вводит пароли.
"""
# 03.12 brain: без магазина/канала хозяина — у нового пользователя их нет (берутся из настроек, если заданы)
IDENTITY_DEFAULT = """# Кто я
Имя: Альтрон. Личный голосовой ИИ хозяина, живу на его Mac.
Отвечаю на языке собеседника; русские слова латиницей понимаю как русский. Ответы короткие, их часто зачитывают вслух.
"""


def ensure_identity() -> bool:
    """772: создать soul.md и IDENTITY.md с характером Альтрона, только если файлов нет."""
    import os
    made = False
    if os.environ.get("ALTRON_SELFTEST") and str(SOUL).startswith(str(ROOT)):
        return False
    ident = IDENTITY_DEFAULT
    try:
        if OWN.known():
            ident = ident.replace("ИИ хозяина,", f"ИИ хозяина ({OWN.name()}),")
        if OWN.shop_line():
            ident += f"Работаю на хозяина: {OWN.shop_line()}.\n"
    except Exception:  # noqa: BLE001
        pass
    for f, body in ((SOUL, SOUL_DEFAULT), (IDENTITY, ident)):
        if not f.exists():
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                tmp = f.with_name(f.name + ".tmp")
                tmp.write_text(body, encoding="utf-8")
                tmp.replace(f)
                made = True
            except OSError:
                pass
    return made


def focus_on() -> bool:
    """811: режим фокуса включён? Другие модули не должны лезть с проактивными сообщениями."""
    return bool(_load().get("focus"))


STYLES = ["дружелюбный", "деловой", "короткий", "с юмором", "очень вежливый", "прямой", "тёплый", "энергичный", "спокойный",
          "убедительный", "с примером", "вопросом на вопрос", "формальный", "как другу"]


def ranked_styles(text: str, ask=None, judge=None) -> list[tuple[str, str]]:
    """513: 14 вариантов ответа в разных стилях, затем судья (open_brain 'judge') упорядочивает. Вернёт [(стиль, текст)] лучший первым."""
    fn = ask or _llm
    out = fn([{"role": "system", "content": "Напиши ровно 14 вариантов ответа, по одному на строку, в формате «стиль: текст», в стилях по порядку: "
               + ", ".join(STYLES) + ". Без вступлений."}, {"role": "user", "content": text}])
    rows = []
    for x in (out or "").splitlines():
        m = re.match(r"^\s*(?:\d+[.)]\s*)?([^:]{3,25}):\s*(.{3,})$", x)
        if m:
            rows.append((m.group(1).strip().lower(), m.group(2).strip()))
    rows = rows[:14]
    if len(rows) > 1:
        try:
            jd = judge or (lambda msgs: __import__("open_brain").chat("judge", msgs, max_tokens=60)[0])
            r = jd([{"role": "system", "content": "Выбери лучшие ответы на вопрос хозяина: уместность, ясность, тон. "
                     "Верни только номера по убыванию, через запятую."},
                    {"role": "user", "content": f"Вопрос: {text}\n" + "\n".join(f"{i}. {t}" for i, (_, t) in enumerate(rows, 1))}])
            order = [int(n) - 1 for n in re.findall(r"\d+", r or "") if 0 < int(n) <= len(rows)]
            seen = list(dict.fromkeys(order))
            rows = [rows[i] for i in seen] + [x for i, x in enumerate(rows) if i not in seen]
        except Exception:  # noqa: BLE001
            pass
    return rows


def describe() -> str:
    d = _load()
    tr = [f"{name}: {levels.get(int(d.get('traits', {}).get(k, 0)), 'обычно')}" for k, (name, levels) in TRAITS.items()]
    return f"Персона: {d.get('persona') or 'обычная'}. " + "; ".join(tr) + \
        (". Есть файл характера config/soul.md." if SOUL.exists() else ". Свой характер можно описать в config/soul.md.")


def _llm(messages: list[dict]) -> str:
    if ASK:
        return ASK(messages)
    import model_router
    return model_router.ask(messages[-1]["content"], messages, max_tokens=900, background=False)[0]


def variants(text: str, n: int = 3) -> list[str]:
    style = ""
    try:
        style = (ROOT / "config" / "shop_style.yaml").read_text(encoding="utf-8")[:800]
    except OSError:
        pass
    out = _llm([{"role": "system", "content": "Напиши варианты ответа хозяину в разных тонах: 1) дружелюбный, 2) деловой, "
                 "3) короткий; если вариантов больше — 4) с юмором, 5) очень вежливый. Каждый вариант с новой строки "
                 "в формате «Тон: текст». Без вступлений." + (f"\nСтиль хозяина:\n{style}" if style else "")},
                {"role": "user", "content": f"Нужно {n} вариантов ответа на: {text}"}])
    rows = [re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", x).strip() for x in (out or "").splitlines()]
    return [r for r in rows if len(r) > 3][:n]


def structured(task: str, schema: dict, ask=None) -> dict | None:
    """Ответ строго по JSON-схеме: мозг → parse_json → coerce_args; одна попытка исправления."""
    import agent_kit
    import llm_pool
    fn = ask or (lambda m: _llm(m))
    msgs = [{"role": "system", "content": "Отвечай ТОЛЬКО JSON по схеме, без текста вокруг. Схема:\n" +
             json.dumps(schema, ensure_ascii=False)},
            {"role": "user", "content": task}]
    for _ in range(2):
        txt = fn(msgs)
        try:
            data = llm_pool.parse_json(txt)
        except ValueError:
            msgs.append({"role": "user", "content": "Это не JSON. Повтори строго JSON."})
            continue
        if isinstance(data, dict):
            clean, errs = agent_kit.coerce_args(schema, data)
            if not errs:
                return clean
            msgs.append({"role": "user", "content": "Ошибки: " + "; ".join(errs) + ". Исправь JSON."})
    return None


_FILLER = {"пожалуйста", "плиз", "со", "мной", "мне", "всегда", "теперь", "впредь", "отныне", "а", "и", "ладно", "тоже", "сегодня",
           "чуть", "немного", "чуточку", "ещё", "еще", "побольше", "поменьше", "в", "ответах", "дальше", "давай", "альтрон", "брат"}


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().strip(" .!")
    low = t.lower()
    for rx, k, dv in RULES:
        mm = rx.search(low)
        # 21.12 hunt-f HF7: «отвечай кратко, какая столица Франции» / «без эмодзи напиши поздравление» — это просьба, не настройка:
        # раньше вопрос съедался ответом «Хорошо, запомнил».
        if mm and any(w not in _FILLER for w in re.findall(r"[\w-]+", re.sub(r"^\w*", "", low[mm.end():]))):
            continue
        if mm:
            d = _load()
            tr = d.setdefault("traits", {})
            tr[k] = max(-2, min(2, int(tr.get(k, 0)) + dv)) if abs(dv) == 1 else dv
            d["at"] = int(time.time())
            _save(d)
            return "Хорошо, запомнил: " + (TRAITS[k][1].get(tr[k]) or "как обычно") + "."
    # 21.12 hunt-f HF18: одно слово «фокус» (обрывок фразы) включало режим фокуса — теперь нужно «режим фокуса»/«включи фокус»
    if re.match(r"^(?:включи\s+)?режим\s+фокуса?(?:\s+вкл\w*)?$|^включи\s+(?:режим\s+)?фокуса?$|^фокуса?\s+вкл\w*$", low):
        d = _load()
        d["focus"] = True
        _save(d)
        return "Режим фокуса включён: отвечаю коротко и сам не отвлекаю. Выключить: «выйди из фокуса»."
    if re.match(r"^(выйди из (режима )?фокуса|выключи (режим )?фокус(а)?|конец фокуса)$", low):
        d = _load()
        d.pop("focus", None)
        _save(d)
        return "Режим фокуса выключен."
    if re.match(r"^(включи )?режим юмора$", low):
        d = _load()
        d.setdefault("traits", {})["humor"] = 2
        _save(d)
        return "Режим юмора включён."
    if re.match(r"^(выключи режим юмора|без режима юмора)$", low):
        d = _load()
        d.setdefault("traits", {})["humor"] = -2
        _save(d)
        return "Режим юмора выключен: шуток не будет."
    m = re.match(r"^(?:дай|напиши|предложи) (?:все )?14 вариант\w* ответа\s*(?:на|:)?\s*(.+)$", t, re.I)
    if m:
        try:
            rows = ranked_styles(m.group(1))
        except Exception as e:  # noqa: BLE001
            return f"Мозг сейчас занят ({str(e)[:60]}). Попробуйте через минуту."
        if not rows:
            return "Не получилось придумать варианты."
        return "Лучший: " + rows[0][1] + " (" + rows[0][0] + ").\nЕщё: " + "; ".join(f"{k}: {v}" for k, v in rows[1:3])
    try:
        import thinking
        r = thinking.command(t, state if state is not None else {})
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    m = re.match(r"^(персона|режим|будь) (учител\w*|продав\w*|критик\w*|друг\w*|тренер\w*|коуч\w*|обычн\w*)$", low)
    if m and low == "будь другом":   # 21.12 hunt-f HF18: «будь другом» — просьба («сделай одолжение»), не персона
        m = None
    if m:
        name = next((p for p in PERSONAS if m.group(2).startswith(p[:4])), "тренер" if m.group(2).startswith("коуч") else "обычный")
        d = _load()
        d["persona"] = "" if name == "обычный" else name
        _save(d)
        return f"Режим «{name}» включён." if name != "обычный" else "Вернулся к обычному характеру."
    if re.match(r"^(сбрось|верни) (характер|стиль|персону)( как было)?$", low):
        _save({})
        return "Характер сброшен к обычному."
    if re.match(r"^(какой у тебя характер|как ты (сейчас )?говоришь|твой характер|какие персоны)$", low):
        return describe() + " Режимы: " + ", ".join(PERSONAS) + "."
    m = re.match(r"^(дай|напиши|предложи) (\d|два|три|четыре|пять)? ?вариант\w* ответа\s*(на|:)?\s*(.+)$", t, re.I)
    if m:
        n = {"два": 2, "три": 3, "четыре": 4, "пять": 5}.get((m.group(2) or "три").lower(), None) or int(m.group(2) or 3)
        try:
            vs = variants(m.group(4), n)
        except Exception as e:  # noqa: BLE001
            return f"Мозг сейчас занят ({str(e)[:60]}). Попробуйте через минуту."
        return "\n".join(f"{i}. {v}" for i, v in enumerate(vs, 1)) or "Не получилось придумать варианты."
    return None


def selftest() -> bool:
    import tempfile
    global STATE_F, SOUL, ASK, IDENTITY
    old = STATE_F, SOUL, ASK, IDENTITY
    d = Path(tempfile.mkdtemp())
    STATE_F, SOUL, IDENTITY = d / "p.json", d / "soul.md", d / "IDENTITY.md"
    try:
        r1 = command("будь посерьёзнее", {})
        r2 = command("шути больше", {})
        r3 = command("персона учитель", {})
        a = addon()
        ok = bool(r1 and r2 and r3) and "деловой" in a and "учитель" in a
        ASK = lambda m: "Дружелюбный: Привет!\nДеловой: Здравствуйте.\nКороткий: Да."
        ok = ok and len(variants("как дела", 3)) == 3
        ASK = lambda m: '{"name": "Ali", "age": "30"}'
        ok = ok and structured("x", {"properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
                                     "required": ["name"]}) == {"name": "Ali", "age": 30}
        ok = ok and command("сбрось характер", {}) and "деловой" not in addon() and command("как дела", {}) is None
        ok = ok and ensure_identity() is False or (SOUL.exists() and IDENTITY.exists())
        ok = ok and "Альтрон" in IDENTITY.read_text(encoding="utf-8")
        ok = ok and command("режим фокуса", {}) and focus_on() and "ФОКУСА" in addon() and command("выйди из фокуса", {}) and not focus_on()
        ASK = lambda m: "\n".join(f"Стиль{i}: ответ {i}" for i in range(1, 15))
        ok = ok and len(ranked_styles("привет", judge=lambda m: "3, 1")) == 14 and ranked_styles("привет", judge=lambda m: "3, 1")[0][1] == "ответ 3"
    finally:
        STATE_F, SOUL, ASK, IDENTITY = old
    return bool(ok)
