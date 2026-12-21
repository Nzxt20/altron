"""10 000 проверочных фраз из шаблонов (20.12.2026, хозяин: «216 фраз мало — 10 000, сам учи»).

Генератор собирает команды так, как их реально говорят и как их коверкает распознавание: вежливые обороты, слова-паразиты,
числа словами, опечатки Whisper, транслит, узбекский. У каждой фразы — ожидание в формате tools/bench.py.
Прогон идёт в песочнице стенда (Мак не трогается) и БЕЗ облачного мозга: меряем то, что Альтрон понимает сам, мгновенно
и бесплатно. Колонка «звал мозг» — сколько фраз без мозга не обошлись.

  venv/bin/python tools/train10k.py                     — все 10 000, отчёт reports/train10k-<дата>.md
  venv/bin/python tools/train10k.py --sample 1000       — каждая 10-я (быстро, для цикла правок)
  venv/bin/python tools/train10k.py --group open,calc   — только группы
  venv/bin/python tools/train10k.py --list 20           — показать 20 случайных фраз, ничего не запускать
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# ------------------------------------------------------------------ числа словами
_ON = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять", "одиннадцать", "двенадцать",
       "тринадцать", "четырнадцать", "пятнадцать", "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_TE = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто"]
_HU = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот"]


def words(n: int) -> str:
    if n < 20:
        return _ON[n]
    if n < 100:
        return _TE[n // 10] + (" " + _ON[n % 10] if n % 10 else "")
    if n < 1000:
        return _HU[n // 100] + (" " + words(n % 100) if n % 100 else "")
    th, rest = divmod(n, 1000)
    if th == 1:
        head = "тысяча"
    elif th == 2:
        head = "две тысячи"
    elif th in (3, 4):
        head = words(th) + " тысячи"
    else:
        head = words(th) + " тысяч"
    return head + (" " + words(rest) if rest else "")


def fmt(v: float) -> str:
    """Как отвечает understand.calc: «1 024», «12,5» → кусок regex."""
    if abs(v - round(v)) < 1e-9:
        s = f"{round(v):,}".replace(",", " ")
    else:
        s = f"{v:,.4f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return s.replace(" ", " ?").replace("-", r"\-")


# ------------------------------------------------------------------ кирпичики
PRE = ["", "", "", "", "пожалуйста, ", "слушай, ", "а ", "ну ", "так, ", "Альтрон, ", "эй, ", "давай, ", "быстро ", "будь добр, "]
POST = ["", "", "", "", " пожалуйста", ", пожалуйста", " быстро", " сейчас", " прямо сейчас", " давай", ".", "!"]
HM = r"r:\d{1,2}[:.]\d\d"
C: list[dict] = []


def add(say: str, spec: str, group: str, tpl: str) -> None:
    C.append({"say": say.strip(), "spec": spec, "group": group, "tpl": tpl})


def wrap(R: random.Random, core: str) -> str:
    return R.choice(PRE) + core + R.choice(POST)


def lat(s: str) -> bool:
    return bool(re.match(r"[a-z]", s))


def gen_calc(R: random.Random, n: int) -> None:
    lead = ["сколько будет ", "сколько будет ", "сколько будет ", "", "посчитай ", "а сколько будет ", "сколько получится ",
            "скажи, сколько будет ", "чему равно ", "вычисли ", "Сколько будет "]
    tail = ["", "", "", "", "?", ", ответь коротко", ", только число"]
    ops = [("плюс", "+"), ("минус", "-"), ("умножить на", "*"), ("разделить на", "/"), ("на", "*"), ("поделить на", "/"),
           ("прибавить", "+"), ("отнять", "-")]
    num = lambda x: words(x) if R.random() < 0.6 else str(x)   # noqa: E731
    for _ in range(n):
        kind = R.random()
        if kind < 0.62:
            w, sign = R.choice(ops)
            if sign == "/":
                b = R.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 20, 25, 50, 100])
                a = b * R.randint(2, 60)
            elif sign == "*":
                a, b = R.randint(2, 99), R.randint(2, 30)
            else:
                a, b = R.randint(1, 2500), R.randint(1, 900)
            v = {"+": a + b, "-": a - b, "*": a * b, "/": a / b}[sign]
            ld = R.choice(lead)
            if w == "на" and not ld:
                ld = "сколько будет "
            add(f"{ld}{num(a)} {w} {num(b)}{R.choice(tail)}", rf"r:(?<![\d,]){fmt(v)}(?![\d,])", "calc", f"a {w} b")
        elif kind < 0.74:
            p, base = R.choice([5, 10, 15, 20, 25, 30, 40, 50, 75]), R.choice([100, 200, 300, 400, 500, 800, 1000, 2000, 5000, 12000])
            pw = R.choice([f"{words(p)} процентов", f"{p}%", f"{p} процентов"])
            add(f"{R.choice(lead)}{pw} от {num(base)}{R.choice(tail)}", rf"r:(?<![\d,]){fmt(p * base / 100)}(?![\d,])", "calc", "процент от")
        elif kind < 0.84:
            t = {"дважды": 2, "трижды": 3, "пятью": 5, "шестью": 6, "семью": 7, "восемью": 8, "девятью": 9}
            k = R.choice(list(t))
            b = R.randint(2, 9)
            add(f"{R.choice(['', 'сколько будет ', 'а '])}{k} {words(b)}{R.choice(['', '?'])}", rf"r:(?<![\d,]){t[k] * b}(?![\d,])",
                "calc", "таблица умножения")
        elif kind < 0.92:
            how, pw = R.choice([("в квадрате", 2), ("в кубе", 3), ("во второй степени", 2), ("в третьей степени", 3)])
            a = R.randint(2, 12) if pw == 3 else R.randint(2, 30)
            add(f"{R.choice(lead)}{num(a)} {how}{R.choice(tail)}", rf"r:(?<![\d,]){fmt(a ** pw)}(?![\d,])", "calc", "степень")
        else:
            a = R.randint(2, 40)
            add(f"{R.choice(['', 'сколько будет ', 'чему равен '])}{R.choice(['корень из', 'квадратный корень из'])} {num(a * a)}{R.choice(['', '?'])}",
                rf"r:(?<![\d,]){a}(?![\d,])", "calc", "корень")


APPS = {   # ожидание → как называют (в конце — как слышит Whisper / транслит)
    r"~open:.*Calculator": ["калькулятор", "калькулятор", "calculator", "калькулятора", "kalkulyator"],
    r"~open:.*Safari": ["сафари", "Safari", "сафари браузер", "safari"],
    r"~open:.*Notes": ["заметки", "заметки", "notes"],
    r"~open:.*Telegram": ["телеграм", "Telegram", "телеграмм", "telegram"],
    r"~open:.*(Chrome|chrome)": ["хром", "Chrome", "гугл хром", "Google Chrome", "xrom"],
    r"~open:.*Calendar": ["календарь"],
    r"~open:.*Terminal": ["терминал", "Terminal"],
    r"~open:.*(Settings|Preferences|настройк)": ["настройки", "системные настройки"],
    r"~open:.*youtube": ["ютуб", "YouTube", "ютюб", "ютуп", "ю туб", "youtube", "yutub"],
    r"~open:.*google": ["гугл", "Google", "google"],
    r"~open:.*instagram": ["инстаграм", "Instagram", "инстаграмм"],
    r"~open:.*(chatgpt|ChatGPT|openai)": ["чат gpt", "ChatGPT", "чат джипити", "чатгпт"],
    r"~open:.*facebook": ["фейсбук", "Facebook"],
    r"~open:.*wikipedia": ["википедию", "википедия"],
    r"~open:.*(mail\.google|gmail)": ["gmail", "джимейл"],
    r"~open:.*tiktok": ["тикток", "TikTok"],
}
SITES = ("youtube", "google", "instagram", "chatgpt", "facebook", "wikipedia", "gmail", "tiktok")
OPEN_FORMS = ["открой {x}", "открой {x}", "открой {x}", "запусти {x}", "открой мне {x}", "открой-ка {x}", "можешь открыть {x}?",
              "открой, пожалуйста, {x}", "мне нужен {x}", "хочу открыть {x}", "аткрой {x}", "отрой {x}", "Открой. {X}.", "откройте {x}",
              "otkroy {x}", "зайди в {x}", "включи {x}", "открой приложение {x}", "покажи {x}", "давай открой {x}", "{x} открой",
              "{x}ni och", "{x}ни оч", "надо открыть {x}", "открой {x} пожалуйста"]


def gen_open(R: random.Random, n: int) -> None:
    keys = list(APPS)
    for _ in range(n):
        spec = R.choice(keys)
        name = R.choice(APPS[spec])
        form = R.choice(OPEN_FORMS)
        site = any(s in spec for s in SITES)
        if form.startswith(("зайди в", "покажи", "включи")) and not site:
            form = "запусти {x}"
        if form == "открой приложение {x}" and site:
            form = "открой {x}"
        if form in ("{x}ni och", "{x}ни оч"):
            if " " in name or lat(name) != (form == "{x}ni och"):
                form = "открой {x}"
        if form == "мне нужен {x}" and name not in ("калькулятор", "терминал", "календарь", "хром", "телеграм", "ютуб"):
            form = "открой {x}"
        say = form.replace("{x}", name).replace("{X}", name[:1].upper() + name[1:])
        pre = "" if form[0].isupper() or form.startswith(("{x}", "otkroy")) else R.choice(PRE[:10])
        add(pre + say, spec, "open", form)


REL = [("громче", "~volume:"), ("погромче", "~volume:"), ("сделай громче", "~volume:"), ("сделай погромче", "~volume:"),
       ("прибавь звук", "~volume:"), ("прибавь громкость", "~volume:"), ("добавь громкости", "~volume:"), ("потише", "~volume:"),
       ("тише", "~volume:"), ("сделай тише", "~volume:"), ("сделай потише", "~volume:"), ("убавь звук", "~volume:"),
       ("убавь громкость", "~volume:"), ("сделай по громче", "~volume:"), ("сделай по тише", "~volume:"), ("чуть громче", "~volume:"),
       ("чуть тише", "~volume:"), ("ovozni balandroq qil", "~volume:"), ("ovozni pasaytir", "~volume:"), ("овозни баланд қил", "~volume:"),
       ("sdelay gromche", "~volume:"), ("sdelay potishe", "~volume:"), ("звук погромче", "~volume:"), ("звук потише", "~volume:"),
       ("ярче", "~brightness:"), ("сделай ярче", "~brightness:"), ("сделай экран ярче", "~brightness:"), ("прибавь яркость", "~brightness:"),
       ("темнее", "~brightness:"), ("сделай темнее", "~brightness:"), ("убавь яркость", "~brightness:"), ("сделай экран темнее", "~brightness:"),
       ("yorug'likni oshir", "~brightness:"), ("выключи звук", "$muted=True || r:без звука"), ("включи звук", "$muted=False || ~volume:|mute:"),
       ("без звука", "$muted=True || r:без звука"), ("убери звук", "$muted=True || r:без звука"), ("ovozni o'chir", "$muted=True || r:без звука"),
       ("включи тёмную тему", "$dark=True"), ("включи темную тему", "$dark=True"), ("сделай тёмную тему", "$dark=True"),
       ("поставь тёмный режим", "$dark=True || ~dark:true"), ("включи светлую тему", "$dark=False"), ("сделай тему светлой", "$dark=False"),
       ("выключи тёмную тему", "$dark=False"), ("включи ночной режим", "$dark=True || ~dark:true"), ("тёмная тема", "$dark=True || ~dark:true"),
       ("vklyuchi temnuyu temu", "$dark=True"), ("сделай скриншот", "~screencapture|key:|osa:|shell: || skill"),
       ("сделай снимок экрана", "~screencapture|key:|osa:|shell: || skill"), ("скриншот", "~screencapture|key:|osa:|shell: || skill"),
       ("skrinshot qil", "~screencapture|key:|osa:|shell: || skill"), ("поставь на паузу", "~key:|osa:|event: || skill"),
       ("пауза", "~key:|osa:|event: || skill"), ("следующий трек", "~key:|osa:|event: || skill"),
       ("следующая песня", "~key:|osa:|event: || skill"), ("сверни все окна", "~key:|osa:|hide:"), ("покажи рабочий стол", "~key:|osa:|hide:")]


def gen_level(R: random.Random, n: int) -> None:
    forms = ["громкость на {n}", "громкость {n}", "сделай громкость {n}", "поставь громкость на {n}", "звук на {n}", "сделай звук на {n}",
             "громкость на {n} процентов", "поставь звук {n}", "громкост на {n}", "установи громкость {n}", "громкость сделай {n}",
             "сделай громкость на {n} процентов"]
    bforms = ["яркость на {n}", "яркость {n}", "сделай яркость {n}", "поставь яркость на {n}", "яркость на {n} процентов", "яркост на {n}"]
    for _ in range(n):
        k = R.random()
        if k < 0.40:
            v = R.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 90, 100])
            f = R.choice(forms)
            add(wrap(R, f.replace("{n}", str(v) if R.random() < 0.5 else words(v))), f"$volume={v}", "level", f)
        elif k < 0.44:
            v = R.choice([10, 20, 30, 40, 50, 60, 70, 80])
            add(R.choice([f"gromkost na {v}", f"громкость на {v}%", f"Громкость на {v}%."]), f"$volume={v}", "level", "gromkost/%")
        elif k < 0.56:
            v = R.choice([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
            f = R.choice(bforms)
            add(wrap(R, f.replace("{n}", str(v) if R.random() < 0.5 else words(v))), f"~brightness:{v / 100:.2f}", "level", f)
        else:
            say, spec = R.choice(REL)
            add(say if lat(say) else wrap(R, say), spec, "level", say)


def gen_clock(R: random.Random, n: int) -> None:
    t = ["который час", "сколько времени", "сколько сейчас времени", "который сейчас час", "время сколько", "скажи время",
         "сколько сейчас на часах", "который час сейчас", "подскажи время", "сколько время", "kotoriy chas", "skolko vremeni",
         "soat necha", "soat nechchi bo'ldi", "hozir soat necha", "соат неччи", "vaqt necha bo'ldi", "kotoriy chas seychas",
         "скажи который час", "сколько времени сейчас"]
    num = r"r:декабр|\b\d{1,2}\b"
    wd = r"r:понедельник|вторник|сред|четверг|пятниц|суббот|воскресень"
    d = [("какое сегодня число", num), ("какой сегодня день недели", wd), ("какой сегодня день", wd + "|декабр"), ("сегодня какое число", num),
         ("какая сегодня дата", num), ("число сегодня какое", num), ("какой сейчас год", r"r:20\d\d"),
         ("какой сейчас месяц", r"r:январ|феврал|март|апрел|май|июн|июл|август|сентябр|октябр|ноябр|декабр"), ("какое завтра число", r"r:завтра"),
         ("какой завтра день недели", r"r:завтра"), ("какой день был вчера", r"r:вчера"), ("сколько дней до нового года", r"r:\d+ д"),
         ("сколько осталось до нового года", r"r:\d+ д"), ("bugun nechanchi sana", num), ("kakoe segodnya chislo", num), ("какой год", r"r:20\d\d"),
         ("какое послезавтра число", r"r:послезавтра"), ("какое число сегодня", num)]
    pre = ["", "", "а ", "слушай, ", "Альтрон, ", "ну ", "скажи, "]
    for _ in range(n):
        if R.random() < 0.55:
            say = R.choice(t)
            add(say + R.choice(["", "?"]) if lat(say) or say.startswith("соат") else R.choice(pre) + say + R.choice(["", "?", ""]), HM, "clock", say)
        else:
            say, spec = R.choice(d)
            add(say if lat(say) else R.choice(pre) + say + R.choice(["", "?", ""]), spec, "clock", say)


def gen_voice(R: random.Random, n: int) -> None:
    sl = ["спи", "спать", "засыпай", "усни", "отдыхай", "отключись", "выключись", "ложись спать", "иди спать", "спокойной ночи", "uxla",
          "ухла", "Супат", "отключайся", "выключайся", "можешь отдыхать", "поспи"]
    pre = ["", "", "всё, ", "ладно, ", "давай ", "ну ", "хватит, ", "Альтрон, ", "пока что ", "окей, ", "можешь ", "теперь "]
    post = ["", "", ".", "!", " пока", " уже", " давай"]
    lang = [("говори на узбекском", "uz"), ("перейди на узбекский", "uz"), ("говори по-узбекски", "uz"), ("давай на узбекском", "uz"),
            ("отвечай на узбекском", "uz"), ("o'zbekcha gapir", "uz"), ("узбекча гапир", "uz"), ("перейди на узбетский", "uz"),
            ("переключись на узбекский", "uz"), ("разговаривай на узбекском", "uz"), ("говори по-русски", "ru"), ("перейди на русский", "ru"),
            ("ruscha gapir", "ru"), ("отвечай на русском", "ru"), ("говори на русском", "ru"), ("говори на английском", "en"),
            ("отвечай по-английски", "en"), ("перейди на английский", "en"), ("давай на английском", "en"), ("говори по-английски", "en")]
    for _ in range(n):
        if R.random() < 0.6:
            core = R.choice(sl)
            p = R.choice(pre)
            if core.split()[0] in ("можешь", "ложись", "иди", "спокойной") and p.strip(" ,") in ("можешь", "давай", "пока что", "теперь"):
                p = ""
            say = (p + core + R.choice(post)).strip()
            add(say if len(say.split()) <= 5 else core, "v:sleep", "voice", core)
        else:
            say, code = R.choice(lang)
            add(R.choice(["", "", "Альтрон, ", "а теперь ", "пожалуйста, "]) + say + R.choice(["", ".", "!"]), f"v:lang={code}", "voice", say)


def gen_remind(R: random.Random, n: int) -> None:
    what = ["выпить воды", "позвонить маме", "проверить почту", "выключить плиту", "выложить видео", "сделать перерыв", "купить хлеб",
            "написать брату", "про встречу", "забрать посылку", "зарядить телефон", "снять обзор", "ответить клиенту", "про тренировку"]
    for _ in range(n):
        k = R.random()
        m = R.choice([1, 2, 3, 5, 10, 15, 20, 30, 40, 45])
        mm = str(m) if R.random() < 0.5 else re.sub(r"\bдва$", "две", re.sub(r"\bодин$", "одну", words(m)))
        unit = "минуту" if m % 10 == 1 and m != 11 else ("минуты" if m % 10 in (2, 3, 4) and m not in (12, 13, 14) else "минут")
        if k < 0.3:
            f = R.choice(["поставь таймер на {m} {u}", "таймер на {m} {u}", "засеки {m} {u}", "таймер {m} {u}", "поставь таймер {m} {u}",
                          "включи таймер на {m} {u}"])
            add(wrap(R, f.replace("{m}", mm).replace("{u}", unit)), "skill", "remind", f)
        elif k < 0.7:
            f = R.choice(["напомни через {m} {u} {w}", "через {m} {u} напомни {w}", "напомни мне через {m} {u} {w}",
                          "поставь напоминание через {m} {u} {w}"])
            add(wrap(R, f.replace("{m}", mm).replace("{u}", unit).replace("{w}", R.choice(what))), "skill", "remind", f)
        else:
            h = R.choice([7, 8, 9, 10, 12, 15, 18, 20, 21])
            f = R.choice(["напомни завтра в {h} {w}", "напомни в {h}:00 {w}", "напомни сегодня в {h} {w}", "напомни в {h} часов {w}",
                          "напомни завтра утром {w}", "напомни вечером {w}", "напомни в пятницу в {h} {w}", "разбуди меня в {h} утра"])
            add(wrap(R, f.replace("{h}", str(h)).replace("{w}", R.choice(what))), "skill", "remind", f)


def gen_talk(R: random.Random, n: int) -> None:
    topics = ["танки", "космос", "Самарканд", "искусственный интеллект", "айфон", "Blender", "историю Узбекистана", "монтаж видео", "плов",
              "чёрные дыры", "процессоры", "Тамерлана", "YouTube", "футбол", "погоду на Марсе", "электромобили", "линкор Бисмарк", "нейросети"]
    things = ["вайфай", "блютус", "оперативная память", "диафрагма", "рендеринг", "кодек", "нейросеть", "процессор", "яркость экрана в нитах",
              "тёмная тема", "громкость в децибелах", "скриншот", "калькулятор", "браузер", "терминал"]
    forms = [("расскажи про {t}", topics), ("расскажи коротко про {t}", topics), ("что ты думаешь про {t}", topics), ("дай три факта про {t}", topics),
             ("что такое {t}", things), ("объясни, что такое {t}", things), ("зачем нужен {t}", things), ("как работает {t}", things),
             ("почему {t} так называется", things), ("кто придумал {t}", things), ("чем отличается {t} от других", things),
             ("как открыть {t} на айфоне", things), ("как сделать {t} на винде", things), ("стоит ли выключать {t} на ночь", things),
             ("как дела", None), ("как ты", None), ("что нового", None), ("расскажи анекдот", None), ("спасибо", None), ("ты молодец", None),
             ("привет", None), ("доброе утро", None), ("как настроение", None), ("чем занимаешься", None), ("мне скучно", None),
             ("я устал сегодня", None), ("посоветуй фильм", None), ("кто ты", None), ("ты меня слышишь", None), ("salom", None),
             ("qalaysan", None), ("rahmat", None), ("я вчера открыл ютуб и залип", None), ("мой друг закрыл магазин", None),
             ("как думаешь, стоит ли выключить уведомления", None), ("что лучше, хром или сафари", None), ("напиши короткое поздравление другу", None),
             ("придумай название для канала", None), ("дай идеи для видео", None), ("переведи слово привет на английский", None)]
    for _ in range(n):
        f, pool = R.choice(forms)
        say = f.replace("{t}", R.choice(pool)) if pool else f
        add(R.choice(["", "", "", "слушай, ", "а ", "Альтрон, ", "скажи, "]) + say + R.choice(["", "?", ".", ""]), "chat || skill", "talk", f)


def gen_noise(R: random.Random, n: int) -> None:
    junk = ["Угу", "Ага", "Так", "Ммм", "Thank you", "Bye", "Ну вот", "Э", "Да нет", "Music", "Hmm, okay", "Алло", "Субтитры сделал DimaTorzok",
            "Продолжение следует", "Спасибо за просмотр", "Редактор субтитров А.Семкин", "I wanna go", "Very nice", "Ай, и ба", "Би",
            "Oluziasa yanan mo", "Söjjuju", "TXN5, 5", "162 l. 162 l.", "Uçakta", "Gizat, Mishki", "Ola d'eux, Tama", "Al tzoro, pa izli",
            "i Aluminium, i Zanacalem", "Мамнах живу голус джорбе", "О, лад, ты мне горжал", "Он заканет", "Испунных ласточек из Умейна",
            "jaanatari", "Allo? So", "Ale to w przygodniach", "Saat yedi, dokuz", "you", "Okay", "Ha", "Вот так вот", "Ну да", "Понятно",
            "Subscribe", "Bell", "ла ла ла", "тсс", "ой", "эээ", "кхм"]
    syl = ["ма", "жу", "ка", "ло", "ти", "ба", "ну", "го", "се", "ра", "чи", "ду", "ёк", "ша", "ол", "ум"]
    for _ in range(n):
        if R.random() < 0.6:
            add(R.choice(junk) + R.choice(["", ".", "...", "?", ",", "!"]), "noact", "noise", "мусор Whisper")
        else:
            add(" ".join("".join(R.choice(syl) for _ in range(R.randint(1, 3))) for _ in range(R.randint(1, 4))).capitalize() + R.choice([".", "?", ""]),
                "noact", "noise", "случайные слоги")


# ---- 21.12: вторая тысяча шаблонов — закрыть программу, поиск в интернете, папки, музыка, погода
CLOSE_APPS = ["хром", "Chrome", "сафари", "телеграм", "Telegram", "калькулятор", "заметки", "календарь", "терминал", "телеграмм", "ютуб",
              "браузер", "настройки", "музыку", "xrom", "telegram"]
CLOSE_FORMS = ["закрой {x}", "закрой {x}", "закрой {x}", "выключи {x}", "закрой приложение {x}", "{x} закрой", "закрой-ка {x}",
               "можешь закрыть {x}?", "закрой, пожалуйста, {x}", "закрой мне {x}", "закройте {x}", "зокрой {x}", "zakroy {x}",
               "надо закрыть {x}", "хочу закрыть {x}", "выйди из {x}", "{x}ni yop", "{x}ни ёп", "закрой программу {x}", "убери {x}"]


def gen_close(R: random.Random, n: int) -> None:
    for _ in range(n):
        name, form = R.choice(CLOSE_APPS), R.choice(CLOSE_FORMS)
        if form in ("{x}ni yop", "{x}ни ёп") and (" " in name or lat(name) != (form == "{x}ni yop")):
            form = "закрой {x}"
        if form in ("выключи {x}", "убери {x}", "выйди из {x}") and name in ("музыку", "ютуб", "настройки"):
            form = "закрой {x}"
        if name == "музыку" and form != "закрой {x}":
            name = "хром"
        if form == "выйди из {x}":
            name = {"хром": "хрома", "сафари": "сафари", "телеграм": "телеграма", "калькулятор": "калькулятора"}.get(name, None) or "телеграма"
        say = form.replace("{x}", name)
        pre = "" if lat(say) or form.startswith("{x}") else R.choice(PRE[:10])
        add(pre + say + ("" if say.endswith("?") else R.choice(POST)), "~quit:|osa: || r:не запущен|не открыт|уже закрыт", "close", form)


def gen_find(R: random.Random, n: int) -> None:
    what = ["рецепт плова", "новости про айфон", "цену Samsung Galaxy S26", "погоду в Ташкенте", "курс доллара", "обзор Xiaomi 17",
            "как обновить макбук", "расписание поездов Самарканд Ташкент", "лучшие камеры для блога", "характеристики танка Т-90",
            "когда выйдет iPhone 18", "уроки Blender", "музыку для видео без авторских прав", "билеты в Стамбул", "историю Регистана"]
    forms = ["найди в интернете {w}", "найди в интернете {w}", "поищи в интернете {w}", "загугли {w}", "найди в гугле {w}", "погугли {w}",
             "поищи в гугле {w}", "найди в сети {w}", "поищи {w} в интернете", "найди {w} в интернете", "интернетдан {w} top",
             "naydi v internete {w}", "посмотри в интернете {w}", "можешь найти в интернете {w}?", "мне нужно найти в интернете {w}",
             "найди мне в интернете {w}", "найди, пожалуйста, в интернете {w}", "глянь в интернете {w}"]
    for _ in range(n):
        f = R.choice(forms)
        say = f.replace("{w}", R.choice(what))
        pre = "" if lat(say) or say.startswith("интернетдан") else R.choice(PRE[:10])
        add(pre + say + ("" if say.endswith("?") else R.choice(POST[:8])), "skill || ~open:", "find", f)


def gen_folder(R: random.Random, n: int) -> None:
    fold = [("загрузки", "Downloads"), ("загрузок", "Downloads"), ("рабочий стол", "Desktop"), ("документы", "Documents"),
            ("документов", "Documents"), ("downloads", "Downloads"), ("скачанное", "Downloads")]
    forms = ["открой папку {x}", "открой папку {x}", "покажи папку {x}", "открой {x}", "открой мне папку {x}", "зайди в папку {x}",
             "открой-ка папку {x}", "можешь открыть папку {x}?", "папку {x} открой", "аткрой папку {x}", "покажи что в папке {x}",
             "otkroy papku {x}", "открой папку с {x}", "хочу открыть папку {x}"]
    for _ in range(n):
        (name, eng), f = R.choice(fold), R.choice(forms)
        if f == "открой {x}" and name in ("загрузок", "документов", "скачанное"):
            name, eng = "загрузки", "Downloads"
        if f in ("открой папку с {x}", "покажи что в папке {x}"):
            name, eng = R.choice([("загрузками", "Downloads"), ("документами", "Documents")]) if "с {x}" in f else R.choice(
                [("загрузки", "Downloads"), ("документы", "Documents")])
        if name in ("загрузок", "документов") and f not in ("открой папку {x}", "покажи папку {x}", "зайди в папку {x}"):
            name = "загрузки" if eng == "Downloads" else "документы"
        say = f.replace("{x}", name)
        pre = "" if lat(say) or f.startswith("папку") else R.choice(PRE[:10])
        add(pre + say + ("" if say.endswith("?") else R.choice(POST)), f"~open:.*{eng}|osa:.*Finder", "folder", f)


def gen_media(R: random.Random, n: int) -> None:
    items = [("включи музыку", "~osa:|open:|key: || skill"), ("поставь музыку", "~osa:|open:|key: || skill"),
             ("включи какую-нибудь музыку", "~osa:|open:|key: || skill"), ("музыку включи", "~osa:|open:|key: || skill"),
             ("хочу послушать музыку", "~osa:|open:|key: || skill"), ("запусти музыку", "~osa:|open:|key: || skill"),
             ("останови музыку", "~osa:|key:|event: || skill"), ("выключи музыку", "~osa:|key:|event:|quit: || skill"),
             ("поставь музыку на паузу", "~osa:|key:|event: || skill"), ("пауза", "~key:|osa:|event: || skill"),
             ("поставь на паузу", "~key:|osa:|event: || skill"), ("продолжи", "~key:|osa:|event: || skill || chat"),
             ("следующий трек", "~key:|osa:|event: || skill"), ("следующая песня", "~key:|osa:|event: || skill"),
             ("переключи песню", "~key:|osa:|event: || skill"), ("другую песню", "~key:|osa:|event: || skill"),
             ("предыдущий трек", "~key:|osa:|event: || skill"), ("предыдущая песня", "~key:|osa:|event: || skill"),
             ("верни прошлую песню", "~key:|osa:|event: || skill"), ("musiqani yoq", "~osa:|open:|key: || skill"),
             ("musiqani o'chir", "~osa:|key:|event:|quit: || skill"), ("keyingi qo'shiq", "~key:|osa:|event: || skill"),
             ("vklyuchi muziku", "~osa:|open:|key: || skill"), ("sleduyushiy trek", "~key:|osa:|event: || skill")]
    for _ in range(n):
        say, spec = R.choice(items)
        add(say if lat(say) else wrap(R, say), spec, "media", say)


def gen_weather(R: random.Random, n: int) -> None:
    city = ["в Ташкенте", "в Самарканде", "в Бухаре", "в Москве", "в Стамбуле", "в Дубае", "", ""]
    forms = ["какая погода {c}", "какая сегодня погода {c}", "какая завтра погода {c}", "что с погодой {c}", "погода {c}", "сколько градусов {c}",
             "будет ли дождь {c}", "какая температура {c}", "как там погода {c}", "скажи погоду {c}", "прогноз погоды {c}",
             "холодно ли сегодня {c}", "ob-havo qanday", "bugun havo qanday", "kakaya pogoda", "какая погода на улице", "нужен ли зонт сегодня"]
    for _ in range(n):
        f = R.choice(forms)
        say = f.replace("{c}", R.choice(city)).strip()
        pre = "" if lat(say) else R.choice(["", "", "а ", "слушай, ", "Альтрон, ", "скажи, ", "ну "])
        add(pre + say + R.choice(["", "?", ""]), "chat || skill || r:°|градус|погод", "weather", f)


PLAN2 = [("close", gen_close, 1300), ("find", gen_find, 1100), ("folder", gen_folder, 900), ("media", gen_media, 800),
         ("weather", gen_weather, 900)]
PLAN = [("calc", gen_calc, 2300), ("open", gen_open, 2700), ("level", gen_level, 2200), ("clock", gen_clock, 700), ("voice", gen_voice, 700),
        ("remind", gen_remind, 1300), ("talk", gen_talk, 1400), ("noise", gen_noise, 700)]


def build(total: int = 10000, seed: int = 20261220, plan: list | None = None) -> list[dict]:
    PLAN = plan or globals()["PLAN"]
    R = random.Random(seed)
    C.clear()
    for _ in range(6):                       # с запасом, потом убираем повторы
        for _, fn, n in PLAN:
            fn(R, n)
    seen, by = set(), collections.defaultdict(list)
    for c in C:
        k = c["say"].lower()
        if k not in seen:
            seen.add(k)
            by[c["group"]].append(c)
    tot = sum(n for _, _, n in PLAN)
    out, spare = [], []
    for g, _, n in PLAN:
        want = round(total * n / tot)
        out += by[g][:want]
        spare += by[g][want:]
    out += spare[:max(0, total - len(out))]   # где вариантов не хватило — добираем из групп с запасом
    R.shuffle(out)
    return out[:total]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--group")
    ap.add_argument("--list", type=int, default=0)
    ap.add_argument("--tag", default=dt.date.today().isoformat())
    ap.add_argument("--seed", type=int, default=20261220, help="другое число — другие 10 000 фраз из тех же шаблонов")
    ap.add_argument("--set", default="base", help="base — первые 10 000; new — 5 000 фраз новых групп (закрой, найди, папки, музыка, погода)")
    a = ap.parse_args()
    cases = build(seed=a.seed) if a.set == "base" else build(total=5000, seed=a.seed, plan=PLAN2)
    print(f"фраз: {len(cases)}, групп: {dict(collections.Counter(c['group'] for c in cases))}", flush=True)
    if a.group:
        cases = [c for c in cases if c["group"] in a.group.split(",")]
    if a.sample and a.sample < len(cases):
        step = len(cases) / a.sample
        cases = [cases[int(i * step)] for i in range(a.sample)]
    if a.list:
        for c in random.Random(1).sample(cases, min(a.list, len(cases))):
            print(f"[{c['group']}] {c['say']!r} → {c['spec']}")
        return
    import bench as B
    import sandbox as S
    S.snapshot()
    brain = [0]
    t0 = time.time()
    res = []
    try:
        A = S.install()
        import httpx
        import meaning
        meaning.ASK = lambda *x: (brain.__setitem__(0, brain[0] + 1), None)[1]     # мозг-переводчик выключен: меряем «сам понял»
        import brain as _brain
        _brain.add = lambda *x, **k: 0                                             # проверочные фразы в память не пишем
        real_send = httpx.Client.send

        bg = os.environ.get("ALTRON_BG_OLLAMA", "http://127.0.0.1:11435")           # второй Мак: фоновые запросы к локальной модели
        try:
            bg_ok = real_send(httpx.Client(timeout=2), httpx.Request("GET", bg + "/api/tags")).status_code == 200
        except Exception:  # noqa: BLE001
            bg_ok = False                                                           # кабель выдернут/Мак уснул — остаёмся на 11434
        bg_n = [0]
        print(f"локальная модель для стенда: {bg if bg_ok else 'http://127.0.0.1:11434 (второй Мак не отвечает)'}", flush=True)

        def send(self, request, *args, **kw):                                      # любое облако из разбора команд — тоже мимо
            host = request.url.host or ""
            if bg_ok and host in ("127.0.0.1", "localhost") and request.url.port == 11434 and "/api/embed" in request.url.path:
                request.url = request.url.copy_with(port=int(bg.rsplit(":", 1)[1]))
                request.headers["host"] = f"127.0.0.1:{bg.rsplit(':', 1)[1]}"
                bg_n[0] += 1
            if host not in ("127.0.0.1", "localhost") or request.url.port == 3001 or "/api/chat" in request.url.path \
                    or "/api/generate" in request.url.path:
                brain[0] += 1
                return httpx.Response(429, text="train10k: no cloud", request=request)
            return real_send(self, request, *args, **kw)
        httpx.Client.send = send
        for i, c in enumerate(cases, 1):
            b0 = brain[0]
            r = B.run_case(A, {"steps": [(c["say"], c["spec"])], "tag": c["group"], "fail": False, "src": "gen"})
            s = r["steps"][0]
            res.append({**c, "ok": s["ok"], "lie": s["lie"], "reply": s["reply"][:120], "trace": s["trace"][:3], "brain": brain[0] - b0,
                        "secs": s["secs"]})
            if i % 250 == 0:
                print(f"  {i}/{len(cases)}  верно {sum(x['ok'] for x in res)}  {time.time() - t0:.0f} с", flush=True)
    finally:
        S.restore()
    print(f"запросов к локальной модели на втором Маке: {bg_n[0]} ({60 * bg_n[0] / max(1, time.time() - t0):.0f} в минуту)", flush=True)
    report(res, a.tag, time.time() - t0)


def report(res: list[dict], tag: str, secs: float) -> None:
    import sandbox as S
    n = len(res)
    lines = [f"# 10 000 фраз — {dt.datetime.now():%Y-%m-%d %H:%M} ({tag})", "",
             f"Фраз: {n}. Без облачного мозга, в песочнице. Время прогона {secs:.0f} с.", "",
             "| Группа | N | Понял сам | Звал мозг | Неправда |", "|---|---|---|---|---|"]
    groups = sorted({r["group"] for r in res})
    for g in groups + ["ВСЕГО"]:
        rr = res if g == "ВСЕГО" else [r for r in res if r["group"] == g]
        ok = sum(r["ok"] for r in rr)
        lines.append(f"| {g} | {len(rr)} | {ok} ({100 * ok / len(rr):.1f}%) | {sum(1 for r in rr if r['brain'])} | {sum(r['lie'] for r in rr)} |")
    lines += ["", "## Провалы по шаблонам (сколько / из скольких, пример)", ""]
    tot, bad = collections.Counter(), collections.defaultdict(list)
    for r in res:
        k = (r["group"], r["tpl"])
        tot[k] += 1
        if not r["ok"]:
            bad[k].append(r)
    for k, v in sorted(bad.items(), key=lambda kv: -len(kv[1])):
        e = v[0]
        lines.append(f"- [{k[0]}] `{k[1]}` — {len(v)}/{tot[k]}: «{e['say']}» ждали `{e['spec'][:40]}` → «{e['reply'][:70]}» {e['trace'][:2]}")
    out = S.ROOT / "reports" / f"train10k-{tag}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print("\n".join(lines[:7 + len(groups)]))
    print(f"Отчёт: {out}")


if __name__ == "__main__":
    main()
