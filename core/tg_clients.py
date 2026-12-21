"""Ответы клиентам в Telegram: черновики → отправка только после «да» хозяина.

«ответь клиентам в телеграме» — Альтрон читает непрочитанные личные чаты, пишет черновики
  (правила и данные магазина — config/tg_rules.yaml) и спрашивает «Отправить?».
«ответ 2: <свой текст>» — заменить черновик; «отправь ответы 1 и 3» — отправить только эти.
Без «да» ничего не уходит. Исключение — шаблоны из tg_rules.yaml, если хозяин сам поставил auto_send: true.
"""
from __future__ import annotations

import re
import time

import yaml

import altron as A
import tg

RULES_FILE = A.ROOT / "config" / "tg_rules.yaml"
MAX = 5


def rules() -> dict:
    try:
        return yaml.safe_load(RULES_FILE.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def inbox() -> list[dict]:
    """Непрочитанные личные чаты (не боты, не группы, не каналы)."""
    ignore = {str(x).lower().lstrip("@") for x in rules().get("ignore") or []}

    async def go(cl):
        out = []
        async for d in cl.iter_dialogs(limit=150):
            ent = d.entity
            if not (d.is_user and d.unread_count) or getattr(ent, "bot", False) or getattr(ent, "is_self", False):
                continue
            if (d.name or "").lower() in ignore or (getattr(ent, "username", "") or "").lower() in ignore:
                continue
            msgs = [m async for m in cl.iter_messages(d.id, limit=min(d.unread_count, 5)) if m.text and not m.out]
            if msgs:
                out.append({"id": d.id, "name": d.name or "клиент", "msgs": [m.text[:500] for m in reversed(msgs)]})
            if len(out) >= MAX:
                break
        return out
    return tg.run(go)


def template(msgs: list[str]) -> str | None:
    text = " ".join(msgs).lower()
    for t in rules().get("templates") or []:
        try:
            if re.search(t["when"], text, re.I):
                return t["reply"]
        except (re.error, KeyError, TypeError):
            continue
    return None


def draft(c: dict) -> str:
    r = rules()
    sys_p = ("Ты помощник магазина. Пишешь ответ клиенту в Telegram от имени магазина.\n"
             f"О магазине:\n{r.get('shop', '')}\nКак отвечать:\n{r.get('style', '')}\n"
             "Не выдумывай часы работы, адреса, цены и людей. Про хозяина и его личные данные (адрес, телефон, где он) "
             "ничего не утверждай и не говори, что такого человека нет, — напиши, что уточнишь и ответишь.\n"
             "Только текст ответа, 1–3 предложения, без кавычек и пояснений.")
    out = A.llm([{"role": "system", "content": sys_p},
                 {"role": "user", "content": "Сообщения клиента:\n" + "\n".join(c["msgs"])}], max_tokens=250, temperature=0.3)
    out = out.strip().strip("«»\"")
    if re.search(r"нет\s+(?:такого\s+)?сотрудник|не\s+работает\s+у\s+нас|нет\s+человека\s+по\s+имени|\d{1,2}[:.]\d{2}\s*(?:-|–|—|до)\s*\d{1,2}[:.]\d{2}",
                 out, re.I) and not re.search(r"\d{1,2}[:.]\d{2}", str(r.get("shop", ""))):   # 21.12 r3: выдумка про людей/часы
        out = "Уточню и напишу вам чуть позже."
    return out


def send(items: list[dict]) -> str:
    async def go(cl):
        ok = []
        for it in items:
            await cl.send_message(it["id"], it["draft"])
            await cl.send_read_acknowledge(it["id"])
            ok.append(it["name"])
        return ok
    names = tg.run(go)
    A.log("tg_clients_send", n=len(names))
    return f"Отправил ответы: {', '.join(names)}." if names else "Нечего отправлять."


def _ask(state: dict, nums: list[int] | None = None) -> str:
    drafts = state.get("tg_drafts") or []
    pick = [d for i, d in enumerate(drafts, 1) if not nums or i in nums]
    if not pick:
        return "Таких черновиков нет."
    who = ", ".join(d["name"] for d in pick)
    def go() -> str:
        r = send(pick)
        left = [d for d in state.get("tg_drafts") or [] if d not in pick]
        if left:
            state["tg_drafts"] = left
        else:
            state.pop("tg_drafts", None)
        return r
    state["pending"] = (f"отправить ответы клиентам в Telegram: {who}", go, time.time(),
                        "tg_clients_send", "high")
    return f"Отправить {len(pick)} {'ответ' if len(pick) == 1 else 'ответа' if len(pick) < 5 else 'ответов'} ({who})? Скажите «да» или «нет»."


def answer_clients(state: dict) -> str:
    if not tg.ready():
        return tg.NOT_READY
    clients = inbox()
    if not clients:
        return "Новых сообщений от клиентов в Telegram нет."
    auto = bool(rules().get("auto_send"))
    drafts, auto_sent = [], []
    for c in clients:
        t = template(c["msgs"])
        if t and auto:
            auto_sent.append({**c, "draft": t})
        else:
            drafts.append({**c, "draft": t or draft(c)})
    head = (send(auto_sent) + " (по вашим шаблонам). ") if auto_sent else ""
    if not drafts:
        return head.strip()
    state["tg_drafts"] = drafts
    lines = [f"{i}) {d['name']}: «{d['msgs'][-1][:120]}» → «{d['draft']}»" for i, d in enumerate(drafts, 1)]
    A.log("tg_clients_drafts", n=len(drafts))
    return (head + f"Клиентов с новыми сообщениями: {len(drafts)}.\n" + "\n".join(lines) +
            "\nИзменить: «ответ 2: ваш текст». " + _ask(state))


def edit(text: str, low: str, state: dict) -> str | None:
    """Правка/выбор черновиков. Вызывается из skills.handle раньше, чем ответ на «Отправить?»."""
    if not state.get("tg_drafts"):
        return None
    m = re.match(r"^(?:ответ|черновик)\s*(\d+)\s*[:—-]\s*(.+)$", text.strip(), re.I | re.S)
    if m:
        n, drafts = int(m.group(1)), state["tg_drafts"]
        if not 1 <= n <= len(drafts):
            return "Такого номера нет."
        drafts[n - 1]["draft"] = m.group(2).strip()
        return f"Черновик {n} для {drafts[n - 1]['name']}: «{drafts[n - 1]['draft']}». " + _ask(state)
    m = re.match(r"^отправь\s+(ответы|ответ|черновики|черновик)\b(.*)$", low)
    if m:
        nums = [int(x) for x in re.findall(r"\d+", m.group(2))]
        return _ask(state, nums or None)
    return None


def handle(text: str, low: str, state: dict) -> str | None:
    if re.search(r"(ответь|ответить|отвечай|черновик\w*|кто написал|сообщения)\b.{0,25}клиент", low):
        return answer_clients(state)
    return edit(text, low, state)
