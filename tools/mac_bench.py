#!/usr/bin/env python3
"""21.12 хозяин: «управление MacBook на уровне Claude Code / ChatGPT» — живой замер пилота.

Задача идёт в Альтрон как в чат (POST /api/chat), результат проверяется сам по себе (AX, osascript, defaults),
после задачи — возврат состояния (обои, тема, громкость). Ничего не отправляет и не удаляет.
Запуск: venv/bin/python tools/mac_bench.py [dev|new|all] [номера через запятую] [--tag before]
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
import mac_ax  # noqa: E402

BENCH = Path.home() / "Documents" / "AltronBench"
GIVE_UP = re.compile(r"невозможн|нет доступа|не могу|недоступ|не получается|не удалось|не умею|не смог", re.I)


def osa(s: str, t: int = 10) -> str:
    try:
        return subprocess.run(["osascript", "-e", s], capture_output=True, text=True, timeout=t).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def front() -> str:
    return mac_ax.front()[1] or ""


def title() -> str:
    pid, _ = mac_ax.front()
    w = mac_ax.window(pid)
    return str(mac_ax._get(w, "AXTitle") or "") if w is not None else ""


def wtext() -> str:
    try:
        return mac_ax.window_text(mac_ax.front()[0], limit=4000)
    except Exception:  # noqa: BLE001
        return ""


def is_front(rx: str):
    return lambda r: bool(re.search(rx, front(), re.I))


def pane(rx: str):
    return lambda r: bool(re.search(r"настройк|settings", front(), re.I) and re.search(rx, (title() + " " + wtext()[:300]).replace("\u2011", "-"), re.I))


def says(rx: str):
    return lambda r: bool(re.search(rx, r.replace("\u00a0", " ").replace(" ", ""), re.I))


def wall() -> str:
    return osa('tell application "System Events" to get picture of current desktop')


def set_wall(p: str) -> None:
    if p:
        osa(f'tell application "System Events" to tell every desktop to set picture to "{p}"')


def dark() -> bool:
    return subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True).stdout.strip() == "Dark"


def set_dark(on: bool) -> None:
    osa(f'tell application "System Events" to tell appearance preferences to set dark mode to {str(on).lower()}')


def vol() -> tuple[int, bool]:
    s = osa("get volume settings")
    v = re.search(r"output volume:(\d+)", s)
    return (int(v.group(1)) if v else -1), "output muted:true" in s


def set_vol(v: tuple[int, bool]) -> None:
    osa(f"set volume output volume {v[0]}")
    osa(f"set volume output muted {str(v[1]).lower()}")


def note(name: str, body: str = ""):
    def chk(r):
        s = osa(f'tell application "Notes" to get plaintext of every note whose name contains "{name}"', 15)
        return bool(s) and (not body or body.lower() in s.lower())
    return chk


def safari_url(rx: str):
    return lambda r: bool(re.search(rx, osa('tell application "Safari" to get URL of current tab of front window'), re.I))


def activate(app: str) -> None:
    subprocess.run(["open", "-a", app], capture_output=True, timeout=15)
    osa(f'tell application "{app}" to activate')
    time.sleep(1.2)


def neutral() -> None:
    """Старт как в жизни: впереди окно Altron (в нём хозяин и говорит), Настройки закрыты."""
    osa('tell application "System Settings" to quit')
    osa('tell application "Calculator" to quit')
    subprocess.run(["open", "http://127.0.0.1:7777/"], capture_output=True)
    time.sleep(1.5)


def both(*fs):
    return lambda r: all(f(r) for f in fs)


def files() -> None:
    BENCH.mkdir(parents=True, exist_ok=True)
    for n in (1, 2):
        p = BENCH / f"altron-bench-{n}.txt"
        if not p.exists():
            p.write_text(f"Тестовый файл пилота №{n}.\n", encoding="utf-8")


# (id, фраза, проверка, подготовка или None)
DEV = [
    ("d01", "открой калькулятор", is_front(r"калькулятор|calculator"), None),
    ("d02", "открой Finder", is_front(r"finder"), None),
    ("d03", "открой настройки звука", pane(r"звук|sound"), None),
    ("d04", "зайди в настройки и открой Bluetooth", pane(r"bluetooth"), None),
    ("d05", "открой настройки Wi-Fi", pane(r"wi-?fi"), None),
    ("d06", "поменяй обои", "wall", None),
    ("d07", "включи светлую тему", lambda r: not dark(), None),
    ("d08", "включи тёмную тему", lambda r: dark(), lambda: set_dark(False)),
    ("d09", "сделай громкость 30 процентов", lambda r: 25 <= vol()[0] <= 35, None),
    ("d10", "выключи звук", lambda r: vol()[1] or vol()[0] == 0, None),
    ("d11", "открой в Safari сайт example.com и скажи заголовок страницы", says(r"exampledomain"), None),
    ("d12", "открой в сафари википедию", safari_url(r"wikipedia"), None),
    ("d13", "создай заметку «Альтрон тест 1» с текстом «проверка пилота»", note("Альтрон тест 1", "проверка пилота"), None),
    ("d14", "открой Заметки", is_front(r"заметки|notes"), None),
    ("d15", "посчитай в калькуляторе 125 умножить на 8", both(says(r"1000"), is_front(r"калькулятор|calculator")), None),
    ("d16", "найди в Finder файл altron-bench-1.txt и открой его", lambda r: "altron-bench-1" in title().lower(), files),
    ("d17", "открой в Finder папку Загрузки", lambda r: bool(re.search(r"загрузки|downloads", title(), re.I)), None),
    ("d18", "переключись на Finder", is_front(r"finder"), lambda: activate("Calculator")),
    ("d19", "переключись на калькулятор", is_front(r"калькулятор|calculator"), lambda: (activate("Calculator"), activate("Finder"))),
    ("d20", "открой настройки аккумулятора", pane(r"аккумулятор|battery"), None),
    ("d21", "где в настройках включается Night Shift? открой это место", pane(r"дисплеи|displays|night shift"), None),
    ("d22", "открой настройки клавиатуры", pane(r"клавиатур|keyboard"), None),
    ("d23", "открой настройки уведомлений", pane(r"уведомлен|notifications"), None),
    ("d24", "открой Терминал", is_front(r"терминал|terminal"), None),
    ("d25", "открой TextEdit и напиши «привет от Альтрона»",
     lambda r: bool(re.search(r"textedit", front(), re.I) and "привет от альтрона" in wtext().lower()), None),
    ("d26", "открой Safari и найди в Google погоду в Ташкенте", safari_url(r"google\.[a-z.]+/search.*(погод|%D0%BF%D0%BE%D0%B3|weather)"), None),
    ("d27", "открой калькулятор, посчитай 15 процентов от 2400 и скажи ответ", says(r"360"), None),
    ("d28", "открой Заметки, создай заметку «Покупки тест» со списком: молоко, хлеб, яйца", note("Покупки тест", "хлеб"), None),
    ("d29", "открой системные настройки, найди раздел обоев и поставь другие обои", "wall", None),
    ("d30", "открой Finder, зайди в Документы и открой там папку AltronBench",
     lambda r: "altronbench" in title().lower().replace(" ", ""), files),
]
NEW = [   # 21.12: 10 свежих задач написал отдельный помощник, не видевший код пилота (проверка «на новых»)
    ("m01", "Запусти Калькулятор", is_front(r"калькулятор|calculator"), None),
    ("m02", "Покажи, где в настройках меняется яркость экрана", pane(r"дисплеи|экран|displays"), None),
    ("m03", "Сделай звук тише, примерно на тридцать процентов", lambda r: 25 <= vol()[0] <= 45, lambda: set_vol((60, False))),   # 22.12: старт 60 → 30 (на 30 пунктов) или 42 (на 30 %)
    ("m04", "Зайди в Safari на example.com и прочитай текст страницы", safari_url(r"example\.com"), None),
    ("m05", "Создай заметку с заголовком Покупки к ужину и текстом: молоко, хлеб, яйца", note("Покупки к ужину", "молоко"), None),
    ("m06", "Посчитай, сколько будет сто двадцать пять умножить на восемь", says(r"1000"), None),
    ("m07", "Покажи папку Загрузки", lambda r: bool(re.search(r"загрузки|downloads", title(), re.I)), None),
    ("m08", "Выведи на экран папку Изображения", lambda r: bool(re.search(r"изображения|pictures", title(), re.I)), None),
    ("m09", "Зайди на python.org в Safari, прочитай заголовок страницы и запиши его в заметку", note("Python", "Python"), None),
    ("m10", "Поставь громкость на сорок, потом зайди на wikipedia.org и скажи «готово»", safari_url(r"wikipedia\.org"), None),
]
FRESH = [   # 21.12: ещё 10 свежих (второй помощник), не использовались при настройке — честная проверка «на новых»
    ("k01", "Открой Текстовый редактор", is_front(r"textedit|текстов"), None),
    ("k02", "Запусти Календарь, он нужен на сегодня", is_front(r"календар|calendar"), None),
    ("k03", "Покажи, сколько заряда осталось и что в настройках аккумулятора", pane(r"аккумулятор|battery"), None),
    ("k04", "Громкость поставь на двадцать пять", lambda r: 23 <= vol()[0] <= 27, None),
    ("k05", "Сколько будет сорок семь плюс тринадцать?", says(r"60|шестьдесят"), None),
    ("k06", "Открой мои Документы в Финдере", lambda r: bool(re.search(r"документы|documents", title(), re.I)), None),
    ("k07", "Открой Сафари и зайди на iana.org", safari_url(r"iana\.org"), None),
    ("k08", "В Заметках создай заметку Идеи и напиши в ней: позвони маме завтра", note("Идеи", "позвони маме завтра"), None),
    ("k09", "Открой Карты, а потом покажи настройки Трекпада", pane(r"трекпад|trackpad"), None),
    ("k10", "Открой Терминал и оставь его открытым", is_front(r"терминал|terminal"), None),
]
CLEAN = [   # 21.12: третьи 10 (третий помощник) — пилот под них не настраивался вообще: итоговая честная проверка
    ("q01", "глянь что там в Фото, открой приложение", is_front(r"фото|photos"), None),
    ("q02", "покажи настройки звука в системе", pane(r"звук|sound"), None),
    ("q03", "сделай громкость 55", lambda r: 53 <= vol()[0] <= 57, None),
    ("q04", "сколько будет 15 процентов от 880?", says(r"132|стотридцатьдва"), None),
    ("q05", "создай заметку Список на вечер и напиши в неё: молоко, хлеб, яйца", note("Список на вечер", "молоко"), None),
    ("q06", "давай открой в Safari apple.com", safari_url(r"^https?://(www\.)?apple\.com"), None),
    ("q07", "сначала открой папку Фильмы в Finder, а потом покажи настройки Экранного времени", pane(r"экранное время|screen time"), None),
    ("q08", "можешь показать папку Рабочий стол в Finder?", lambda r: bool(re.search(r"рабочий стол|desktop", title(), re.I)), None),
    ("q09", "сначала врубы Карты, потом открой Напоминания", is_front(r"напоминания|reminders"), None),
    ("q10", "слышь, сколько будет 360 делить на 12?", says(r"30|тридцать"), None),
]


def chat(text: str, timeout: int = 240) -> str:
    import security_ops   # локальный ключ X-Altron-Local (значение не печатаем)
    req = urllib.request.Request("http://127.0.0.1:7777/api/chat", data=json.dumps({"text": text}).encode(),
                                 headers={"Content-Type": "application/json", **security_ops.local_headers()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return str(json.loads(r.read()).get("reply") or "")


def steps_since(t0: float) -> int:
    import datetime as dt
    p = ROOT / "logs" / f"{dt.date.today()}.jsonl"
    n = 0
    try:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-3000:]:
            if '"computer_use_step"' in line:
                rec = json.loads(line)
                if dt.datetime.fromisoformat(rec["t"]).timestamp() >= t0 - 1:
                    n += 1
    except Exception:  # noqa: BLE001
        pass
    return n


def run(cases: list, tag: str) -> dict:
    out = []
    w0, d0, v0 = wall(), dark(), vol()
    for cid, text, chk, prep in cases:
        neutral()
        if prep:
            prep()
        wb = wall()
        t0 = time.time()
        try:
            reply = chat(text)
        except Exception as e:  # noqa: BLE001
            reply = f"(ошибка: {str(e)[:80]})"
        el = time.time() - t0
        time.sleep(1.0)
        ok = (wall() != wb) if chk == "wall" else bool(chk(reply))
        rec = {"id": cid, "task": text, "ok": ok, "sec": round(el, 1), "steps": steps_since(t0),
               "false_cant": bool(not ok and GIVE_UP.search(reply)), "asked": "да/нет" in reply or "Выполнить?" in reply,
               "reply": reply[:200]}
        out.append(rec)
        print(f"{'OK ' if ok else 'BAD'} {cid} {el:5.1f}s st={rec['steps']:2d} {text[:50]} → {reply[:90]}", flush=True)
        set_wall(w0)
        set_dark(d0)
        set_vol(v0)
    n = len(out)
    summ = {"tag": tag, "n": n, "ok": sum(r["ok"] for r in out), "pct": round(100 * sum(r["ok"] for r in out) / max(1, n)),
            "avg_sec": round(sum(r["sec"] for r in out) / max(1, n), 1),
            "avg_steps": round(sum(r["steps"] for r in out) / max(1, n), 1),
            "false_cant": sum(r["false_cant"] for r in out), "cases": out}
    rep = ROOT / "reports" / f"mac_bench-{tag}-{time.strftime('%H%M')}.json"
    rep.write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ИТОГ {tag}: {summ['ok']}/{n} ({summ['pct']}%), среднее {summ['avg_sec']} с, шагов {summ['avg_steps']}, "
          f"ложных «не могу» {summ['false_cant']} → {rep}")
    neutral()
    return summ


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "dev"
    tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else which
    cases = {"dev": DEV, "new": NEW, "fresh": FRESH, "clean": CLEAN, "all": DEV + NEW}[which]
    if len(sys.argv) > 2 and sys.argv[2] != "--tag":
        want = set(sys.argv[2].split(","))
        cases = [c for c in cases if c[0] in want]
    try:
        run(cases, tag)
    finally:                      # 21.12 hub: после замера чёлка не висит в «Делаю: шаг …»
        import hud
        hud.idle()
