"""Знания из официального дампа Stack Exchange (archive.org, CC BY-SA): вопрос + лучший ответ, со ссылкой и авторами.
Архивы лежат в cache/se_dump/<сайт>/<сайт>.7z (каждый сайт — своя папка); Posts.xml и Users.xml распаковывает bsdtar.
Берём вопросы с оценкой ≥ 3 и ответом ≥ 2: принятым, если он ≥ 2, иначе лучшим по оценке.
Запись — пачками через learn_github.BATCH (wal_checkpoint после каждой). Архивы и распакованное не удаляем.

venv/bin/python -u tools/learn_se_dump.py [сайт ...]      — залить (по умолчанию все скачанные)
venv/bin/python tools/learn_se_dump.py --plan             — что есть и что уже залито
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import learn_github as G   # noqa: E402  пачки, вежливые паузы, фильтр подсказок-ловушек
import learn_dev as D      # noqa: E402  HTML → текст, нарезка на куски

ROOT = pathlib.Path(__file__).resolve().parent.parent
DUMP = ROOT / "cache" / "se_dump"
STATE = ROOT / "cache" / "learn_se_dump.json"
Q_MIN, A_MIN = 3, 2
G.BATCH.SIZE = 200   # 21.12 12:50, hub после сбоев диска: малыми пачками
DUMP_DATE = "2024-04"   # файлы внутри архивов archive.org — от 7 апреля 2024
LABEL = {
    "ru.stackoverflow.com": "Stack Overflow на русском", "apple.stackexchange.com": "Ask Different (Apple)",
    "superuser.com": "Super User", "askubuntu.com": "Ask Ubuntu", "unix.stackexchange.com": "Unix & Linux",
    "softwareengineering.stackexchange.com": "Software Engineering", "graphicdesign.stackexchange.com": "Graphic Design",
    "avp.stackexchange.com": "Video Production",
}


def load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"done": [], "added": 0}


def unpack(site: str) -> pathlib.Path:
    d = DUMP / site
    if not (d / "Posts.xml").exists() or not (d / "Users.xml").exists():
        subprocess.run(["nice", "-n", "19", "bsdtar", "-xf", str(d / f"{site}.7z"), "-C", str(d), "Posts.xml", "Users.xml"], check=True)
    return d


def rows(path: pathlib.Path):
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "row":
            yield el.attrib
            el.clear()


def have_links(site: str) -> set[str]:
    """Вопросы, уже залитые ночью через API, — не дублируем."""
    con = sqlite3.connect(f"file:{ROOT / 'memory' / 'brain.db'}?mode=ro", uri=True, timeout=60)
    pre = f"https://{site}/questions/"
    return {re.sub(r"(/questions/\d+).*", r"\1", s) for (s,) in con.execute("SELECT DISTINCT source FROM docs WHERE source LIKE ?", (pre + "%",))}


def run_site(site: str) -> int:
    d = unpack(site)
    label = LABEL.get(site, site)
    qs: dict[str, tuple] = {}
    cand: dict[str, list] = {}
    for r in rows(d / "Posts.xml"):   # проход 1: вопросы ≥ Q_MIN и оценки ответов ≥ A_MIN (без текста ответов)
        t = r.get("PostTypeId")
        if t == "1" and int(r.get("Score", 0)) >= Q_MIN and r.get("ClosedDate") is None:
            ask = re.sub(r"\s+", " ", re.sub(r"```.*?```", " ", D.to_text(r.get("Body", "")), flags=re.S))[:300]
            qs[r["Id"]] = (html.unescape(r.get("Title", "")), ask, r.get("Tags", ""), int(r["Score"]), r.get("AcceptedAnswerId"),
                           r.get("OwnerUserId") or "", r.get("OwnerDisplayName") or "")
        elif t == "2" and int(r.get("Score", 0)) >= A_MIN:
            cand.setdefault(r.get("ParentId"), []).append((int(r["Score"]), r["Id"]))
    pick: dict[str, str] = {}   # id ответа → id вопроса
    for qid, q in qs.items():
        c = cand.get(qid)
        if c:
            ids = {i for _, i in c}
            pick[q[4] if q[4] in ids else max(c)[1]] = qid
    del cand
    ans: dict[str, tuple] = {}
    need = {q[5] for q in qs.values() if q[5]}
    for r in rows(d / "Posts.xml"):   # проход 2: тексты выбранных ответов
        i = r.get("Id")
        if r.get("PostTypeId") == "2" and i in pick:
            qid = pick[i]
            ans[qid] = (i, int(r.get("Score", 0)), r.get("Body", ""), r.get("OwnerUserId") or "", r.get("OwnerDisplayName") or "",
                        qs[qid][4] == i)
            if r.get("OwnerUserId"):
                need.add(r["OwnerUserId"])
    users = {r["Id"]: r.get("DisplayName", "") for r in rows(d / "Users.xml") if r.get("Id") in need}
    who = lambda uid, nm: users.get(uid) or nm or "аноним"   # noqa: E731
    done_links = have_links(site)
    n = skipped = 0
    for k, (qid, a) in enumerate(ans.items()):
        link = f"https://{site}/questions/{qid}"
        if link in done_links:
            skipped += 1
            continue
        title, ask, tags, score, _, quid, qname = qs[qid]
        aid, ascore, abody, auid, aname, accepted = a
        text = D.to_text(abody)
        if G.INJECT.search(text) or G.INJECT.search(ask):
            continue
        tg = ", ".join(t for t in re.split(r"[|<>]+", tags) if t)[:60]
        top = f"{label} ({tg}, ▲{score}): {title}\n"
        body = (f"Вопрос (автор {who(quid, qname)}): {ask}\n\n{'Принятый' if accepted else 'Лучший'} ответ "
                f"(▲{ascore}, автор {who(auid, aname)}, {link}/{aid}):\n\n{text}")
        for p in D.pieces(top, body, 3):
            G.BATCH.add("code", link, f"{label}: {title}"[:160], p, f"stackexchange-dump:{site} {DUMP_DATE} лицензия:CC-BY-SA")
            n += 1
        if k % 1000 == 999:
            G.polite(most=180)   # 21.12 15:15: флажок разговора свежий почти всегда — ждём не дольше 3 мин
            print(f"  {label}: вопросов {k + 1}/{len(ans)}, кусков +{n}", flush=True)
    G.BATCH.flush()
    print(f"{label}: вопросов ≥{Q_MIN} — {len(qs)}, с ответом ≥{A_MIN} — {len(ans)}, уже были — {skipped}, кусков +{n}", flush=True)
    return n


def main() -> None:
    st = load()
    sites = [a for a in sys.argv[1:] if not a.startswith("--")] or sorted(p.name for p in DUMP.iterdir() if (p / f"{p.name}.7z").exists())
    if "--plan" in sys.argv:
        for s in sites:
            print(("✅ " if s in st["done"] else "… ") + s)
        print("залито всего:", st["added"])
        return
    for s in sites:
        if s in st["done"]:
            continue
        n = run_site(s)
        st["done"].append(s)
        st["added"] += n
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print("готово: из дампа Stack Exchange всего", st["added"], flush=True)


if __name__ == "__main__":
    main()
