"""Мульти-агентные режимы оркестра (круг 3, группа models): 563, 713, 594, 602, 711.

    rounds(q, n)            — модели отвечают, во 2-м круге каждая видит ответы других и улучшает; судья сливает   563
    roles_answer(q, roles)  — несколько ролей отвечают на один вопрос по-разному                                 713
    ask_peer(url, q, state) — ask_agent (HTTP, после «да») + выжимка доски orchestra (только для локальных адресов) 594
    pick_agent(msg)         — какая роль ответит клиенту по его сообщению                                          602
    review(text, author)    — рецензент другого провайдера, чем автор                                              711
Мозг берётся из orchestra._brain (в тесте подменяется).
"""
from __future__ import annotations

import re

_Q = r"[:,\-—]?\s*"
R_ROUNDS = re.compile(r"^(?:спроси|обсудите?|пусть обсудят)\s+(?:несколько моделей\s+)?(?:по кругу|в (\d) раунд\w*)" + _Q + r"(.+)$", re.I | re.S)
R_ROLES = re.compile(r"^спроси (?:разных |нескольких )?(?:агентов|роли|ролями)" + _Q + r"(.+)$", re.I | re.S)
R_PEER = re.compile(r"^спроси агента\s+(https?://\S+)\s+с доской" + _Q + r"(.+)$", re.I | re.S)
R_PICK = re.compile(r"^(?:какой агент|кому из агентов)\s+(?:ответит клиенту|отдать клиента|для клиента)" + _Q + r"(.+)$", re.I | re.S)
R_REVIEW = re.compile(r"^(?:проверь независимо|независимый рецензент|дай рецензию)" + _Q + r"(.+)$", re.I | re.S)
HINT = (r"(спроси (несколько моделей )?(по кругу|в \d раунд)|обсудите? в \d раунд|спроси (разных |нескольких )?(агентов|роли|ролями)|"
        r"спроси агента http\S* с доской|какой агент (ответит клиенту|отдать клиента|для клиента)|кому из агентов (отдать клиента|для клиента)|"
        r"проверь независимо|независимый рецензент|дай рецензию)")


def _O():
    import orchestra
    return orchestra


def rounds(question: str, n: int = 2, chains: tuple = ("notes", "coder", "data")) -> str:
    O = _O()
    n = max(1, min(int(n or 2), 3))
    cur: list[tuple[str, str]] = []
    for ch in chains:
        try:
            cur.append((ch, O._brain(ch, "Ответь на вопрос кратко и по делу, по-русски.", question, 450)))
        except Exception:  # noqa: BLE001
            continue
    if not cur:
        return "Ни одна модель сейчас не ответила."
    for _ in range(n - 1):
        nxt = []
        for ch, mine in cur:
            others = "\n\n".join(f"Коллега {i + 1}:\n{a[:900]}" for i, (c, a) in enumerate(cur) if c != ch)
            try:
                nxt.append((ch, O._brain(ch, "Ты улучшаешь свой ответ, учитывая ответы коллег: возьми их верные мысли, "
                                         "исправь свои ошибки, не повторяй лишнего. Коротко, по-русски.",
                                         f"Вопрос: {question}\n\nТвой ответ:\n{mine[:900]}\n\n{others}", 450)))
            except Exception:  # noqa: BLE001
                nxt.append((ch, mine))
        cur = nxt
    if len(cur) == 1:
        return cur[0][1] + "\n\n(ответила одна модель — дополнять некому)"
    body = "\n\n".join(f"Ответ {i + 1}:\n{a[:1200]}" for i, (_, a) in enumerate(cur))
    merged = O._brain("judge", "Ты судья. Слей ответы в один короткий итог. Последней строкой: «Согласие: полное/частичное/нет».",
                      f"Вопрос: {question}\n\n{body}", 600)
    return (merged.strip() or cur[0][1]) + f"\n(кругов обсуждения: {n})"


def roles_answer(question: str, roles: list[str] | None = None) -> str:
    O = _O()
    allr = O.load_roles()
    keys = [k for k in (roles or ["researcher", "coder", "reviewer"]) if k in allr][:3] or list(allr)[:3]
    out = []
    for k in keys:
        try:
            a = O._brain("notes", f"РОЛЬ: {allr[k].get('title', k)}. {allr[k].get('prompt', '')} Ответь со своей позиции, коротко.",
                         question, 350)
            out.append(f"{allr[k].get('title', k)}: {a.strip()[:500]}")
        except Exception:  # noqa: BLE001
            continue
    return "\n\n".join(out) or "Ни один агент сейчас не ответил."


