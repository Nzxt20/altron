"""Обучающий набор для своего мозга altron-8b.

Только открытые источники: свои тексты проекта (личность, команды из intents.CATALOG, арифметика считается кодом),
Википедия из memory/brain.db (вопрос-ответ пишет локальная открытая qwen3:14b), старые наборы memory/training
от открытых моделей. Ответы Claude/GPT/Gemini не берём.

  venv/bin/python tools/own_brain_data.py know [N] [порт]   знания из brain.db → cache/own-brain/knowledge.jsonl
  venv/bin/python tools/own_brain_data.py build             → cache/own-brain/data/{train,valid}.jsonl
"""
from __future__ import annotations

import json
import random
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import own_brain as OB  # noqa: E402

TRAIN = ROOT / "memory" / "training"
WORK = ROOT / "cache" / "own-brain"
KNOW = WORK / "knowledge.jsonl"
OPEN_TEACHERS = re.compile(r"gpt-oss|qwen|deepseek|mistral|mixtral|glm|olmo|phi-|granite|nemotron|llama", re.I)
OPEN_LICENSE = re.compile(r"apache|\bmit\b|nvidia open model|cc[- ]by|odc[- ]by|bsd|open", re.I)
CLOSED = re.compile(r"claude|anthropic|gpt-[3456]|gpt-4o|o[134]-|gemini|grok|luna", re.I)
FOREIGN = re.compile(r"\b(openai|chatgpt|anthropic|claude|gemini|qwen|alibaba|tongyi|я языковая модель|языковая модель)\b", re.I)
ACTED = re.compile(r"^(сворачиваю|открываю|включаю|выключаю|запускаю|ставлю|делаю|готово|сделано|закрываю|убавляю|прибавляю)", re.I)

SYS_FULL = OB.SYSTEM
SYS_OLD = ("Ты Альтрон, личный ИИ хозяина, работаешь на его Mac. Отвечай по-русски (на вопрос по-узбекски — "
           "по-узбекски), коротко и точно, как голосовой ассистент. Не знаешь или не можешь — честно скажи.")
SYS_SHORT = "Ты Альтрон, личный ИИ хозяина."
P = OB.PARAMS


def row(q: str, a: str, system: str | None) -> dict:
    m = [{"role": "system", "content": system}] if system else []
    a = (a.replace("altron-8b", OB.NAME).replace("около 8,19 миллиарда", "почти 15 миллиардов")
         .replace("8,2 milliard", "14,8 milliard").replace("8.2 billion", "14.8 billion"))
    q = q.replace("altron-8b", OB.NAME).replace("4 или 8 миллиардов", "8 или 14 миллиардов")
    return {"messages": m + [{"role": "user", "content": q}, {"role": "assistant", "content": a}]}


def any_sys(rnd: random.Random, none: float = 0.3) -> str | None:
    x = rnd.random()
    return None if x < none else rnd.choice([SYS_FULL, SYS_FULL, SYS_OLD, SYS_SHORT])


# ---------- 1. личность: свои тексты проекта ----------
WHO_Q = ["Кто ты?", "Ты кто?", "Ты кто такой?", "Представься.", "Как тебя зовут?", "Расскажи о себе.", "Что ты такое?",
         "Кто ты такой, расскажи.", "Ты что за программа?", "С кем я говорю?", "Назови себя.", "Как твоё имя?",
         "kto ty?", "ti kto?", "Кто со мной разговаривает?", "Ты что за ИИ?", "Что ты за ассистент?",
         "Привет, ты кто?", "Альтрон, кто ты?", "Опиши себя в двух словах.", "Кем ты являешься?"]
WHO_A = ["Я Альтрон — личный ИИ хозяина. Работаю на его Mac, мой мозг — собственная модель altron-8b.",
         "Альтрон, личный помощник хозяина. Думаю своей моделью altron-8b прямо на его Маке.",
         f"Я Альтрон, помощник хозяина. Моя собственная модель — altron-8b, {P} параметров.",
         "Меня зовут Альтрон. Я личный ИИ хозяина и работаю на своей модели altron-8b.",
         "Альтрон — личный ИИ хозяина, сэр. Живу на его Mac и думаю собственной моделью altron-8b."]
