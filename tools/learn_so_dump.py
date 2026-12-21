"""21.12, хозяин «да, качай»: Stack Overflow (английский) из официального дампа archive.org (CC BY-SA) — вопрос + лучший ответ.

Чем отличается от learn_se_dump.py: дамп Stack Overflow в ~20 раз больше (Posts.7z 23 ГБ, внутри ~100 ГБ XML), поэтому
 1) Posts.xml не распаковываем на диск — bsdtar отдаёт его потоком (-xOf), разбираем на лету;
 2) отобранное сначала кладём в отдельную рабочую базу cache/se_dump/stackoverflow.com/stage.db (не в мозг):
    вопросы «с принятым ответом или оценкой ≥ 3», не закрытые; ответ — принятый, иначе лучший с оценкой ≥ 2;
 3) в мозг (brain.db) грузим частями от лучших вопросов к худшим: --load --min N берёт вопросы с оценкой ≥ N,
    ещё не залитые. Так после каждой части можно замерить поиск и остановиться, если он стал медленным.
Запись в мозг — пачками learn_github.BATCH (WAL ≤ 600 МБ, пауза, пока хозяин говорит). Архивы не удаляем.

venv/bin/python -u tools/learn_so_dump.py --stage [Posts.7z Users.7z]  — разобрать архив в stage.db (часы; прерванный — заново)
venv/bin/python -u tools/learn_so_dump.py --load --min 50              — залить вопросы с оценкой ≥ 50
venv/bin/python tools/learn_so_dump.py --plan                          — сколько в stage.db и сколько уже залито
"""
from __future__ import annotations

import html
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
SITE = "stackoverflow.com"
DIR = ROOT / "cache" / "se_dump" / SITE
STAGE = DIR / "stage.db"
LABEL = "Stack Overflow"
DUMP_DATE = "2024-04"
Q_MIN, A_MIN = 3, 2
G.BATCH.SIZE = 200


def stream(archive: pathlib.Path, member: str):
    """Строки <row …/> из файла внутри .7z — потоком, без распаковки на диск."""
    p = subprocess.Popen(["nice", "-n", "19", "bsdtar", "-xOf", str(archive), member], stdout=subprocess.PIPE)
    try:
        for _, el in ET.iterparse(p.stdout, events=("end",)):
            if el.tag == "row":
                yield el.attrib
                el.clear()
    finally:
        p.stdout.close()
        p.wait()


def stage(archive: pathlib.Path | None = None, users_archive: pathlib.Path | None = None, stage_db: pathlib.Path | None = None) -> None:
    archive = archive or DIR / f"{SITE}-Posts.7z"
    users_archive = users_archive or DIR / f"{SITE}-Users.7z"
    out = stage_db or STAGE
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript("""PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE q(id INTEGER PRIMARY KEY, title TEXT, ask TEXT, tags TEXT, score INT, acc INT, quid TEXT, qname TEXT);
        CREATE TABLE a(qid INTEGER PRIMARY KEY, id INT, score INT, body TEXT, auid TEXT, aname TEXT, accepted INT);
        CREATE TABLE u(id TEXT PRIMARY KEY, name TEXT);""")
    want: dict[int, int] = {}   # вопрос → id принятого ответа (0 — нет)
    best: dict[int, int] = {}   # вопрос → оценка лучшего записанного ответа (−1 — записан принятый, больше не меняем)
    n = 0
    for r in stream(archive, "Posts.xml"):   # в дампе вопрос всегда раньше своих ответов (Id растут)
        n += 1
        t = r.get("PostTypeId")
        if t == "1":
            sc = int(r.get("Score", 0))
            acc = int(r.get("AcceptedAnswerId") or 0)
            if r.get("ClosedDate") is None and (acc or sc >= Q_MIN):
                ask = re.sub(r"\s+", " ", re.sub(r"```.*?```", " ", D.to_text(r.get("Body", "")), flags=re.S))[:300]
                qid = int(r["Id"])
                con.execute("INSERT INTO q VALUES (?,?,?,?,?,?,?,?)", (qid, html.unescape(r.get("Title", "")), ask, r.get("Tags", ""), sc, acc,
                                                                    r.get("OwnerUserId") or "", r.get("OwnerDisplayName") or ""))
                want[qid] = acc
        elif t == "2":
            pid = int(r.get("ParentId") or 0)
            if pid not in want:
                continue
            aid, sc = int(r["Id"]), int(r.get("Score", 0))
            is_acc = want[pid] == aid
            if best.get(pid) == -1 or (not is_acc and (sc < A_MIN or sc <= best.get(pid, -10**9))):
                continue
            con.execute("INSERT OR REPLACE INTO a VALUES (?,?,?,?,?,?,?)", (pid, aid, sc, r.get("Body", ""), r.get("OwnerUserId") or "",
                                                                         r.get("OwnerDisplayName") or "", int(is_acc)))
            best[pid] = -1 if is_acc else sc
        if n % 1_000_000 == 0:
            con.commit()
            print(f"  постов {n // 1_000_000} млн, вопросов {len(want)}, с ответом {len(best)}", flush=True)
            if not (ROOT / "memory").is_dir():
                raise SystemExit("диск пропал — стоп")
    con.commit()
    need = {x for (x,) in con.execute("SELECT quid FROM q WHERE quid != '' AND id IN (SELECT qid FROM a) UNION SELECT auid FROM a WHERE auid != ''")}
    for r in stream(users_archive, "Users.xml"):
        if r.get("Id") in need:
            con.execute("INSERT OR IGNORE INTO u VALUES (?,?)", (r["Id"], r.get("DisplayName", "")))
    con.execute("CREATE INDEX q_score ON q(score)")
    con.commit()
    con.close()
    tmp.rename(out)
    print(f"stage готов: вопросов {len(want)}, с ответом {len(best)}", flush=True)


