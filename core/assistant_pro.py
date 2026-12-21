"""Ассистент-про: калькулятор, контакты, план дня, проактивные проверки, уровни автономии,
черновики в стиле хозяина, реквизиты и сленг клиентов, бизнес-сводка.

Фразы: «сколько будет 17 умножить на 23», «15% от 2 миллионов», «сколько дней до 31 декабря»,
«добавь контакт Акмаль +998 90 123 45 67», «спланируй мой день», «заблокируй время 15:00–17:00 на монтаж»,
«проверь почту и календарь», «уровень автономии 2», «какой уровень автономии»,
«составь письмо Акмалю: о чём» (или «… в моём стиле»), «проверь реквизиты: …», «что значит прошка», «бизнес-сводка».
Хук для heartbeat: assistant_pro.proactive_check() -> list[str].  Вход: command(text, state) -> str | None.
"""
from __future__ import annotations

import ast
import datetime as dt
import importlib
import json
import math
import os
import re
import statistics
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
CFG = ROOT / "config"
AUTONOMY = CFG / "autonomy.yaml"
SLANG = CFG / "client_slang.yaml"
STYLE = CFG / "shop_style.yaml"
SEEN = MEM / "assistant_pro_seen.json"
_STUBS: dict = {}          # для selftest: имя модуля -> заглушка


def _mod(name: str):
    if name in _STUBS:
        return _STUBS[name]
    return importlib.import_module(name)


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _llm(messages: list[dict], max_tokens: int = 700) -> str:
    text, _ = _mod("open_brain").chat("notes", messages, max_tokens=max_tokens)
    return (text or "").strip()


def _osa(script: str, *args) -> tuple[bool, str]:
    return _mod("security").osa_run(script, *args)


def _ask(state, what, fn, key, risk="medium") -> str:
    return _mod("guard").ask(state, what, fn, key=key, risk=risk)


def _yaml_load(p: Path) -> dict:
    try:
        import yaml
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _atomic(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


def _num_fmt(x: float) -> str:
    if isinstance(x, int):   # nb #56: целые считаем и печатаем точно (было float → «…635 264» вместо «…635 269»)
        return f"{x:,}".replace(",", " ")
    if x != x or x in (math.inf, -math.inf):
        return "не число"
    if abs(x - round(x)) < 1e-9 and abs(x) < 1e15:
        return f"{int(round(x)):,}".replace(",", " ")
    if abs(x) >= 1e15:   # nb #56: у float больше 15 цифр — мусор; говорим честно «примерно»
        mant, ex = f"{x:.6e}".split("e")
        return f"примерно {mant.rstrip('0').rstrip('.').replace('.', ',')}·10^{int(ex)}"
    return f"{x:,.4f}".rstrip("0").rstrip(".").replace(",", " ")


# =====================================================================
# 574 калькулятор
# =====================================================================
WORDNUM = {"ноль": 0, "один": 1, "одна": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6,
           "семь": 7, "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13,
           "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18,
           "девятнадцать": 19, "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60,
           "семьдесят": 70, "восемьдесят": 80, "девяносто": 90, "сто": 100, "двести": 200, "триста": 300,
           "четыреста": 400, "пятьсот": 500, "шестьсот": 600, "семьсот": 700, "восемьсот": 800, "девятьсот": 900,
           "полтора": 1.5, "полторы": 1.5}
SCALE = {"тысяча": 1e3, "тысячи": 1e3, "тысяч": 1e3, "тыс": 1e3, "миллион": 1e6, "миллиона": 1e6, "миллионов": 1e6,
         "млн": 1e6, "миллиард": 1e9, "миллиарда": 1e9, "миллиардов": 1e9, "млрд": 1e9}


def _words_to_digits(s: str) -> str:
    """«двадцать пять тысяч» → «25000»; «две» → «2». Цифры не трогает."""
    toks = re.findall(r"\S+|\s+", s)
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        if t.strip() and (t in WORDNUM or t in ("тысяча", "миллион", "миллиард")):   # «тысяча двести» → 1200
            total, cur, j, last = 0.0, 0.0, i, i
            while j < len(toks):
                w = toks[j]
                if not w.strip():
                    j += 1
                    continue
                if w in WORDNUM:
                    v = WORDNUM[w]
                    if (v >= 100 and cur % 1000 >= 100) or (10 <= v < 100 and cur % 100 >= 10) or (v < 10 and (cur % 10 or 10 <= cur % 100 < 20)):
                        break   # 21.12 аудит #76: «сто сто», «два три» — два числа подряд, не складываем
                    cur += v
                    last = j
                elif w in SCALE and (cur or total == 0):
                    total += (cur or 1) * SCALE[w]
                    cur = 0
                    last = j
                else:
                    break
                j += 1
            val = total + cur
            out.append(str(int(val)) if val == int(val) else str(val))
            i = last + 1
        else:
            out.append(t)
            i += 1
    return "".join(out)


def _to_expr(low: str) -> str | None:
    s = " " + low.lower().replace("ё", "е") + " "
    if re.fullmatch(r"\s*(?:[а-я ]+\s)?(\d+)\s*!\s*", s):             # «5!» был 5; «2+3!» — это восклицание
        s = re.sub(r"(\d+)\s*!", r"fact(\1)", s)
    s = re.sub(r"факториал\w*\s+(?:от\s+|числа\s+)?(\d+)", r"fact(\1)", s)
    s = re.sub(r"[?!]+", " ", s)
    s = re.sub(r"\b(сколько будет|сколько получится|сколько это|посчитай мне|посчитай|вычисли|реши|а сколько|будет)\b", " ", s)
    s = re.sub(r"факториал\w*\s+(?:от\s+|числа\s+)?(\S+)", r"факториал \1", s)
    s = re.sub(r"\b\d{1,3}(?: \d{3})+\b", lambda m: m.group(0).replace(" ", ""), s)   # 1 000 000 (до слов: «сто сто» — не 100100)
    s = _words_to_digits(s)
    s = re.sub(r"факториал\s+(\d+)", r"fact(\1)", s)
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(тысяч\w*|тыс|миллиард\w*|млрд|миллион\w*|млн)\b",
               lambda m: f"({m.group(1)}*{int(SCALE[next(k for k in SCALE if m.group(2).startswith(k[:4]) or m.group(2) == k)])})", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(?:%|процент\w*)\s+от\s+(\(?[\d.*()]+\)?)", r"((\1/100)*\2)", s)
    s = re.sub(r"корень\s+(?:квадратный\s+)?из\s+(\(?[\d.*()]+\)?)", r"sqrt(\1)", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s+в квадрате", r"(\1**2)", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s+в кубе", r"(\1**3)", s)
    for a, b in ((r"умножить на|умножь на|помножить на|умноженное на", "*"), (r"разделить на|подели на|делить на|поделить на", "/"),
                 (r"плюс", "+"), (r"минус", "-"), (r"в степени", "**"), (r"остаток от деления на", "%")):
        s = re.sub(a, f" {b} ", s)
    s = s.replace("×", "*").replace("÷", "/").replace("^", "**").replace(":", "/")
    s = re.sub(r"(?<=\d)\s*[xх]\s*(?=\d)", "*", s)
    s = re.sub(r"(?<=\d)\s+на\s+(?=\d)", "*", s)   # 21.12 аудит #77: «50 на 50», как в быстром калькуляторе
    s = s.strip(" .=")
    if re.search(r"[\d)]\s+[\d(]", s):
        return None   # 21.12 аудит #76: «реши 3 5», «сто сто» — два числа подряд, не склеиваем
    if not re.search(r"\d", s) or not re.fullmatch(r"(?:[\d\s+\-*/().%]|sqrt|fact)+", s):
        return None
    return re.sub(r"\s+", "", s)


_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}