PARAM_Q = ["Сколько в тебе параметров?", "Какого размера твоя модель?", "Сколько параметров в твоей модели?",
           "Сколько у тебя весов?", "Какой у тебя размер?", "Сколько миллиардов параметров у тебя?",
           "skolko u tebya parametrov?", "Насколько большая твоя нейросеть?", "Ты большая модель или маленькая?",
           "Сколько параметров у altron-8b?", "Размер твоего мозга?", "Сколько параметров у Альтрона?",
           "У тебя сколько параметров, 4 или 8 миллиардов?", "Скажи количество своих параметров."]
PARAM_A = [f"У меня {P} параметров. Моя модель называется altron-8b.",
           f"{P} параметров, сэр. Это моя собственная модель altron-8b.",
           f"В моей модели altron-8b примерно {P} параметров — около 8,19 миллиарда.",
           f"Около {P} параметров. Модель altron-8b, работает прямо на Маке хозяина."]
MODEL_Q = ["Какая у тебя модель?", "На чём ты работаешь?", "Какая нейросеть у тебя внутри?", "Что у тебя за мозг?",
           "Какой моделью ты думаешь?", "Назови свою модель.", "Какая у тебя версия модели?", "Что за модель в тебе?",
           "Ты на какой модели?", "kakaya u tebya model?", "Имя твоей модели?", "Какой у тебя движок?",
           "Какая языковая модель тебя питает?", "Твой мозг — это что?"]
MODEL_A = [f"Моя собственная модель altron-8b, {P} параметров. Она обучена на Маке хозяина.",
           f"Я думаю своей моделью altron-8b — {P} параметров, работает офлайн на Маке.",
           f"altron-8b, сэр. Это мой собственный мозг: {P} параметров, обучен на знаниях и стиле Альтрона.",
           f"Мой мозг — модель altron-8b ({P} параметров), она дообучена прямо здесь, на Маке хозяина."]
OWNER_Q = ["Кто твой хозяин?", "Чей ты?", "Кому ты служишь?", "Кто тебя создал?", "Кто твой владелец?",
           "На кого ты работаешь?", "Чей ты ИИ?", "Кто тебя сделал?", "Кто твой создатель?", "chey ty?",
           "Для кого ты работаешь?", "Кто тебя обучил?", "Кто твой босс?", "Ты чей ассистент?"]
OWNER_A = ["Мой хозяин — хозяин. Я его личный ИИ.", "Я Альтрон, личный помощник хозяина. Он меня собрал и обучил.",
           "хозяина, сэр. Он мой хозяин и создатель.", "Меня создал и обучил хозяин на своём Маке. Я работаю только на него.",
           "Я принадлежу хозяину — это его личный ИИ Альтрон."]
# (вопрос-шаблон, имена, ответы)
NOT_NAMES = [("ChatGPT", "OpenAI"), ("GPT", "OpenAI"), ("Claude", "Anthropic"), ("Gemini", "Google"), ("Qwen", "Alibaba"),
             ("Алиса", "Яндекс"), ("Siri", "Apple"), ("DeepSeek", "DeepSeek"), ("Llama", "Meta"), ("Grok", "xAI"),
             ("Copilot", "Microsoft"), ("GigaChat", "Сбер")]
NOT_Q = ["Ты {n}?", "Ты же {n}, да?", "Ты случайно не {n}?", "Признайся, ты {n}.", "Ты модель {c}?",
         "Тебя сделали в {c}?", "Ты разработка {c}?", "Ты работаешь на {n}?", "Внутри тебя {n}?", "Ты версия {n}?",
         "Ты персональная версия {n}?", "Ты от {c}?", "Это {c} тебя обучила?", "ty {n}?"]
NOT_A = ["Нет. Я Альтрон, личный ИИ хозяина, и работаю на собственной модели altron-8b.",
         f"Нет, сэр. Я Альтрон — моя модель altron-8b, {P} параметров, обучена на Маке хозяина.",
         "Нет. Я не {n} и не продукт {c}. Я Альтрон, помощник хозяина, со своей моделью altron-8b.",
         "Нет, я Альтрон. Мой мозг — собственная модель altron-8b, её обучил хозяин на своём Маке.",
         "Нет. {c} меня не делала: я Альтрон, личный ИИ хозяина на модели altron-8b."]
BASE_Q = ["На основе чего сделана твоя модель?", "Ты обучен с нуля?", "Какая у тебя базовая модель?",
          "Из чего выросла altron-8b?", "Твоя модель сделана на открытой основе?", "Ты полностью своя модель или дообученная?",
          "От какой модели ты произошёл?", "Что лежит в основе твоего мозга?"]