def have_links() -> set[int]:
    con = sqlite3.connect(f"file:{ROOT / 'memory' / 'brain.db'}?mode=ro", uri=True, timeout=60)
    pre = f"https://{SITE}/questions/"
    out = set()
    for (s,) in con.execute("SELECT DISTINCT source FROM docs WHERE source LIKE ?", (pre + "%",)):
        m = re.match(re.escape(pre) + r"(\d+)", s)
        if m:
            out.add(int(m.group(1)))
    return out


def load(min_score: int) -> int:
    st = sqlite3.connect(STAGE)
    st.execute("CREATE TABLE IF NOT EXISTS done(qid INTEGER PRIMARY KEY)")
    have = have_links()
    users = dict(st.execute("SELECT id, name FROM u"))
    who = lambda uid, nm: users.get(uid) or nm or "аноним"   # noqa: E731
    rows = st.execute("SELECT q.id, q.title, q.ask, q.tags, q.score, q.quid, q.qname, a.id, a.score, a.body, a.auid, a.aname, a.accepted "
                      "FROM q JOIN a ON a.qid = q.id WHERE q.score >= ? AND q.id NOT IN (SELECT qid FROM done) ORDER BY q.score DESC",
                      (min_score,))
    total = st.execute("SELECT count(*) FROM q JOIN a ON a.qid = q.id WHERE q.score >= ? AND q.id NOT IN (SELECT qid FROM done)",
                       (min_score,)).fetchone()[0]
    print(f"часть ≥{min_score}: вопросов {total}", flush=True)
    n = k = 0
    done: list[int] = []
    for qid, title, ask, tags, score, quid, qname, aid, ascore, abody, auid, aname, accepted in rows:
        link = f"https://{SITE}/questions/{qid}"
        if qid not in have:
            text = D.to_text(abody)
            if not (G.INJECT.search(text) or G.INJECT.search(ask)):
                tg = ", ".join(t for t in re.split(r"[|<>]+", tags) if t)[:60]
                top = f"{LABEL} ({tg}, ▲{score}): {title}\n"
                body = (f"Вопрос (автор {who(quid, qname)}): {ask}\n\n{'Принятый' if accepted else 'Лучший'} ответ "
                        f"(▲{ascore}, автор {who(auid, aname)}, {link}/{aid}):\n\n{text}")
                for p in D.pieces(top, body, 3):
                    G.BATCH.add("code", link, f"{LABEL}: {title}"[:160], p, f"stackexchange-dump:{SITE} {DUMP_DATE} лицензия:CC-BY-SA")
                    n += 1
        done.append(qid)
        k += 1
        if k % 1000 == 0:
            G.BATCH.flush()
            sqlite3.connect(STAGE).executemany("INSERT OR IGNORE INTO done VALUES (?)", [(x,) for x in done]).connection.commit()
            done.clear()
            G.polite(most=180)
            print(f"  вопросов {k}/{total}, кусков +{n}", flush=True)
            if not (ROOT / "memory").is_dir():
                raise SystemExit("диск пропал — стоп")
    G.BATCH.flush()
    c = sqlite3.connect(STAGE)
    c.executemany("INSERT OR IGNORE INTO done VALUES (?)", [(x,) for x in done])
    c.commit()
    print(f"часть ≥{min_score} залита: кусков +{n}", flush=True)
    return n


def plan() -> None:
    if not STAGE.exists():
        print("stage.db ещё нет")
        return
    st = sqlite3.connect(STAGE)
    st.execute("CREATE TABLE IF NOT EXISTS done(qid INTEGER PRIMARY KEY)")
    for m in (500, 100, 50, 20, 10, 5, 3, 0):
        c = st.execute("SELECT count(*) FROM q JOIN a ON a.qid=q.id WHERE q.score >= ?", (m,)).fetchone()[0]
        print(f"оценка ≥{m}: {c}")
    print("залито вопросов:", st.execute("SELECT count(*) FROM done").fetchone()[0])


def main() -> None:
    a = sys.argv[1:]
    if "--stage" in a:
        i = a.index("--stage")
        args = [pathlib.Path(x) for x in a[i + 1:i + 4] if not x.startswith("--")]
        stage(*args)
    elif "--load" in a:
        load(int(a[a.index("--min") + 1]) if "--min" in a else 50)
    else:
        plan()


if __name__ == "__main__":
    main()
