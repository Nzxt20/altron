"""Фактчекер характеристик смартфона для обзоров My Shop.

factcheck("Galaxy S26 Ultra") → собирает характеристики с официального сайта производителя и двух
независимых источников (GSMArena + ещё один), сравнивает и отмечает расхождения.
Отчёт: reports/factcheck-<модель>.md. Запуск: venv/bin/python core/factcheck.py "iPhone 17 Pro"
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_pool as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
REACH = str(Path.home() / ".local/bin/agent-reach")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
OFFICIAL = {"iphone": "apple.com", "apple": "apple.com", "galaxy": "samsung.com", "samsung": "samsung.com",
            "xiaomi": "mi.com", "redmi": "mi.com", "poco": "po.co", "pixel": "store.google.com",
            "honor": "honor.com", "huawei": "consumer.huawei.com", "oppo": "oppo.com", "vivo": "vivo.com",
            "realme": "realme.com", "oneplus": "oneplus.com", "nothing": "nothing.tech", "tecno": "tecno-mobile.com",
            "infinix": "infinixmobility.com", "motorola": "motorola.com"}
INDEPENDENT = ["gsmarena.com", "nanoreview.net", "kimovil.com", "notebookcheck.net"]
FIELDS = ["Экран", "Процессор", "Оперативная память", "Встроенная память", "Основная камера", "Широкоугольная камера",
          "Телефото", "Фронтальная камера", "Аккумулятор", "Зарядка проводная", "Зарядка беспроводная",
          "Вес", "Размеры", "Защита от воды", "ОС", "Дата выхода"]
CHAIN = [("free", "nemotron-3-ultra-550b"), ("free", "mistral-small-3.2-24b"), ("free", "qwen3.6-27b"),
         ("free", "nemotron-3.5-super-vl"), ("free", "auto")]  # + P.tail(): Gemini → OpenRouter → Ollama ночью


def search(q: str, n: int = 5) -> list[dict]:
    try:
        r = subprocess.run([REACH, "web", "search", q, "--limit", str(n)], capture_output=True, text=True,
                           timeout=90, cwd="/tmp")
        return json.loads(r.stdout or "{}").get("items") or []
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        return []


def page_text(url: str, fallback: str = "") -> str:
    try:
        import trafilatura
        r = httpx.get(url, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
        txt = trafilatura.extract(r.text, include_tables=True) or "" if r.status_code == 200 else ""
        if len(txt) < 1500 and r.status_code == 200:  # страница рисуется скриптом — берём весь текст
            raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", r.text)
            raw = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))
            txt = raw if len(raw) > len(txt) else txt
    except httpx.HTTPError:
        txt = ""
    return txt if len(txt) >= len(fallback) else fallback


def gsmarena_spec(url: str) -> str:
    """Из ссылки на обзор/новость GSMArena делает ссылку на страницу характеристик."""
    m = re.search(r"gsmarena\.com/([a-z0-9_]+?)(?:-reviews)?-(\d+)(?:p\d+)?\.php", url)
    return f"https://www.gsmarena.com/{m.group(1)}-{m.group(2)}.php" if m and "news" not in url else url


def find_source(model: str, domain: str) -> dict | None:
    items = [it for it in search(f"{model} full specifications site:{domain}")
             if domain in urlparse(it.get("url") or "").netloc]
    if domain == "gsmarena.com":  # нужна страница характеристик, не новость
        spec = [it for it in items if re.search(r"gsmarena\.com/[a-z0-9_]+-\d+\.php$", it["url"])]
        rev = [it for it in items if "-reviews-" in it["url"]]
        items = spec or [{**it, "url": gsmarena_spec(it["url"]), "text": ""} for it in rev]
    if not items:
        return None
    return {"site": domain, "url": items[0]["url"], "text": items[0].get("text") or ""}


def factcheck(model: str) -> str:
    brand = next((d for k, d in OFFICIAL.items() if k in model.lower()), None)
    sources = []
    if brand:
        s = find_source(model, brand)
        if s:
            sources.append({**s, "kind": "официальный"})
    for dom in INDEPENDENT:
        if sum(s["kind"] == "независимый" for s in sources) >= 2:
            break
        s = find_source(model, dom)
        if s:
            sources.append({**s, "kind": "независимый"})
    if len(sources) < 2:
        return f"Не нашёл достаточно источников для «{model}»."
    for s in sources:
        s["text"] = page_text(s["url"], s["text"])[:9000]
    blocks = "\n\n".join(f"### Источник {i + 1}: {s['site']} ({s['kind']})\n{s['text']}" for i, s in enumerate(sources))
    prompt = (f"Модель: {model}. Ниже тексты страниц характеристик из {len(sources)} источников.\n\n{blocks}\n\n"
              f"Для каждого поля из списка {FIELDS} выпиши значение по КАЖДОМУ источнику (как написано, кратко; "
              "если в источнике нет — null). Затем перечисли расхождения: где источники называют разные значения "
              "(НЕ считай расхождением разный формат записи одного и того же и отсутствие значения в источнике). "
              "Ответь только JSON: "
              '{"fields": {"Поле": ["значение ист.1", "значение ист.2", ...]}, '
              '"discrepancies": [{"field": "...", "note": "что отличается и чему верить (обычно официальному)"}], '
              '"model_found": true/false — действительно ли страницы про эту модель}')
    try:
        data, used = P.ask_json(CHAIN + P.tail(), [{"role": "user", "content": prompt}], max_tokens=4000, want=dict)
    except (P.RateLimited, RuntimeError) as e:
        return f"Модели сейчас недоступны ({e}). Источники: " + ", ".join(s["url"] for s in sources)
    head = "| Характеристика | " + " | ".join(f"[{s['site']}]({s['url']})" for s in sources) + " |"
    rows = [head, "|---" * (len(sources) + 1) + "|"]
    for f, vals in (data.get("fields") or {}).items():
        vals = (list(vals) + [None] * len(sources))[:len(sources)] if isinstance(vals, list) else [vals]
        rows.append(f"| {f} | " + " | ".join(str(v) if v else "—" for v in vals) + " |")
    disc = [f"- ⚠️ **{d.get('field')}**: {d.get('note')}" for d in data.get("discrepancies") or []
            if isinstance(d, dict) and not re.search(r"не (упомина|указ)|отсутству", str(d.get("note")), re.I)]
    md = [f"# Фактчек: {model}", f"_{dt.datetime.now():%d.%m.%Y %H:%M}, сравнивала модель {used}_", ""]
    if data.get("model_found") is False:
        md += ["**Внимание: часть страниц, похоже, не про эту модель — проверьте ссылки.**", ""]
    md += ["## Расхождения", *(disc or ["- не найдено — источники совпадают"]), "", "## Характеристики", *rows, ""]
    path = REPORTS / f"factcheck-{re.sub(r'[^a-z0-9]+', '-', model.lower()).strip('-')}.md"
    path.write_text("\n".join(md), encoding="utf-8")
    return f"Фактчек «{model}»: расхождений {len(disc)}. Отчёт: {path.relative_to(ROOT)}"


if __name__ == "__main__":
    print(factcheck(" ".join(sys.argv[1:]) or "Galaxy S26 Ultra"))