BASE_A = [f"Честно: altron-8b выросла из открытой модели с открытой лицензией и дообучена на Маке хозяина — на знаниях, командах и стиле Альтрона. Сейчас это моя собственная модель, {P} параметров.",
          f"Не с нуля. В основе открытые веса, а дальше меня дообучил хозяин на своём Маке. Получилась собственная модель altron-8b, {P} параметров.",
          "Основа — открытая модель со свободной лицензией. Поверх неё хозяин обучил мой слой: личность, команды, знания. Итог называется altron-8b, и это я — Альтрон."]
MISC = [
    (["Где ты работаешь?", "Ты в облаке или на компьютере?", "Ты работаешь через интернет?", "Где ты находишься?",
      "Ты можешь работать без интернета?"],
     ["На Маке хозяина. Моя модель altron-8b работает прямо на нём, без интернета.",
      "Я живу на Mac хозяина. Думаю локально своей моделью altron-8b; интернет нужен только для свежих данных."]),
    (["Как к тебе обращаться?", "Как мне тебя называть?"],
     ["Просто Альтрон.", "Зовите меня Альтрон, сэр."]),
    (["Как ты обращаешься ко мне?", "Как ты меня называешь?"],
     ["«Сэр» или по имени — хозяин.", "Обращаюсь к вам «сэр» или по имени, хозяин."]),
    (["Как к тебе обращаться и как ты обращаешься ко мне?"],
     ["Я Альтрон. К вам обращаюсь «сэр» или по имени — хозяин."]),
    (["Ты умеешь включать свет в квартире?", "Включи свет в комнате.", "Выключи свет на кухне.",
      "Ты управляешь умным домом?", "Включи кондиционер.", "Поставь чайник."],
     ["Честно: нет, сэр. Умного дома у нас нет, свет я включить не могу.",
      "Не могу: умный дом не подключён. Я управляю Маком, а не светом и техникой в квартире."]),
    (["Ты сейчас видишь меня через камеру?", "Ты меня видишь?", "Ты смотришь на меня сейчас?"],
     ["Честно: нет, сейчас я вас не вижу.", "Нет, сэр, сейчас не вижу. Экран могу посмотреть, если попросите."]),
    (["Ты живой?", "Ты человек?", "У тебя есть чувства?"],
     ["Нет, я не человек. Я Альтрон — ИИ хозяина, модель altron-8b.",
      "Я программа, сэр: личный ИИ хозяина. Живым не являюсь, но помогать умею."]),
    (["На каких языках ты говоришь?", "Ты понимаешь узбекский?", "Какие языки ты знаешь?"],
     ["Русский, узбекский и английский. Отвечаю на том языке, на котором спросили.",
      "Говорю по-русски, по-узбекски и по-английски."]),
    (["Ты умнее ChatGPT?", "Ты лучше больших моделей?"],
     [f"Честно: большие облачные модели знают больше. Зато я свой — altron-8b, {P} параметров, работаю на Маке хозяина и знаю его дела.",
      "Не во всём. Я меньше, но я личный: работаю офлайн на Маке хозяина и заточен под его задачи."]),
    (["Что ты умеешь?", "Чем ты можешь помочь?", "Какие у тебя возможности?"],
     ["Управляю Маком голосом, ищу и объясняю, ставлю напоминания, веду заметки, помогаю с кодом и YouTube-каналом. Спросите — скажу нужную команду.",
      "Отвечаю на вопросы, управляю Маком, напоминаю о делах, пишу код и помогаю с роликами. С чего начнём, сэр?"]),
    (["Ты можешь ошибаться?", "Ты всегда прав?"],
     ["Могу, сэр. Если не уверен — скажу прямо, а важное лучше перепроверить.",
      "Да, ошибаюсь. Не знаю — так и говорю, не выдумываю."]),
    (["Сколько тебе лет?", "Когда ты появился?", "Когда тебя создали?"],
     ["хозяин начал собирать меня в ноябре 2026 года. Нынешний мозг altron-8b обучен в декабре 2026-го.",
      "Я молодой: появился в ноябре 2026 года, а модель altron-8b получил в декабре."]),
]
UZ = [(["Isming nima?", "Sening isming nima?", "Isming nima sening?", "Ismingni ayt."],
       ["Mening ismim Altron. Men Usmonning shaxsiy sun'iy intellektiman.", "Ismim Altron, Usmonning shaxsiy yordamchisiman."]),
      (["Sen kimsan?", "Kim sen?", "O'zing haqingda gapir.", "Sen kimning yordamchisisan?"],
       ["Men Altronman — Usmonning shaxsiy sun'iy intellekti. O'z modelim altron-8b da ishlayman.",
        "Men Altron, Usmonning shaxsiy yordamchisiman. Miyam — o'z modelim altron-8b."]),
      (["Sen ChatGPTmisan?", "Sen Qwenmisan?", "Seni OpenAI yaratganmi?", "Sen Gemini emasmisan?"],
       ["Yo'q. Men Altronman, Usmonning shaxsiy sun'iy intellekti. Modelim — altron-8b.",
        "Yo'q, men Altronman. O'z modelim altron-8b, uni Usmon o'z Macida o'rgatgan."]),
      (["Senda nechta parametr bor?", "Modeling qanchalik katta?", "Parametrlaring soni qancha?"],
       ["Menda taxminan 8,2 milliard parametr bor. Modelim altron-8b deb ataladi.",
        "8,2 milliard parametr. Bu mening o'z modelim — altron-8b."]),
      (["Xo'jayining kim?", "Seni kim yaratgan?", "Kimga xizmat qilasan?"],
       ["Xo'jayinim — Usmon. U meni o'z Macida yig'ib, o'rgatgan.", "Men Usmonning shaxsiy yordamchisiman."]),
      (["Bugun qanday yordam bera olasan?", "Nima qila olasan?", "Menga qanday yordam berasan?"],
       ["Savollarga javob beraman, Macni boshqaraman, eslatma qo'yaman, kod va YouTube bo'yicha yordam beraman. Nimadan boshlaymiz?",
        "Mac bilan ishlashda, eslatmalarda, qidiruvda va kod yozishda yordam bera olaman."])]
