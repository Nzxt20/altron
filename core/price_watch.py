"""Цены на смартфоны в Узбекистане: texnomart.uz, mediapark.uz, asaxiy.uz (открытые страницы каталога).

Вежливо: соблюдаем robots.txt (проверка перед каждым адресом), пауза между запросами, кэш страниц.
История: memory/prices/<дата-время>.json (все найденные телефоны). Сводка: reports/prices-<дата>.md —
«подешевело / подорожало / новинки» по моделям из config/price_watch.yaml.

Запуск:
  venv/bin/python core/price_watch.py --once     # собрать сейчас и написать сводку
  venv/bin/python core/price_watch.py --daemon   # каждые every_hours часов
  venv/bin/python core/price_watch.py --brief    # короткий текст для утренней сводки (печать)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "price_watch.yaml").read_text(encoding="utf-8"))
HIST = ROOT / "memory" / "prices"
CACHE = ROOT / "cache" / "prices"
REPORTS = ROOT / "reports"
PID = ROOT / "cache" / "price_watch.pid"
UA = "Mozilla/5.0 (compatible; AltronPriceWatch/1.0; personal price tracker, few requests per day)"
for d in (HIST, CACHE):
    d.mkdir(parents=True, exist_ok=True)


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


# ---------- robots.txt (с поддержкой * и $) ----------
_ROBOTS: dict[str, list[tuple[str, str]]] = {}


def _rules(host: str) -> list[tuple[str, str]]:
    if host not in _ROBOTS:
        rules, active = [], False
        try:
            txt = httpx.get(f"https://{host}/robots.txt", headers={"User-Agent": UA}, timeout=20,
                            follow_redirects=True).text
        except httpx.HTTPError:
            txt = ""
        for line in txt.splitlines():
            line = line.split("#")[0].strip()
            if ":" not in line:
                continue
            k, v = (s.strip() for s in line.split(":", 1))
            if k.lower() == "user-agent":
                active = v == "*"
            elif active and k.lower() in ("allow", "disallow") and v:
                rules.append((k.lower(), v))
        _ROBOTS[host] = rules
    return _ROBOTS[host]


def allowed(url: str) -> bool:
    u = urlparse(url)
    path = u.path + ("?" + u.query if u.query else "")
    best = ("allow", "")
    for kind, pat in _rules(u.netloc):
        rx = "^" + re.escape(pat).replace(r"\*", ".*").replace(r"\$", "$")
        if not pat.startswith(("/", "*")):
            rx = "^.*" + rx[1:]
        # побеждает самое длинное правило; при равенстве — allow (как у Google)
        if re.match(rx, path) and (len(pat) > len(best[1]) or (len(pat) == len(best[1]) and kind == "allow")):
            best = (kind, pat)
    return best[0] == "allow"


_LAST: dict[str, float] = {}


def fetch(url: str) -> str | None:
    f = CACHE / (hashlib.md5(url.encode()).hexdigest() + ".html")
    if f.exists() and time.time() - f.stat().st_mtime < CFG["cache_hours"] * 3600:
        return f.read_text(encoding="utf-8")
    if not allowed(url):
        out(f"robots.txt запрещает: {url}")
        return None
    host = urlparse(url).netloc
    wait = CFG["pause_seconds"] - (time.time() - _LAST.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _LAST[host] = time.time()
    try:
        r = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "ru"}, timeout=40, follow_redirects=True)
    except httpx.HTTPError as e:
        out(f"сеть: {url}: {e}")
        return None
    if r.status_code != 200:
        out(f"{r.status_code}: {url}")
        return None
    f.parent.mkdir(parents=True, exist_ok=True)   # 21.12 аудит #365: папку кэша удалили — 5 часов ошибок подряд
    f.write_text(r.text, encoding="utf-8")
    return r.text


# ---------- разбор магазинов ----------
def parse_texnomart(h: str, url: str) -> list[dict]:
    items = []
    for m in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', h, re.S):
        try:
            data = json.loads(m)
        except json.JSONDecodeError:
            continue
        for il in (data if isinstance(data, list) else [data]):
            for el in il.get("itemListElement", []) if isinstance(il, dict) else []:
                it = el.get("item") if isinstance(el, dict) else None
                if not isinstance(it, dict):
                    continue
                off = it.get("offers") or {}
                if isinstance(off, list):
                    off = next((o for o in off if isinstance(o, dict)), {})
                if not isinstance(off, dict):
                    continue
                if it.get("@type") == "Product" and off.get("price") and it.get("name"):
                    items.append({"name": it["name"], "price": int(float(off["price"])), "url": it.get("url", url),
                                  "stock": "InStock" in str(off.get("availability", ""))})
    return items


def parse_mediapark(h: str, url: str) -> list[dict]:
    h = h.replace('\\"', '"')
    items = []
    for m in re.finditer(r'"ru":"([^"]{6,160})"\},"actual_price":(\d+)', h):
        slug = re.search(r'"slug":\{"uz":"([^"]+)"', h[m.end():m.end() + 4000])
        items.append({"name": m.group(1), "price": int(m.group(2)), "stock": True,
                      "url": f"https://mediapark.uz/products/view/{slug.group(1)}" if slug else url})
    return items


def parse_asaxiy(h: str, url: str) -> list[dict]:
    items = []
    for m in re.finditer(r"show_one_click_modal\(`[^`]*`,\s*`\d+`,\s*`[^`]*`,\s*`([^`]+)`,\s*`([\d\s ]+)сум`"
                         r"(?:,\s*`([^`]+)`)?", h):
        price = int(re.sub(r"\D", "", m.group(2)) or 0)
        items.append({"name": m.group(1), "price": price, "stock": True,
                      "url": f"https://asaxiy.uz/ru/product/{m.group(3)}" if m.group(3) else url})
    return items


PARSERS = {"texnomart": parse_texnomart, "mediapark": parse_mediapark, "asaxiy": parse_asaxiy}


def storage(name: str) -> str:
    low = name.lower()
    m = re.search(r"\b(\d{1,2})\s*/\s*(\d{2,4})\b", low)
    if m and int(m.group(2)) >= 32:
        return f"{m.group(2)} ГБ"
    tb = re.search(r"\b(\d)\s*(?:tb|тб)\b", low)
    if tb:
        return f"{tb.group(1)} ТБ"
    gbs = [int(x) for x in re.findall(r"\b(\d{2,5})\s*(?:gb|гб)\b", low) if int(x) >= 32]
    gbs = [g % 1000 if g > 2048 and g % 1000 in (128, 256, 512) else g for g in gbs]  # «8256 ГБ» = 8/256
    return f"{max(gbs)} ГБ" if gbs else "?"


def watch_of(name: str) -> str | None:
    low = name.lower()
    toks = set(re.findall(r"[a-zа-я0-9]+", low))

    def has(w: str) -> bool:
        return ("+" in low or "plus" in toks) if w == "+" else w.lower() in toks

    for w in CFG["watch"]:
        if all(has(x) for x in w["match"]) and not any(has(x) for x in w.get("not", [])) \
                and (not w.get("any") or any(has(x) for x in w["any"])):
            return w["name"]
    return None


def collect() -> list[dict]:
    rows, seen = [], set()
    for shop, urls in CFG["shops"].items():
        n = 0
        for url in urls:
            h = fetch(url)
            if not h:
                continue
            for it in PARSERS[shop](h, url):
                key = (shop, it["name"], it["price"])
                if it["price"] > 100000 and key not in seen:
                    seen.add(key)
                    rows.append({**it, "shop": shop, "model": watch_of(it["name"]), "storage": storage(it["name"])})
                    n += 1
        out(f"{shop}: {n} телефонов")
    return rows


# ---------- история и сводка ----------
def best(rows: list[dict]) -> dict[str, dict]:
    """Минимальная цена по (модель, память) по всем магазинам."""
    res: dict[str, dict] = {}
    for r in rows:
        if r.get("model"):
            k = f"{r['model']} {r['storage']}"
            if k not in res or r["price"] < res[k]["price"]:
                res[k] = r
    return res


def snapshots() -> list[Path]:
    return sorted(p for p in HIST.glob("*.json") if not p.name.startswith("._"))


def money(x: int) -> str:
    return f"{x:,}".replace(",", " ") + " сум"


def report(rows: list[dict], prev: list[dict] | None) -> tuple[Path, str]:
    now, thr = dt.datetime.now(), CFG["change_percent"]
    cur, old = best(rows), best(prev or [])
    old_names = {r["name"] for r in prev or []}
    down, up, new = [], [], []
    for k, r in sorted(cur.items()):
        o = old.get(k)
        if o and o["price"]:
            ch = (r["price"] - o["price"]) / o["price"] * 100
            line = f"- **{k}**: {money(o['price'])} → {money(r['price'])} ({ch:+.0f}%), {r['shop']} — [ссылка]({r['url']})"
            if ch <= -thr:
                down.append(line)
            elif ch >= thr:
                up.append(line)
    if prev is not None:
        for r in rows:
            if r.get("model") and r["name"] not in old_names:
                new.append(f"- {r['name']} — {money(r['price'])}, {r['shop']} — [ссылка]({r['url']})")
    table = [f"| {k} | {money(r['price'])} | {r['shop']} |" for k, r in sorted(cur.items())]
    md = [f"# Цены на смартфоны — {now:%d.%m.%Y %H:%M}", "",
          f"Магазины: {', '.join(CFG['shops'])}. Всего телефонов в выборке: {len(rows)}"
          # 21.12 аудит #384: нераспознанные раньше молча выпадали из «лучших цен»
          f", из них не в списке слежения (config/price_watch.yaml → watch): {sum(1 for r in rows if not r.get('model'))}.", ""]
    if prev is None:
        md += ["_Первый замер — сравнивать пока не с чем, изменения появятся со следующего раза._", ""]
    md += ["## 📉 Подешевело", *(down or ["- нет"]), "", "## 📈 Подорожало", *(up or ["- нет"]), "",
           "## 🆕 Новинки в продаже", *(new[:20] or ["- нет"]), "",
           "## Лучшие цены сейчас", "| Модель | Цена | Магазин |", "|---|---|---|", *table, ""]
    path = REPORTS / f"prices-{now:%Y-%m-%d}.md"
    path.write_text("\n".join(md), encoding="utf-8")
    brief = (f"Цены: подешевело {len(down)}, подорожало {len(up)}, новинок {len(new)}."
             + (" " + "; ".join(re.sub(r"\*\*|\s—.*", "", d[2:]) for d in down[:3]) if down else ""))
    (REPORTS / f"prices-{now:%Y-%m-%d}.brief.txt").write_text(brief, encoding="utf-8")
    return path, brief


def run_once() -> str:
    rows = collect()
    if not rows:
        return "Цены не собрались (сайты не ответили)."
    snaps = snapshots()
    prev = json.loads(snaps[-1].read_text(encoding="utf-8")) if snaps else None
    # 21.12 аудит #366: магазин не ответил (0 телефонов) — берём его прошлые цены, иначе ложные «новинки»/«подорожало»
    silent = sorted(set(CFG["shops"]) - {r["shop"] for r in rows})
    if prev and silent:
        rows = rows + [{**r, "stale": True} for r in prev if r.get("shop") in silent]
    HIST.mkdir(parents=True, exist_ok=True)
    (HIST / f"{dt.datetime.now():%Y-%m-%d_%H%M}.json").write_text(
        json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    path, brief = report(rows, prev)
    if silent:
        brief += f" Не ответили: {', '.join(silent)} — взяты прошлые цены."
        (REPORTS / f"prices-{dt.datetime.now():%Y-%m-%d}.brief.txt").write_text(brief, encoding="utf-8")
    out(f"{brief} → {path.relative_to(ROOT)}")
    return brief


def morning_brief() -> str:
    """Для утренней сводки: последняя короткая строка о ценах (или пусто)."""
    files = sorted(REPORTS.glob("prices-*.brief.txt"))
    text = files[-1].read_text(encoding="utf-8") if files else ""
    snaps = snapshots()   # 21.12 аудит #368: простой сутками был не виден — старую сводку честно помечаем
    if text and snaps:
        h = (time.time() - snaps[-1].stat().st_mtime) / 3600
        if h > 2 * CFG["every_hours"] + 1:
            text = f"(Цены не обновлялись {__import__('ru_plural').pl(round(h), 'час', 'часа', 'часов')}.) " + text
    return text


def daemon() -> None:
    import bg_health   # 21.12 аудит #377: PID чужого процесса после перезагрузки не мешает старту
    if bg_health.pid_alive(PID, "price_watch.py"):
        sys.exit("price_watch уже работает")
    PID.write_text(str(os.getpid()))
    out(f"price_watch: старт, каждые {CFG['every_hours']} ч")
    fails = 0
    import supervisor   # 21.12 audit #305: метка «я жив» для сторожа
    while True:
        supervisor.beat("price_watch")
        snaps = snapshots()
        last = snaps[-1].stat().st_mtime if snaps else 0
        if time.time() - last >= CFG["every_hours"] * 3600:
            try:
                run_once()
                fails = 0
            except Exception as e:  # noqa: BLE001
                fails += 1
                out(f"ошибка: {type(e).__name__}: {e}")
                if fails == 3:   # 21.12 аудит #365: раньше молча падал 5 часов подряд
                    alert(f"Слежение за ценами: 3 ошибки подряд — {str(e)[:120]}")
        time.sleep(900)


def alert(text: str) -> None:
    try:
        import alerts
        alerts.deliver(text, "цены", priority=3)
    except Exception as e:  # noqa: BLE001
        out(f"уведомление не ушло: {e}")


if __name__ == "__main__":
    try:
        os.nice(10)
    except OSError:
        pass
    if "--daemon" in sys.argv:
        daemon()
    elif "--brief" in sys.argv:
        print(morning_brief())
    else:
        run_once()
