"""Намаз, салам и часовой пояс хозяина (круг 3, 03.12.2026).

«время намаза», «когда следующий намаз», «прочитал зухр», «какие намазы сегодня», «напоминай о намазе» / «не напоминай о намазе»,
«ассалому алейкум» (ответ), «мой часовой пояс», «поставь часовой пояс Asia/Tashkent», «сколько времени у меня».
Время намаза: бесплатный api.aladhan.com (через security.safe_get), по умолчанию Ташкент, ханафитский аср.
Часовой пояс хозяина (memory/owner_tz.json, по умолчанию Asia/Tashkent): tz_line() идёт в промпт через persona.addon.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import time
from pathlib import Path

import lifeutil as U
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml
from urllib.parse import quote  # noqa: E402

NAMES = [("Fajr", "фаджр", "утренний"), ("Dhuhr", "зухр", "обеденный"), ("Asr", "аср", "послеполуденный"),
         ("Maghrib", "магриб", "вечерний"), ("Isha", "хуфтон", "ночной")]
RU = {k: r for k, r, _ in NAMES}
DEFAULT_TZ = OWN.tz() or "Asia/Tashkent"
TZ_ALIASES = {"ташкент": "Asia/Tashkent", "узбекистан": "Asia/Tashkent", "москв": "Europe/Moscow", "стамбул": "Europe/Istanbul",
              "турци": "Europe/Istanbul", "дубай": "Asia/Dubai", "алматы": "Asia/Almaty", "казахстан": "Asia/Almaty",
              "лондон": "Europe/London", "берлин": "Europe/Berlin", "париж": "Europe/Paris", "нью-йорк": "America/New_York",
              "сеул": "Asia/Seoul", "пекин": "Asia/Shanghai", "китай": "Asia/Shanghai", "баку": "Asia/Baku",
              "джидда": "Asia/Riyadh", "саудовск": "Asia/Riyadh", "бишкек": "Asia/Bishkek", "киев": "Europe/Kyiv"}


# ---------- 2005 часовой пояс ----------
def owner_tz() -> str:
    tz = (U.load("owner_tz.json", {}) or {}).get("tz")
    return tz if isinstance(tz, str) and tz else DEFAULT_TZ


def set_tz(name: str) -> str | None:
    from zoneinfo import ZoneInfo
    cand = TZ_ALIASES.get(next((k for k in TZ_ALIASES if k in name.lower()), ""), name.strip())
    try:
        ZoneInfo(cand)
    except Exception:  # noqa: BLE001
        return None
    U.save("owner_tz.json", {"tz": cand, "ts": time.time()})
    return cand


def owner_now(tz: str | None = None) -> dt.datetime:
    from zoneinfo import ZoneInfo
    try:
        return dt.datetime.now(ZoneInfo(tz or owner_tz()))
    except Exception:  # noqa: BLE001
        return dt.datetime.now()


def tz_line() -> str:
    """Строка для промпта: часовой пояс хозяина и его местное время."""
    n = owner_now()
    off = n.utcoffset()
    h = int(off.total_seconds() // 3600) if off else 0
    return f"Часовой пояс хозяина: {owner_tz()} (UTC{h:+d}), у него сейчас {n:%H:%M %d.%m}."


def _tz_cmd(low: str, text: str) -> str | None:
    if re.match(r"^(?:мой\s+)?часов\w+\s+пояс\??$|^какой\s+у\s+меня\s+часов\w+\s+пояс\??$", low):
        return tz_line()
    m = re.match(r"^(?:поставь|установи|привяжи|смени)\s+(?:мой\s+)?часов\w+\s+пояс\s+(.+)$", low)
    if m:
        raw = re.sub(r"^(?:на|в)\s+", "", re.split(r"пояс\w*\s+", text.strip(), maxsplit=1, flags=re.I)[-1].strip(), flags=re.I)
        tz = set_tz(raw)
        return f"Часовой пояс: {tz}. {tz_line()}" if tz else "Не знаю такой пояс. Скажите город или вид Asia/Tashkent."
    if re.match(r"^(?:сколько\s+времени|который\s+час)\s+у\s+меня\??$", low):
        return f"У вас {owner_now():%H:%M}, {owner_tz()}."
    return None


# ---------- 2067 время намаза ----------
def _cache() -> dict:
    return U.load("prayer.json", {"days": {}, "log": {}, "remind": False, "reminded": {}})


NEED_CITY = "Скажите ваш город, например «мой город Ташкент», — и я посчитаю время намаза для него."


def _place() -> tuple[str, str, str] | None:
    """(метка для кэша, часть запроса aladhan, как назвать место). Город из настроек → геолокация Мака → None.
    04.12: раньше без города молча считалось для Ташкента."""
    city = OWN.city("en") or OWN.city()
    if city:
        return f"city:{city}", f"timingsByAddress/{{d}}?address={quote(city)}", OWN.city() or city
    if os.environ.get("ALTRON_SELFTEST"):
        return None
    c = _cache()
    g = c.get("geo")
    if not g or time.time() - g[2] > 86400:
        try:
            import home_plus
            loc = home_plus.location()
        except Exception:  # noqa: BLE001
            loc = None
        if not loc:
            return None
        g = [round(loc[0], 3), round(loc[1], 3), time.time()]
        c["geo"] = g
        U.save("prayer.json", c)
    return f"geo:{g[0]},{g[1]}", f"timings/{{d}}?latitude={g[0]}&longitude={g[1]}", "по геолокации"


def timings(day: dt.date | None = None) -> dict[str, str] | None:
    day = day or owner_now().date()
    pl = _place()
    if not pl:
        return None
    c = _cache()
    key = f"{day.isoformat()}|{pl[0]}"
    if key in c["days"]:
        return c["days"][key]
    try:
        j = U.get("https://api.aladhan.com/v1/" + pl[1].format(d=f"{day:%d-%m-%Y}") + "&method=3&school=1").json()
        tm = j["data"]["timings"]
        out = {k: re.match(r"\d\d:\d\d", tm[k]).group(0) for k, _, _ in NAMES}
        out["Sunrise"] = re.match(r"\d\d:\d\d", tm["Sunrise"]).group(0)
    except Exception:  # noqa: BLE001
        return None
    c["days"] = {k: v for k, v in c["days"].items() if k >= (day - dt.timedelta(days=3)).isoformat()}
    c["days"][key] = out
    U.save("prayer.json", c)
    return out


def next_prayer(now: dt.datetime | None = None) -> tuple[str, str, int] | None:
    now = now or owner_now()
    tm = timings(now.date())
    if not tm:
        return None
    cur = now.hour * 60 + now.minute
    for k, ru, _ in NAMES:
        h, m = map(int, tm[k].split(":"))
        if h * 60 + m > cur:
            return ru, tm[k], h * 60 + m - cur
    tm2 = timings(now.date() + dt.timedelta(days=1))
    if not tm2:
        return None
    h, m = map(int, tm2["Fajr"].split(":"))
    return "фаджр", tm2["Fajr"], 24 * 60 - cur + h * 60 + m


def _times_text() -> str:
    pl = _place()
    if not pl:
        return NEED_CITY
    tm = timings()
    if not tm:
        return "Не получил время намаза: нет связи с api.aladhan.com. Попробуйте позже."
    return f"Намаз сегодня ({pl[2]}): " + ", ".join(f"{ru} {tm[k]}" for k, ru, _ in NAMES) + f". Восход {tm['Sunrise']}."


def log_prayer(name_ru: str) -> str:
    c = _cache()
    today = owner_now().date().isoformat()
    done = c["log"].setdefault(today, [])
    if name_ru not in done:
        done.append(name_ru)
    c["log"] = {k: v for k, v in c["log"].items() if k >= (owner_now().date() - dt.timedelta(days=60)).isoformat()}
    U.save("prayer.json", c)
    return f"Записал: {name_ru}. Сегодня прочитано {len(done)} из 5. Да примет Аллах."


def day_report() -> str:
    c = _cache()
    done = c["log"].get(owner_now().date().isoformat(), [])
    left = [ru for _, ru, _ in NAMES if ru not in done]
    week = sum(len(v) for k, v in c["log"].items() if k >= (owner_now().date() - dt.timedelta(days=6)).isoformat())
    return (f"Сегодня прочитано: {', '.join(done) or 'пока ничего'}." + (f" Осталось: {', '.join(left)}." if left else " Все пять намазов.")
            + f" За 7 дней отмечено {week} из 35.")


def due(window_min: int = 10) -> list[str]:
    """Для проактивной проверки: напоминание за ≤window_min минут до намаза, раз на намаз (если включено командой)."""
    if os.environ.get("ALTRON_SELFTEST") and not U.MEMDIR:
        return []
    c = _cache()
    if not c.get("remind"):
        return []
    n = next_prayer()
    if not n:
        return []
    ru, hhmm, mins = n
    key = f"{owner_now().date().isoformat()}-{ru}"
    if 0 <= mins <= window_min and key not in c["reminded"]:
        c["reminded"] = {key: 1}
        U.save("prayer.json", c)
        return [f"Через {mins} мин. {ru} намаз ({hhmm})."]
    return []


GREET = re.compile(r"^(?:ассалому?\s*[-]?\s*алейкум|ассаламу\s*алейкум|ассалаумалейкум|ассалом\s*алейкум|салом\s*алейкум|салам\s*алейкум|"
                   r"салам|салом|as-?salamu\s*alaykum|assalomu\s*alaykum|salom|salam)(?:\s+ва\s+рахматуллох\w*)?(?:\s+(?:альтрон|брат|дружище))?$")
NAME_RX = re.compile(r"(?:прочитал[аи]?|совершил[аи]?|сделал[аи]?)\s+(?:намаз\s+)?(фаджр|утренний|зухр|обеденный|аср|послеполуденный|магриб|вечерний|хуфтон|ишо|ночной)(?:\s+намаз)?")


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip()
    low = U.norm(t).rstrip(",!?")
    if not low:
        return None
    if GREET.match(low):
        return "Ва алейкум ассалом! Слушаю вас."
    r = _tz_cmd(low, t)
    if r:
        return r
    m = re.match(r"^(?:мой\s+город|город\s+для\s+намаза)\s+(.{2,40})$", low)
    if m:
        c = m.group(1).strip(" .!")
        try:
            cc = U.city(c)
            c = cc[3] if cc else c[:1].upper() + c[1:]
        except Exception:  # noqa: BLE001
            c = c[:1].upper() + c[1:]
        OWN.save(city_ru=c, city=c)
        return f"Запомнил: ваш город — {c}. Время намаза и погода теперь для него."
    m = NAME_RX.search(low) if "намаз" in low or re.match(r"^(?:прочитал|совершил)\w*\s+(?:фаджр|зухр|аср|магриб|хуфтон|ишо)", low) else None
    if m:
        w = m.group(1)
        ru = next((r_ for _, r_, alt in NAMES if w in (r_, alt) or (w == "ишо" and r_ == "хуфтон")), "зухр")
        return log_prayer(ru)
    if re.match(r"^(?:время|расписание)\s+намаз\w*(?:\s+сегодня)?$|^когда\s+намаз\??$|^намаз\s+сегодня$", low):
        return _times_text()
    if re.match(r"^(?:когда\s+)?(?:следующ\w+|ближайш\w+)\s+намаз\??$|^когда\s+следующий\s+намаз\??$", low):
        if not _place():
            return NEED_CITY
        n = next_prayer()
        if not n:
            return "Не получил время намаза: нет связи с api.aladhan.com."
        ru, hhmm, mins = n
        return f"Следующий: {ru} в {hhmm}, через {mins // 60} ч {mins % 60} мин." if mins >= 60 else f"Следующий: {ru} в {hhmm}, через {mins} мин."
    if re.match(r"^(?:какие\s+)?намазы\s+(?:за\s+)?сегодня\??$|^сколько\s+намазов\s+(?:я\s+)?(?:прочитал\w*\s+)?сегодня\??$|^учет\s+намазов$", low):
        return day_report()
    if re.match(r"^напоминай\s+(?:мне\s+)?о\s+намаз\w*$", low):
        c = _cache()
        c["remind"] = True
        U.save("prayer.json", c)
        return "Хорошо, буду напоминать за 10 минут до каждого намаза."
    if re.match(r"^не\s+напоминай\s+(?:мне\s+)?о\s+намаз\w*$", low):
        c = _cache()
        c["remind"] = False
        U.save("prayer.json", c)
        return "Хорошо, напоминания о намазе выключены."
    return None


def selftest() -> bool:
    import tempfile
    os.environ["ALTRON_SELFTEST"] = "1"
    old = U.MEMDIR, U.get
    U.MEMDIR = Path(tempfile.mkdtemp())
    ok = True

    class R:
        def json(self):
            return {"data": {"timings": {"Fajr": "05:50 (+05)", "Sunrise": "07:20 (+05)", "Dhuhr": "12:30 (+05)", "Asr": "15:40 (+05)",
                                         "Maghrib": "17:45 (+05)", "Isha": "19:10 (+05)"}}}
    U.get = lambda url, **kw: R()
    old_city, old_save = OWN.city, OWN.save
    saved: dict = {}
    OWN.city = lambda lang="ru": "Tashkent" if lang == "en" else "Ташкент"   # тест не зависит от config хозяина
    OWN.save = lambda **kv: saved.update(kv)

    def chk(c, why=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL prayer", why)
    try:
        chk(command("как дела", {}) is None, "foreign")
        chk(command("ассалому алейкум", {}).startswith("Ва алейкум"), "salam")
        chk(command("салам", {}).startswith("Ва алейкум") and command("салам, что делаешь", {}) is None, "salam2")
        chk("фаджр 05:50" in command("время намаза", {}), "times")
        OWN.city = lambda lang="ru": ""   # 04.12: города нет (а геолокация в тесте выключена) → спросить, не Ташкент молча
        chk(command("время намаза", {}) == NEED_CITY and command("когда следующий намаз", {}) == NEED_CITY, "no city")
        chk("Самарканд" in (command("мой город Самарканд", {}) or "") and saved.get("city_ru") == "Самарканд", f"set city {saved}")
        OWN.city = lambda lang="ru": "Tashkent" if lang == "en" else "Ташкент"
        n = next_prayer(dt.datetime(2026, 12, 3, 13, 0, tzinfo=None))
        chk(n and n[0] == "аср" and n[2] == 160, f"next {n}")
        chk("1 из 5" in command("прочитал зухр", {}), "log")
        chk("зухр" in command("какие намазы сегодня", {}), "report")
        chk("10 минут" in command("напоминай о намазе", {}), "remind on")
        chk("UTC+5" in command("мой часовой пояс", {}), "tz")
        chk("Europe/Istanbul" in command("поставь часовой пояс Стамбул", {}), "tz set")
        chk(command("поставь часовой пояс Asia/Dubai", {}) and owner_tz() == "Asia/Dubai", "tz iana")
        chk(not tz_line().startswith("Часовой пояс хозяина: Europe"), "tz line")
    finally:
        U.MEMDIR, U.get = old
        OWN.city, OWN.save = old_city, old_save
    return ok
