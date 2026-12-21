"""Новости для Альтрона: свежие события по темам хозяина → короткий дайджест + долгая память.

Источники через Agent-Reach (~/.local/bin/agent-reach, без входа): веб (Exa), Reddit (поиск),
YouTube, GitHub. Twitter/X и Instagram без входа хозяина не отвечают — модуль сам проверяет
и пишет это в отчёт. LinkedIn без входа даёт только вакансии, новостей там нет.

Запуск:
  venv/bin/python core/news_reader.py --once      # один дайджест сейчас
  venv/bin/python core/news_reader.py --daemon    # каждые HOURS часов
  venv/bin/python core/news_reader.py --status    # что работает, последний дайджест
Результат: reports/news-<дата>.md, важное → brain (kind="note", source="news"), лог logs/news_reader.log.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import altron as A  # noqa: E402
import llm_pool as P  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = A.ROOT
REACH = str(Path.home() / ".local/bin/agent-reach")
STATE_F = A.KNOW / "news_reader.json"
PID = ROOT / "cache" / "news_reader.pid"
HOURS = 6            # как часто собирать дайджест
FRESH_DAYS = 3       # новость старше — не берём
MAX_ITEMS = 10

TOPICS = {
    "Видеокарты/GPU": ["GPU graphics card news NVIDIA AMD Intel", "видеокарты новости"],
    "Смартфоны": ["new smartphone launch news", "новые смартфоны анонс"],
    "ИИ и нейросети": ["AI model release news", "нейросети новости"],
    "Apple": ["Apple news iPhone Mac iOS"],
    "Android": ["Android news Samsung Xiaomi Pixel"],
    "Программирование": ["programming developer tools release news"],
    "Узбекистан": ["Uzbekistan news", "новости Узбекистана сегодня"],
}
REDDIT_TOPICS = {"Видеокарты/GPU", "Смартфоны", "ИИ и нейросети", "Apple", "Android", "Программирование"}
GITHUB_TOPICS = {"ИИ и нейросети": "llm OR ai-agent", "Программирование": "developer tool"}
SOCIAL = ("twitter", "instagram")  # без входа: проверяем один раз за прогон

LLM_CHAIN_DAY = [("free", "nemotron-3-ultra-550b"), ("free", "mistral-small-3.2-24b"), ("free", "qwen3.6-27b"),
                 ("free", "nemotron-3.5-super-vl"), ("free", "nemotron-3.5-lightning"), ("free", "auto")]
LLM_CHAIN_NIGHT = LLM_CHAIN_DAY


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def load() -> dict:
    if STATE_F.exists():
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    return {"seen": [], "important": [], "channels": {}, "last_run": None}


def save(st: dict) -> None:
    st["seen"], st["important"] = st["seen"][-4000:], st["important"][-1000:]
    STATE_F.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def reach(*args: str, timeout: int = 90) -> dict:
    try:
        r = subprocess.run([REACH, *args, "--timeout", str(timeout - 10)], capture_output=True,
                           text=True, timeout=timeout, cwd="/tmp")
        return json.loads(r.stdout or "{}")
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as e:
        return {"ok": False, "error": {"code": "LOCAL", "message": str(e)[:200]}, "items": []}


def fresh(published: str | None, days: int = FRESH_DAYS) -> bool:
    if not published:
        return True
    try:
        t = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
    except ValueError:
        return True
    return (dt.datetime.now(dt.timezone.utc) - t).days <= days


def is_article(url: str) -> bool:
    p = urlparse(url)
    return bool(p.scheme.startswith("http") and len(p.path.strip("/")) > 3)


def gather(st: dict) -> list[dict]:
    seen, items, ch = set(st["seen"]), [], {}
    month = dt.date.today().strftime("%B %Y")

    def take(source: str, topic: str, res: dict, days: int = FRESH_DAYS) -> None:
        name = source.split(":")[0]
        if not res.get("ok"):
            code = (res.get("error") or {}).get("code", "?")
            ch.setdefault(name, code)
            return
        ch[name] = "ok"
        for it in res.get("items", []):
            url = it.get("url") or ""
            if not url or url in seen or not is_article(url) or not fresh(it.get("published_at"), days):
                continue
            seen.add(url)
            items.append({"topic": topic, "source": source, "title": (it.get("title") or "")[:200], "url": url,
                          "date": (it.get("published_at") or "")[:10],
                          "text": " ".join((it.get("text") or "").split())[:400]})

    topics = dict(TOPICS)
    for i in A.CFG.get("interests") or []:
        topics.setdefault(i, [i + " news"])
    for topic, queries in topics.items():
        for q in queries:
            take("web", topic, reach("web", "search", f"{q} {month}", "--limit", "6"))
        if topic in REDDIT_TOPICS:
            take("reddit", topic, reach("reddit", "search", queries[0], "--limit", "3"), days=7)
        if topic in TOPICS:
            take("youtube", topic, reach("youtube", "search", f"{queries[0]} {month}", "--limit", "2"))
        if topic in GITHUB_TOPICS:
            since = (dt.date.today() - dt.timedelta(days=7)).isoformat()
            take("github", topic, reach("github", "search", f"{GITHUB_TOPICS[topic]} stars:>30 created:>{since}",
                                        "--limit", "3"), days=7)
    for net in SOCIAL:  # без входа обычно NEED_LOGIN — фиксируем честно
        take(net, "ИИ и нейросети", reach(net, "search", "AI news", "--limit", "3"))
    if not any(v == "ok" for k, v in ch.items() if k == "web"):  # Exa не ответил — запасной поиск Альтрона
        for topic, queries in TOPICS.items():
            for h in A.web_search(queries[0] + " " + month, 4):
                if h["url"] not in seen and is_article(h["url"]):
                    seen.add(h["url"])
                    items.append({"topic": topic, "source": "ddgs", "title": h["title"], "url": h["url"],
                                  "date": "", "text": h["snippet"][:400]})
    st["channels"] = {**st.get("channels", {}), **ch, "_checked": dt.datetime.now().isoformat(timespec="minutes")}
    return items


def digest(items: list[dict]) -> list[dict]:
    lines = [f"{i}. [{x['topic']}|{x['source']}|{x['date']}] {x['title']} — {x['text'][:180]} <{x['url']}>"
             for i, x in enumerate(items[:70])]
    prompt = (
        f"Ты редактор новостей для {OWN.name('gen')} — автора техно-канала {OWN.shop('name', 'мой магазин')} (смартфоны, ИИ, Apple, Android, "
        "видеокарты, программирование) из Узбекистана. Ниже свежие материалы.\n\n" + "\n".join(lines) +
        f"\n\nВыбери от 5 до {MAX_ITEMS} самых важных и разных НОВОСТЕЙ (не реклама, не старьё, не дубли одной "
        "истории). Старайся охватить разные темы — по одной-две на тему, обязательно Узбекистан, если есть. Для каждой верни JSON-объект: {\"n\": номер, \"title\": заголовок по-русски, "
        "\"summary\": 1–2 предложения по-русски, только факты из текста, \"topic\": тема, "
        "\"important\": true если это стоит запомнить надолго (крупный анонс, релиз, цена, закон)}. "
        "Ответь только JSON-массивом.")
    chain = LLM_CHAIN_DAY + P.tail()  # FreeLLMAPI → Gemini → OpenRouter → Ollama ночью
    for attempt in range(3):
        try:
            data, model = P.ask_json(chain, [{"role": "user", "content": prompt}], log=out, max_tokens=6000, want=list)
            picked = []
            for r in data if isinstance(data, list) else []:
                n = int(r.get("n", -1))
                if 0 <= n < len(items) and r.get("title"):
                    picked.append({**items[n], "title_ru": r["title"], "summary": r.get("summary", ""),
                                   "important": bool(r.get("important")), "model": model})
            if picked:
                return picked[:MAX_ITEMS]
        except P.RateLimited as e:
            out(f"лимит моделей, жду {min(e.wait, 600):.0f} с")
            time.sleep(min(e.wait, 600))
        except (RuntimeError, ValueError) as e:
            out(f"дайджест: {e}")
    out("модели недоступны — дайджест без пересказа")
    by_topic: dict[str, list[dict]] = {}
    for x in items:
        by_topic.setdefault(x["topic"], []).append(x)
    mix = [x for group in zip(*[g + [None] * MAX_ITEMS for g in by_topic.values()]) for x in group if x]
    return [{**x, "title_ru": x["title"], "summary": x["text"][:200], "important": False, "model": "-"}
            for x in mix[:MAX_ITEMS]]


def write_report(picked: list[dict], ch: dict) -> Path:
    now = dt.datetime.now()
    path = A.REPORTS / f"news-{now:%Y-%m-%d}.md"
    head = "" if path.exists() else f"# Новости {now:%d.%m.%Y}\n"
    body = [f"\n## Дайджест {now:%H:%M}\n"]
    for i, x in enumerate(picked, 1):
        star = " ⭐" if x["important"] else ""
        body.append(f"{i}. **{x['title_ru']}**{star} ({x['topic']}) — {x['summary']} [ссылка]({x['url']})")
    srcs = ", ".join(f"{k}: {'работает' if v == 'ok' else 'нужен вход' if v == 'NEED_LOGIN' else v}"
                     for k, v in ch.items() if not k.startswith("_"))
    body.append(f"\n_Источники: {srcs}._\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(head + "\n".join(body) + "\n")
    return path


def remember(picked: list[dict], st: dict) -> int:
    import brain
    done, n = set(st["important"]), 0
    for x in picked:
        if x["important"] and x["url"] not in done:
            brain.add("note", "news", x["title_ru"],
                      f"Новость {dt.date.today()} ({x['topic']}): {x['title_ru']}. {x['summary']} Источник: {x['url']}")
            st["important"].append(x["url"])
            n += 1
    return n


def run_once() -> str:
    st = load()
    t0 = time.time()
    items = gather(st)
    out(f"собрано новых материалов: {len(items)}; каналы: {st['channels']}")
    if not items:
        save(st)
        return "Новых новостей нет."
    picked = digest(items)
    path = write_report(picked, st["channels"])
    mem = remember(picked, st)
    st["seen"] += [x["url"] for x in items]
    st["last_run"] = dt.datetime.now().isoformat(timespec="minutes")
    save(st)
    A.log("news_digest", items=len(picked), important=mem, secs=round(time.time() - t0))
    msg = f"Дайджест: {len(picked)} новостей, в память {mem} → {path.relative_to(ROOT)}"
    out(msg)
    return msg


def daemon() -> None:
    if PID.exists():
        try:
            os.kill(int(PID.read_text()), 0)
            sys.exit("news_reader уже работает")
        except (ProcessLookupError, ValueError):
            pass
    PID.write_text(str(os.getpid()))
    out(f"news_reader: старт, каждые {HOURS} ч")
    import supervisor   # 21.12 audit #305: метка «я жив» для сторожа
    while True:
        supervisor.beat("news_reader")
        st = load()
        last = dt.datetime.fromisoformat(st["last_run"]) if st.get("last_run") else None
        if not last or dt.datetime.now() - last >= dt.timedelta(hours=HOURS):
            try:
                run_once()
            except Exception as e:  # noqa: BLE001 — демон не должен падать
                out(f"ошибка: {e}")
        time.sleep(600)


def status() -> None:
    st = load()
    print("Последний дайджест:", st.get("last_run"))
    print("Каналы:", st.get("channels"))
    print("Видел ссылок:", len(st["seen"]), "| в памяти важных:", len(st["important"]))


if __name__ == "__main__":
    P.low_priority()
    if "--daemon" in sys.argv:
        daemon()
    elif "--status" in sys.argv:
        status()
    else:
        run_once()
