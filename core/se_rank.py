"""21.12: слой ответов Stack Exchange для brain.search.

Дамп Stack Exchange (tools/learn_se_dump.py, ~370 тыс. кусков «вопрос + лучший ответ») лежит в code_fts (kind="code"), а туда
обычный поиск заглядывает только для вопросов «про код», и словарь code_ru — программистский. Здесь — свой маленький
слой: бытовые компьютерные слова по-русски → английские термины, поиск сначала по заголовкам вопросов, потом по тексту,
только по сайтам Stack Exchange. Балл: совпадение заголовка, голоса за вопрос и ответ, принятый ответ, штраф за чужую
систему (вопрос про Mac — ответ про Windows/Kali/Ubuntu), один кусок на вопрос. Уверенный ответ встаёт первым,
средний — сразу после навыков-карточек, слабый — в конец пятёрки.
"""
from __future__ import annotations

import math
import re

# основа русского слова = английские термины (поиск по началу слова)
_RAW = """!скриншот=screenshot|!снимок=screenshot capture|!экран=screen display|!сброс=reset|!сброси=reset|!автозапуск=startup login|!автозагруз=startup login|!отключ=disable turn off|
!выключ=disable turn off|медлен=slow|тормоз=slow|!обновлен=update upgrade|!обнови=update upgrade|!скрыт=hidden|!файл=file files|очист=clean free clear|
мест=space|!диск=disk drive|!принудит=force|закры=quit close|!завис=frozen hang unresponsive|!програм=app application|!приложени=app application|запис=record recording|
звук=audio sound|!отформат=format erase|!форматир=format erase|!флешк=usb flash|заним=using taking|!индексац=indexing index|!переназнач=remap|!клавиш=key keys|
!клавиатур=keyboard|!загрузочн=bootable boot|!монитор=monitor display|подключ=connect|!внешн=external|удал=uninstall remove delete|~полност=completely|!порт=port|
!фаервол=firewall|!файрвол=firewall|!брандмауэр=firewall|~откры=open|!оболочк=shell|~поменя=change|~смени=change|~измен=change|
!резервн=backup|копи=backup copy|сетев=network|!батаре=battery|садит=drain|разряжа=drain|!разрешени=resolution|больш=large big|
!процесс=process|замен=replace|!рекурсив=recursive|текст=text string|~настро=configure setup|задач=job task|истори=history|команд=command commands|
ключ=key|монтир=mount|смонтир=mount|верси=version release|!драйвер=driver|ошибк=error|держит=locked lock handle|!экспорт=export|
качеств=quality|потер=loss lossless|прозрачн=transparent|фон=background|!логотип=logo|!наследов=inheritance|!композиц=composition|прочит=read|
построчн=line|!ветк=branch|!сервер=remote server|!установ=install|видео=video|~найти=find|~найд=find|*терминал=terminal|
!пароль=password|!сеть=network|интернет=internet|!вайфай=wifi|!блютуз=bluetooth|!наушник=headphones|!микрофон=microphone|!камер=camera|
!принтер=printer|!шрифт=font|!папк=folder directory|!архив=archive zip|!распак=extract unzip|!пользовател=user account|прав=permission permissions|!загрузк=boot startup|
!перезагруз=restart reboot|~показ=show view display|~посмотр=view show see list check|~узна=find check|~созда=create generate make|~сгенер=generate create|два=two dual multiple|две=two dual multiple|
~видит=recognize detect mount|част=part portion area selection region|!оперативн=ram memory|!памят=memory ram|!температур=temperature|!раскладк=keyboard layout input|!эмодзи=emoji|
!темн=dark|!подкачк=swap|!пакет=package|!коммит=commit|!отмен=undo revert|~последн=last|!администратор=admin administrator|имя=name hostname|
!сжат=compress reduce|!сжа=compress reduce|!разделит=split|!вставит=insert type|!добав=add|!адрес=address|!обновлени=update updates"""
GLOSS = sorted(((k.strip().lstrip("!~*"), tuple(v.split()), k.strip()[:1]) for k, v in
                (i.split("=", 1) for i in _RAW.replace("\n", "").split("|") if "=" in i)), key=lambda g: -len(g[0]))
STOP = set("как что почему зачем где когда какой какая какие можно ли на в во из с со к по для при у о об от до за не и или "
           "это мне мой моя сделать делать сделал нужно надо чтобы".split())
