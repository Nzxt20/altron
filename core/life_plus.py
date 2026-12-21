"""Жизнь, деньги, здоровье, поездки — дополнение к life.py (круг 3, 03.12.2026).

«раздели счёт 900 тысяч на 4 человек», «общий расход: Али заплатил 300 тысяч за отель на Али, Вали», «кто кому должен»,
«список вещей в Стамбул на 5 дней», «добавь актив машина 120 млн», «добавь долг банк 30 млн», «чистый капитал»,
«что необычного в тратах», «неразмеченные расходы», «разметь расход 3 как еда», «рецепт из курицы и риса»,
«программа тренировок похудеть 3 раза в неделю», «стоит ли бежать», «план путешествия в Дубай на 7 дней бюджет 20 млн»,
«заказал мыло для рук», «что пора перезаказать», «скидка на подписку Netflix».
Ничего не покупает и не отправляет: только считает, советует и пишет черновики.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import statistics
import time

import lifeutil as U
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

_ASKS = {"два": 2, "двоих": 2, "три": 3, "троих": 3, "четыре": 4, "четверых": 4, "пять": 5, "пятерых": 5, "шесть": 6}


def _fin() -> dict:
    return U.load("finance.json", {"spend": [], "budgets": {}, "saving": None})


# ---------- 585 общие расходы + список вещей ----------
def _split(low: str, text: str) -> str | None:
    m = re.match(r"^раздели\s+(?:счет|счёт|расходы?|сумму)\s+(.+?)\s+на\s+(\d+|\w+)(?:\s+человек\w*)?$", low)
    if m:
        v = U.num(m.group(1).replace(" сум", "").strip())
        n = int(m.group(2)) if m.group(2).isdigit() else _ASKS.get(m.group(2))
        if not v or not n or n < 1:
            return None
        # 21.12 hunt-f HF10: «раздели счёт 100 долларов на 3» отвечало «100 сум… по 33 сум»
        cur = next((u for rx, u in ((r"долл|\$|usd|бакс", "$"), (r"евро|€|eur", "€"), (r"рубл|₽|rub", "₽")) if re.search(rx, m.group(1))), "")
        if cur:
            f2 = lambda x: (f"{x:,.2f}".rstrip("0").rstrip(".") if x % 1 else f"{x:,.0f}").replace(",", " ") + " " + cur  # noqa: E731
            return f"{f2(v)} на {n}: по {f2(v / n)} с человека."
        return f"{U.fmt(v)} на {n}: по {U.fmt(v / n)} с человека."
    m = re.match(r"^общий\s+расход[:,\s]+(\w+)\s+заплатил\w*\s+(.+?)\s+за\s+(.+?)\s+на\s+(.+)$", text.strip(), re.I)
    if m:
        v = U.num(m.group(2).replace(" сум", "").strip())
        who = [w.strip().capitalize() for w in re.split(r"\s*,\s*|\s+и\s+", m.group(4)) if w.strip()]
        payer = m.group(1).capitalize()
        if not v or not who:
            return None
        if payer not in who:
            who.append(payer)
        d = U.load("shared_expenses.json", {"rows": []})
        d["rows"].append({"ts": time.time(), "payer": payer, "amount": v, "what": m.group(3)[:60], "people": who})
        U.save("shared_expenses.json", d)
        return f"Записал: {payer} заплатил {U.fmt(v)} за {m.group(3)[:40]}, на {len(who)} чел., по {U.fmt(v / len(who))}. Спросите: кто кому должен."
    if re.match(r"^кто\s+кому\s+должен\??$", low):
        return debts_report(U.load("shared_expenses.json", {"rows": []})["rows"])
    if re.match(r"^(?:очисти|сбрось)\s+общие\s+расходы$", low):
        U.save("shared_expenses.json", {"rows": []})
        return "Общие расходы очищены."
    return None


def debts_report(rows: list[dict]) -> str:
    if not rows:
        return "Общих расходов пока нет. Скажите: общий расход: Али заплатил 300 тысяч за отель на Али, Вали."
    bal: dict[str, float] = {}
    for r in rows:
        share = r["amount"] / len(r["people"])
        bal[r["payer"]] = bal.get(r["payer"], 0) + r["amount"]
        for p in r["people"]:
            bal[p] = bal.get(p, 0) - share
    cred = sorted([[p, v] for p, v in bal.items() if v > 1], key=lambda x: -x[1])
    debt = sorted([[p, -v] for p, v in bal.items() if v < -1], key=lambda x: -x[1])
    out = []
    i = j = 0
    while i < len(debt) and j < len(cred):
        x = min(debt[i][1], cred[j][1])
        out.append(f"{debt[i][0]} должен {cred[j][0]} {U.fmt(x)}")
        debt[i][1] -= x
        cred[j][1] -= x
        if debt[i][1] < 1:
            i += 1
        if cred[j][1] < 1:
            j += 1
    return ("; ".join(out) + ".") if out else "Все в расчёте."


PACK_BASE = ["паспорт и билеты", "деньги и карта", "зарядка и повербанк", "телефон", "лекарства и аптечка", "средства гигиены",
             "документы на отель", "удобная обувь"]


def packing(dest: str, days: int) -> str:
    r = U.llm("Составь список вещей в поездку: документы, одежда по погоде и дням, техника, гигиена, аптечка. "
              "Короткие пункты через запятую по группам. По-русски.", f"Куда: {dest}. Дней: {days}.", 500)
    if r:
        body = r
    else:
        cl = max(2, min(days, 7))
        body = ", ".join(PACK_BASE + [f"одежда на {days} дн. (комплектов белья: {cl})", "головной убор и очки"])
    slug = re.sub(r"\W+", "_", dest.lower())[:30]
    U.write_text(f"trips/packing-{slug}.md", f"# Вещи: {dest}, {days} дн.\n\n{body}\n")
    return f"Список вещей для «{dest}» (на {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}): " + U.short(body, 500)


def _pack(low: str, text: str) -> str | None:
    m = re.match(r"^(?:составь\s+)?список\s+вещей\s+(?:в|на|для|до)\s+(.+?)(?:\s+на\s+(\d+)\s+(?:дн\w*|день|суток))?$", low)
    if m:
        return packing(m.group(1).strip().capitalize(), max(1, min(int(m.group(2) or 3), 30)))
    return None


# ---------- 588 чистый капитал ----------
def _worth(low: str, text: str) -> str | None:
    m = re.match(r"^(?:добавь|запиши)\s+(актив|долг)\s+(.+?)\s+(\d[\d\s.,]*\s*(?:тысяч\w*|тыс\.?|млн\.?|миллион\w*|млрд\.?|миллиард\w*|к)?)(?:\s*(?:сум|сумов))?$", low)
    if m:
        v = U.num(m.group(3).strip())
        if v is None:
            return None
        d = U.load("networth.json", {"assets": {}, "debts": {}})
        key = "assets" if m.group(1) == "актив" else "debts"
        d[key][m.group(2).strip()] = v
        U.save("networth.json", d)
        return f"{m.group(1).capitalize()} «{m.group(2).strip()}»: {U.fmt(v)}. " + net_worth_text()
    m = re.match(r"^убери\s+(актив|долг)\s+(.+)$", low)
    if m:
        d = U.load("networth.json", {"assets": {}, "debts": {}})
        key = "assets" if m.group(1) == "актив" else "debts"
        if d[key].pop(m.group(2).strip(), None) is None:
            return f"Не нашёл {m.group(1)} «{m.group(2)}»."
        U.save("networth.json", d)
        return "Убрал. " + net_worth_text()
    if re.match(r"^(?:мой\s+)?(?:чистый\s+капитал|капитал|мои\s+активы\s+и\s+долги)$", low):
        return net_worth_text()
    return None


def net_worth_text() -> str:
    d = U.load("networth.json", {"assets": {}, "debts": {}})
    a, b = sum(d["assets"].values()), sum(d["debts"].values())
    f = _fin().get("saving")
    extra = f" Накоплено по цели: {U.fmt(f['saved'])}." if f and f.get("saved") else ""
    if not a and not b:
        return "Активов и долгов нет. Скажите: добавь актив машина 120 млн; добавь долг банк 30 млн."
    return f"Активы {U.fmt(a)}, долги {U.fmt(b)}, чистый капитал {U.fmt(a - b)}." + extra


# ---------- 761 необычные траты / 764 неразмеченные ----------
def unusual(spend: list[dict], now: float | None = None) -> list[str]:
    now = now or time.time()
    out = []
    by: dict[str, list[dict]] = {}
    for x in spend:
        by.setdefault(x["cat"], []).append(x)
    for cat, rows in by.items():
        recent = [x for x in rows if now - x["ts"] < 7 * 86400]
        old = [x for x in rows if 7 * 86400 <= now - x["ts"] < 35 * 86400]
        amts = [x["amount"] for x in old] or [x["amount"] for x in rows if x not in recent]
        if len(amts) >= 3:
            med = statistics.median(amts)
            for x in recent:
                if med > 0 and x["amount"] >= 3 * med:
                    out.append(f"«{cat}»: {U.fmt(x['amount'])} — это в {x['amount'] / med:.0f} раза больше обычного ({U.fmt(med)}).")
        if len(old) >= 3:
            weekly = sum(x["amount"] for x in old) / 4
            cur = sum(x["amount"] for x in recent)
            if weekly > 0 and cur >= 2 * weekly and cur >= 100000:
                out.append(f"«{cat}»: за неделю {U.fmt(cur)}, обычно около {U.fmt(weekly)} в неделю.")
    return out


def _unusual(low: str, text: str) -> str | None:
    if re.match(r"^(?:что\s+)?необычн\w*\s+(?:в\s+)?(?:мо\w+\s+)?(?:трат\w*|расход\w*)\??$|^необычные\s+(?:траты|расходы)$|^где\s+я\s+(?:слишком\s+)?(?:много\s+)?трачу$", low):
        rows = unusual(_fin()["spend"])
        if not rows:
            return "Ничего необычного: траты в пределах привычного (или записей мало, нужно хотя бы 3 за прошлые недели)."
        tip = ""
        top = max(_fin()["spend"], key=lambda x: x["amount"], default=None)
        if top:
            tip = f" Для экономии начните с «{top['cat']}»."
        return "Необычное: " + " ".join(rows[:4]) + tip
    return None


def uncategorized(spend: list[dict]) -> list[tuple[int, dict]]:
    counts: dict[str, int] = {}
    for x in spend:
        counts[x["cat"]] = counts.get(x["cat"], 0) + 1
    known = {"еда", "транспорт"}
    return [(i, x) for i, x in enumerate(spend, 1)
            if x["cat"] in ("", "разное", "прочее") or (x["cat"] not in known and counts[x["cat"]] == 1 and len(x["cat"].split()) > 1)]


def _uncat(low: str, text: str) -> str | None:
    if re.match(r"^(?:найди\s+)?(?:неразмеченн\w+|непонятн\w+|без\s+категори\w+)\s+(?:расход\w*|траты)$|^расходы\s+без\s+категори\w+$", low):
        f = _fin()
        rows = uncategorized(f["spend"])
        if not rows:
            return "Все расходы размечены."
        lst = "; ".join(f"№{i}: {U.fmt(x['amount'])} ({x.get('text') or x['cat']})" for i, x in rows[-8:])
        return (f"Без категории {__import__('ru_plural').pl(len(rows), 'расход', 'расхода', 'расходов')}: {lst}. План: скажите «разметь расход N как еда» (или транспорт, одежда, "
                "связь, дом), и я перенесу в бюджет.")
    m = re.match(r"^разметь\s+расход\s+(?:№\s*)?(\d+)\s+как\s+(.+)$", low)
    if m:
        f = _fin()
        i = int(m.group(1))
        if not 1 <= i <= len(f["spend"]):
            return "Нет расхода с таким номером."
        cat = m.group(2).strip()[:30]
        f["spend"][i - 1]["cat"] = cat
        U.save("finance.json", f)
        return f"Расход №{i} теперь в категории «{cat}»."
    return None


# ---------- 752 рецепты и тренировки ----------
def _food(low: str, text: str) -> str | None:
    m = re.match(r"^рецепт\s+(?:из\s+)?(.+)$", text.strip(), re.I)
    if m:
        what = m.group(1).strip()
        r = U.llm("Дай один простой рецепт: название, ингредиенты списком, шаги кратко, время и примерные калории на порцию. "
                  "Если названы продукты — приготовь из них. По-русски, коротко.", what, 700)
        if not r:
            return "Мозг сейчас занят, попробуйте чуть позже."
        U.write_text(f"recipes/{time.strftime('%Y%m%d-%H%M%S')}.md", f"# {what}\n\n{r}\n")
        return U.short(r, 900)
    m = re.match(r"^программа\s+тренировок\s+(.+?)(?:\s+(\d)\s+раз\w*\s+в\s+недел\w*)?$", low)
    if m:
        goal, n = m.group(1).strip(), int(m.group(2) or 3)
        r = U.llm("Составь программу тренировок на неделю: дни, упражнения, подходы×повторы, отдых. Для новичка, дома или в зале. "
                  "Коротко по-русски.", f"Цель: {goal}. Тренировок в неделю: {n}.", 700)
        if not r:
            days = ["Пн: ноги и ягодицы", "Ср: спина и руки", "Пт: грудь, плечи, пресс", "Сб: кардио 30 мин", "Вс: растяжка"]
            r = "Базовая неделя (без мозга): " + "; ".join(days[:max(1, min(n, 5))]) + ". Отдых между подходами 60-90 с."
        U.write_text(f"training/{time.strftime('%Y%m%d')}.md", f"# {goal}, {n}/нед\n\n{r}\n")
        return U.short(r, 900)
    return None


# ---------- 900 бежать или нет ----------
def run_advice(weather: dict | None, workouts: list[dict], now: float | None = None) -> str:
    now = now or time.time()
    why, go = [], True
    if weather:
        t, rain, wind = weather.get("t"), weather.get("rain", 0), weather.get("wind", 0)
        if t is not None and (t < -5 or t > 33):
            go = False
            why.append(f"{t:g}°C — слишком {'холодно' if t < 0 else 'жарко'}")
        if rain >= 60:
            go = False
            why.append(f"дождь {rain:g}%")
        if wind >= 35:
            go = False
            why.append(f"ветер {wind:g} км/ч")
        if go:
            why.append(f"погода нормальная: {t:g}°C, дождь {rain:g}%, ветер {wind:g} км/ч")
    else:
        why.append("погоду узнать не удалось")
    last = [w for w in workouts if now - w["ts"] < 4 * 86400]
    if last and now - last[-1]["ts"] < 20 * 3600 and last[-1].get("minutes", 0) >= 45:
        go = False
        why.append("вчера-сегодня уже была долгая тренировка, телу нужен отдых")
    elif len(last) >= 3:
        go = False
        why.append("три тренировки за четыре дня, сегодня лучше отдых или прогулка")
    elif not last and go:
        why.append("давно не тренировались, начните с лёгких 20-30 минут")
    return ("Бегите. " if go else "Лучше не бежать. ") + "; ".join(why) + "."


def _weather(city_name: str) -> dict | None:
    c = U.city(city_name) or U.city(OWN.city()) or U.CITIES["ташкент"]
    try:
        j = U.get(f"https://api.open-meteo.com/v1/forecast?latitude={c[0]}&longitude={c[1]}&current=temperature_2m,wind_speed_10m"
                  "&hourly=precipitation_probability&forecast_days=1&timezone=auto").json()
        cur = j["current"]
        pr = (j.get("hourly") or {}).get("precipitation_probability") or [0]
        return {"t": float(cur["temperature_2m"]), "wind": float(cur["wind_speed_10m"]), "rain": float(max(pr[:24]))}
    except Exception:  # noqa: BLE001
        return None


def _run(low: str, text: str) -> str | None:
    if re.match(r"^(?:стоит\s+ли|можно\s+ли|надо\s+ли)\s+(?:мне\s+)?(?:сегодня\s+)?(?:бежать|бегать|пробежк\w+)\??$|^(?:бежать|бегать)\s+сегодня\??$|^совет\s+по\s+пробежк\w+$", low):
        rows = []
        try:
            import json
            rows = [json.loads(x) for x in (U.mem() / "health.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        except (OSError, ValueError):
            pass
        w = [r for r in rows if r.get("kind") == "workout"]
        return run_advice(_weather(OWN.city() or "ташкент"), w)
    return None


# ---------- 932 план путешествия с бюджетом ----------
def travel_budget(city: str, days: int, budget: float, months: int | None = None) -> str:
    per = budget / days
    split = {"жильё": 0.4, "еда": 0.25, "транспорт": 0.15, "развлечения и покупки": 0.2}
    r = U.llm(f"Составь маршрут на {days} дней по дням: 2-3 места на день, где поесть, как перемещаться. Бюджет на день "
              f"{U.fmt(per)}: подбирай места под него, отметь бесплатные. Кратко, по-русски.", f"Город: {city}.", 1600)
    lines = [f"Бюджет {U.fmt(budget)} на {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: {U.fmt(per)} в день. Примерно: " +
             ", ".join(f"{k} {U.fmt(per * v)}" for k, v in split.items()) + "."]
    if months:
        lines.append(f"Чтобы накопить за {__import__('ru_plural').pl(months, 'месяц', 'месяца', 'месяцев')}, откладывайте {U.fmt(budget / months)} в месяц ({U.fmt(budget / months / 30)} в день).")
    body = r or "Маршрут мозг не составил, но бюджет по дням посчитан."
    slug = re.sub(r"\W+", "_", city.lower())[:30]
    U.write_text(f"trips/{slug}-budget.md", "# " + city + f", {days} дн.\n\n" + "\n".join(lines) + "\n\n" + body + "\n")
    return " ".join(lines) + "\n" + U.short(body, 500)


def _trip(low: str, text: str) -> str | None:
    m = re.match(r"^(?:план|спланируй)\s+(?:путешестви\w+|поездк\w+)\s+(?:в|на)\s+(.+?)\s+на\s+(\d+)\s+(?:дн\w*|день)\s+(?:с\s+)?бюджет\w*\s+(.+?)(?:\s+накопить\s+за\s+(\d+)\s+мес\w*)?$", low)
    if m:
        v = U.num(m.group(3).replace(" сум", "").strip())
        if not v:
            return None
        days = max(1, min(int(m.group(2)), 30))
        return travel_budget(m.group(1).strip().capitalize(), days, v, int(m.group(4)) if m.group(4) else None)
    return None


# ---------- 779 пора перезаказать ----------
def reorder_due(items: dict[str, list[float]], now: float | None = None) -> list[str]:
    now = now or time.time()
    out = []
    for name, ts in items.items():
        ts = sorted(ts)
        if len(ts) < 2:
            continue
        gaps = [(b - a) / 86400 for a, b in zip(ts, ts[1:]) if b > a]
        if not gaps:
            continue
        med = statistics.median(gaps)
        since = (now - ts[-1]) / 86400
        if since >= 0.9 * med:
            _p = __import__('ru_plural').pl
            out.append(f"{name}: обычно раз в {_p(round(med), 'день', 'дня', 'дней')}, последний раз {_p(round(since), 'день', 'дня', 'дней')} назад")
    return out


def _reorder(low: str, text: str) -> str | None:
    m = re.match(r"^заказал[аи]?\s+(.+)$", low)
    # 21.12 hunt-f HF9: «заказал пиццу час назад, а её всё нет», «заказал такси?» — жалоба/вопрос, а не запись покупки
    if m and text.strip().endswith("?") or m and re.search(r"[,?]|\b(?:где|нет|жду|ждем|ждём|не\s+привезл\w*|не\s+пришл\w*|"
                                                                    r"опаздыва\w*|когда|назад|уже|до\s+сих\s+пор)\b", m.group(1)):
        return None
    if m:
        name = m.group(1).strip()[:60]
        d = U.load("purchases.json", {"items": {}})
        d["items"].setdefault(name, []).append(time.time())
        U.save("purchases.json", d)
        n = len(d["items"][name])
        return f"Записал: {name} (раз {n}). Когда будет пора, подскажу; сам ничего не закажу."
    if re.match(r"^что\s+(?:мне\s+)?пора\s+(?:перезаказать|заказать\s+снова|докупить)\??$|^что\s+я\s+обычно\s+заказываю\??$", low):
        d = U.load("purchases.json", {"items": {}})
        rows = reorder_due(d["items"])
        if not rows:
            return "Пока нечего повторять: нужно хотя бы по два заказа одного товара."
        return "Похоже, пора заказать снова: " + "; ".join(rows[:5]) + ". Это только подсказка: заказывать вам."
    return None


# ---------- 2065 скидка на подписку: только черновик ----------
def discount_draft(service: str) -> str:
    r = U.llm("Напиши короткое вежливое сообщение в поддержку сервиса с просьбой о скидке на подписку: я давний клиент, бюджет ограничен, "
              "рассматриваю отмену, спроси про скидку или промо-тариф. 4-6 предложений, без выдумок о фактах. По-русски.",
              f"Сервис: {service}.", 400)
    body = r or (f"Здравствуйте! Я пользуюсь {service} давно и доволен сервисом, но бюджет ограничен, и я думаю об отмене подписки. "
                 "Есть ли скидка, промо-тариф или годовая подписка дешевле? Буду благодарен за ответ.")
    slug = re.sub(r"\W+", "_", service.lower())[:30]
    U.write_text(f"drafts/discount-{slug}.md", body + "\n")
    return "Черновик готов (не отправлен, отправляйте сами): " + U.short(body, 700)


def _discount(low: str, text: str) -> str | None:
    m = re.match(r"^(?:выбей|выпроси|попроси)\s+скидк\w+\s+на\s+подписк\w+\s+(.+)$|^(?:напиши|составь|подготовь)\s+(?:сообщение|текст|скрипт)\s+(?:про|для|на)\s+скидк\w+\s+на\s+подписк\w+\s+(.+)$|^скидка\s+на\s+подписку\s+(.+)$", text.strip(), re.I)
    if m:
        return discount_draft(next(g for g in m.groups() if g).strip())
    return None


def due_reorders() -> list[str]:
    """Для проактивной проверки: короткие подсказки «пора заказать»."""
    return reorder_due(U.load("purchases.json", {"items": {}})["items"])


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip()
    if not t:
        return None
    low = U.norm(t)
    for fn in (_split, _pack, _worth, _unusual, _uncat, _food, _run, _trip, _reorder, _discount):
        r = fn(low, t)
        if r is not None:
            return r
    return None


def selftest() -> bool:
    import tempfile
    from pathlib import Path
    os.environ["ALTRON_SELFTEST"] = "1"
    old = U.MEMDIR, U.llm, U.get
    U.MEMDIR = Path(tempfile.mkdtemp())
    U.llm = lambda system, user, max_tokens=900, chain="notes": "ответ мозга"
    ok = True

    def chk(c, why=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL life_plus", why)

    class R:
        def __init__(self, j):
            self._j = j

        def json(self):
            return self._j
    U.get = lambda url, **kw: R({"current": {"temperature_2m": 18, "wind_speed_10m": 8}, "hourly": {"precipitation_probability": [5, 10]}})
    try:
        chk(command("привет", {}) is None, "foreign")
        chk("по 225 000" in command("раздели счёт 900 тысяч на 4 человек", {}), "split")
        command("общий расход: Али заплатил 300 тысяч за отель на Али, Вали, Саид", {})
        r = command("кто кому должен", {})
        chk(r and "Вали должен Али 100 000" in r, "debts " + str(r))
        chk("Список вещей" in command("список вещей в Стамбул на 5 дней", {}), "pack")
        command("добавь актив машина 120 млн", {})
        r = command("добавь долг банк 30 млн", {})
        chk("чистый капитал 90 000 000" in r, "networth " + str(r))
        now = time.time()
        f = {"spend": [{"ts": now - (14 + i) * 86400, "amount": 50000, "cat": "еда", "text": "обед"} for i in range(4)]
             + [{"ts": now - 86400, "amount": 400000, "cat": "еда", "text": "банкет"},
                {"ts": now - 3600, "amount": 20000, "cat": "разное", "text": "что-то"}], "budgets": {}, "saving": None}
        U.save("finance.json", f)
        chk("больше обычного" in command("что необычного в тратах", {}), "unusual")
        chk("№6" in command("неразмеченные расходы", {}), "uncat")
        chk("категории «одежда»" in command("разметь расход 6 как одежда", {}), "mark")
        chk(command("рецепт из курицы и риса", {}) == "ответ мозга", "recipe")
        chk(command("программа тренировок похудеть 3 раза в неделю", {}) == "ответ мозга", "train")
        chk(command("стоит ли бежать", {}).startswith("Бегите"), "run ok")
        chk("не бежать" in run_advice({"t": 20, "rain": 80, "wind": 5}, []), "run rain")
        r = command("план путешествия в Дубай на 7 дней бюджет 21 млн накопить за 3 мес", {})
        chk("3 000 000 сум в день" in r and "7 000 000 сум в месяц" in r, "trip " + str(r))
        day = 86400
        d = {"items": {"мыло": [now - 70 * day, now - 40 * day, now - 10 * day], "чай": [now - day]}}
        chk(len(reorder_due(d["items"], now + 25 * day)) == 1, "reorder")
        command("заказал мыло", {})
        chk("не отправлен" in command("скидка на подписку Netflix", {}), "discount")
    finally:
        U.MEMDIR, U.llm, U.get = old
    return ok
