#!/usr/bin/env python3
"""YouTube-агент роста канала History Shorts (05.12, просьба хозяина: «самый лучший YouTube агент»).

Раз в сутки (из демона yt_channel):
1. Свои цифры (yt_dash, без квоты): просмотры по роликам, прирост за сутки, рубрики-хиты и провалы.
2. Конкуренты (yt-dlp, без квоты Data API): хиты последних Shorts 6 исторических каналов.
3. Мозг (chain "story") → микс рубрик, 3 формулы крючков недели, шаблон названия → memory/history/growth.json.
   videomap._ask() берёт микс/крючки отсюда.
4. Обновляет темы ещё не начатых роликов дня +3 (входит в окно сборки) (готовое, выложенное и hold не трогает).
5. Короткий отчёт: лог + уведомление Мака + growth.json["report"] (Телеграм — только по «да» хозяина).
Запуск вручную: venv/bin/python core/yt_growth.py [run|show]
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import history_channel as H  # noqa: E402

GROWTH_F = H.MEM / "growth.json"
EVERY = 24 * 3600
COMP = ["ChatarraHeroica1", "SimpleHistory", "KingsandGenerals", "TheHistoryGuyChannel", "HistoryMatters", "zackdfilms"]
log = H.log


def load() -> dict:
    try:
        return json.loads(GROWTH_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(g: dict) -> None:
    GROWTH_F.parent.mkdir(parents=True, exist_ok=True)
    GROWTH_F.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")


def own(prev: dict) -> dict:
    import yt_dash
    d = yt_dash.served()
    h = next(c for c in d["channels"] if c.get("key") == "hist" and not c.get("error"))
    vids = {v["id"]: {"t": v["title"], "v": v.get("views") or 0, "date": v.get("date")}
            for v in h["videos"] if v.get("privacy") == "public"}
    pv = prev.get("vids", {})
    for k, v in vids.items():
        v["d24"] = v["v"] - pv.get(k, {}).get("v", 0) if k in pv else None
    ch = h.get("channel", {})
    return {"subs": ch.get("subs"), "views": ch.get("views"), "vids": vids,
            "d_views": (ch.get("views") or 0) - (prev.get("views") or 0) if prev.get("views") else None,
            "d_subs": (ch.get("subs") or 0) - (prev.get("subs") or 0) if prev.get("subs") is not None else None}


def competitors(n: int = 30) -> list[dict]:
    """Хиты среди последних n Shorts каждого канала (yt-dlp --flat-playlist, без квоты)."""
    y = shutil.which("yt-dlp") or str(Path.home() / ".local/bin/yt-dlp")
    out = []
    for c in COMP:
        try:
            r = subprocess.run([y, "--flat-playlist", "-J", "--playlist-end", str(n), f"https://www.youtube.com/@{c}/shorts"],
                               capture_output=True, text=True, timeout=90)
            e = [x for x in (json.loads(r.stdout or "{}") or {}).get("entries") or [] if x.get("view_count")]
        except Exception as ex:  # noqa: BLE001
            log(f"рост: {c} — {str(ex)[:60]}")
            continue
        if not e:
            continue
        med = statistics.median(x["view_count"] for x in e)
        for x in sorted(e, key=lambda x: -x["view_count"])[:4]:
            if x["view_count"] >= 2 * med:
                out.append({"ch": c, "t": x["title"].split("#")[0].strip()[:90], "v": x["view_count"], "x": round(x["view_count"] / med, 1)})
    return sorted(out, key=lambda x: -x["x"])[:20]


def decide(o: dict, comp: list[dict], data_w: dict, avg: dict) -> dict:
    import videomap as V
    vids = sorted(o["vids"].values(), key=lambda v: -v["v"])
    raw = H.brain(
        "You are a growth strategist for the English YouTube Shorts channel 'History Shorts' "
        "(2 military-vehicle videos + 3 history stories per day). Goal: 10-20k subscribers in a month.\n"
        f"Our top videos: {'; '.join(f'{v['t']} — {v['v']}' for v in vids[:8])}\n"
        f"Our flops: {'; '.join(f'{v['t']} — {v['v']}' for v in vids[-5:])}\n"
        f"Average views by story category (our data): {json.dumps(avg)}\n"
        f"Competitor hits (views, x = times their median): {'; '.join(f'{c['t']} — {c['v']} ({c['x']}x)' for c in comp)}\n"
        f"Story categories: {', '.join(f'{k} = {v[1]}' for k, v in V.STORY.items())}\n"
        f"Current data-based weights: {json.dumps(data_w)}\n"
        "Decide the story mix for the next days (weights sum 1, each 0.08-0.4), 3 hook formulas of the week "
        "(short patterns with an example), one title template, and a 1-sentence reason in Russian.\n"
        'Return ONLY JSON: {"w": {"bizarre": 0.2, ...}, "hooks": ["..."], "title_tpl": "...", "why_ru": "..."}',
        max_tokens=1500, chain="story")
    j = H.parse_json(raw)
    w = {k: float(j.get("w", {}).get(k, data_w.get(k, 0.2))) for k in V.STORY}
    w = {k: min(0.4, max(0.08, 0.5 * v + 0.5 * data_w.get(k, v))) for k, v in w.items()}   # мозг + данные пополам
    tot = sum(w.values())
    return {"w": {k: round(v / tot, 3) for k, v in w.items()}, "hooks": [str(x)[:160] for x in j.get("hooks", [])][:3],
            "title_tpl": str(j.get("title_tpl", ""))[:160], "why_ru": str(j.get("why_ru", "")).split(". ")[0][:300]}


def run() -> str:
    import videomap as V
    prev = load()
    o = own(prev)
    V.mix_review(force=True)                       # средние просмотры по рубрикам → базовые веса по данным
    mx = json.loads(V.MIX_F.read_text(encoding="utf-8")) if V.MIX_F.exists() else {"w": dict(V.STORY_W0), "avg": {}}
    comp = competitors()
    try:
        dec = decide(o, comp, mx["w"], mx.get("avg", {}))
    except Exception as e:  # noqa: BLE001
        log(f"рост: мозг не ответил ({str(e)[:80]}) — веса по данным")
        dec = {"w": mx["w"], "hooks": prev.get("hooks", []), "title_tpl": prev.get("title_tpl", ""), "why_ru": ""}
    d0 = dt.date.today()
    try:
        day = (d0 + dt.timedelta(days=3)).isoformat()   # день, который завтра войдёт в 72-часовое окно сборки:
        ideas = V.refresh_ideas(day, day)               # каждая тема обновляется один раз, по свежим данным
    except Exception as e:  # noqa: BLE001
        ideas = f"темы не обновлены: {str(e)[:80]}"
    vids = sorted(o["vids"].values(), key=lambda v: -(v["d24"] if v["d24"] is not None else v["v"]))
    best = vids[0] if vids else None
    rep = (f"Канал истории: {o['views']} просмотров, {o['subs']} подписчиков"
           + (f" (за сутки +{o['d_views']} просм., +{o['d_subs']} подп.)" if o["d_views"] is not None else "")
           + (f". Лучший: «{best['t']}» {best['v']}" if best else "")
           + ". Микс: " + ", ".join(f"{V.STORY[k][0]} {int(v * 100)}%" for k, v in dec["w"].items())
           + (f". {dec['why_ru']}" if dec.get("why_ru") else "") + f". {ideas}")
    g = {"ts": time.time(), "date": time.strftime("%F %T"), "views": o["views"], "subs": o["subs"],
         "vids": {k: {"v": v["v"], "t": v["t"]} for k, v in o["vids"].items()}, "comp": comp, **dec, "report": rep}
    save(g)
    log("рост: " + rep)
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                        "-e", "end run", rep[:220]], check=False, timeout=10)
    except Exception:  # noqa: BLE001
        pass
    return rep


def step() -> None:
    """Из демона yt_channel: раз в сутки, днём (8–23 Ташкента), не во время сборки ролика."""
    import videomap as V
    g = load()
    if time.time() - g.get("ts", 0) < EVERY or not 8 <= dt.datetime.now(V.TZ).hour < 23 or V._busy():
        return
    save({**g, "ts": time.time()})   # отметка заранее: упадёт — не повторять каждые 5 минут
    run()


def summary() -> str:
    """Короткий отчёт для чата/голоса/MCP: последний анализ, микс, крючки недели."""
    g = load()
    if not g.get("report"):
        return "Агент роста канала истории ещё не запускался. Скажи «проанализируй канал истории»."
    return (f"{g['report']}\nКрючки недели: " + " | ".join(g.get("hooks", [])) + f"\nШаблон названия: {g.get('title_tpl', '')}"
            + f"\n(анализ от {g.get('date', '?')}; правила — docs/HISTORY_GROWTH.md)")


def command(text: str) -> str | None:
    """«отчёт по каналу истории», «как растёт канал истории» → отчёт; «проанализируй канал истории» → анализ в фоне."""
    low = (text or "").lower()
    if not re.search(r"канал\w* истори|history shorts|untold|агент\w* роста|рост\w* канала", low) \
            or re.search(r"видеокарт|видео карт|ролик|шортс|сделай|сними|выложи", low):
        return None
    if re.search(r"анализ|пересчита\w* микс|обнови\w* (микс|анализ)", low):
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), "run"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return "Запустил анализ канала истории: статистика, конкуренты, новый микс тем. Минуты через 2 скажи «отчёт по каналу истории»."
    if re.search(r"отч[её]т|как раст|рост|статистик|сколько|микс|что залет", low):
        return summary()
    return None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    print(run() if cmd == "run" else summary())