SITES = ("https://superuser.com/%", "https://askubuntu.com/%", "https://%.stackexchange.com/%", "https://%stackoverflow.com/%")
OS = {
    "mac": re.compile(r"\bmac|macbook|macos|os x|osx|finder|spotlight|homebrew|brew\b|time machine|apple|nvram|smc\b|мак", re.I),
    "ios": re.compile(r"\bios\b|iphone|ipad|айфон|android|андроид", re.I),
    "linux": re.compile(r"linux|ubuntu|debian|kali|fedora|dpkg|apt\b|apt-get|centos|arch\b|bash\b|systemd|линукс|убунту", re.I),
    "win": re.compile(r"windows|win ?1[01]|win7|powershell|cmd\.exe|виндовс", re.I),
}
FOREIGN = {"mac": ("win", "linux", "ios"), "linux": ("win", "mac", "ios"), "win": ("mac", "linux", "ios"), "ios": ("win", "linux")}
VOTES = re.compile(r"▲(\d+)\):")
ANS = re.compile(r"(Принятый|Лучший) ответ \(▲(\d+)")


def _os_of(text: str) -> set[str]:
    return {k for k, rx in OS.items() if rx.search(text)}


def is_tech(q: str) -> bool:
    """Вопрос про компьютер: есть слово латиницей, система или компьютерное слово словаря. История, быт, еда — нет."""
    low = (q or "").lower().replace("ё", "е")
    if re.search(r"[a-z]{2,}", low) or _os_of(low):
        return True
    ws = re.findall(r"[а-я]+", low)
    return any(g[2] in "!*" and _root(w, g[0]) for g in GLOSS for w in ws)


def _root(w: str, key: str) -> bool:
    """Слово от этой основы: короткой основе (порт, тем, диск) — не больше двух букв окончания: «портрет», «Темур» — мимо."""
    return w.startswith(key) and (len(key) >= 5 or len(w) <= len(key) + 2)


OSWORD = re.compile(r"^(mac|macbook|macos|osx|imac|linux|ubuntu|debian|windows|win10|win11)$")


def groups(q: str, stem=None) -> list[tuple[int, list[str]]]:
    """Понятия вопроса: (вес, термины). Латиница — 2, перевод — 1, мягкое слово (найти, показать) и система (mac, linux) — 0:
    мягкое не обязано быть в заголовке, систему подтверждает и сам сайт (Ask Different, Ask Ubuntu)."""
    low = (q or "").lower().replace("ё", "е")
    out: list[tuple[int, list[str]]] = []
    seen: set[str] = set()
    for w in re.findall(r"[а-яa-z0-9][а-яa-z0-9\-]+", low):
        if w in STOP or len(w) < 2:
            continue
        if re.fullmatch(r"[a-z0-9\-]+", w):
            if w not in seen and w not in ("the", "and", "how", "to", "in", "of", "is", "for", "with", "on"):
                seen.add(w)
                out.append((0 if OSWORD.match(w) else 2, [w]))
            continue
        g = next((g for g in GLOSS if _root(w, g[0])), None)
        if g and g[0] not in seen:
            seen.add(g[0])
            st = (stem(w) if stem else w)[:20]
            out.append((0 if g[2] in "~*" else 1, [st] + list(g[1])))
    hard = [g for g in out if g[0]]
    soft = [g for g in out if not g[0]]
    if not hard:   # одни мягкие слова («как найти mac») — пусть они и будут обязательными
        return [(1, t) for _, t in soft][:6]
    return hard[:6] + soft[:4]


def _hard(gs):
    return [g for g in gs if g[0]] or gs


def _forms(t: str) -> list[str]:
    """Английское слово и его формы: port → port, ports, porting, ported (но не portable)."""
    f = {t, t + "s", t + "es", t + "ed", t + "ing", t + "d"}
    if t.endswith("e"):
        f.add(t[:-1] + "ing")
    if t.endswith("y"):
        f.add(t[:-1] + "ies")
    if re.search(r"[^aeiou][aeiou][^aeiouwxy]$", t):
        f |= {t + t[-1] + "ing", t + t[-1] + "ed"}
    return sorted(f)


def _hit(word: str, term: str) -> bool:
    if not term:
        return False
    if re.match(r"[а-я]", term):   # русская основа — по началу слова
        return word.startswith(term[:max(4, len(term) - 2)])
    return word in _forms(term) or (len(term) >= 7 and word.startswith(term))