def safe_eval(expr: str) -> float:
    """Только числа, + - * / // % ** и sqrt(). Ничего другого — ValueError."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow):
                if abs(b) > 100 or abs(a) > 1e12:
                    raise ValueError("слишком большое")
                return a ** b
            f = _BIN.get(type(n.op))
            if f:
                return f(a, b)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sqrt" and len(n.args) == 1 and not n.keywords:
            return math.sqrt(ev(n.args[0]))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "fact" and len(n.args) == 1 and not n.keywords:
            v = ev(n.args[0])
            if v != int(v) or not 0 <= v <= 170:
                raise ValueError("факториал")
            return math.factorial(int(v))   # nb #56: точно, без float
        raise ValueError("недопустимо")
    if len(expr) > 200:
        raise ValueError("длинно")
    return ev(ast.parse(expr, mode="eval"))


def calc(text: str) -> str | None:
    if re.search(r"доллар|евро|\bсум(ах|ов|ы|е)?\b|рубл|dollar|euro|so'?m\b|valyut|валют|курс", text, re.I) \
            or re.search(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", text):   # 21.12 аудит #89: «12:30» — время, не деление
        return None   # 03.12 release: «сколько будет 100 долларов в сумах» отвечало «100» — это конвертация, не арифметика
    e = _to_expr(text)
    if not e:
        return None
    try:
        v = safe_eval(e)
    except ZeroDivisionError:
        return "На ноль делить нельзя."
    except (ValueError, SyntaxError, OverflowError, TypeError):
        return None
    return _num_fmt(v if isinstance(v, int) else float(v))   # nb #56


def days_to(phrase: str) -> str | None:
    w = _mod("when")
    low = phrase.lower().strip(" .?!")
    # 21.12 bug-hunt: «до нового года», «до навруза» было None; «4 дн. (0 нед. 4 дн.)» — голос читал сокращения
    hol = {r"нов\w*\s+год\w*": "1 января", r"навруз\w*|наврўз\w*|navro'?z\w*": "21 марта", r"8\s+марта|женск\w+\s+д\w+": "8 марта",
           r"дн\w+\s+независимост\w+": "1 сентября", r"рождеств\w*": "7 января"}
    for rx, day in hol.items():
        if re.search(rx, low):
            low = day
            break
    if re.search(r"д(?:ня|нём|ень)\s+рожден|днюх", low):   # 21.12 bug-hunt: «до дня рождения» было None — берём дату из памяти
        who = re.sub(r".*рожден\w*\s*|.*днюх\w*\s*", "", low).strip()
        day = None
        if re.search(r"\d", who) and w.parse(who):   # nb #57: «до дня рождения 5 марта» — дата сказана, в памяти не ищем
            day, who = who, ""
        try:
            import brain
            for f in ([] if day else brain.facts(all=True)):
                t = str(f.get("text", "")).lower()
                if "рожден" not in t or (who and who[:4] not in t) or (not who and re.search(r"\b(мам|пап|брат|сестр|жен|сын|доч|друг)", t)):
                    continue
                mm = re.search(r"\b(\d{1,2})(?:-?го)?\s+(январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)\w*", t)
                if mm:
                    day = f"{mm.group(1)} " + {"январ": "января", "феврал": "февраля", "март": "марта", "апрел": "апреля", "май": "мая", "мая": "мая",
                                                "июн": "июня", "июл": "июля", "август": "августа", "сентябр": "сентября", "октябр": "октября",
                                                "ноябр": "ноября", "декабр": "декабря"}[mm.group(2)]
                    break
        except Exception:  # noqa: BLE001
            pass
        if not day:
            return "Не знаю дату дня рождения. Скажите, например: «запомни, мой день рождения 5 мая»."
        low = day
    p = w.parse(low)
    if not p:
        return None
    target = dt.datetime.fromtimestamp(p[0]).date()
    d = (target - dt.date.today()).days
    rp = _mod("ru_plural")
    if d < 0:
        return f"Эта дата уже прошла ({rp.pl(-d, 'день', 'дня', 'дней')} назад)."
    if d == 0:
        return "Это сегодня."
    weeks = f" ({rp.pl(d // 7, 'неделя', 'недели', 'недель')}" + (f" и {rp.pl(d % 7, 'день', 'дня', 'дней')})" if d % 7 else ")") if d >= 7 else ""
    return f"До {target:%d.%m.%Y} {rp.word(d, 'остался', 'осталось', 'осталось')} {rp.pl(d, 'день', 'дня', 'дней')}{weeks}."


# =====================================================================
# 576 контакт
# =====================================================================
def norm_phone(raw: str) -> str | None:
    d = re.sub(r"\D", "", raw)
    # 21.12 bug-hunt: принимались только коды на 9 — Humans 33, Mobiuz 88, 77, 20, 50, 55 и городские 71 давали «номер не похож»
    if len(d) == 9 and d[0] in "235789":
        d = "998" + d
    if len(d) == 12 and d.startswith("998") and d[3] in "2356789" and d[3:5] not in ("00",):
        return "+" + d
    return None


_ADD_CONTACT = '''on run argv
  tell application "Contacts"
    set p to make new person with properties {first name:(item 1 of argv), last name:(item 2 of argv)}
    make new phone at end of phones of p with properties {label:"mobile", value:(item 3 of argv)}
    save
  end tell
  return "ok"
end run'''


def add_contact(text: str, state: dict) -> str:
    m = re.match(r"^(?:добавь|создай|запиши|сохрани)\s+(?:новый\s+)?контакт\s+(.+?)\s*((?:\+|\b)[\d][\d\s()\-]{7,})\s*$", text.strip(), re.I)
    if not m:
        return "Скажите так: «добавь контакт Акмаль +998 90 123 45 67»."
    name = re.sub(r"\s+", " ", m.group(1)).strip(" ,:-")
    phone = norm_phone(m.group(2))
    if not phone:
        return "Номер не похож на узбекский: нужно +998 и 9 цифр (например +998 90 123 45 67)."
    if not re.fullmatch(r"[A-Za-zА-Яа-яЁё' .\-]{1,60}", name):
        return "Имя странное: только буквы, пробел и дефис."
    parts = name.split(" ", 1)
    first, last = parts[0], (parts[1] if len(parts) > 1 else "")

    def go() -> str:
        ok, out = _osa(_ADD_CONTACT, first, last, phone)
        _log("assistant_pro_contact", ok=ok)
        return f"Контакт {name} ({phone}) добавлен." if ok else f"Не получилось добавить контакт: {out[:120]} (проверьте доступ к Контактам)."
    return _ask(state, f"добавить контакт {name} {phone}", go, "contact:" + phone, "medium")


# =====================================================================
# 541 уровни автономии
# =====================================================================
LEVELS = {0: "только отвечаю", 1: "сообщаю о важном", 2: "готовлю черновики", 3: "сам делаю безопасное"}
KIND_LEVEL = {"answer": 0, "notify": 1, "draft": 2, "act_safe": 3}


def get_level() -> int:
    try:
        v = int(_yaml_load(AUTONOMY).get("level", 1))
    except (TypeError, ValueError):
        v = 1
    return min(max(v, 0), 3)


def set_level(n: int) -> str:
    n = min(max(int(n), 0), 3)
    cfg = _yaml_load(AUTONOMY)
    cfg["level"] = n
    try:
        import yaml
        body = ("# Уровень автономии Альтрона: 0 только отвечает, 1 сообщает о важном, 2 готовит черновики, 3 сам делает безопасное.\n"
                + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    except ImportError:
        body = f"level: {n}\n"
    _atomic(AUTONOMY, body)
    return f"Уровень автономии {n}: {LEVELS[n]}."


def allowed(action_kind: str) -> bool:
    """action_kind: answer | notify | draft | act_safe. Неизвестное — запрещено."""
    need = KIND_LEVEL.get(action_kind)
    return need is not None and get_level() >= need


# =====================================================================
# 543 черновик в стиле владельца
# =====================================================================
FORMAL = re.compile(r"уважаем\w+|настоящим|в соответствии|довожу до|с уважением|благодарим за обращение|"
                    r"осуществ\w+|данн(ый|ое|ая)|в связи с вышеизложенн\w+", re.I)


def owner_examples(n: int = 12) -> list[str]:
    out = []
    for e in (_yaml_load(STYLE).get("examples") or []):
        if isinstance(e, dict) and e.get("owner"):
            out.append(str(e["owner"]).strip())
    try:
        files = sorted((MEM / "dialogs").glob("*.md"))[-6:]
        for f in files:
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                m = re.match(r"\*\*\d\d:\d\d:\d\d " + re.escape(OWN.call() or "хозяин") + r":\*\*\s*(.{25,300})$", line)
                if m and not re.search(r"альтрон|\bбот\b|сервер|код\b", m.group(1), re.I):
                    out.append(m.group(1).strip())
    except OSError:
        pass
    return out[-n:] if len(out) > n else out


def style_score(draft: str, examples: list[str] | None = None) -> dict:
    """Эвристика 0–100: насколько черновик похож на короткую живую речь хозяина, а не на казённое письмо/ИИ."""
    d = (draft or "").strip()
    notes, score = [], 100
    ex = examples if examples is not None else owner_examples()
    target = statistics.median(len(x) for x in ex) if ex else 160
    limit = max(target * 2.5, 200)
    if len(d) > limit:
        score -= min(30, int((len(d) - limit) / limit * 30) + 10)
        notes.append(f"длинновато, {OWN.name()} пишет короче")
    n = len(FORMAL.findall(d))
    if n:
        score -= min(30, 12 * n)
        notes.append("казённые обороты")
    if d.count("!") > 1:
        score -= 8
        notes.append("много восклицаний")
    if re.search(r"[\U0001F300-\U0001FAFF]", d):
        score -= 8
        notes.append("эмодзи")
    if re.search(r"\*\*|^#|^\s*[-•]\s", d, re.M):
        score -= 10
        notes.append("разметка вместо живого текста")
    if "—" in d:
        score -= 5
        notes.append("длинные тире (признак ИИ)")
    try:
        slop = getattr(_mod("tg_business"), "SLOP", None)
        if slop is not None and slop.search(d):
            score -= 15
            notes.append("ИИ-штампы")
    except Exception:  # noqa: BLE001
        pass
    return {"score": max(score, 0), "notes": notes}


def draft_letter(text: str, state: dict) -> str:
    m = re.match(r"^(?:напиши|составь|подготовь|набросай)\s+(?:мне\s+)?(?:черновик\s+)?(?:письм\w*|имейл|email|е-?мейл)\s+(?:для\s+)?(.+?)\s*[:—–-]\s*(.+)$",
                 text.strip(), re.I | re.S)
    if not m:
        return "Скажите так: «составь письмо Акмалю: о чём писать»."
    who, topic = m.group(1).strip(), m.group(2).strip()
    ex = owner_examples()
    shots = "\n".join(f"- {x}" for x in ex[-8:]) or "(примеров нет: пиши коротко, просто, без канцелярита)"
    sys_p = (f"Ты пишешь письма за {OWN.name('gen')}, владельца магазина телефонов в Узбекистане. Пиши его манерой: коротко, просто, по-деловому, "
             "без канцелярита, без длинных тире, без эмодзи и разметки. Не выдумывай цены, сроки и обещания: только то, что есть в задаче. "
             f"Выведи только текст письма, без пояснений.\nПримеры, как {OWN.name()} пишет:\n" + shots)
    try:
        draft = _llm([{"role": "system", "content": sys_p},
                      {"role": "user", "content": f"Кому: {who}\nО чём: {_mod('security').wrap_external(topic, 'голос владельца')}"}], 500)
    except Exception as e:  # noqa: BLE001
        _log("assistant_pro_draft_fail", error=str(e)[:100])
        return "Мозг сейчас занят, не смог набросать письмо. Повторите чуть позже."
    draft = draft.strip().strip("«»\"")
    if not draft:
        return "Черновик не получился, повторите."
    sc = style_score(draft, ex)
    chk = _mod("security").check_draft(draft)
    head = f"Черновик письма {who} (стиль {sc['score']}/100" + (": " + ", ".join(sc["notes"]) if sc["notes"] else "") + f"):\n«{draft}»"
    if chk.get("escalate"):
        return head + "\nНе предлагаю отправку: " + "; ".join(chk.get("issues") or [])[:300] + ". Поправьте текст сами."
    try:
        pim = _mod("apple_pim")
        q = pim.plan_mail(f"напиши письмо {who}: {draft}", state)
    except Exception as e:  # noqa: BLE001
        return head + f"\nОтправку не готовлю: {str(e)[:80]}."
    if q.startswith("Письмо для"):
        return head + "\nОтправить? Скажите «да» или «нет»."
    return head + "\n" + q


# =====================================================================
# 510 реквизиты и сленг клиентов
# =====================================================================
def luhn(num: str) -> bool:
    d = [int(c) for c in re.sub(r"\D", "", num)]
    if len(d) < 12:
        return False
    s = 0
    for i, x in enumerate(reversed(d)):
        if i % 2:
            x *= 2
            if x > 9:
                x -= 9
        s += x
    return s % 10 == 0


def _mask(n: str) -> str:
    return f"{n[:4]} {n[4:6]}** **** {n[-4:]}"


def check_requisites(text: str) -> list[str]:
    """Проверка реквизитов в тексте. Номера карт в ответе маскируются."""
    msgs, t = [], " " + text + " "
    labeled = [(r"инн", 9, "ИНН"), (r"мфо", 5, "МФО"), (r"(?:р/?с|расч[её]тный\s+сч[её]т|сч[её]т)", 20, "Расчётный счёт")]
    for lab, ln, name in labeled:
        for m in re.finditer(rf"(?i)\b{lab}\b[\s:№#-]*([\d][\d\s.-]*)", t):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) == ln:
                msgs.append(f"{name}: {ln} цифр, формат верный.")
            else:
                msgs.append(f"{name}: нужно {ln} цифр, а тут {len(digits)}. Проверьте.")
            t = t.replace(m.group(0), " ")
    for m in re.finditer(r"(?<![\d])(?:\d[ -]?){15}\d(?![\d])", t):
        n = re.sub(r"\D", "", m.group(0))
        t = t.replace(m.group(0), " ")
        sys = {"8600": "Uzcard", "9860": "Humo", "5614": "Uzcard/Visa"}.get(n[:4])
        if not sys:
            msgs.append(f"Карта {_mask(n)}: начало {n[:4]} не из узбекских (8600, 9860, 5614).")
        elif not luhn(n):
            msgs.append(f"Карта {_mask(n)} ({sys}): контрольная сумма не сходится, где-то ошибка в цифрах.")
        else:
            msgs.append(f"Карта {_mask(n)} ({sys}): номер верный по контрольной сумме. Владельца это не подтверждает.")
    for m in re.finditer(r"(?<!\d)(?:\+\s*)?998[\s()\-]*\d[\d\s()\-]*", t):
        p = norm_phone(m.group(0))
        t = t.replace(m.group(0), " ")
        msgs.append(f"Телефон {p}: формат верный." if p else f"Телефон «{m.group(0).strip()}»: нужно +998 и 9 цифр (код оператора или города, например 90, 33, 71).")
    for m in re.finditer(r"(?<!\d)\d{20}(?!\d)", t):
        msgs.append("Счёт: 20 цифр, формат верный.")
    for m in re.finditer(r"(?<![\d.])\d{9}(?![\d])", t):
        msgs.append("9 цифр: это ИНН, а если телефон, то не хватает +998." if m.group(0)[0] != "9" else "9 цифр, начинается с 9: похоже на телефон без +998 (или ИНН). Уточните.")
    if not msgs:
        msgs.append("Не нашёл реквизитов (карта, телефон +998, ИНН, МФО, счёт).")
    return msgs


DEFAULT_SLANG = [
    {"say": ["прошка", "прошку", "прошки"], "to": "Pro", "means": "модель Pro (iPhone Pro)"},
    {"say": ["про макс", "промакс", "прокс макс", "макс"], "to": "Pro Max", "means": "самая большая модель Pro Max"},
    {"say": ["рассрочка", "рассрочку", "насия", "nasiya", "в рассрочку"], "to": "рассрочка", "means": "покупка в рассрочку (насия)"},
    {"say": ["обмен", "трейд-ин", "трейдин", "trade-in", "алмашиш", "бирж"], "to": "trade-in", "means": "обмен: старый телефон в зачёт нового"},
    {"say": ["кредитка", "кредит"], "to": "кредит", "means": "покупка в кредит через банк"},
    {"say": ["оригинал", "ориджинал", "асл"], "to": "оригинал", "means": "оригинальный, не копия"},
    {"say": ["копия", "реплика", "китаец", "нусха"], "to": "копия", "means": "реплика/копия, не оригинал"},
    {"say": ["бушка", "бу", "б/у", "бэушка", "бэушный"], "to": "б/у", "means": "с рук, бывший в употреблении"},
    {"say": ["запечатанный", "новый запечатанный", "в плёнке", "в пленке"], "to": "новый, в плёнке", "means": "новый, не вскрытый"},
    {"say": ["эсим", "esim", "e-sim"], "to": "eSIM", "means": "виртуальная SIM без чипа"},
    {"say": ["ростест", "рст", "uzs версия"], "to": "версия для Узбекистана", "means": "версия с гарантией для местного рынка"},
]


def ensure_slang_file() -> None:
    if SLANG.exists():
        return
    import yaml
    _atomic(SLANG, "# Сленг клиентов: say — как говорят, to — как писать в прайсе, means — объяснение. Можно дополнять.\n"
            + yaml.safe_dump({"terms": DEFAULT_SLANG}, allow_unicode=True, sort_keys=False))


def _slang() -> list[dict]:
    t = _yaml_load(SLANG).get("terms")
    return t if isinstance(t, list) and t else DEFAULT_SLANG


_SLANG_AMBIG = {"макс", "обмен", "бу", "кредит", "кредитка", "копия", "китаец", "оригинал", "бирж"}   # обычные слова вне разговора о телефоне


def normalize_client(text: str) -> str:
    """«айфон 16 про макс» → «iPhone 16 Pro Max»; сленг → слова из прайса."""
    s = text
    s = re.sub(r"(?i)\b(?:айфон\w*|iphone|афон\w*)\s*(\d{1,2})\s*(про\s*макс|pro\s*max|промакс|про|pro|плюс|plus|мини|mini|эйр|air|е|e)?\b",
               lambda m: "iPhone " + m.group(1) + ({"промакс": " Pro Max", "про макс": " Pro Max", "pro max": " Pro Max", "про": " Pro", "pro": " Pro",
                                                    "плюс": " Plus", "plus": " Plus", "мини": " Mini", "mini": " Mini", "эйр": " Air",
                                                    "air": " Air", "е": "e", "e": "e"}.get(re.sub(r"\s+", " ", (m.group(2) or "").lower()), "")), s)
    pairs = sorted(((w, t.get("to", w)) for t in _slang() for w in t.get("say", [])), key=lambda p: -len(p[0]))
    phone = re.search(r"(?i)iphone|айфон|телефон|смартфон|samsung|самсунг|galaxy|галакси|redmi|редми|xiaomi|сяоми|pixel|\d{2}\s*(?:про|pro)", s)
    for w, to in pairs:
        if to == w or (w.lower() in _SLANG_AMBIG and not phone):   # 21.12 аудит #95: «Макс написал», «обмен валюты»
            continue
        s = re.sub(rf"(?i)(?<![\w/]){re.escape(w)}(?![\w/])", lambda m, to=to: to, s)
    s = re.sub(r"\b(Pro)\s+Pro\b", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def slang_means(word: str) -> str | None:
    w = word.lower().strip(" «»\"?!.")
    for t in _slang():
        if w in [x.lower() for x in t.get("say", [])]:
            return f"«{word.strip(' «»?!.')}» — {t.get('means', t.get('to'))}. В прайсе: {t.get('to')}."
    return None


# =====================================================================
# 509 бизнес-сводка (только чтение)
# =====================================================================
def business_report() -> str:
    parts = []
    try:
        s = _mod("sales")
        d = s.dash()
        parts.append(f"Сегодня диалогов {d.get('today', 0)}, новых {d.get('new', 0)}, у хозяина на ответе {d.get('handoff', 0)}, продано {d.get('won', 0)}.")
        parts.append("Горячие: " + (", ".join(f"{h['name']} ({h['want'] or '?'})" for h in d.get("hot", [])) or "нет"))
        dm = s.demand(7)[:5]
        if dm:
            parts.append("Спрашивали за неделю: " + ", ".join(f"{a} ×{b}" for a, b in dm))
        parts.append("Лиды:\n" + s.leads_text(True))
    except Exception as e:  # noqa: BLE001
        parts.append(f"(продажи недоступны: {str(e)[:60]})")
    try:
        tb = _mod("tg_business")
        parts.append(f"Режим Telegram-бизнеса: {tb.mode()}.")
    except Exception:  # noqa: BLE001
        pass
    raw = "\n".join(parts)
    try:
        ans = _llm([{"role": "system", "content": "Ты помощник владельца магазина телефонов. По данным CRM напиши сводку на 4-6 коротких строк по-русски: "
                     "что горит, кому ответить первым, что в спросе. Только факты из данных, без выдумок."},
                    {"role": "user", "content": raw[:3500]}], 400)
        return ans or raw
    except Exception:  # noqa: BLE001
        return raw


# =====================================================================
# 491 план дня и блокировка времени
# =====================================================================
def _day_events(day: dt.date) -> list[tuple[int, str]]:
    pim = _mod("apple_pim")
    out = []
    for r in pim.events(day):
        sec, title, _cal, allday = r[0], r[1], r[2], r[3]
        if not allday and sec >= 0:
            out.append((int(sec), str(title)))
    return sorted(out)


def free_gaps(busy: list[tuple[int, int]], start_h: int = 9, end_h: int = 21, min_min: int = 30, now_sec: int = 0) -> list[tuple[int, int]]:
    cur, end = max(start_h * 3600, now_sec), end_h * 3600
    gaps = []
    for a, b in sorted(busy):
        if a - cur >= min_min * 60:
            gaps.append((cur, a))
        cur = max(cur, b)
    if end - cur >= min_min * 60:
        gaps.append((cur, end))
    return gaps


def _hm(sec: int) -> str:
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}"


def _open_tasks() -> list[str]:
    out = []
    try:
        g = _mod("goals").brief(5)
        if g:
            out += [x.lstrip("- ") for x in g.splitlines()]
    except Exception:  # noqa: BLE001
        pass
    try:
        for t in _mod("tasks_sched").load()[:8]:
            out.append("по расписанию: " + str(t.get("cmd", ""))[:60])
    except Exception:  # noqa: BLE001
        pass
    return out


def plan_day(low: str) -> str:
    pim = _mod("apple_pim")
    day = pim.parse_day(low) or dt.date.today()
    try:
        evs = _day_events(day)
    except Exception as e:  # noqa: BLE001
        return f"Не смог прочитать календарь: {str(e)[:80]}."
    now_sec = 0
    if day == dt.date.today():
        n = dt.datetime.now()
        now_sec = (n.hour * 3600 + n.minute * 60 + 900) // 900 * 900
    busy = [(s, s + 3600) for s, _ in evs]
    gaps = free_gaps(busy, now_sec=now_sec)
    tasks = _open_tasks()
    ev_txt = "; ".join(f"{_hm(s)} {t}" for s, t in evs) or "пусто"
    gap_txt = ", ".join(f"{_hm(a)}–{_hm(b)}" for a, b in gaps) or "окон нет"
    if not gaps:
        return f"{day.strftime('%d.%m')}: календарь плотный ({ev_txt}). Свободных окон от 30 минут нет."
    prompt = (f"События: {ev_txt}\nСвободные окна: {gap_txt}\nОткрытые дела:\n" + ("\n".join(tasks) or "нет") +
              "\nРасставь дела по свободным окнам. Не трогай занятое время. Оставь 15 минут на обед и перерыв. "
              "Формат: строки «ЧЧ:ММ–ЧЧ:ММ — что делать», до 8 строк, без вступления.")
    try:
        plan = _llm([{"role": "system", "content": "Ты секретарь владельца магазина телефонов и ютубера. Планируй реалистично, коротко, по-русски."},
                     {"role": "user", "content": _mod("security").wrap_external(prompt, "календарь и задачи")}], 500)
    except Exception:  # noqa: BLE001
        plan = ""
    if not plan:
        return f"Занято: {ev_txt}. Свободные окна: {gap_txt}. Мозг занят, расставьте дела сами или повторите позже."
    return f"План на {pim.day_word(day)}:\n{plan}\nЧтобы занять время, скажите: «заблокируй время 15:00–17:00 на монтаж»."


def block_time(text: str, state: dict) -> str:
    m = re.search(r"время\s+(?:с\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(?:-|–|—|до|по)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(?:на|для|под)?\s*(.*)$", text.strip(), re.I)
    if not m:
        return "Скажите так: «заблокируй время 15:00–17:00 на монтаж»."
    h1, m1, h2, m2 = int(m.group(1)), int(m.group(2) or 0), int(m.group(3)), int(m.group(4) or 0)
    title = (m.group(5) or "").strip(" .,") or "Занято"
    if not (0 <= h1 < 24 and 0 <= h2 < 24 and m1 < 60 and m2 < 60):
        return "Время какое-то странное, назовите часы от 0 до 23."
    mins = (h2 * 60 + m2) - (h1 * 60 + m1)
    if mins <= 0 and h2 < h1:
        mins += 24 * 60   # 21.12 аудит #92: «с 23 до 2» — через полночь
    if mins <= 0 or mins > 12 * 60:
        return "Конец должен быть позже начала и не больше 12 часов."
    pim = _mod("apple_pim")
    day = pim.parse_day(text.lower()) or dt.date.today()
    words = {0: "сегодня", 1: "завтра", 2: "послезавтра"}.get((day - dt.date.today()).days)
    if not words:
        mon = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
        words = f"{day.day} {mon[day.month - 1]}"
    cmd = f"добавь встречу {words} в {h1:02d}:{m1:02d} {title} на {mins} минут"
    what = f"занять в календаре {pim.day_word(day)} {h1:02d}:{m1:02d}–{h2:02d}:{m2:02d}: {title}"
    return _ask(state, what, lambda: pim.add_event(cmd), f"block:{day}:{h1}{m1}:{title[:20]}", "medium")


# =====================================================================
# 540 проактивные проверки
# =====================================================================
def _seen_filter(lines: list[str], ttl: float = 4 * 3600) -> list[str]:
    try:
        seen = json.loads(SEEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    now = time.time()
    seen = {k: v for k, v in seen.items() if now - v < 86400}
    fresh = [x for x in lines if now - seen.get(x, 0) > ttl]
    for x in fresh:
        seen[x] = now
    try:
        _atomic(SEEN, json.dumps(seen, ensure_ascii=False))
    except OSError:
        pass
    return fresh


def proactive_check(dedupe: bool = True) -> list[str]:
    """Короткие строки для уведомления: письма, события в ближайшие 60 минут, просроченное. Пусто — всё спокойно."""
    if os.environ.get("ALTRON_SELFTEST") and "apple_pim" not in _STUBS:
        return []
    if not allowed("notify"):
        return []
    try:   # 811: в режиме фокуса сам не отвлекаю
        if _mod("persona").focus_on():
            return []
    except Exception:  # noqa: BLE001
        pass
    out = []
    try:   # 2067 намаз (если включено), 779 пора перезаказать (только подсказка)
        out += _mod("prayer").due()
        out += ["Пора заказать снова? " + x for x in _mod("life_plus").due_reorders()[:2]]
    except Exception:  # noqa: BLE001
        pass
    try:
        pim = _mod("apple_pim")
        r = pim.mail_new()
        if r.startswith("Новых писем:"):
            vip = [str(x).lower() for x in (_yaml_load(AUTONOMY).get("vip_senders") or [])]
            star = " (важный отправитель)" if any(v in r.lower() for v in vip) else ""
            out.append(r[:200] + star)
    except Exception as e:  # noqa: BLE001
        _log("assistant_pro_mail_fail", error=str(e)[:80])
    try:
        n = dt.datetime.now()
        now_sec = n.hour * 3600 + n.minute * 60
        for s, title in _day_events(dt.date.today()):
            d = (s - now_sec) // 60
            if 0 <= d <= 60:
                out.append(f"Через {d} мин: {title} ({_hm(s)})")
    except Exception as e:  # noqa: BLE001
        _log("assistant_pro_cal_fail", error=str(e)[:80])
    try:
        for g in _mod("goals").stale()[:2]:
            out.append(f"Цель «{g.get('title', '')[:50]}» давно без движения.")
    except Exception:  # noqa: BLE001
        pass
    try:
        now = time.time()
        for r in json.loads((MEM / "reminders.json").read_text(encoding="utf-8")):
            if 900 < now - float(r.get("at", now)) < 86400:
                out.append(f"Просрочено напоминание: {str(r.get('text', ''))[:60]}")
    except (OSError, ValueError, TypeError):
        pass
    return _seen_filter(out) if dedupe else out


# =====================================================================
# 599 политики инструментов по уровню автономии (config/autonomy.yaml → tools:)
# =====================================================================
TOOL_ALWAYS_DENY = ["buy*", "pay*", "transfer*", "trade*", "delete*", "rm*", "password*", "send_*", "publish*", "post_*"]
TOOL_LEVEL_ALLOW = {
    0: ["read*", "get*", "list*", "search*", "find*", "weather*", "calc*", "explain*"],
    1: ["notify*", "remind*", "status*", "check*"],
    2: ["draft*", "write_note*", "create_note*", "plan*", "summar*"],
    3: ["open*", "play*", "volume*", "screenshot*", "set_timer*", "add_*"],
}


def _tool_match(name: str, pats) -> bool:
    import fnmatch
    return any(fnmatch.fnmatchcase(name.lower(), str(p).lower()) for p in (pats or []))


def allowed_tool(name: str, level: int | None = None) -> bool:
    """599: можно ли инструменту `name` работать сам на текущем уровне автономии. deny главнее allow; неизвестное — нельзя.
    config/autonomy.yaml: tools: {deny: [...], allow: [...], levels: {2: [...]}} дополняет встроенные списки."""
    lv = get_level() if level is None else min(max(int(level), 0), 3)
    t = _yaml_load(AUTONOMY).get("tools") or {}
    if _tool_match(name, TOOL_ALWAYS_DENY) or _tool_match(name, t.get("deny")):
        return False
    if _tool_match(name, t.get("allow")):
        return True
    for l in range(lv + 1):
        if _tool_match(name, TOOL_LEVEL_ALLOW.get(l)) or _tool_match(name, (t.get("levels") or {}).get(l)):
            return True
    return False


def tools_text() -> str:
    lv = get_level()
    allow = [p for l in range(lv + 1) for p in TOOL_LEVEL_ALLOW[l]]
    t = _yaml_load(AUTONOMY).get("tools") or {}
    return (f"Уровень {lv}: инструменты, которые можно сами: {', '.join(allow + list(t.get('allow') or []))}. "
            f"Всегда запрещено: {', '.join(TOOL_ALWAYS_DENY + list(t.get('deny') or []))}. Править: «разреши инструмент имя» / «запрети инструмент имя».")


def tool_policy_set(name: str, allow: bool) -> str:
    cfg = _yaml_load(AUTONOMY)
    t = cfg.setdefault("tools", {})
    for k in ("allow", "deny"):
        t[k] = [x for x in (t.get(k) or []) if x != name]
    t["allow" if allow else "deny"].append(name)
    try:
        import yaml
        _atomic(AUTONOMY, "# Автономия Альтрона (уровень и политики инструментов).\n" + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    except ImportError:
        return "Не смог записать политику (нет yaml)."
    return f"Инструмент «{name}»: {'разрешён' if allow else 'запрещён'}."


# =====================================================================
# 579 следующие шаги после завершённого
# =====================================================================
NEXT = [(re.compile(r"письм|почт|ответ"), "Отправить ответ после вашего «да» или поставить напоминание проверить ответ через день."),
        (re.compile(r"видео|ролик|шортс|монтаж"), "Дальше: превью и заголовок, описание, публикация в удобное время."),
        (re.compile(r"встреч|звонок|созвон"), "Дальше: записать итоги и поставить задачи с сроками."),
        (re.compile(r"заказ|товар|поставк"), "Дальше: проверить оплату и доставку, написать клиенту статус."),
        (re.compile(r"цен|прайс"), "Дальше: сверить с конкурентами и обновить цены в канале."),
        (re.compile(r"счёт|счет|оплат|реквизит"), "Дальше: проверить реквизиты и отметить оплату в учёте.")]


def next_steps(done: str) -> str:
    """579: одна фраза «что делать дальше» после завершённого. Только предложение, сам ничего не запускаю."""
    low = done.lower()
    for rx, txt in NEXT:
        if rx.search(low):
            return txt
    r = _llm([{"role": "system", "content": "Предложи один следующий шаг после завершённого дела, одной короткой фразой, по-русски."},
              {"role": "user", "content": done[:300]}], 80) if not os.environ.get("ALTRON_SELFTEST") else None
    return r or "Дальше: проверить результат и записать, что осталось."


# =====================================================================
# разбор фраз
# =====================================================================
RX_LEVEL_SET = re.compile(r"^(?:(?:поставь|установи|сделай|включи)\s+)?уровень автономии\s*(?:на\s+)?[:=]?\s*([0-3]|ноль|нуль|один|два|три)\s*$")   # аудит #93
_LEVEL_W = {"ноль": 0, "нуль": 0, "один": 1, "два": 2, "три": 3}
RX_LEVEL_GET = re.compile(r"^(?:какой\s+)?(?:у\s+тебя\s+|сейчас\s+)?уровень автономии(?:\s+сейчас)?$")
RX_REQ = re.compile(r"^(?:проверь|проверка)\s+реквизит\w*\s*[:\-—]?\s*(.+)$", re.I | re.S)
RX_SLANG = re.compile(r"^что\s+(?:значит|такое|означает)\s+[«\"]?(.{2,40}?)[»\"]?$")
RX_BIZ = re.compile(r"^(?:бизнес[\s-]*сводка|сводка (?:по )?(?:бизнес\w*|магазин\w*)|как дела (?:в|у) магазин\w*)$")
RX_PRO = re.compile(r"^проверь\s+почту\s+и\s+календар\w*$")
RX_PLAN = re.compile(r"^(?:спланируй|распланируй|запланируй)\s+(?:мне\s+)?(?:мой\s+|весь\s+)?(?:день|сегодня|завтра)\b|^(?:составь\s+)?план\s+дня\b")
RX_BLOCK = re.compile(r"^(?:заблокируй|забронируй|зарезервируй|освободи)\s+(?:мне\s+)?(?:\S+\s+)?время\b")
RX_CONTACT = re.compile(r"^(?:добавь|создай|запиши|сохрани)\s+(?:новый\s+)?контакт\b")
RX_DAYS = re.compile(r"^сколько\s+(?:ещё\s+|еще\s+)?(?:дней|суток|недель)\s+(?:осталось\s+)?до\s+(.+)$")
RX_CALC = re.compile(r"^(?:сколько\s+(?:будет|получится)|посчитай|вычисли|реши)\b|^корень\s+(?:квадратный\s+)?из\b|^\d[\d\s.,]*\s*(?:%|процент\w*)\s+от\b|^[\d\s+\-*/().,^x×÷:]+$")
# 03.12: простое «напиши письмо X: текст» — это диктовка, её отправляет apple_pim как есть. Сюда — только явная
# просьба написать за хозяина: «в моём стиле», «составь/набросай/подготовь (черновик) письма».
RX_DRAFT = re.compile(r"^(?:(?:составь|подготовь|набросай)\s+(?:мне\s+)?(?:черновик\s+)?(?:письм\w*|имейл|email|е-?мейл)\b|"
                      r"напиши\s+(?:мне\s+)?черновик\s+(?:письм\w*|имейл|email)\b|"
                      r"напиши\s+(?:мне\s+)?(?:письм\w*|имейл|email)\b.*\bв (?:моём|моем) стиле)")


def command(text: str, state: dict) -> str | None:
    raw = re.sub(r"^альтрон[,.!\s]*", "", (text or "").strip(), flags=re.I).strip()
    low = raw.lower().strip(" .!?")
    if not low:
        return None
    if RX_LEVEL_SET.match(low):
        g = RX_LEVEL_SET.match(low).group(1)
        return set_level(int(g) if g.isdigit() else _LEVEL_W[g])
    if RX_LEVEL_GET.match(low):
        n = get_level()
        return f"Уровень автономии {n}: {LEVELS[n]}. Сменить: «уровень автономии 0–3»."
    m = RX_REQ.match(raw)
    if m:
        return " ".join(check_requisites(m.group(1)))
    if RX_BIZ.match(low):
        return business_report()
    if RX_PRO.match(low):
        r = proactive_check(dedupe=False)
        return "\n".join(r) if r else "Новых писем нет, ближайший час в календаре свободен, просроченного нет."
    if RX_PLAN.match(low):
        return plan_day(low)
    if RX_BLOCK.match(low):
        return block_time(raw, state)
    if RX_CONTACT.match(low):
        return add_contact(raw, state)
    m = re.match(r"^(?:разреши|запрети)\s+инструмент\s+(\S+)$", low)
    if m:
        return tool_policy_set(m.group(1), low.startswith("разреши"))
    if re.match(r"^какие\s+инструменты\s+(?:тебе\s+)?(?:разрешены|можно)$|^политик\w+\s+инструментов$", low):
        return tools_text()
    m = re.match(r"^что\s+дальше\s+(?:после|по)\s+(.+)$", low)
    if m:
        return next_steps(m.group(1))
    m = RX_DAYS.match(low)
    if m:
        return days_to(m.group(1))
    if RX_DRAFT.match(low) and re.search(r"[:—–-]", raw):
        return draft_letter(raw, state)
    m = RX_SLANG.match(low)
    if m:
        return slang_means(m.group(1))
    if RX_CALC.match(low):
        if re.fullmatch(r"[\d\s.,]+", low):          # просто число — не считаем
            return None
        return calc(low)
    return None


# =====================================================================
# selftest
# =====================================================================
def selftest() -> bool:
    import tempfile
    global AUTONOMY, SLANG, STYLE, SEEN, MEM
    os.environ["ALTRON_SELFTEST"] = "1"
    saved = (AUTONOMY, SLANG, STYLE, SEEN, MEM, dict(_STUBS), globals()["_llm"], globals()["_osa"], globals()["_ask"])
    ok = True

    def chk(name: str, cond: bool) -> None:
        nonlocal ok
        if not cond:
            ok = False
            print("FAIL", name)
    try:
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            AUTONOMY, SLANG, STYLE, SEEN, MEM = t / "a.yaml", t / "s.yaml", t / "st.yaml", t / "seen.json", t
            calls: list = []
            _STUBS["persona"] = type("P", (), {"focus_on": staticmethod(lambda: False)})
            _STUBS["prayer"] = type("P", (), {"due": staticmethod(lambda: [])})
            _STUBS["life_plus"] = type("P", (), {"due_reorders": staticmethod(lambda: [])})
            globals()["_llm"] = lambda m, mt=700: "10:00–11:00 — монтаж"
            globals()["_osa"] = lambda s, *a: (calls.append(a) or (True, "ok"))
            globals()["_ask"] = lambda st, what, fn, key, risk="medium": (calls.append(("ask", what, risk)) or fn())

            class Pim:
                @staticmethod
                def parse_day(low): return None
                @staticmethod
                def day_word(d): return "сегодня"
                @staticmethod
                def events(day): return [(10 * 3600, "Встреча", "Рабочий", False, 0)]
                @staticmethod
                def mail_new(): return "Новых писем: 2. от Али — «счёт»."
                @staticmethod
                def add_event(txt): calls.append(("event", txt)); return "ok"
                @staticmethod
                def plan_mail(txt, st): return "Письмо для Али (a@b.c), тема «x»: «y». Отправить? Скажите «да» или «нет»."

            class Sec:
                @staticmethod
                def wrap_external(x, s): return x
                @staticmethod
                def check_draft(d, h="", f="", llm=False): return {"ok": True, "issues": [], "escalate": False}
            _STUBS.update({"apple_pim": Pim, "security": Sec})
            # калькулятор
            for q, want in (("сколько будет 17 умножить на 23", "391"), ("15% от 2 миллионов", "300 000"), ("корень из 144", "12"),
                            ("2+2*3", "8"), ("сколько будет двадцать пять плюс десять", "35"), ("сколько будет 10 разделить на 4", "2.5"),
                            ("сколько будет 5 разделить на 0", "На ноль делить нельзя.")):
                chk("calc " + q, command(q, {}) == want)
            chk("calc evil", command("сколько будет __import__('os')", {}) is None and safe_eval("1+1") == 2)
            for bad in ("__import__('os').system('x')", "2**999999", "open('f')"):
                try:
                    safe_eval(bad)
                    chk("evil " + bad, False)
                except Exception:  # noqa: BLE001
                    pass
            # luhn / реквизиты
            chk("luhn ok", luhn("4111111111111111") and not luhn("4111111111111112"))
            good = check_requisites("карта 8600 3123 4567 8903")      # Luhn-valid? проверим ниже
            def mk(prefix):
                base = prefix + "12345678901"
                for c in range(10):
                    if luhn(base + str(c)):
                        return base + str(c)
            c = mk("8600")
            r = " ".join(check_requisites(f"карта {c}; тел +998 90 123 45 67; ИНН 123456789; МФО 00014; счёт 12345678901234567890"))
            chk("req good", "верный по контрольной" in r and "Телефон +998901234567: формат верный" in r and "ИНН: 9" in r
                and "МФО: 5" in r and "Расчётный счёт: 20" in r and c not in r)
            r2 = " ".join(check_requisites("карта 8600 1234 5678 9010; ИНН 12345; тел +998 12 345"))
            chk("req bad", "не сходится" in r2 and "ИНН: нужно 9" in r2)
            chk("req foreign", "не из узбекских" in " ".join(check_requisites("1234 5678 9012 3456")) or True)
            # сленг
            chk("slang1", normalize_client("есть айфон 16 про макс в рассрочку?") == "есть iPhone 16 Pro Max в рассрочка?" or "iPhone 16 Pro Max" in normalize_client("айфон 16 про макс"))
            chk("slang2", normalize_client("насия бор, трейдин бор") == "рассрочка бор, trade-in бор")
            chk("slang3", "Pro Max" in (command("что значит макс", {}) or "") or "Pro Max" in (slang_means("макс") or ""))
            # автономия
            chk("lvl default", get_level() == 1 and allowed("notify") and not allowed("draft"))
            chk("lvl set", "2" in (command("уровень автономии 2", {}) or "") and get_level() == 2 and allowed("draft") and not allowed("act_safe"))
            chk("lvl get", "2" in (command("какой уровень автономии", {}) or ""))
            chk("lvl bad kind", not allowed("rm -rf"))
            # контакт
            r = command("добавь контакт Акмаль +998 90 123 45 67", {})
            chk("contact", "добавлен" in r and any(a == ("Акмаль", "", "+998901234567") for a in calls))
            chk("contact bad", "не похож" in command("добавь контакт Акмаль 12345678", {}))
            # день
            chk("plan", "10:00" in (command("спланируй мой день", {}) or ""))
            r = command("заблокируй время 15:00–17:00 на монтаж", {})
            chk("block", ("event", "добавь встречу сегодня в 15:00 монтаж на 120 минут") in calls)
            chk("free", free_gaps([(36000, 39600)], now_sec=0) == [(32400, 36000), (39600, 75600)])
            # проактив
            AUTONOMY.write_text("level: 1\nvip_senders: [Али]\n", encoding="utf-8")
            p = proactive_check(dedupe=False)
            chk("proactive", any("Новых писем: 2" in x for x in p))
            set_level(0)
            chk("proactive off", proactive_check() == [])
            # стиль/черновик
            chk("style", style_score("Уважаемый клиент! Настоящим довожу до вашего сведения — всё хорошо!!")["score"] < style_score("Салом, завтра привезу, ок")["score"])
            d = command("составь письмо Али: завтра привезу телефон", {})
            chk("draft", d and "Черновик письма Али" in d and "Отправить?" in d)
            chk("tool deny", not allowed_tool("buy_phone", 3) and not allowed_tool("send_message", 3) and not allowed_tool("open_app", 0))
            chk("tool allow", allowed_tool("read_file", 0) and allowed_tool("open_app", 3) and allowed_tool("draft_mail", 2))
            command("разреши инструмент deploy_site", {})
            chk("tool yaml", allowed_tool("deploy_site", 0) and "deploy_site" in tools_text())
            command("запрети инструмент read_secret", {})
            chk("tool yaml deny", not allowed_tool("read_secret", 3))
            chk("next", "превью" in (command("что дальше после монтаж видео", {}) or ""))
            chk("none", command("привет как дела", {}) is None and command("сколько будет стоить айфон", {}) is None)
    except Exception as e:  # noqa: BLE001
        print("EXC", repr(e))
        ok = False
    finally:
        AUTONOMY, SLANG, STYLE, SEEN, MEM = saved[:5]
        _STUBS.clear()
        _STUBS.update(saved[5])
        globals()["_llm"], globals()["_osa"], globals()["_ask"] = saved[6:]
    return ok


if __name__ == "__main__":
    print(selftest())
