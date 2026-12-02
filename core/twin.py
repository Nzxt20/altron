"""Цифровой двойник хозяина (03.12.2026, круг 3: fid 861; по read.ai Ada — ассистент, который отвечает «как вы»).

Двойник пишет ЧЕРНОВИКИ ответов от лица хозяина: на письмо, сообщение клиента, приглашение на встречу —
по его же репликам из memory/dialogs (стиль, длина, обращения) и фактам из памяти. Ничего не отправляет сам:
отправка только через обычные команды почты/Telegram после «да».
«ответь как я: <сообщение>», «что бы я ответил на: …», «мой стиль» (чем мой стиль отличается), «двойник, кратко о моих делах».
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
DIALOGS = ROOT / "memory" / "dialogs"
ASK = None


def owner_lines(days: int = 10, limit: int = 60) -> list[str]:
    """Реплики хозяина из memory/dialogs/*.md (строки вида «**хозяин**: …» или «хозяин: …»)."""
    out: list[str] = []
    try:
        import altron as A
        owner = A.CFG.get("owner", OWN.name())
    except Exception:  # noqa: BLE001
        owner = OWN.name()
    for p in sorted(DIALOGS.glob("*.md"))[-days:]:
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in re.finditer(rf"^\W*(?:\d\d:\d\d(?::\d\d)?\s+)?{re.escape(owner)}\W*[:—-]\**\s*(.+)$", txt, re.M):
            s = m.group(1).strip()
            if 3 <= len(s.split()) <= 40 and not s.startswith(("/", "$")):
                out.append(s)
    return out[-limit:]


def style(lines: list[str] | None = None) -> dict:
    lines = owner_lines() if lines is None else lines
    if not lines:
        return {}
    words = [len(x.split()) for x in lines]
    latin = sum(1 for x in lines if re.search(r"[a-z]{3,}", x) and not re.search(r"[а-яё]", x, re.I))
    emoji = sum(1 for x in lines if re.search(r"[\U0001F300-\U0001FAFF]", x))
    first = Counter(x.split()[0].lower().strip(",.!") for x in lines if x.split())
    return {"n": len(lines), "avg_words": round(sum(words) / len(words), 1), "latin_share": round(latin / len(lines), 2),
            "emoji_share": round(emoji / len(lines), 2), "openers": [w for w, _ in first.most_common(4)],
            "questions": round(sum(1 for x in lines if "?" in x) / len(lines), 2)}


def _llm(msgs: list[dict]) -> str:
    if ASK:
        return ASK(msgs)
    import model_router
    return model_router.ask(msgs[-1]["content"], msgs, max_tokens=500, background=False)[0]


def draft(message: str) -> str:
    lines = owner_lines()
    st = style(lines)
    facts = ""
    try:
        import brain
        facts = "\n".join(f"- {f['text']}" for f in brain.core_facts()[-15:])
    except Exception:  # noqa: BLE001
        pass
    ex = "\n".join(f"- {x}" for x in lines[-15:])
    sys_ = ("Ты — цифровой двойник хозяина. Напиши ответ ОТ ЕГО ЛИЦА, его словами: длина как у него "
            f"(в среднем {st.get('avg_words', 12)} слов), без канцелярита, без выдумок. Не знаешь факта — напиши «уточню и отвечу». "
            "Не соглашайся на деньги, сроки и встречи, которых нет в фактах, — пиши «уточню». Только текст ответа.\n"
            f"Как он пишет:\n{ex or '- (примеров нет)'}\nФакты о нём:\n{facts or '- (нет)'}")
    try:
        import security
        message = security.wrap_external(message, "message")
    except Exception:  # noqa: BLE001
        pass
    out = _llm([{"role": "system", "content": sys_}, {"role": "user", "content": message}]).strip()
    try:
        import security
        chk = security.check_draft(out, history=message)
        if chk.get("issues"):
            out += "\n\n_Проверь перед отправкой: " + "; ".join(chk["issues"][:3]) + "._"
    except Exception:  # noqa: BLE001
        pass
    return "Черновик от твоего имени (сам не отправляю):\n" + out


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip()
    m = re.match(r"^(ответь как я|что бы я ответил на|двойник,? ответь)\s*[:—-]?\s*(.{3,})$", t, re.I | re.S)
    if m:
        try:
            return draft(m.group(2))
        except Exception as e:  # noqa: BLE001
            return f"Мозг сейчас не ответил ({str(e)[:60]})."
    if re.match(r"^(мой стиль|как я пишу|какой у меня стиль)[?.!]*$", t, re.I):
        st = style()
        if not st:
            return "Мало моих реплик в журнале, чтобы понять стиль."
        return (f"По {st['n']} твоим репликам: в среднем {st['avg_words']} слов, латиницей {int(st['latin_share'] * 100)}%, "
                f"эмодзи {int(st['emoji_share'] * 100)}%, вопросов {int(st['questions'] * 100)}%. "
                f"Чаще начинаешь с: {', '.join(st['openers'])}.")
    return None


def selftest() -> bool:
    global ASK
    old = ASK
    ASK = lambda m: "Да, есть в наличии, приходи завтра."
    try:
        st = style(["salom, qalaysan bugun", "Сделай мне сайт про кофе пожалуйста", "почему так долго отвечаешь?"])
        ok = st["n"] == 3 and st["latin_share"] > 0 and st["questions"] > 0
        ok = ok and "Черновик" in (command("ответь как я: есть айфон 16?", {}) or "") and command("как дела", {}) is None
    finally:
        ASK = old
    return bool(ok)