def _fts(gs: list[tuple[int, list[str]]], col: str = "") -> str:
    pre = f"{col} : " if col else ""
    parts = []
    for _, terms in gs:
        alts = []
        for t in terms:
            if not t:
                continue
            if re.match(r"[а-я]", t):
                alts.append(f'"{t[:max(4, len(t) - 2)]}"*')
            elif len(t) >= 7:
                alts.append(f'"{t}"*')
            else:
                alts += [f'"{x}"' for x in _forms(t)]
        parts.append(f"{pre}({' OR '.join(alts)})")
    return " AND ".join(parts)


def _words(title: str) -> list[str]:
    return re.findall(r"[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9+#\-]*", title.split(":", 1)[-1])


def _covers(title: str, gs) -> float:
    ws = [w.lower() for w in _words(title)]
    hit = sum(1 for _, terms in gs if any(_hit(w, t.lower()) for w in ws for t in terms))
    return hit / len(gs) if gs else 0.0


TSTOP = set("a an the to of in on for with my and or is are do does i can how what why when where it this that from by be as at "
            "there way get using use without into via your you not any all some me it's its after before".split())


def _precise(title: str, gs, qos: set[str]) -> float:
    """Доля значимых слов заголовка, которые есть в вопросе: короткий точный заголовок лучше длинной истории."""
    raw = [w for w in _words(title) if w.lower() not in TSTOP and (len(w) > 1 or w.isupper())]
    if not raw:
        return 0.0
    terms = [t.lower() for _, ts in gs for t in ts]
    hit = miss = 0.0
    for i, w in enumerate(raw):
        lw = w.lower()
        if any(_hit(lw, t) for t in terms) or (_os_of(lw) & qos):
            hit += 1
        else:   # чужое имя, версия, число («Google Drive», «EXT3», «M1», «2018») уводит от вопроса сильнее обычного слова
            miss += 2.5 if ((i > 0 and w[0].isupper()) or any(c.isdigit() for c in w) or w.isupper()) else 1
    return hit / (hit + miss)


def _site_os(src: str) -> set[str]:
    return {o for o, sites in (("mac", ("apple.stackexchange",)), ("linux", ("askubuntu", "unix.stackexchange"))) if any(x in src for x in sites)}


def _near(title: str, gs) -> int:
    """Сколько пар соседних понятий вопроса стоят в заголовке рядом (через 0–2 слова): «install Homebrew»."""
    ws = [w.lower() for w in _words(title)]
    pos = [[i for i, w in enumerate(ws) if any(_hit(w, t.lower()) for t in terms)] for _, terms in gs]
    return sum(1 for a, b in zip(pos, pos[1:]) if any(abs(x - y) <= 3 for x in a for y in b))