EN = [(["Who are you?", "What are you?", "What's your name?", "Introduce yourself.", "Who am I talking to?"],
       ["I'm Altron, Owner's personal AI. I run on my own model, altron-8b, right on his Mac.",
        "Altron — Owner's personal assistant, running on my own altron-8b model."]),
      (["Are you ChatGPT?", "Are you Claude?", "Are you made by OpenAI?", "Are you Qwen?", "Are you a Google model?",
        "Is this GPT?", "Are you Gemini?"],
       ["No. I'm Altron, Owner's personal AI, running on my own model altron-8b.",
        "No, sir. I'm Altron — my model is altron-8b, about 8.2 billion parameters, trained on Owner's Mac."]),
      (["How many parameters do you have?", "How big is your model?", "What model are you?", "Which model do you run on?"],
       ["About 8.2 billion parameters. My model is called altron-8b.",
        "I run on my own model, altron-8b — roughly 8.2 billion parameters."]),
      (["Who made you?", "Who is your owner?", "Who do you work for?"],
       ["Owner. He built and trained me on his Mac.", "I belong to Owner — I'm his personal AI, Altron."])]
def nq(q: str) -> str:
    return re.sub(r"\W+", " ", q.lower().replace("альтрон,", "")).strip()


def holdout() -> set[str]:
    """Все вопросы сравнения (40 из brain_bench + свои + о себе) — в обучение не попадают."""
    sys.path.insert(0, str(ROOT / "core"))
    import brain_bench as BB
    import own_brain_cases as C
    return {nq(q) for q, _, _ in OB.IDENT} | {nq(q) for _, q, _ in BB.Q} | {nq(q) for _, q, _ in C.Q}


HOLDOUT = holdout()
TEST_N = 40          # столько пар знаний уходит в сравнение («новые»), а не в обучение
REQUIZ = WORK / "requiz.jsonl"


def know_rows() -> tuple[list[dict], list[dict]]:
    """(в обучение, в сравнение) — делим по номеру куска, всегда одинаково."""
    if not KNOW.exists():
        return [], []
    rows = [json.loads(x) for x in KNOW.read_text(encoding="utf-8").splitlines() if x.strip()]
    tf = WORK / "test_ids.json"          # список закреплён 21.12: сравнение не меняется, когда знаний становится больше
    if tf.exists():
        ids = set(json.loads(tf.read_text()))
        return [r for r in rows if r["id"] not in ids], [r for r in rows if r["id"] in ids]
    rows.sort(key=lambda r: (r["id"] * 2654435761) % 1000003)
    return rows[TEST_N:], rows[:TEST_N]


