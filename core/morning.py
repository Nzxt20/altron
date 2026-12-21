"""Утренняя сводка: при первой разблокировке Mac за день (после 5:00).

Погода (wttr.in, город — `city` в config.yaml), 3 свежие новости по интересам,
состояние Mac и что Альтрон выучил ночью. Сводка сохраняется в reports/.
Если хозяин вернулся после перерыва больше 30 мин — коротко «С возвращением».
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import time

import httpx

import altron as A
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

STATE_FILE = A.MEM / "morning.json"


def screen_locked() -> bool:
    import Quartz
    d = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(d.get("CGSSessionScreenIsLocked", False))


def weather() -> str:
    city = OWN.city("en")
    try:
        r = httpx.get(f"https://wttr.in/{city}", params={"format": "%t, %C", "lang": "ru", "m": ""},
                      timeout=10, headers={"User-Agent": "curl/8"})
        txt = r.text.strip()
        return f"В городе {A.CFG.get('city_ru', city)} {txt}." if r.status_code == 200 and txt else ""
    except httpx.HTTPError:
        return ""


def news(n: int = 3) -> list[dict]:
    out = []
    try:
        from ddgs import DDGS
        for topic in (A.CFG.get("interests") or [])[:6]:
            if len(out) >= n:
                break
            try:
                res = DDGS().news(topic, region="ru-ru", max_results=2)
            except Exception:  # noqa: BLE001 — поисковик иногда отказывает, пробуем ещё раз
                time.sleep(2)
                res = DDGS().news(topic, region="wt-wt", max_results=2)
            for r in res or []:
                if r.get("title") and r["title"] not in [o["title"] for o in out]:
                    out.append({"title": r["title"], "url": r.get("url", "")})
                    break
    except Exception as e:  # noqa: BLE001
        A.log("morning_news_error", error=str(e)[:200])
    return out[:n]


def brief() -> str:
    owner = A.CFG["owner"]
    parts = [f"Доброе утро, {owner}!"]
    w = weather()
    if w:
        parts.append(w)
    items = news()
    if items:
        parts.append("Новости: " + " ".join(f"{i + 1}) {x['title']}." for i, x in enumerate(items)))
    parts.append(A.mac_brief().replace(f"{owner}, ", "Mac: ", 1))
    learned = _night()
    if learned:
        parts.append(learned)
    try:
        import price_watch
        prices = price_watch.morning_brief().strip()
        if prices:
            parts.append(prices)
    except Exception:  # noqa: BLE001 — сводка не должна падать из-за цен
        pass
    try:   # 21.12 аудит #368: модули цен/конкурентов/заказов простаивали сутками — никто не знал
        import bg_health
        idle = bg_health.line()
        if idle:
            parts.append(idle)
    except Exception:  # noqa: BLE001
        pass
    try:
        import social
        subs = social.morning_line()
        if subs:
            parts.append(subs)
    except Exception:  # noqa: BLE001 — сводка не должна падать из-за соцсетей
        pass
    try:   # 03.12: итог прошлой сессии/дня и список на одобрение — в утренний брифинг
        days = sorted((A.ROOT / "cache" / "day_summaries").glob("*.txt"))
        if days:
            first = [l.strip("-• ") for l in days[-1].read_text(encoding="utf-8").splitlines() if l.strip()][:3]
            parts.append("Вчера: " + "; ".join(first)[:300])
        import proposals
        line = proposals.morning_line()
        if line:
            parts.append(line)
        import alerts
        q = alerts.briefing(clear=False)
        if not q.startswith("Ничего"):
            parts.append(q.split("\n")[0] + " Скажите «что я пропустил».")
    except Exception:  # noqa: BLE001
        pass
    text = " ".join(parts)
    md = f"# Утренняя сводка {dt.date.today()}\n\n{text}\n\n" + "\n".join(f"- [{x['title']}]({x['url']})" for x in items)
    (A.REPORTS / f"morning-{dt.date.today()}.md").write_text(md + "\n", encoding="utf-8")
    A.log("morning", chars=len(text))
    return text


def _night() -> str:
    """Что изучено за прошедшую ночь (вчера после 20:00 и сегодня)."""
    src = A.KNOW / "sources.jsonl"
    if not src.exists():
        return ""
    days = {str(dt.date.today()), str(dt.date.today() - dt.timedelta(days=1))}
    titles = [json.loads(l)["title"] for l in src.read_text(encoding="utf-8").splitlines()
              if l.strip() and json.loads(l).get("date") in days]
    return ("Ночью я изучил: " + "; ".join(titles[-4:]) + ".") if titles else "Ночью нового не изучал."


def watch(speak, busy) -> None:
    """Фоновый цикл: каждые 5 с смотрим на экран блокировки."""
    try:
        st = json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        st = {}
    was_locked, locked_at = screen_locked(), time.time()
    while True:
        time.sleep(5)
        try:
            locked = screen_locked()
        except Exception:  # noqa: BLE001
            continue
        if locked and not was_locked:
            locked_at = time.time()
        hour = int(A.CFG.get("morning_hour", 10))   # сводка в это время; если Mac закрыт — при первом открытии после
        today = str(dt.date.today())
        due = st.get("day") != today and time.localtime().tm_hour >= hour
        if due and not locked and A.CFG.get("morning_speak", False):   # ровно в назначенный час (или сразу при открытии крышки после него)
            while busy():
                time.sleep(2)
            st["day"] = today
            STATE_FILE.write_text(json.dumps(st))
            speak(brief())
            flag = Path.home() / "Library/Application Support/Altron/mic_off"
            if flag.exists() and A.CFG.get("morning_wake", True):   # спал — после сводки просыпается сам
                flag.unlink()
                A.log("morning_wake")
                import os
                os._exit(0)   # запускатель через 10 с поднимет слух (listen.py)
        elif was_locked and not locked and time.time() - locked_at > 1800 and A.CFG.get("welcome_back", False):
            while busy():
                time.sleep(2)
            speak(f"С возвращением, {A.CFG['owner']}.")
        was_locked = locked
