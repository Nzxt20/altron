"""Умные шаблоны с формами (191, круг 3): шаблон с полями заполняется по одному вопросу за раз через state["_form"].

Шаблоны: config/form_templates.yaml  (имя: {title, fields: [{key, ask, default, options}], text: "…{key}…"}).
Встроенные: «письмо клиенту», «благодарность», «заявка на ремонт».
Команды: «какие шаблоны форм», «заполни шаблон <имя>», в процессе: ответ на поле, «пропусти» (значение по умолчанию),
«назад», «отмена». Итог — готовый текст (ничего не отправляется сам).
"""
from __future__ import annotations

import re
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config" / "form_templates.yaml"
TTL = 600
BUILTIN = {
    "письмо клиенту": {"fields": [{"key": "имя", "ask": "Как зовут клиента?"},
                                  {"key": "тема", "ask": "О чём письмо?"},
                                  {"key": "тон", "ask": "Какой тон?", "options": ["деловой", "дружелюбный"], "default": "деловой"}],
                       "text": "Здравствуйте, {имя}! Пишу по поводу: {тема}. Жду вашего ответа. С уважением, " + (OWN.call() or "{подпись}") + "."},
    "благодарность": {"fields": [{"key": "кому", "ask": "Кого благодарим?"}, {"key": "за что", "ask": "За что именно? (одной фразой)"}],
                      "text": "{кому}, спасибо вам! {за что}. Это очень помогло."},
    "заявка на ремонт": {"fields": [{"key": "устройство", "ask": "Какое устройство?"}, {"key": "поломка", "ask": "Что сломалось?"},
                                    {"key": "телефон", "ask": "Телефон для связи?", "default": "не указан"}],
                         "text": "Заявка: {устройство}, проблема: {поломка}. Контакт: {телефон}."},
}


def templates() -> dict:
    out = dict(BUILTIN)
    try:
        import yaml
        d = yaml.safe_load(CONF.read_text(encoding="utf-8")) or {}
        for k, v in d.items():
            if isinstance(v, dict) and v.get("fields") and v.get("text"):
                out[str(k).lower()] = v
    except Exception:  # noqa: BLE001
        pass
    return out


def _ask_text(form: dict) -> str:
    f = form["fields"][form["i"]]
    q = f.get("ask") or f"{f['key']}?"
    if f.get("options"):
        import dialog_tools
        # варианты через общий помощник: «1/2»
        form["state"]["_choice"] = {"q": q, "opts": [str(o) for o in f["options"]], "cb": lambda o, i: advance(form["state"], o), "at": time.time()}
        return q + "\n" + "\n".join(f"{n}. {o}" for n, o in enumerate(f["options"], 1)) + "\nСкажите номер."
    return q + (f" (по умолчанию: {f['default']})" if f.get("default") else "")


def start(state: dict, name: str) -> str:
    tpl = templates().get(name.lower().strip())
    if not tpl:
        return f"Шаблона «{name}» нет. Скажите «какие шаблоны форм»."
    form = {"name": name.lower().strip(), "fields": tpl["fields"], "text": tpl["text"], "i": 0, "vals": {}, "at": time.time(), "state": state}
    state["_form"] = form
    return _ask_text(form)


def _finish(state: dict, form: dict) -> str:
    state.pop("_form", None)
    state.pop("_choice", None)
    text = re.sub(r"\{([^{}]+)\}", lambda m: str(form["vals"].get(m.group(1), m.group(0))), form["text"])
    return "Готово:\n" + text


def advance(state: dict, value: str) -> str:
    form = state.get("_form")
    if not form:
        return "Форма не открыта."
    f = form["fields"][form["i"]]
    form["vals"][f["key"]] = value
    form["i"] += 1
    form["at"] = time.time()
    if form["i"] >= len(form["fields"]):
        return _finish(state, form)
    return _ask_text(form)


_CMD = re.compile(r"^(?:альтрон\w*|открой|закрой|включи|выключи|запусти|останови|напомни|поставь|покажи|найди|сделай|скажи|"
                  r"расскажи|позвони|напиши|отправь|удали|отмени|добавь|переведи|прочитай|посчитай|какая|какой|какие|"
                  r"каков\w*|сколько|когда|где|почему|зачем|громче|тише|стоп)(?![\w-])", re.I)   # 21.12 nb #99


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = t.lower().rstrip(".!?")
    form = state.get("_form")
    if form:
        # 21.12 nb #99 (как №70 в plans): ждём ответ на поле 3 минуты; команда/вопрос — не значение поля, форму снимаем
        if time.time() - form["at"] > min(TTL, 180) or (not re.match(r"^(?:отмен|стоп|хватит|выйди|закрой\s+форм)", low) and _CMD.match(low)) \
                or "?" in t or re.search(r"(?<![\w-])(?:напомни|погод\w*|открой|включи)(?![\w-])", low):
            state.pop("_form", None)
            state.pop("_choice", None)
            if time.time() - form["at"] <= min(TTL, 180):
                return None
        else:
            if re.match(r"^(?:отмен\w*|стоп|хватит|выйди|закрой\s+форм\w*)(?![\w-])", low):
                state.pop("_form", None)
                state.pop("_choice", None)
                return "Форму закрыл."
            if form["fields"][form["i"]].get("options") and state.get("_choice"):
                return None    # ответ на варианты разберёт dialog_tools («1/2»)
            f = form["fields"][form["i"]]
            if low in ("пропусти", "дальше", "по умолчанию"):
                return advance(state, str(f.get("default", "")))
            if low == "назад" and form["i"] > 0:
                form["i"] -= 1
                return _ask_text(form)
            return advance(state, t)
    if re.match(r"^какие (у (меня|тебя) )?(шаблоны форм|формы)$|^шаблоны форм$", low):
        return "Шаблоны: " + ", ".join(templates()) + ". Скажите «заполни шаблон …»."
    if re.match(r"^какие (у (меня|тебя) )?шаблоны$", low):   # 21.12 nb #100: голое «какие шаблоны» — и формы, и шаблоны задач
        r = "Шаблоны форм: " + ", ".join(templates()) + ". Скажите «заполни шаблон …»."
        try:
            import lifeutil
            d = lifeutil.load("templates.json", {})
            if d:
                r += " Шаблоны задач: " + ", ".join(d) + ". Скажите «запусти шаблон <имя>»."
        except Exception:  # noqa: BLE001
            pass
        return r
    m = re.match(r"^(?:заполни|открой|начни) (?:умный )?(?:шаблон|форму)\s+(.+)$", t, flags=re.I)
    if m:
        return start(state, m.group(1).strip(" «»\""))
    return None


def selftest() -> bool:
    import dialog_tools
    st: dict = {}
    assert command("привет", st) is None
    assert "письмо клиенту" in command("какие шаблоны форм", st)
    assert "зовут" in command("заполни шаблон письмо клиенту", st)
    assert "О чём" in command("Иван", st)
    r = command("цены", st)
    assert "1. деловой" in r
    out = dialog_tools.command("2", st)      # варианты — общий помощник
    assert out and "Иван" in out and "цены" in out and "_form" not in st, out
    start(st, "благодарность")
    assert command("отмена", st) == "Форму закрыл." and command("кто-то", st) is None
    return True


if __name__ == "__main__":
    print(selftest())