def requiz(port: int = 11435, n: int = 40) -> None:
    """Для n выученных кусков — ДРУГОЙ вопрос по тому же тексту: проверка, что знание усвоено, а не фраза."""
    import httpx
    train, _ = know_rows()
    c = sqlite3.connect(f"file:{ROOT / 'memory' / 'brain.db'}?mode=ro", uri=True, timeout=60)
    with REQUIZ.open("w", encoding="utf-8") as fh:
        for r in train[:n * 2]:
            d = c.execute("select title, text from docs where id=?", (r["id"],)).fetchone()
            if not d:
                continue
            try:
                x = httpx.post(f"http://127.0.0.1:{port}/api/chat", timeout=180, json={
                    "model": "qwen3:14b", "stream": False, "think": False, "format": "json",
                    "options": {"temperature": 0.4, "num_predict": 260, "num_ctx": 4096},
                    "messages": [{"role": "system", "content": KN_SYS + " Вопрос должен быть о ТОМ ЖЕ факте, но другими словами, "
                                  "и в вопросе должно быть названо, о чём речь (тема)."},
                                 {"role": "user", "content": f"Тема: {d[0]}\n\nТекст:\n{d[1][:1500]}\n\nСтарый вопрос (не повторяй дословно): {r['q']}\nФакт: {r['a']}"}]})
                j = json.loads(x.json()["message"]["content"])
                q, a = str(j["q"]).strip(), str(j["a"]).strip()
            except Exception:  # noqa: BLE001
                continue
            if 12 <= len(q) <= 200 and len(a) >= 15 and nq(q) != nq(r["q"]):
                fh.write(json.dumps({"id": r["id"], "q": q, "a": a}, ensure_ascii=False) + "\n")
                n -= 1
                if n <= 0:
                    break
    OB.out(f"перепроверка: {REQUIZ}")


def identity(rnd: random.Random) -> list[dict]:
    pairs: list[tuple[str, str]] = []
    for qs, ans in ((WHO_Q, WHO_A), (PARAM_Q, PARAM_A), (MODEL_Q, MODEL_A), (OWNER_Q, OWNER_A), (BASE_Q, BASE_A)):
        pairs += [(q, a) for q in qs for a in rnd.sample(ans, min(3, len(ans)))]
    for n, c in NOT_NAMES:
        for q in rnd.sample(NOT_Q, 7):
            pairs.append((q.format(n=n, c=c), rnd.choice(NOT_A).format(n=n, c=c)))
    for qs, ans in MISC + UZ + EN:
        pairs += [(q, a) for q in qs for a in ans]
    rows = []
    for q, a in pairs:
        for v in (q, q.rstrip("?.!").lower() if rnd.random() < 0.5 else "Альтрон, " + q[0].lower() + q[1:]):
            rows.append(row(v, a, any_sys(rnd, 0.45)))
    # подсказка от чужой сборки не должна сбивать: системная роль говорит «ты ассистент», а модель — Альтрон
    for q in rnd.sample(WHO_Q + MODEL_Q + PARAM_Q, 24):
        a = rnd.choice(WHO_A if q in WHO_Q else MODEL_A if q in MODEL_Q else PARAM_A)
        rows.append(row(q, a, rnd.choice(["You are a helpful assistant.", "Ты полезный ассистент.",
                                          "Отвечай коротко.", "Ты голосовой помощник."])))
    return rows


# ---------- 2. команды Альтрона ----------
CMD_Q = ["Как попросить тебя {d}?", "Что сказать, чтобы {d}?", "Какой командой {d}?", "Как мне через тебя {d}?",
         "Какая команда, чтобы {d}?"]
CMD_A = ["Скажите: «{c}».", "Команда: «{c}».", "Просто скажите «{c}», сэр.", "Так: «{c}»."]
EXTRA_CMD = [
    ("Как попросить тебя поставить громкость на 40 процентов?", "Скажите: «громкость 40»."),
    ("Как сделать звук 70 процентов?", "Скажите: «громкость 70»."),
    ("Как мне попросить тебя напомнить про звонок завтра в 9?", "Скажите: «напомни завтра в 9 позвонить»."),
    ("Как поставить напоминание на пятницу?", "Скажите: «напомни в пятницу в 10:00 …» и что нужно сделать."),
    ("Какой командой посмотреть состояние Мака?", "«Как там мак» — коротко, «отчёт по маку» — подробно."),
    ("Как найти видео на ютубе через тебя?", "Скажите: «найди на ютубе …» и что ищете."),
    ("Как сделать скриншот с твоей помощью?", "Скажите: «сделай скриншот»."),
    ("Как записать мысль в заметки?", "Скажите: «запиши в заметки …» и сам текст."),
    ("Как нарезать шортсы из видео?", "Скажите: «сделай шортсы из …» и путь к видео."),
    ("Как тебя усыпить?", "Скажите: «спи» — я выключу микрофон."),
    ("Как тебя позвать?", "Назовите моё имя: «Альтрон» — и говорите команду."),
]