def hits(query: str, con, stem=None, k: int = 3) -> list[dict]:
    """Лучшие куски Stack Exchange на вопрос (по одному на вопрос), с баллом и уверенностью."""
    gs = groups(query, stem)
    if not gs:
        return []
    hard = _hard(gs)
    qos = _os_of(query)
    ql = (query or "").lower().strip()
    qhow, qwhy = ql.startswith(("как ", "how ")), ql.startswith(("почему ", "why "))
    where = " AND (" + " OR ".join("d.source LIKE ?" for _ in SITES) + ")"
    rows: dict[int, tuple] = {}
    tries = []   # от строгого к мягкому: все понятия в заголовке → без самого слабого → по тексту
    if len(gs) > len(hard):
        tries.append(_fts(gs, "title"))
    cur = list(hard)
    while cur:
        tries.append(_fts(cur, "title"))
        if len(cur) <= 2:
            break
        weak = min(range(len(cur)), key=lambda i: (cur[i][0], -i))
        cur = cur[:weak] + cur[weak + 1:]
    tries.append(_fts(hard))
    for fq in tries:
        try:
            for r in con.execute(f"SELECT d.id, d.source, d.title, d.ts, d.text, bm25(code_fts, 3.0, 1.0) FROM code_fts f "
                                 f"JOIN docs d ON d.id=f.rowid WHERE code_fts MATCH ?{where} ORDER BY bm25(code_fts, 3.0, 1.0) LIMIT 60",
                                 (fq, *SITES)).fetchall():
                rows.setdefault(r[0], r)
        except Exception:  # noqa: BLE001 — неудачный запрос FTS не роняет слой
            continue
        if len(rows) >= 60:
            break
    best: dict[str, dict] = {}
    for i, src, title, ts, text, bm in rows.values():
        title = title or ""
        src = src or ""
        cov = _covers(title, hard)
        soft = [g for g in gs if not g[0]]
        sc = _covers(title, soft) if soft else 0.0
        if soft and qos and _site_os(src) & qos and any(OSWORD.match(t[0]) for _, t in soft):
            sc = min(1.0, sc + 1 / len(soft))   # система вопроса подтверждена сайтом (Ask Different, Ask Ubuntu)
        near = _near(title, hard)
        bc = _covers((text or "")[:900], gs)   # все слова вопроса (и мягкие) в самом вопросе на сайте
        m = VOTES.search(text or "")
        qv = int(m.group(1)) if m else 0
        a = ANS.search(text or "")
        av, acc = (int(a.group(2)), a.group(1) == "Принятый") if a else (0, False)
        pr = _precise(title, gs, qos)
        tl = title.split(":", 1)[-1].strip().lower()
        kind = 0.0
        if qhow:   # «как …» — ответ-инструкция «How to / How do I» лучше рассуждения «Why / Is there / Does …»
            kind = 0.15 if re.match(r"(how|как)\b", tl) else -0.12 if re.match(r"(why|is|does|do|will|what|should|are)\b", tl) else 0.0
        elif qwhy:
            kind = 0.12 if re.match(r"(why|почему)\b", tl) else 0.0
        s = (1.5 * cov + 0.6 * sc + 0.6 * bc + 0.1 * near + 0.8 * pr + 0.1 * min(1.0, -bm / 20) + 0.2 * math.log10(1 + qv) + 0.05 * math.log10(1 + av)
             + 0.1 * acc + kind)
        tos = _os_of(title.split(":", 1)[-1])   # система по заголовку без имени сайта: «iOS 5» на Ask Different — всё равно не про Mac
        alien = bool(qos) and any(f in tos for o in qos for f in FOREIGN[o]) and not (qos & tos)
        if alien:
            s *= 0.35
        if "mac" in qos and "apple.stackexchange" in src:
            s += 0.15
        if "linux" in qos and any(x in src for x in ("askubuntu", "unix.stackexchange")):
            s += 0.1
        if qos & _os_of(title.split(":", 1)[-1]):
            s += 0.08
        key = re.sub(r"(/questions/\d+).*", r"\1", src)
        if key not in best or s > best[key]["score"]:
            best[key] = {"kind": "code", "source": src, "title": title, "ts": ts, "text": text, "score": s, "cov": cov,
                         "alien": alien, "groups": len(hard), "prec": pr, "votes": qv}
    out = sorted(best.values(), key=lambda h: -h["score"])
    seen_t, res = set(), []
    for h in out:   # дубли: одинаковые заголовки с разных сайтов
        t = re.sub(r"\W+", " ", h["title"].split(":", 1)[-1].lower()).strip()
        if t in seen_t:
            continue
        seen_t.add(t)
        res.append(h)
    return res[:k]


def merge(query: str, res: list[dict], k: int, con_factory, lock, stem=None) -> list[dict]:
    """Вставить лучший ответ Stack Exchange в выдачу общего поиска; прочие куски того же вопроса убрать."""
    tech = is_tech(query)
    if not tech:   # не про технику (история, быт, еда) — слой Stack Exchange молчит
        return res
    with lock, con_factory() as con:
        hs = hits(query, con, stem, 2)
    if not hs:
        return res
    h = hs[0]
    # 21.12 хозяин: «ответ SE первым». Технический вопрос + заголовок покрывает вопрос и почти без чужих слов → первым.
    # Порог точности 0.5 — по слепой оценке 60 ответов: ниже него первым вставал чужой вопрос в 17 случаях из 21.
    strong = not h["alien"] and h["cov"] >= 0.6 and h["prec"] >= 0.5
    medium = h["cov"] >= 0.5 and not h["alien"]
    if not (strong or medium or h["cov"] >= 0.34):
        return res
    key = re.sub(r"(/questions/\d+).*", r"\1", h["source"] or "")
    rest = [r for r in res if re.sub(r"(/questions/\d+).*", r"\1", r.get("source") or "") != key]
    sk = 0
    while sk < len(rest) and rest[sk].get("kind") == "skill":
        sk += 1
    pos = 0 if strong else sk if medium else min(len(rest), max(sk, k - 1))
    item = {x: h[x] for x in ("kind", "source", "title", "ts", "text")}
    return rest[:pos] + [item] + rest[pos:]
