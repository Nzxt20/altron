"""Карточки в чате: готовые блоки ```altron …``` для команд (рендерит ui/cards.js) + текст для промпта мозга.

Формат блока: ```altron {"type":"card","title":"…","text":"…","items":[{"k":"…","v":"…"}],"link":"https://…"} ```
  {"type":"buttons","items":[{"label":"Да","say":"да"},{"label":"Нет","say":"нет"}]}
  {"type":"chart","kind":"bar"|"line","title":"…","data":[{"x":"пн","y":3}]}
Функции:  card / buttons / chart / yes_no -> dict;  block(*specs) -> str (готовый блок для ответа);
          portfolio_card() , mac_status_card() , confirm_card(вопрос, да, нет) -> str;  prompt_addon() -> текст для system prompt.
Подключение (делает главный чат): в altron.system_prompt добавить `+ "\n" + cards.prompt_addon()` (читает config/prompts/cards.md);
в server.respond / ответ чата текст уже уходит как есть, ui/cards.js вырезает блок (AltronCards.mount).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "config" / "prompts" / "cards.md"
DRY = bool(os.environ.get("ALTRON_SELFTEST"))


def card(title: str = "", text: str = "", items: list[tuple] | None = None, link: str = "") -> dict:
    d: dict = {"type": "card"}
    if title: d["title"] = title
    if text: d["text"] = text
    if items: d["items"] = [{"k": str(k), "v": str(v)} for k, v in items]
    if link.startswith(("http://", "https://")): d["link"] = link
    return d


def buttons(items: list[tuple[str, str]]) -> dict:
    return {"type": "buttons", "items": [{"label": a, "say": b} for a, b in items]}


def yes_no(yes: str = "да", no: str = "нет") -> dict:
    return buttons([("Да", yes), ("Нет", no)])


def chart(title: str, data: list[tuple], kind: str = "bar") -> dict:
    return {"type": "chart", "kind": kind if kind in ("bar", "line") else "bar", "title": title,
            "data": [{"x": str(x), "y": float(y)} for x, y in data]}


def block(*specs: dict) -> str:
    """Готовый блок для вставки в текст ответа."""
    s = list(specs)
    return "```altron\n" + json.dumps(s[0] if len(s) == 1 else s, ensure_ascii=False) + "\n```"


def confirm_card(question: str, yes: str = "да", no: str = "нет") -> str:
    return block(card(text=question), yes_no(yes, no))


def portfolio_card() -> str:
    f = ROOT / "memory" / "finance" / "portfolio.json"
    try:
        pf = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "Портфель пуст: скажите «в портфеле 3 акции apple»."
    items, total = [], 0.0
    for k, q in pf.items():
        price = None
        if not DRY:
            try:
                import web_plus
                if k.lower() in web_plus.CRYPTO or k.lower() in web_plus.CRYPTO.values():
                    cid = web_plus.CRYPTO.get(k.lower(), k.lower())
                    price = web_plus._json(f"https://api.coingecko.com/api/v3/simple/price?ids={cid}&vs_currencies=usd")[cid]["usd"]
                else:
                    r = web_plus._quote(k)
                    price = r[0] if r else None
            except Exception:  # noqa: BLE001
                price = None
        if price is None:
            items.append((k, f"{q:g} шт, цена недоступна"))
        else:
            total += price * q
            items.append((k, f"{q:g} шт × {price:,.2f} = {price * q:,.0f} $".replace(",", " ")))
    return block(card("Портфель", (f"Итого {total:,.0f} $".replace(",", " ") if total else "цены недоступны"), items))


def mac_status_card() -> str:
    try:
        import psutil
        bat = psutil.sensors_battery()
        vm = psutil.virtual_memory()
        items = [("Процессор", f"{psutil.cpu_percent(interval=0.2):.0f}%"), ("Память", f"{vm.percent:.0f}%"),
                 ("Диск свободно", f"{psutil.disk_usage('/').free / 2**30:.0f} ГБ")]
        if bat:
            items.append(("Батарея", f"{bat.percent:.0f}%" + (", заряжается" if bat.power_plugged else "")))
    except Exception:  # noqa: BLE001
        return "Состояние Мака получить не смог."
    return block(card("Mac", "", items))


def prompt_addon() -> str:
    try:
        return PROMPT.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def extract(text: str) -> tuple[str, list]:
    """Как ui/cards.js: (текст без блоков, список спецификаций). Для проверки формата."""
    specs: list = []

    def rep(m):
        try:
            v = json.loads(m.group(1))
            specs.extend(v if isinstance(v, list) else [v])
        except ValueError:
            pass
        return ""
    return re.sub(r"```altron\s*([\s\S]*?)```", rep, text).strip(), specs


def specs(ToolSpec, P) -> list:  # noqa: N803
    return [
        ToolSpec("card_portfolio", "Карточка портфеля (бумаги, цены, итог) — вставь результат в ответ как есть.", run=lambda: portfolio_card(), category="web"),
        ToolSpec("card_mac_status", "Карточка состояния Mac (процессор, память, диск, батарея) — вставь результат в ответ как есть.", run=lambda: mac_status_card(), category="mac"),
    ]


_RE_P = re.compile(r"^(карточк\w+|покажи карточк\w+) (портфел\w+)|^портфель карточкой")
_RE_M = re.compile(r"^(карточк\w+|покажи карточк\w+) (состояни\w+ мак\w*|мак\w*)|^состояние мака карточкой")


def handle(t: str, low: str, state: dict) -> str | None:
    if _RE_P.search(low): return portfolio_card()
    if _RE_M.search(low): return mac_status_card()
    return None


def is_command(text: str) -> bool:
    low = text.lower().strip()
    return bool(_RE_P.search(low) or _RE_M.search(low))


def selftest() -> bool:
    b = confirm_card("Удалить файл?")
    t, sp = extract("Привет " + b)
    return t == "Привет" and len(sp) == 2 and sp[1]["type"] == "buttons" and "```altron" in mac_status_card() \
        and bool(prompt_addon()) and is_command("карточка портфеля")