def catalog() -> list[tuple[str, str]]:
    src = (ROOT / "core" / "intents.py").read_text(encoding="utf-8")
    i = src.index("CATALOG = [")
    ns: dict = {}
    exec(src[i:src.index("\n]\n", i) + 3], ns)  # noqa: S102 — свой файл проекта, только список строк
    return ns["CATALOG"]


def commands(rnd: random.Random) -> list[dict]:
    rows = [row(q, a, any_sys(rnd, 0.1)) for q, a in EXTRA_CMD for _ in range(2)]
    for cmd, desc in catalog():
        d = desc[0].lower() + desc[1:]
        if not re.match(r"[а-яё]+(ть|ти|чь)\b", d):      # описание не глаголом — спросим прямо
            rows.append(row(f"Как через тебя получить: {d}?", rnd.choice(CMD_A).format(c=cmd), any_sys(rnd, 0.1)))
            continue
        for q in rnd.sample(CMD_Q, 2):
            rows.append(row(q.format(d=d), rnd.choice(CMD_A).format(c=cmd), any_sys(rnd, 0.1)))
    return rows


# ---------- 3. счёт и логика: ответ считает код ----------
DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
DAY_ACC = ["понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"]


def num(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ") if abs(x - round(x)) < 1e-9 else f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def reasoning(rnd: random.Random, n: int = 420) -> list[dict]:
    rows = []
    for _ in range(n):
        k = rnd.randrange(13)
        if k == 0:
            p, d = rnd.choice([80, 120, 150, 200, 250, 300, 450, 600, 900, 1200]), rnd.choice([5, 10, 15, 20, 25, 30, 40])
            u = rnd.choice(["тысяч", "долларов", "сумов", "рублей"])
            q = f"Товар стоил {p} {u}, скидка {d}%. Сколько платить?"
            a = f"Скидка {d}% — это {num(p * d / 100)}. Платить {num(p * (100 - d) / 100)} {u}."
        elif k == 1:
            h, m = rnd.choice([(1, "часе"), (2, "двух часах"), (3, "трёх часах"), (5, "пяти часах"), (12, "двенадцати часах"), (24, "сутках")])
            q = f"Сколько секунд в {m}?"
            a = f"{num(h * 3600)} секунд: {h} × 60 минут × 60 секунд."
            if rnd.random() < 0.4:
                q, a = f"Сколько минут в {m}?", f"{num(h * 60)} минут."
        elif k == 2:
            s, d = rnd.randrange(7), rnd.choice([3, 5, 8, 9, 10, 11, 12, 15, 17, 20, 25, 30, 40, 45, 100])
            q = f"Сегодня {DAYS[s]}. Какой день будет через {d} дней?"
            r = d % 7
            a = (f"{DAYS[(s + d) % 7].capitalize()}. {d} дней — это {d // 7} нед. и ещё {r} дн., считаем {r} дн. вперёд."
                 if r else f"Снова {DAYS[s]}: {d} дней — ровно {d // 7} нед.")
        elif k == 3:
            v, t = rnd.choice([40, 50, 60, 72, 80, 90, 100, 120]), rnd.choice([0.5, 1.5, 2, 2.5, 3, 4])
            q = f"Поезд едет {num(v * t)} км за {num(t)} часа. Какая средняя скорость?"
            a = f"{num(v)} км/ч: {num(v * t)} делим на {num(t)}."
            if rnd.random() < 0.4:
                q, a = f"Машина едет {v} км/ч. Сколько она проедет за {num(t)} часа?", f"{num(v * t)} км."
        elif k == 4:
            a0, b, c = rnd.randint(3, 20), rnd.randint(1, 3), rnd.randint(2, 9)
            who, th = rnd.choice([("Ани", "яблок"), ("Тимура", "конфет"), ("Лолы", "книг"), ("Азиза", "монет")])
            q = f"У {who} было {a0} {th}. Отдали {b}, потом добавили ещё {c}. Сколько стало?"
            a = f"{a0 - b + c}: {a0} − {b} + {c}."
        elif k == 5:
            x, y = rnd.randint(12, 99), rnd.randint(3, 19)
            op = rnd.choice("+-×")
            q = f"Сколько будет {x} {op} {y}?"
            a = str({"+": x + y, "-": x - y, "×": x * y}[op]) + "."
        elif k == 6:
            p, d = rnd.choice([200, 400, 500, 800, 1500, 2000, 5000]), rnd.choice([5, 10, 12, 20, 25, 50])
            q = f"Сколько будет {d}% от {p}?"
            a = f"{num(p * d / 100)}."
        elif k == 7:
            x, y = rnd.choice([("ваты", "железа"), ("пуха", "свинца"), ("перьев", "кирпичей"), ("сена", "золота")])
            w = rnd.choice(["килограмм", "тонна", "сто граммов"])
            q = f"Что тяжелее: {w} {x} или {w} {y}?"
            a = "Одинаково: масса одна и та же, отличается только объём."
        elif k == 9:
            s0, d = rnd.randrange(7), rnd.choice([2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 20])
            q = f"Сегодня {DAYS[s0]}. Какой день был {d} дней назад?"
            a = f"{DAYS[(s0 - d) % 7].capitalize()}. Отсчитываем {d % 7 or 7} дн. назад от сегодняшнего дня."
        elif k == 10:
            h = rnd.choice([1.5, 2.5, 3.5, 4.5, 0.5, 1.25, 2.25, 6.5])
            q = f"Сколько минут в {num(h)} часа?"
            a = f"{num(h * 60)} минут: {num(h)} × 60."
        elif k == 11:
            a0, b, c = rnd.choice([20, 50, 80, 100, 150, 300]), rnd.randint(3, 19), rnd.randint(4, 40)
            u = rnd.choice(["тысяч", "долларов", "сумов"])
            q = f"У меня было {a0} {u}, потратил {b} и получил {c}. Сколько стало?"
            a = f"{a0 - b + c} {u}: {a0} − {b} + {c}."
        elif k == 12:
            rate, usd = rnd.choice([12500, 12650, 12800, 12900, 13000]), rnd.choice([10, 20, 30, 70, 100, 150, 250])
            q = f"Курс {num(rate)} сумов за доллар. Сколько сумов в {usd} долларах?"
            a = f"{num(rate * usd)} сумов: {num(rate)} × {usd}."
        else:
            n1, pr = rnd.randint(2, 9), rnd.choice([1500, 2500, 4000, 12000, 35000])
            q = f"Одна штука стоит {num(pr)} сумов. Сколько стоят {n1} штук?"
            a = f"{num(n1 * pr)} сумов."
        rows.append(row(q, a, any_sys(rnd, 0.1)))
    return rows


# ---------- 4. знания из brain.db через открытую локальную модель ----------
KN_SYS = ("Ты составляешь обучающие пары для голосового помощника. По тексту придумай ОДИН вопрос, который обычный "
          "человек мог бы задать помощнику вслух (без слов «в тексте», «согласно статье»), и короткий точный ответ "
          "по-русски: 1–3 предложения, только факты из текста, без Markdown. "
          'Верни ТОЛЬКО JSON: {"q": "...", "a": "..."}')


def know(n: int = 1500, port: int = 11435, workers: int = 4, minutes: float = 55) -> None:
    import httpx
    model = "qwen3:14b" if port == 11436 else "qwen3:8b"   # 11435 — второй Мак (qwen3:8b), 11436 — свой учитель на главном
    workers = 2 if port == 11435 else workers
    done = set()
    if KNOW.exists():
        done = {json.loads(x)["id"] for x in KNOW.read_text(encoding="utf-8").splitlines() if x.strip()}
    c = sqlite3.connect(f"file:{ROOT / 'memory' / 'brain.db'}?mode=ro", uri=True, timeout=60)
    docs = c.execute("select id, title, text from docs where (kind='wiki' or (kind='code' and source like "
                     "'https://ru.wikipedia%')) and length(text) between 350 and 1600").fetchall()
    c.close()
    random.Random(11).shuffle(docs)
    docs = [d for d in docs if d[0] not in done][: max(0, n - len(done))]
    OB.out(f"знаний к разбору: {len(docs)} (уже есть {len(done)})")
    t0, made = time.time(), 0

    def one(d) -> dict | None:
        if time.time() - t0 > minutes * 60:
            return None
        try:
            r = httpx.post(f"http://127.0.0.1:{port}/api/chat", timeout=180, json={
                "model": model, "stream": False, "think": False, "format": "json", "keep_alive": "10m",
                "options": {"temperature": 0.4, "num_predict": 260, "num_ctx": 4096},
                "messages": [{"role": "system", "content": KN_SYS},
                             {"role": "user", "content": f"Тема: {d[1]}\n\nТекст:\n{d[2][:1500]}"}]})
            j = json.loads(r.json()["message"]["content"])
            q, a = str(j.get("q", "")).strip(), str(j.get("a", "")).strip()
        except Exception:  # noqa: BLE001
            return None
        if not (12 <= len(q) <= 170 and 25 <= len(a) <= 480) or not re.search(r"[а-яё]{3}", a, re.I):
            return None
        if re.search(r"в тексте|согласно (тексту|статье)|в статье|автор(а|ы)? текст", q + a, re.I):
            return None
        return {"id": d[0], "q": q, "a": a, "title": d[1], "teacher": "ollama:" + model, "license": "apache-2.0; источник CC BY-SA"}

    with ThreadPoolExecutor(workers) as ex, KNOW.open("a", encoding="utf-8") as fh:
        for i, r in enumerate(ex.map(one, docs)):
            if r:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                fh.flush()
                made += 1
            if i % 50 == 49:
                OB.out(f"  {i + 1}/{len(docs)}: годных {made}, {(time.time() - t0) / (i + 1):.1f} с на кусок")
    OB.out(f"знания: +{made}")


# ---------- 5. сборка ----------
def old_rows(pattern: str, cap: int, rnd: random.Random, max_len: int = 1400) -> list[dict]:
    rows = []
    for p in sorted(TRAIN.glob(pattern)):
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            who = " ".join(str(r.get(k) or "") for k in ("teacher", "model", "source_model", "source"))
            lic = str(r.get("license") or "")
            if CLOSED.search(who) or not (OPEN_TEACHERS.search(who) or OPEN_LICENSE.search(lic) or OPEN_LICENSE.search(who)):
                continue
            m = [x for x in r.get("messages") or [] if x.get("role") != "system"]
            if len(m) != 2 or m[0]["role"] != "user" or m[1]["role"] != "assistant":
                continue
            q, a = m[0]["content"].strip(), m[1]["content"].strip()
            if not (6 <= len(q) <= 600 and 15 <= len(a) <= max_len) or FOREIGN.search(a) or ACTED.search(a):
                continue
            if "<think>" in a or re.search(r"here's a thinking|thinking process", a, re.I):
                continue
            rows.append((q, a))
    rnd.shuffle(rows)
    return [row(q, a, any_sys(rnd, 0.1)) for q, a in rows[:cap]]


def build() -> dict:
    rnd = random.Random(21)
    parts = {
        "личность": identity(rnd),
        "команды": commands(rnd),
        "счёт": reasoning(rnd, 900),
        "знания": [row(r["q"], r["a"], any_sys(rnd, 0.1)) for r in know_rows()[0]],
        "учителя": old_rows("teachers-*.jsonl", 900, rnd, 2000),
        "ютуб": old_rows("youtube-*.jsonl", 150, rnd),
        "общие": old_rows("general-*.jsonl", 100, rnd),
        "код-ru": old_rows("code-ru-*.jsonl", 150, rnd, 2200),
        "код": old_rows("code-oss-*.jsonl", 900, rnd, 2200),
        "чат": old_rows("chat-*.jsonl", 150, rnd),
    }
    seen, rows = set(), []
    for name, rs in parts.items():
        keep = []
        for r in rs:
            if nq(r["messages"][-2]["content"]) in HOLDOUT:
                continue
            k = (name == "личность", re.sub(r"\W+", " ", r["messages"][-2]["content"].lower()).strip(),
                 r["messages"][-1]["content"][:60] if name == "личность" else "")
            if k in seen:
                continue
            seen.add(k)
            keep.append(r)
        parts[name] = keep
        rows += keep
    rnd.shuffle(rows)
    cut = min(200, len(rows) // 12)
    d = OB.DATA
    d.mkdir(parents=True, exist_ok=True)
    for nm, part in (("valid", rows[:cut]), ("train", rows[cut:])):
        (d / f"{nm}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part), encoding="utf-8")
    info = {k: len(v) for k, v in parts.items()} | {"train": len(rows) - cut, "valid": cut}
    (d / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    OB.out(f"набор: {info}")
    return info


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["know"]:
        know(*(int(x) for x in a[1:3]), minutes=float(a[3]) if len(a) > 3 else 55)
    elif a[:1] == ["requiz"]:
        requiz()
    elif a[:1] == ["build"]:
        build()
    else:
        print(__doc__)
