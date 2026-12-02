"""«Альтрон, исследуй <тема>»: глубокое исследование темы.

Мозг делит тему на 3–5 подвопросов → поиск и чтение страниц по каждому →
отчёт в Markdown со ссылками-номерами → reports/research-<slug>.md и долгая
память. Голосом — только краткий вывод. Идея из OpenJarvis deep_research,
код свой.
"""
from __future__ import annotations

import datetime as dt
import json
import re

import altron as A


def subquestions(topic: str, n: int = 5) -> list[str]:
    raw = A.llm([{"role": "user", "content": (
        f"Тема исследования: {topic}\nРазбей её на {min(3, n)}–{n} конкретных подвопросов для поиска в интернете. "
        "Ответь только JSON-списком строк на русском.")}], max_tokens=300, temperature=0.3)
    m = re.search(r"\[.*\]", raw, flags=re.S)
    try:
        qs = [q for q in json.loads(m.group(0)) if isinstance(q, str) and q.strip()] if m else []
    except json.JSONDecodeError:
        qs = []
    return (qs or [topic])[:n]


def read_page(url: str, fallback: str) -> str:
    import trafilatura
    try:
        return trafilatura.extract(trafilatura.fetch_url(url) or "") or fallback
    except Exception:  # noqa: BLE001
        return fallback


def research(topic: str, n: int = 5) -> str:
    topic = topic.strip(" .!?:")
    if not topic:
        return "Скажите тему: «исследуй <тема>»."
    A.STATE.get("announce", A.say)(f"Исследую тему «{topic}». Это займёт несколько минут.")
    sources: list[dict] = []
    sections: list[str] = []
    qs = subquestions(topic, n)          # PLAN
    investigate(qs, sources, sections)   # INVESTIGATE
    if sections:                         # REVIEW: чего не хватает — ещё один круг поиска
        extra = gaps(topic, "\n\n".join(sections), qs)
        if extra:
            investigate(extra, sources, sections)
    if not sections:
        return "Не смог выйти в интернет или ничего не нашёл. Проверьте Wi-Fi."
    return write(topic, sources, sections)   # WRITE + VERIFY


def gaps(topic: str, body: str, done: list[str]) -> list[str]:
    try:
        raw = A.llm([{"role": "user", "content": (
            f"Тема: {topic}\nУже разобраны подвопросы: {done}\n\nЧерновик:\n{body[:6000]}\n\n"
            "Каких 1–2 ВАЖНЫХ аспектов темы не хватает? Ответь JSON-списком подвопросов для поиска или [] если всё есть.")}],
            max_tokens=200, temperature=0.2)
        m = re.search(r"\[.*\]", raw, flags=re.S)
        return [q for q in json.loads(m.group(0)) if isinstance(q, str) and q.strip()][:2] if m else []
    except Exception:  # noqa: BLE001
        return []


def verify(body: str, n_sources: int) -> str:
    """Проверка отчёта: утверждения без ссылки и ссылки на несуществующие источники."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+", re.sub(r"^#.*$", "", body, flags=re.M)) if len(x) > 40]
    bare = [x for x in sents if not re.search(r"\[\d+\]", x)]
    wrong = sorted({int(x) for x in re.findall(r"\[(\d+)\]", body) if not 1 <= int(x) <= n_sources})
    return (f"Утверждений: {len(sents)}, со ссылкой на источник: {len(sents) - len(bare)}"
            + (f"; ссылки на несуществующие источники: {wrong}" if wrong else "")
            + ("" if not bare else f". Без источника (проверьте сами): " + " | ".join(b[:100] for b in bare[:3])))


def investigate(qs: list[str], sources: list[dict], sections: list[str]) -> None:
    for q in qs:
        hits = [h for h in A.web_search(q, 4) if h.get("url")][:2]
        pages = dict(zip([h["url"] for h in hits], A.fetch_pages(hits)))
        try:   # 02.12: прочитан чужой текст из веба — действия после этого только с «да» (jarvis-security)
            import security
            security.taint_mark("web", detail=q[:80])
        except Exception:  # noqa: BLE001
            pass
        texts = []
        for h in hits:
            if h["url"] not in [s["url"] for s in sources]:
                sources.append(h)
            n = [s["url"] for s in sources].index(h["url"]) + 1
            texts.append(f"[{n}] {h['title']}\n{(pages.get(h['url']) or h['snippet'])[:2500]}")
        if not texts:
            continue
        part = A.llm([{"role": "user", "content": (
            f"Подвопрос: {q}\n\nМатериалы:\n\n" + "\n\n".join(texts) +
            "\n\nОтветь на подвопрос по-русски, 4–8 предложений, только по материалам. "
            "После каждого факта ставь номер источника в квадратных скобках, например [2].")}], max_tokens=700)
        sections.append(f"## {q}\n\n{part}")


def write(topic: str, sources: list[dict], sections: list[str]) -> str:
    body = "\n\n".join(sections)
    summary = A.llm([{"role": "user", "content": (
        f"Тема: {topic}\n\n{body}\n\nСделай главный вывод по-русски: 3–4 простых предложения, "
        "с конкретикой (названия, цифры, если они есть в отчёте), без ссылок и номеров — это будет сказано голосом.")}], max_tokens=300)
    links = "\n".join(f"{i + 1}. [{s['title']}]({s['url']})" for i, s in enumerate(sources))
    md = (f"# Исследование: {topic}\n\n_{dt.datetime.now():%Y-%m-%d %H:%M}_\n\n**Вывод.** {summary}\n\n"
          f"{body}\n\n## Проверка\n\n{verify(body, len(sources))}\n\n## Источники\n\n{links}\n")
    path = A.REPORTS / f"research-{A.slug(topic)}.md"
    path.write_text(md, encoding="utf-8")
    try:
        import brain
        brain.add("note", str(path.name), f"Исследование: {topic}", md)
    except Exception as e:  # noqa: BLE001
        A.log("research_mem_error", error=str(e)[:200])
    A.log("research", topic=topic, sources=len(sources), file=str(path))
    if A.STATE.get("spoken"):
        return summary + " Полный отчёт сохранил в папку reports."
    return md