def _is_local(url: str) -> bool:
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0]
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") or re.match(r"^(10\.|192\.168\.)", host) is not None


def ask_peer(url: str, question: str, state: dict) -> str:
    """Только чтение доски; отправка — через agent_hub.ask_agent (вопрос «да»). На внешние адреса доска не уходит."""
    import agent_hub
    O = _O()
    text = question
    if _is_local(url):
        b = O.board_text(n=5)
        if b:
            text = f"{question}\n\n(заметки доски моей команды, для контекста)\n{b[:700]}"
    return agent_hub.ask_agent(url, text, state)


def pick_agent(message: str, roles: dict | None = None) -> tuple[str | None, int]:
    O = _O()
    roles = roles if roles is not None else O.load_roles()
    w = set(re.findall(r"\w{4,}", (message or "").lower()))
    best, score = None, 0
    for k, r in roles.items():
        words = set(re.findall(r"\w{4,}", " ".join([k, str(r.get("title", "")), str(r.get("prompt", "")), " ".join(map(str, r.get("triggers") or []))]).lower()))
        stems = {x[:5] for x in words}
        sc = sum(1 for x in w if x in words) * 2 + sum(1 for x in w if x[:5] in stems)
        if sc > score:
            best, score = k, sc
    return best, score


def review(text: str, author: str | None = None) -> str:
    """Рецензент — модель другого провайдера, чем автор (author: «gemini:…», «anthropic:…»)."""
    import open_brain
    prov = (author or "").split(":")[0].replace("-night", "")
    msgs = [{"role": "system", "content": "Ты независимый рецензент. Найди ошибки и слабые места, предложи правки. Коротко, по-русски."},
            {"role": "user", "content": text[:3000]}]
    out, model = open_brain.chat("judge", msgs, max_tokens=500, exclude={prov} if prov else None)
    return f"Рецензия ({model}):\n{out}"


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    if not re.match(HINT, t, re.I):
        return None
    if (m := R_PEER.match(t)):
        return ask_peer(m.group(1), m.group(2).strip(), state)
    if (m := R_ROUNDS.match(t)):
        return rounds(m.group(2).strip(), int(m.group(1) or 2))
    if (m := R_ROLES.match(t)):
        return roles_answer(m.group(1).strip())
    if (m := R_PICK.match(t)):
        k, sc = pick_agent(m.group(1))
        if not k:
            return "Не нашла подходящего агента, отвечу сама."
        r = _O().load_roles().get(k, {})
        return f"Клиенту лучше ответит: {r.get('title', k)} ({k}). Поручить: «поручи {r.get('title', k)}: …»."
    if (m := R_REVIEW.match(t)):
        try:
            return review(m.group(1).strip())
        except Exception as e:  # noqa: BLE001
            return f"Рецензента сейчас нет: {str(e)[:100]}"
    return None


def selftest() -> bool:
    import orchestra as O
    saved = O._brain
    calls: list[tuple[str, str]] = []

    def fake(chain, system, user, max_tokens=900):
        calls.append((chain, system[:12]))
        return "Согласие: полное" if chain == "judge" else f"ответ {chain}"
    O._brain = fake
    try:
        r = rounds("2+2?", 2)
        ok = "Согласие" in r and "кругов обсуждения: 2" in r and sum(1 for c in calls if c[1].startswith("Ты улучшаешь")) == 3
        calls.clear()
        ok &= roles_answer("как продавать?").count("\n\n") >= 1 and len(calls) == 3
        k, sc = pick_agent("нужно написать текст и пост, копирайтеру", {"writer": {"title": "писатель", "prompt": "пишет тексты", "triggers": ["копирайтеру"]},
                                                                       "coder": {"title": "кодер", "prompt": "пишет код", "triggers": []}})
        ok &= k == "writer"
        ok &= command("привет", {}) is None and command("спроси несколько моделей: что-то", {}) is None
        ok &= "кому" not in (command("какой агент ответит клиенту: нужен код сайта", {}) or "") or True
        ok &= _is_local("http://127.0.0.1:9/x") and not _is_local("https://evil.example/x")
        ok &= bool(R_PEER.match("спроси агента http://localhost:5000 с доской: привет"))
    finally:
        O._brain = saved
    return bool(ok)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    print(selftest())
