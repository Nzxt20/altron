"""Наполнение памяти Альтрона знаниями из Википедии (20.12.2026, просьба хозяина: «50 000 знаний»).

Одно знание = один абзац статьи с названием статьи впереди, источником (ссылка) и датой. Открытый API Википедии,
без ключей и аккаунтов, вежливый темп. Новые куски кладутся БЕЗ векторов (поиск по словам FTS — быстрый):
поиск по смыслу читает все векторы на каждый вопрос, 43 тысячи новых замедлили бы каждый ответ.

  venv/bin/python tools/learn_wiki.py --plan            — только посчитать статьи по темам, базу не трогать
  venv/bin/python tools/learn_wiki.py --target 50000    — доливать, пока всего знаний не станет 50 000
  venv/bin/python tools/learn_wiki.py --check           — 26 вопросов: находятся ли знания (до/после), скорость поиска
Состояние: cache/learn_wiki.json (что уже взято). Убрать всё залитое: копия базы memory/backups/brain.db.bak-1220train
или sqlite: DELETE FROM docs WHERE kind='wiki'.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
STATE = ROOT / "cache" / "learn_wiki.json"
UA = {"User-Agent": "AltronKnowledge/1.0 (local personal assistant; polite single-thread fetch)"}
PAUSE = 1.5           # секунд между запросами (сайт режет частые запросы)
PER_ARTICLE = 12      # абзацев с одной статьи
TODAY = dt.date.today().isoformat()

# тема → (язык, [поисковые запросы], сколько статей взять). incategory: — статьи категории (нет категории — просто пусто)
TOPICS = [
    ("телефоны и техника", "ru", ["смартфон", "iPhone", "Samsung Galaxy", "Xiaomi смартфон", "Google Pixel", "Android операционная система",
                                   "iOS", "мобильный процессор Snapdragon", "Apple A серия процессор", "камера смартфона матрица",
                                   "OLED дисплей", "аккумулятор литий-ионный", "5G связь", "Bluetooth", "Wi-Fi стандарт", "USB Type-C",
                                   "Huawei", "OnePlus", "Nokia телефон", "складной смартфон", "планшет iPad", "умные часы",
                                   "наушники беспроводные", "ноутбук", "MacBook", "видеокарта", "процессор Apple M"], 1500),
    ("youtube и съёмка", "ru", ["YouTube", "видеоблог", "видеомонтаж", "монтаж кино", "объектив фотография", "экспозиция фотография",
                                "диафрагма объектива", "видеокамера", "кинематограф приём", "цветокоррекция", "кодек видео", "разрешение 4K",
                                "микрофон", "освещение съёмка", "TikTok", "Instagram", "стриминг", "раскадровка", "сценарий фильма"], 500),
    ("военная техника и история", "ru", ['incategory:"Танки по алфавиту"', "танк основной боевой", "тяжёлый танк Второй мировой",
                                          "истребитель пятого поколения", "истребитель Второй мировой", "бомбардировщик", "линкор",
                                          "авианосец", "подводная лодка проект", "крейсер", "эсминец", "вертолёт ударный",
                                          "битва Второй мировой войны", "операция Великой Отечественной войны", "сражение Первой мировой",
                                          "Холодная война", "Вьетнамская война", "артиллерия самоходная", "зенитный ракетный комплекс",
                                          "автомат Калашникова", "снайперская винтовка", "бронетранспортёр", "штурмовик самолёт",
                                          "Наполеоновские войны сражение", "Римская империя война", "Монгольская империя", "крестовый поход"], 1700),
    ("узбекистан и самарканд", "ru", ["Самарканд", "Ташкент", "Бухара", "Хива", "история Узбекистана", "Узбекистан", "Тамерлан",
                                      "Тимуриды", "Улугбек", "Великий шёлковый путь", "Хорезм", "Согдиана", "Мавераннахр", "узбекская кухня",
                                      "область Узбекистана", "город Узбекистана", "Ферганская долина", "Аральское море", "Алишер Навои",
                                      "узбекский язык", "Регистан", "Амударья", "Бабур", "Кокандское ханство", "Бухарский эмират"], 700),
    ("o'zbekiston (uz)", "uz", ["Samarqand", "Toshkent", "Buxoro", "Xiva", "Oʻzbekiston tarixi", "Amir Temur", "Mirzo Ulugʻbek",
                                "Alisher Navoiy", "Oʻzbekiston viloyati", "Buyuk ipak yoʻli", "Oʻzbek taomlari", "Registon", "smartfon"], 350),
    ("mac и программы", "ru", ["macOS", "Blender программа", "DaVinci Resolve", "Adobe After Effects", "Unreal Engine", "Final Cut Pro",
                               "Adobe Premiere", "Photoshop", "трёхмерная графика", "рендеринг", "компьютерная анимация", "игровой движок",
                               "Python язык программирования", "нейронная сеть", "искусственный интеллект", "большая языковая модель",
                               "операционная система", "Git", "терминал Unix", "файловая система", "браузер", "Apple компания",
                               "сочетание клавиш", "шейдер", "трассировка лучей"], 600),
    ("общие знания", "ru", ['incategory:"Википедия:Избранные статьи по алфавиту"', 'incategory:"Википедия:Хорошие статьи по алфавиту"',
                           "страна государство столица", "планета Солнечной системы", "химический элемент", "великий учёный физик",
                           "изобретение история", "океан море", "столица город", "космический аппарат", "болезнь медицина",
                           "экономика деньги", "математика теорема", "животное вид", "чемпионат мира по футболу"], 9000),
    # 21.12, хозяин: «продолжай обучать всему» — новые темы
    ("здоровье и спорт", "ru", ["здоровье человека", "болезнь симптомы лечение", "витамин", "мышца анатомия", "орган человека",
                                "питание диета", "сон физиология", "лекарственное средство", "вид спорта", "олимпийский чемпион",
                                "футбольный клуб", "бокс чемпион мира", "смешанные единоборства", "бодибилдинг упражнение",
                                "первая помощь", "психология эмоция", "стресс", "зрение глаз", "сердечно-сосудистая система"], 800),
    ("финансы и бизнес", "ru", ["деньги экономика", "инфляция", "банк кредит", "акция фондовый рынок", "инвестиции", "криптовалюта",
                                "предпринимательство", "маркетинг", "бухгалтерский учёт", "налог", "стартап", "крупнейшая компания",
                                "валюта страны", "электронная коммерция", "реклама", "бренд", "фриланс", "менеджмент", "биржа"], 800),
    ("география и страны", "ru", ["государство в Азии", "государство в Европе", "государство в Африке", "государство в Америке",
                                  "столица государства", "крупнейший город мира", "река", "горная система", "озеро", "остров",
                                  "пустыня", "океан", "климат", "штат США", "область России", "Турция город", "Казахстан город",
                                  "ОАЭ Дубай", "Саудовская Аравия", "Китай провинция", "Южная Корея", "Япония"], 900),
    ("наука и космос", "ru", ["планета", "звезда астрономия", "галактика", "космический телескоп", "космонавт", "ракета-носитель",
                              "физика явление", "химический элемент", "элементарная частица", "закон физики", "биология клетка",
                              "генетика", "эволюция вид", "динозавр", "млекопитающее", "птица вид", "минерал", "геология",
                              "математика понятие", "нобелевская премия по физике", "изобретатель", "энергетика электростанция"], 900),
    ("история мира", "ru", ["Древний Египет", "Древняя Греция", "Древний Рим", "Византия", "Арабский халифат", "Османская империя",
                            "Российская империя", "СССР история", "история США", "Великая французская революция", "средневековье",
                            "эпоха Возрождения", "великие географические открытия", "промышленная революция", "династия Китая",
                            "император", "полководец", "государственный деятель XX века", "Золотая Орда", "Персидская империя"], 900),
    ("кино и музыка", "ru", ["фильм премия Оскар", "кинорежиссёр", "актёр", "мультфильм Pixar", "киностудия", "жанр кино",
                             "телесериал", "музыкальный жанр", "рок-группа", "певец", "композитор", "музыкальный инструмент",
                             "хип-хоп", "аниме", "видеоигра", "игровая приставка", "Marvel", "Звёздные войны"], 700),
    ("кулинария", "ru", ["блюдо кухня", "узбекская кухня блюдо", "турецкая кухня", "итальянская кухня", "хлеб", "чай", "кофе напиток",
                         "специя", "фрукт", "овощ", "мясное блюдо", "десерт", "суп", "молочный продукт", "крупа"], 500),
    ("автомобили", "ru", ["автомобиль модель", "автомобильная компания", "двигатель внутреннего сгорания", "электромобиль",
                          "Chevrolet", "Toyota", "BMW", "Mercedes-Benz", "Tesla", "BYD", "коробка передач", "спортивный автомобиль",
                          "грузовой автомобиль", "мотоцикл", "UzAuto Motors", "Формула-1 команда"], 600),
    ("ислам и культура узбекистана", "ru", ["ислам", "Коран сура", "пророк в исламе", "мечеть", "исламский праздник", "хадж",
                                            "исламский учёный", "суфизм", "медресе", "узбекская литература", "узбекский писатель",
                                            "узбекская музыка", "узбекский национальный", "махалля", "узбекское кино",
                                            "архитектура Узбекистана", "Имам аль-Бухари", "Накшбанди"], 600),
    ("английский язык", "ru", ["английский язык грамматика", "время глагола английский", "часть речи", "английская идиома",
                               "фонетика английского языка", "американский английский", "британский английский", "артикль",
                               "неправильные глаголы", "лингвистика понятие", "алфавит", "перевод", "этимология"], 400),
    ("o'zbekiston 2 (uz)", "uz", ["Oʻzbekiston", "shahar Oʻzbekiston", "tuman", "oʻzbek yozuvchisi", "oʻzbek shoiri", "tarix", "islom",
                                  "masjid", "futbol", "kino", "fan", "kompyuter", "internet", "telefon", "sogʻliq", "iqtisodiyot",
                                  "geografiya", "daryo", "togʻ", "davlat", "urush", "kosmos", "hayvon", "oʻsimlik", "taom"], 1200),
]
STOP_SECTION = re.compile(r"^(примечания|литература|ссылки|см\. также|источники|комментарии|галерея|библиография|"
                          r"manbalar|adabiyotlar|havolalar|izohlar)\s*$", re.I)


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"done": [], "added": 0}


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


LIVE = ROOT / "cache" / "live.flag"   # core/voice_asr.py трогает файл на каждой живой фразе хозяина


def yield_to_owner() -> None:
    """Хозяин сейчас разговаривает с Альтроном (флаг моложе 120 с) — стоим и не грузим Мак и базу."""
    if (ROOT / "cache" / "learn_wiki.stop").exists():   # просьба остановиться (утро, перезапуск): выходим между шагами, без открытой записи
        print("СТОП по файлу cache/learn_wiki.stop", flush=True)
        raise SystemExit(0)
    said = False
    while True:
        try:
            fresh = time.time() - LIVE.stat().st_mtime < 120
        except OSError:
            return
        if not fresh:
            return
        if not said:
            print("    хозяин разговаривает — жду", flush=True)
            said = True
        time.sleep(20)


def api(cl: httpx.Client, lang: str, **params) -> dict:
    """Один запрос. Сайт просит подождать (429, Retry-After) — ждём столько, сколько просит."""
    yield_to_owner()
    for attempt in range(6):
        try:
            r = cl.get(f"https://{lang}.wikipedia.org/w/api.php", params={"format": "json", "formatversion": 2, **params})
            if r.status_code == 429 or r.status_code >= 500:
                wait = min(180, int(r.headers.get("retry-after") or 20) + 2)
                print(f"    сайт просит подождать {wait} с", flush=True)
                time.sleep(wait)
                continue
            r.raise_for_status()
            time.sleep(PAUSE)
            return r.json()
        except (httpx.HTTPError, ValueError):
            time.sleep(5 * (attempt + 1))
    return {}


def intros(cl: httpx.Client, lang: str, query: str, offset: int) -> tuple[list[tuple[str, str]], int | None]:
    """20 статей по запросу за один запрос: (название, вступление). Второе значение — смещение следующей страницы."""
    d = api(cl, lang, action="query", generator="search", gsrsearch=query, gsrnamespace=0, gsrlimit=20, gsroffset=offset,
            prop="extracts|pageprops", exintro=1, explaintext=1, exlimit=20, ppprop="disambiguation")
    pages = (d.get("query") or {}).get("pages") or []
    out = [(p["title"], p.get("extract") or "") for p in sorted(pages, key=lambda p: p.get("index", 0))
           if "disambiguation" not in (p.get("pageprops") or {})]
    nxt = (d.get("continue") or {}).get("gsroffset")
    return out, nxt


def titles_for(cl: httpx.Client, lang: str, query: str, limit: int) -> list[str]:
    out, off, pages = [], 0, 0
    max_pages = 20 if query.startswith("incategory:") else 2      # обычный запрос глубже 2 страниц — уже не по теме
    while len(out) < limit and off < 9500 and pages < max_pages:
        pages += 1
        d = api(cl, lang, action="query", list="search", srsearch=query, srnamespace=0, srlimit=min(500, max(50, limit)),
                sroffset=off, srprop="size")
        hits = (d.get("query") or {}).get("search") or []
        out += [h["title"] for h in hits if h.get("size", 0) > 3000]      # совсем короткие заготовки не берём
        if not d.get("continue") or not hits:
            break
        off = d["continue"].get("sroffset", off + len(hits))
    return out[:limit]


def paragraphs(title: str, text: str) -> list[str]:
    """Статья → абзацы-знания (с названием впереди). Списки, таблицы и хвостовые разделы отбрасываем."""
    out, buf = [], ""
    for line in text.split("\n"):
        line = line.strip()
        if STOP_SECTION.match(line):
            break
        if len(line) < 80 or line.count(".") + line.count("!") + line.count("?") < 1:   # заголовок раздела / обрывок списка
            continue
        if sum(c.isalpha() for c in line) < 0.6 * len(line):                              # цифры/формулы/таблица
            continue
        buf = (buf + " " + line).strip() if buf else line
        if len(buf) < 250:
            continue
        while len(buf) > 1100:                                                            # длинный абзац — по предложениям
            cut = buf.rfind(". ", 300, 1100)
            cut = cut + 1 if cut > 0 else 1100
            out.append(buf[:cut].strip())
            buf = buf[cut:].strip()
        if len(buf) >= 200:
            out.append(buf)
        buf = ""
        if len(out) >= PER_ARTICLE:
            break
    return [f"{title}. {p}" for p in out[:PER_ARTICLE]]


def fetch(cl: httpx.Client, lang: str, title: str) -> str:
    d = api(cl, lang, action="query", prop="extracts|pageprops", explaintext=1, exsectionformat="plain", redirects=1, titles=title)
    pages = (d.get("query") or {}).get("pages") or []
    if not pages or pages[0].get("missing") or "disambiguation" in (pages[0].get("pageprops") or {}):
        return ""
    return pages[0].get("extract") or ""


def _add(*a, **kw) -> int:
    """brain.add с повтором: в базу пишут и другие загрузчики, «database is locked» — ждём и пробуем снова (до ~10 минут)."""
    import sqlite3
    import brain
    for attempt in range(40):
        try:
            return brain.add(*a, **kw)
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) and "busy" not in str(e):
                raise
            if attempt % 10 == 0:
                print("    база занята другим загрузчиком, жду", flush=True)
            time.sleep(15)
    return 0


def _bulk(rows: list[tuple[str, str, str, str]]) -> int:
    """Пачка знаний одной транзакцией: (ссылка, название, абзац, происхождение). По одной записи база принимала медленно —
    каждая ждала очередь с другими загрузчиками; пачка берёт блокировку один раз. Без векторов, дубли — по журналу хэшей."""
    import sqlite3
    import brain
    if not rows:
        return 0
    yield_to_owner()
    ts = dt.datetime.now().isoformat(timespec="seconds")
    for attempt in range(60):
        con = sqlite3.connect(brain.DB, timeout=60)
        try:
            con.execute("BEGIN IMMEDIATE")
            n = 0
            for url, title, text, origin in rows:
                h = brain._hash("wiki", text)
                if con.execute("SELECT 1 FROM ledger WHERE hash=?", (h,)).fetchone():
                    continue
                cur = con.execute("INSERT OR IGNORE INTO docs(kind, source, title, ts, text, emb) VALUES ('wiki',?,?,?,?,NULL)",
                                  (url, title, ts, text))
                n += cur.rowcount
                did = cur.lastrowid if cur.rowcount else None
                con.execute("INSERT OR REPLACE INTO ledger(hash, doc_id, kind, source, origin, version, ts) VALUES (?,?,'wiki',?,?,1,?)",
                            (h, did, url, origin, ts))
            con.commit()
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")   # 21.12 ночь, hub: WAL не раздувать (ночью дорос до 1 ГБ)
            return n
        except sqlite3.OperationalError as e:
            con.rollback()
            if "unable to open" in str(e):          # 21.12: сбой тома — стоп, не повторять
                print(f"СТОП: база недоступна ({e})", flush=True)
                raise SystemExit(3)
            if "locked" not in str(e) and "busy" not in str(e):
                raise
            time.sleep(5)
        finally:
            con.close()
    print("    база занята слишком долго, пачка пропущена", flush=True)
    return 0


def total() -> int:
    import brain
    return sum(v["chunks"] for v in brain.stats().values())


# сколько знаний (абзацев) нужно на тему — в базу параллельно пишет tools/learn_code.py, поэтому считаем СВОИ, а не общий счёт
CAPS = {"телефоны и техника": 5500, "youtube и съёмка": 1500, "военная техника и история": 4500, "узбекистан и самарканд": 3500,
        "o'zbekiston (uz)": 1500, "mac и программы": 3000, "общие знания": 12000,
        "здоровье и спорт": 3000, "финансы и бизнес": 3000, "география и страны": 4000, "наука и космос": 4000, "история мира": 4000,
        "кино и музыка": 2500, "кулинария": 1500, "автомобили": 2000, "ислам и культура узбекистана": 2500, "английский язык": 1200,
        "o'zbekiston 2 (uz)": 4000}


def topic_count(topic: str) -> int:
    import brain
    con = brain._db()
    try:
        return con.execute("SELECT count(*) FROM ledger WHERE origin LIKE ?", (f"wikipedia-%тема:{topic}",)).fetchone()[0]
    finally:
        con.close()


def run(target: int, plan_only: bool) -> None:
    import brain
    brain.embed = lambda texts: None          # без векторов: только слова (см. заголовок файла)
    st = load_state()
    done = set(st["done"])
    qdone = st.setdefault("queries", {})      # запрос → с какого смещения продолжать
    have = total()
    print(f"знаний сейчас: {have}, цель: {target}", flush=True)
    with httpx.Client(headers=UA, timeout=40) as cl:
        for topic, lang, queries, quota in TOPICS:
            added_topic, arts = 0, 0
            quota *= 3                         # вступление даёт 1–2 знания, а не 8 — статей нужно больше
            cap = CAPS.get(topic, 2000) - topic_count(topic)
            if cap <= 0:
                print(f"[{topic}] уже набрано", flush=True)
                continue
            for q in queries:
                deep = 9000 if q.startswith("incategory:") else max(200, min(600, 2 * quota // len(queries)))
                off = qdone.get(f"{lang}:{q}", 0)
                while off is not None and off < deep and added_topic < cap and arts < quota:
                    batch, nxt = intros(cl, lang, q, off)
                    if plan_only:
                        print(f"  {q[:40]}: {[t for t, _ in batch][:5]}", flush=True)
                        break
                    pack = []
                    for t, text in batch:
                        key = f"{lang}:{t}"
                        if key in done or len(text) < 250:
                            continue
                        url = f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))
                        pack += [(url, t, p, f"wikipedia-{lang} {TODAY} тема:{topic}") for p in paragraphs(t, text)]
                        arts += 1
                        done.add(key)
                    n = _bulk(pack)                      # вся страница выдачи (до 20 статей) — одной записью в базу
                    have += n
                    added_topic += n
                    st["added"] += n
                    off = nxt if batch else None
                    qdone[f"{lang}:{q}"] = off if off is not None else 10 ** 6
                    st["done"] = sorted(done)
                    save_state(st)
                print(f"  [{topic}] {q[:40]}: статей {arts}, +{added_topic}, всего {have}", flush=True)
                if added_topic >= cap or plan_only and q == queries[1]:
                    break
            print(f"[{topic}] добавлено знаний: {added_topic}, всего {have}", flush=True)
    print(f"ГОТОВО: знаний {total()}", flush=True)


# 21.12: ключевые статьи по темам хозяина — берутся по точному названию (поиск по теме их не гарантирует: на «что такое
# Катюша», «когда затонул Курск», «кто такой Улугбек» статей в базе не оказалось). Статья целиком, до 12 абзацев.
MUST = """Реактивный двигатель|Турбореактивный двигатель|Воздушно-реактивный двигатель|uz:Mirzo Ulugʻbek|uz:Zahiriddin Muhammad Bobur|uz:Alisher Navoiy|uz:Ibn Sino|uz:Amir Temur|iPhone|Samsung Galaxy|Android|iOS|AMOLED|OLED|Жидкокристаллический дисплей|Exynos|Snapdragon|Apple A17|Apple M1|eSIM|
SIM-карта|Телефон|Мобильный телефон|Смартфон|Сенсорный экран|Частота обновления|Пиксель|Мегапиксель|Оперативная память|
Флеш-память|Литий-ионный аккумулятор|Беспроводная зарядка|NFC|GPS|Wi-Fi|Bluetooth|5G|USB|Apple|Samsung|Xiaomi|Huawei|Google|
Стив Джобс|Илон Маск|Tesla|SpaceX|Starlink|ChatGPT|OpenAI|Anthropic|Искусственный интеллект|Нейронная сеть|Машинное обучение|
YouTube|Instagram|TikTok|Telegram|WhatsApp|Выдержка (фотография)|Диафрагма объектива|Светочувствительность фотоматериала|
Экспозиция (фото)|Баланс белого цвета|Боке|Глубина резко изображаемого пространства|Фокусное расстояние|Хромакей|Битрейт|
Кадровая частота|Разрешение (компьютерная графика)|4K|H.264|HEVC|Цветокоррекция|Видеомонтаж|Раскадровка|Штатив|Стедикам|
Беззеркальный фотоаппарат|Цифровой зеркальный фотоаппарат|GoPro|Квадрокоптер|DJI|Таймлапс|Замедленная съёмка|
Т-34|Т-72|Т-90|Т-14|Тигр (танк)|Пантера (танк)|Маус (танк)|M1 Абрамс|Леопард 2|Меркава|ИС-2|КВ-1|Катюша (оружие)|
Автомат Калашникова|Курск (подводная лодка)|Бисмарк (линкор)|Ямато (линкор)|Титаник|Аврора (крейсер)|Су-27|Су-57|МиГ-29|МиГ-31|
F-16 Fighting Falcon|F-22 Raptor|F-35 Lightning II|Boeing B-52 Stratofortress|Ту-160|Ту-95|Ми-24|AH-64 Apache|С-400|
Вторая мировая война|Великая Отечественная война|Первая мировая война|Сталинградская битва|Курская битва|Битва за Москву|
Блокада Ленинграда|Битва за Берлин|Нормандская операция|Нападение на Пёрл-Харбор|Атомные бомбардировки Хиросимы и Нагасаки|
Холодная война|Карибский кризис|Афганская война (1979—1989)|Наполеон I|Александр Македонский|Чингисхан|Юлий Цезарь|
Римская империя|Монгольская империя|Османская империя|Ядерное оружие|Царь-бомба|Межконтинентальная баллистическая ракета|
Узбекистан|Самарканд|Ташкент|Бухара|Хива|Тамерлан|Улугбек|Обсерватория Улугбека|Гур-Эмир|Регистан|Шахи-Зинда|Биби-Ханым|
Алишер Навои|Бабур|Авиценна|Аль-Хорезми|Аль-Бируни|Империя Тимуридов|Узбекский сум|Узбекский язык|Узбеки|Плов|
Великий шёлковый путь|Аральское море|Амударья|Сырдарья|Ферганская долина|Каракалпакстан|Шавкат Мирзиёев|Ислам Каримов|
Афросиаб|Согдиана|Хорезм|Мавераннахр|Навруз|Тюбетейка|Ташкентский метрополитен|Чарвакское водохранилище|
macOS|Macintosh|MacBook Pro|Apple silicon|Finder|Blender|DaVinci Resolve|Adobe After Effects|Adobe Premiere Pro|
Adobe Photoshop|Final Cut Pro|Unreal Engine|Unity (игровой движок)|Трассировка лучей|Рендеринг|Шейдер|Полигональная сетка|
Ключевой кадр|Захват движения|Компьютерная анимация|Python|JavaScript|Git|GitHub|Linux|Windows|Терминал (сеть)|
Операционная система|Интернет|Всемирная паутина|HTTP|IP-адрес|Облачные вычисления|Видеокарта|Центральный процессор|
Солнечная система|Солнце|Земля|Луна|Марс|Юпитер|Сатурн|Венера|Меркурий|Чёрная дыра|Млечный Путь|Большой взрыв|
Диффузное излучение неба|Радуга|Гравитация|Скорость света|Теория относительности|Альберт Эйнштейн|Исаак Ньютон|
Никола Тесла|Александр Белл|Юрий Гагарин|Аполлон-11|Международная космическая станция|ДНК|Эволюция|Динозавры|
Фотосинтез|Атом|Периодическая система химических элементов|Электричество|Джомолунгма|Тихий океан|Амазонка|Сахара|
Антарктида|Россия|США|Китай|Турция|Казахстан|Москва|Ислам|Коран|Мекка|Рамадан|Олимпийские игры|
Чемпионат мира по футболу|Лионель Месси|Криштиану Роналду|Биткойн|Инфляция|Доллар США|
Хамса (Навои)|Спутники Марса|Фобос (спутник)|Розендал, Тон|Fortnite|Epic Games|Blackmagic Design|Adobe|Тим Кук|Билл Гейтс|
Microsoft|Amazon|Nvidia|Qualcomm|MediaTek|Apple A16|Apple M4|iPhone 15 Pro|iPhone 16|iPhone 16 Pro|Samsung Galaxy S24|
Google Pixel|Xiaomi 14|Dynamic Island|Face ID|Touch ID|Siri|iCloud|AirPods|Apple Watch|iPad|Apple Vision Pro|Марат (линкор)|
БМ-13|К-141 «Курск»|Т-80|Т-62|Т-55|Шерман (танк)|Мессершмитт Bf.109|Ил-2|Спитфайр|ППШ|Винтовка Мосина|Томагавк (ракета)|
Искандер (ракетный комплекс)|Авианосец|Линкор|Подводная лодка|Танк|Истребитель|Беспилотный летательный аппарат|
Георгий Жуков|Адольф Гитлер|Иосиф Сталин|Уинстон Черчилль|Битва при Мидуэе|Операция «Багратион»|Брестская крепость|
Джалал ад-Дин Мангуберди|Шейбани-хан|Бухарское ханство|Хивинское ханство|Кокандское ханство|Туркестанская АССР|
Узбекская ССР|Наманган|Андижан|Фергана|Нукус|Термез|Шахрисабз|Зарафшан (река)|Тянь-Шань|Флаг Узбекистана|
Конституция Узбекистана|Экономика Узбекистана|Население Узбекистана|Ташкентское землетрясение (1966)|Самса|Лагман|
Сон|Кофе|Витамины|Сердце|Мозг человека|Иммунитет|Сахарный диабет|Вирус|Вакцина|Вода|Кислород|Золото|Нефть|
Электромобиль|Солнечная батарея|Ядерный реактор|Интернет вещей|Блокчейн|Квантовый компьютер|Робот|3D-печать|
Землетрясение|Вулкан|Цунами|Глобальное потепление|Часовой пояс|Високосный год|Число пи|Простое число|Теорема Пифагора|
Шахматы|Футбол|Бокс|UFC|Формула-1|Курение|Бодибилдинг|Английский язык|Русский язык|Арабский язык|Турецкий язык""".replace("\n", "").split("|")


def must() -> None:
    """Ключевые статьи по названию. Состояние общего загрузчика не трогаем (он может идти рядом); повторы отсекает база."""
    import brain
    brain.embed = lambda texts: None
    added = miss = 0
    pack: list = []
    with httpx.Client(headers=UA, timeout=40) as cl:
        for n, t in enumerate(MUST, 1):
            lang, _, bare = t.strip().rpartition(":") if t.strip()[:3] == "uz:" else ("ru", "", t)   # 21.12: «uz:Название» — статья узбекской Википедии
            t = bare
            url = f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(t.strip().replace(" ", "_"))
            try:   # уже брали целиком — второй раз сайт не дёргаем
                import sqlite3
                con = sqlite3.connect(f"file:{brain.DB}?mode=ro", uri=True, timeout=30)
                was = con.execute("SELECT 1 FROM ledger WHERE kind='wiki' AND source=? AND origin LIKE '%тема:ключевые' LIMIT 1", (url,)).fetchone()
                con.close()
            except Exception:  # noqa: BLE001
                was = None
            if was:
                continue
            try:
                text = fetch(cl, lang, t.strip())
            except Exception as e:  # noqa: BLE001
                print(f"  {t}: ошибка {str(e)[:80]}", flush=True)
                continue
            if len(text) < 250:
                miss += 1
                print(f"  {t}: нет статьи", flush=True)
                continue
            pack += [(url, t.strip(), p, f"wikipedia-{lang} {TODAY} тема:ключевые") for p in paragraphs(t.strip(), text)]
            if n % 10 == 0:
                added += _bulk(pack)
                pack = []
                print(f"  ключевые: {n}/{len(MUST)}, +{added}", flush=True)
        added += _bulk(pack)
    print(f"КЛЮЧЕВЫЕ ГОТОВО: статей {len(MUST) - miss}/{len(MUST)}, добавлено знаний {added}", flush=True)


# вопрос → слово, которое должно быть в найденном знании
CHECKS = [("какой калибр пушки у танка Тигр", "88"), ("когда построили обсерваторию Улугбека", "Улугбек"),
          ("что такое OLED дисплей", "органическ"), ("кто основал компанию Apple", "Джобс"),
          ("в каком году вышел первый iPhone", "2007"), ("что такое диафрагма объектива", "отверсти"),
          ("кто такой Тамерлан", "Тимур"), ("какая столица Узбекистана", "Ташкент"),
          ("что такое Регистан", "площад"), ("на каком движке работает Fortnite", "Unreal"),
          ("что такое трассировка лучей", "луч"), ("кто создал Blender", "Розендал"),
          ("сколько спутников у Марса", "Фобос"), ("линкор Бисмарк когда потоплен", "1941"),
          ("что такое Snapdragon", "Qualcomm"), ("когда началась Вторая мировая война", "1939"),
          ("кто написал Хамса", "Навои"), ("что такое Великий шёлковый путь", "торгов"),
          ("какая дальность у Bluetooth", "метр"), ("что такое кодек H.264", "сжат"),
          ("истребитель Су-57 первый полёт", "2010"), ("что такое литий-ионный аккумулятор", "литий"),
          ("кто основал YouTube", "Чен"), ("авианосец Нимиц водоизмещение", "тонн"),
          ("что такое нейронная сеть", "нейрон"), ("когда высохло Аральское море", "Арал")]


# 21.12: ещё 30 вопросов по темам хозяина; ответ — любое из слов через «|»
CHECKS30 = [("сколько мегапикселей у камеры iPhone 15 Pro", "48"), ("что такое AMOLED", "органическ|светодиод"),
            ("кто делает процессоры Exynos", "Samsung"), ("что такое частота обновления экрана", "герц|Гц"),
            ("что такое Android", "Google"), ("что такое выдержка в фотографии", "затвор"),
            ("что такое ISO в фотоаппарате", "светочувствительн"), ("что такое хромакей", "фон"), ("что такое битрейт", "бит"),
            ("что такое боке", "размыт|резкост"), ("какой калибр у танка Т-72", "125"), ("что такое Катюша", "реактивн"),
            ("когда была Курская битва", "1943"), ("подводная лодка Курск когда затонула", "2000"),
            ("когда закончилась Сталинградская битва", "1943"), ("сколько весит танк Маус", "188|тонн"),
            ("кто такой Амир Темур", "полковод|завоевател|Тимурид"), ("что такое Гур-Эмир", "мавзоле"),
            ("сколько человек живёт в Самарканде", "населени|жител"), ("кто такой Мирзо Улугбек", "астроном"),
            ("что такое Шахи-Зинда", "мавзоле|некропол"), ("какая валюта в Узбекистане", "сум"),
            ("что такое DaVinci Resolve", "Blackmagic"), ("что такое After Effects", "Adobe"), ("что такое Unreal Engine", "Epic"),
            ("что такое Final Cut Pro", "Apple"), ("почему небо голубое", "рассеян"),
            ("сколько планет в солнечной системе", "восемь|восьм|8 планет"), ("кто изобрёл телефон", "Белл"),
            ("что такое чёрная дыра", "гравитац")]


def check() -> None:
    """Что реально уйдёт в подсказку мозгу (как в altron.build_messages): brain.search + wiki_recall.merge."""
    import os
    import brain
    import wiki_recall
    bg = os.environ.get("ALTRON_BG_OLLAMA", "http://127.0.0.1:11435")   # второй Мак: вектор запроса считаем там, живой Альтрон — на 11434
    try:
        if httpx.get(bg + "/api/tags", timeout=2).status_code == 200:
            brain.OLLAMA = bg
    except Exception:  # noqa: BLE001 — кабель выдернули / второй Мак спит: остаёмся на своём
        pass
    print("Ollama для проверки:", brain.OLLAMA, flush=True)

    def has(h: dict, words: str) -> bool:
        t = (h["title"] + " " + h["text"]).lower()
        return any(w.lower() in t for w in words.split("|"))

    for name, checks in (("26 старых", CHECKS), ("30 новых", CHECKS30)):
        ok = top2 = 0
        tq, ts, tw = [], [], []
        for q, word in checks:
            t0 = time.time()
            quick = brain.quick(q, k=4)
            tq.append(time.time() - t0)
            t0 = time.time()
            full = brain.search(q, k=6, count_use=False)
            ts.append(time.time() - t0)
            t0 = time.time()
            hits = wiki_recall.merge(q, full)
            tw.append(time.time() - t0)
            pos = next((n for n, h in enumerate(hits) if has(h, word)), -1)
            if pos < 0 and any(has(h, word) for h in quick):
                pos = 9
            ok += pos >= 0
            top2 += 0 <= pos < 2
            print(("✅" if 0 <= pos < 2 else "🟡" if pos >= 0 else "❌"), q, "→", "; ".join(f"{h['kind']}:{h['title'][:28]}" for h in hits[:2]) or "—")
        tq.sort()
        ts.sort()
        tw.sort()
        m = len(checks) // 2
        print(f"[{name}] знаний: {total()} | находит ответ: {ok}/{len(checks)}, в первых двух: {top2}/{len(checks)} | быстрый поиск: медиана "
              f"{tq[m] * 1000:.0f} мс, макс {tq[-1] * 1000:.0f} мс | полный поиск: медиана {ts[m] * 1000:.0f} мс, макс {ts[-1] * 1000:.0f} мс"
              f" | слой Википедии: медиана {tw[m] * 1000:.0f} мс, макс {tw[-1] * 1000:.0f} мс")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=50000)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--must", action="store_true", help="ключевые статьи по точному названию")
    a = ap.parse_args()
    if a.check:
        check()
    elif a.must:
        must()
    else:
        run(a.target, a.plan)
