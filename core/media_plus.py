"""Звук, еда, маршруты, портфель, заметки, хоткей (03.12, круг 3, пачка home_media).

Белый шум/природа слоями, распознавание музыки (AudD/ACRCloud), заказ еды (только открыть сайт), время в пути (OSRM +
Nominatim), маршрут дня с GPX, отчёт по портфелю, чат с ИИ в Заметках, хоткей для выделенного текста.
Подключение: добавить "media_plus" в EXTRA (mac_tools.py) — делает главный чат.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import html
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

import altron as A
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
ROOT = Path(getattr(A, "ROOT", Path(__file__).resolve().parent.parent))
CONF, MEM = ROOT / "config", ROOT / "memory"
FF = shutil.which("ffmpeg") or str(Path.home() / ".local/bin/ffmpeg")
UA = {"User-Agent": "AltronAssistant/1.0"}


def _open(url: str) -> None:
    if not DRY:
        subprocess.run(["open", url], check=False, timeout=5)


# ===================================================================== шум и природа (578)
# слой → цепочка фильтров (ffmpeg, всё синтетическое, без файлов)
LAYERS = {
    "белый": "anoisesrc=c=white:a=0.5",
    "розовый": "anoisesrc=c=pink:a=0.6",
    "коричневый": "anoisesrc=c=brown:a=0.8",
    "дождь": "anoisesrc=c=pink:a=0.7,highpass=f=800,lowpass=f=9000",
    "ветер": "anoisesrc=c=brown:a=1.0,lowpass=f=700,tremolo=f=0.15:d=0.6",
    "море": "anoisesrc=c=brown:a=1.0,lowpass=f=1200,tremolo=f=0.1:d=0.8",
    "ручей": "anoisesrc=c=white:a=0.3,bandpass=f=2500:width_type=h:w=2500,tremolo=f=3:d=0.2",
    "костёр": "anoisesrc=c=brown:a=0.6,highpass=f=300,lowpass=f=3000,tremolo=f=7:d=0.5",
    "лес": "anoisesrc=c=pink:a=0.35,lowpass=f=2500,tremolo=f=0.2:d=0.4",
}
ALIAS = {"волны": "море", "прибой": "море", "костер": "костёр", "костра": "костёр", "белого": "белый", "дождя": "дождь", "ветра": "ветер",
         "моря": "море", "океана": "море", "океан": "море", "волн": "море", "леса": "лес", "ручья": "ручей", "розового": "розовый",
         "коричневого": "коричневый", "природы": ["лес", "ручей"], "природа": ["лес", "ручей"], "природу": ["лес", "ручей"]}  # 21.12 nb83
NOISE = MEM / "noise.json"


def noise_cmd(layers: list[str], seconds: int, out: str) -> list[str]:
    """Команда ffmpeg: слои микшируются (amix). Чистая функция — её проверяет selftest."""
    ls = [LAYERS[x] for x in layers]
    seconds = max(1, int(seconds))
    cmd = [FF, "-hide_banner", "-loglevel", "error", "-y"]
    for f in ls:
        cmd += ["-f", "lavfi", "-t", str(seconds), "-i", f]
    if len(ls) > 1:
        cmd += ["-filter_complex", f"amix=inputs={len(ls)}:normalize=1,volume=1.0"]
    cmd += ["-c:a", "aac", "-b:a", "64k", out]
    return cmd


def _pick(text: str) -> list[str]:
    found = []
    for w in re.findall(r"[а-яё]+", text.lower()):
        w2 = ALIAS.get(w, w)
        for x in (w2 if isinstance(w2, list) else [w2]):
            if x in LAYERS and x not in found:
                found.append(x)
    return found


def noise_start(layers: list[str] | str = "дождь", minutes: int = 30, volume: float = 0.4) -> str:
    """Генерирует звук в cache и играет afplay с таймером (ограничено 120 минутами). Остановка — noise_stop."""
    if isinstance(layers, str):
        layers = _pick(layers) or ["розовый"]
    layers = [x for x in layers if x in LAYERS][:4] or ["розовый"]
    minutes = max(1, min(120, int(minutes)))
    if DRY:
        return "DRY " + "+".join(layers)
    noise_stop(quiet=True)
    out = ROOT / "cache" / "noise.m4a"
    out.parent.mkdir(exist_ok=True)
    r = subprocess.run(noise_cmd(layers, minutes * 60, str(out)), capture_output=True, text=True, timeout=240)
    if r.returncode != 0 or not out.exists():
        return f"Не получилось собрать звук: {r.stderr[:80]}"
    p = subprocess.Popen(["afplay", "-v", str(max(0.05, min(1.0, volume))), str(out)], start_new_session=True)
    NOISE.write_text(json.dumps({"pid": p.pid, "layers": layers, "until": time.time() + minutes * 60}), encoding="utf-8")
    return f"Включил: {', '.join(layers)}, {__import__('ru_plural').pl(minutes, 'минута', 'минуты', 'минут')}. Сказать «выключи шум» — остановлю."


def noise_stop(quiet: bool = False) -> str:
    try:
        pid = json.loads(NOISE.read_text()).get("pid")
        alive = False   # 21.12 nb92: убиваем только свой живой afplay, иначе «Шум выключен» — ложь, а SIGTERM чужому
        try:
            import psutil
            alive = bool(pid) and "afplay" in psutil.Process(int(pid)).name().lower()
        except Exception:  # noqa: BLE001
            alive = False
        if alive and not DRY:
            os.kill(int(pid), 15)
        if not DRY:
            NOISE.unlink(missing_ok=True)
        return "" if quiet else ("Шум выключен." if alive else "Шум уже не играет.")
    except Exception:  # noqa: BLE001
        return "" if quiet else "Шум и не играл."


# ===================================================================== распознавание музыки (1009)
def _mic_index() -> str:
    out = subprocess.run([FF, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], capture_output=True, text=True).stderr
    aud = out.split("audio devices:")[-1]
    devs = re.findall(r"\[(\d+)\]\s+(.+)", aud)
    pick = next((i for i, n in devs if "MacBook" in n or "Built" in n), None) or (devs[0][0] if devs else "0")
    return pick


def _record(sec: int = 8) -> Path | None:
    out = ROOT / "cache" / f"shazam-{int(time.time())}.m4a"
    out.parent.mkdir(exist_ok=True)
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-f", "avfoundation", "-i", f":{_mic_index()}", "-t", str(sec), "-y", str(out)],
                   capture_output=True, timeout=sec + 15)
    return out if out.exists() and out.stat().st_size > 1000 else None


def music_id(sec: int = 8) -> str:
    """Записывает 8 секунд микрофона и спрашивает AudD (config/audd.key) или ACRCloud (config/acrcloud.json:
    {host, access_key, access_secret}). Звук уходит в интернет к этому сервису."""
    audd = CONF / "audd.key"
    acr = CONF / "acrcloud.json"
    if not audd.exists() and not acr.exists():
        return ("Осталось вставить ключ: положите токен в config/audd.key (где взять: dashboard.audd.io, есть бесплатные запросы) "
                "или данные ACRCloud в config/acrcloud.json.")
    if DRY:
        return "DRY"
    f = _record(max(5, min(15, sec)))
    if not f:
        return "Не записал звук: проверьте разрешение «Микрофон»."
    import httpx
    try:
        if audd.exists():
            r = httpx.post("https://api.audd.io/", data={"api_token": audd.read_text().strip()}, files={"file": f.read_bytes()}, timeout=40).json()
            res = r.get("result")
            if res:
                return f"Это {res.get('artist', '?')} — «{res.get('title', '?')}»."
            return "Не узнал: музыки не расслышал или её нет в базе."
        c = json.loads(acr.read_text())
        ts = str(int(time.time()))
        sts = "\n".join(["POST", "/v1/identify", c["access_key"], "audio", "1", ts])
        sig = base64.b64encode(hmac.new(c["access_secret"].encode(), sts.encode(), hashlib.sha1).digest()).decode()
        data = f.read_bytes()
        r = httpx.post(f"https://{c['host']}/v1/identify", timeout=40,
                       data={"access_key": c["access_key"], "sample_bytes": len(data), "timestamp": ts, "signature": sig,
                             "data_type": "audio", "signature_version": "1"}, files={"sample": data}).json()
        m = (r.get("metadata", {}).get("music") or [None])[0]
        if m:
            return f"Это {', '.join(a['name'] for a in m.get('artists', []))} — «{m.get('title', '?')}»."
        return "Не узнал: музыки не расслышал или её нет в базе."
    except Exception as e:  # noqa: BLE001
        return f"Сервис распознавания не ответил: {str(e)[:60]}."
    finally:
        f.unlink(missing_ok=True)


# ===================================================================== еда (637, 613) — только открыть
FOOD = {
    "яндекс": "https://eda.yandex.ru/search?query={q}", "yandex": "https://eda.yandex.ru/search?query={q}",
    "wolt": "https://wolt.com/ru/search?q={q}", "волт": "https://wolt.com/ru/search?q={q}",
    "узум": "https://uzum.uz/ru/search?query={q}", "uzum": "https://uzum.uz/ru/search?query={q}", "tezkor": "https://uzum.uz/ru/search?query={q}",
}


def food_open(query: str, service: str = "") -> str:
    """Открывает поиск еды на сайте сервиса. Заказ, адрес и оплату выбираете сами."""
    query = query.strip(" .!?")
    if not query:
        return "Что заказать? Скажите, например, «закажи пиццу в wolt»."
    key = next((k for k in FOOD if k in service.lower()), None)
    url = FOOD[key].format(q=quote(query)) if key else f"https://wolt.com/ru/search?q={quote(query)}"
    _open(url)
    return f"Открыл поиск «{query}» ({key or 'wolt'}). Выбрать блюдо и оплатить нужно вам."


# ===================================================================== время в пути (133, 536)
def geocode(place: str) -> tuple[float, float, str] | None:
    import security
    try:
        j = security.safe_get(f"https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language=ru&q={quote(place)}",
                              headers=UA, timeout=10).json()
        return (float(j[0]["lat"]), float(j[0]["lon"]), j[0].get("display_name", place)) if j else None
    except Exception:  # noqa: BLE001
        return None


def osrm(points: list[tuple[float, float]], geometry: bool = False) -> dict | None:
    import security
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    url = f"https://router.project-osrm.org/route/v1/driving/{path}?overview={'full&geometries=geojson' if geometry else 'false'}"
    try:
        j = security.safe_get(url, headers=UA, timeout=15).json()
        return j["routes"][0] if j.get("code") == "Ok" else None
    except Exception:  # noqa: BLE001
        return None


def _fmt(sec: float) -> str:
    m = round(sec / 60)
    return f"{m // 60} ч {m % 60} мин" if m >= 60 else f"{m} мин"


def _here() -> tuple[float, float] | None:
    import home_plus
    p = home_plus.location()
    return (p[0], p[1]) if p else None


def eta(dest: str, origin: str = "") -> str:
    """Сколько ехать на машине (публичный OSRM: без пробок!). Если не вышло — прежний путь: открыть Карты."""
    if DRY:
        return "DRY"
    b = geocode(dest)
    a = geocode(origin) if origin else _here()
    if not b or not a:
        return ""      # вызывающий откроет Карты
    r = osrm([(a[0], a[1]), (b[0], b[1])])
    if not r:
        return ""
    return f"До «{dest}» по дороге {r['distance'] / 1000:.1f} км, около {_fmt(r['duration'])} без учёта пробок."


def route_day(places: list[str]) -> str:
    """Маршрут дня: места по порядку, время/км по участкам, трек GPX в memory/tracks/."""
    places = [p.strip() for p in places if p.strip()]
    if len(places) < 2:
        return "Назовите хотя бы два места через запятую."
    if DRY:
        return "DRY"
    pts = []
    for p in places:
        g = geocode(p)
        if not g:
            return f"Не нашёл на карте «{p}»."
        pts.append((g[0], g[1]))
        time.sleep(1.1)       # правило Nominatim: не чаще 1 запроса в секунду
    r = osrm(pts, geometry=True)
    if not r:
        return "Маршрутизатор OSRM не ответил."
    d = MEM / "tracks"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{dt.date.today()}.gpx"
    seg = "".join(f'<trkpt lat="{la}" lon="{lo}"/>' for lo, la in r["geometry"]["coordinates"])
    f.write_text(f'<?xml version="1.0"?><gpx version="1.1" creator="Altron"><trk><name>{html.escape(" → ".join(places))}</name><trkseg>{seg}</trkseg></trk></gpx>', encoding="utf-8")
    legs = "; ".join(f"{places[i]} → {places[i + 1]}: {_fmt(l['duration'])}" for i, l in enumerate(r.get("legs", [])))
    return f"Маршрут дня: {r['distance'] / 1000:.0f} км, {_fmt(r['duration'])} в пути. {legs}. Трек сохранён: {f}."


# ===================================================================== отчёт по портфелю (1028)
def report(save: bool = True) -> str:
    """Для tasks_sched / mac_daemon: итог портфеля, изменение за день и с прошлого отчёта. Без сделок.
    Портфель — memory/finance/portfolio.json: {"AAPL": 3, "bitcoin": 0.1}."""
    f = MEM / "finance" / "portfolio.json"
    if not f.exists():
        return "Портфель пуст: заполните memory/finance/portfolio.json, например {\"AAPL\": 3, \"bitcoin\": 0.1}."
    if DRY:
        return "DRY"
    import web_plus
    pf = json.loads(f.read_text(encoding="utf-8"))
    total, prev_total, lines = 0.0, 0.0, []
    for k, qty in pf.items():
        v = pv = None
        cid = web_plus.CRYPTO.get(k.lower(), k.lower() if k.lower() in web_plus.CRYPTO.values() else None)
        try:
            if cid:
                j = web_plus._json(f"https://api.coingecko.com/api/v3/simple/price?ids={cid}&vs_currencies=usd&include_24hr_change=true")[cid]
                v = j["usd"]
                pv = v / (1 + j.get("usd_24h_change", 0) / 100)
            else:
                q = web_plus._quote(k)
                v, pv = (q[0], q[1]) if q else (None, None)
        except Exception:  # noqa: BLE001
            pass
        if v is None:
            lines.append(f"{k}: цена недоступна")
            continue
        total += v * qty
        prev_total += pv * qty
        lines.append(f"{k} {(v - pv) / pv * 100:+.1f}%")
    h = MEM / "finance" / "portfolio_history.jsonl"
    last = None
    if h.exists() and h.read_text().strip():
        last = json.loads(h.read_text().strip().splitlines()[-1])
    if save:
        with open(h, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="minutes"), "total": round(total, 2)}) + "\n")
    day = (total - prev_total) / prev_total * 100 if prev_total else 0
    out = f"Портфель {total:,.0f} $, за день {day:+.1f}%. " + ", ".join(lines) + "."
    if last and last.get("total"):
        out += f" С прошлого отчёта {(total - last['total']) / last['total'] * 100:+.1f}%."
    return out.replace(",", " ")


# ===================================================================== чат с ИИ в Заметках (862)
NOTE = "Альтрон чат"


def _note_text() -> str | None:
    import mac_control
    ok, out, _e = mac_control.osa_args('on run argv\ntell application "Notes"\nif not (exists note (item 1 of argv)) then return "NONE"\n'
                                       'return plaintext of note (item 1 of argv)\nend tell\nend run', NOTE)
    return None if (not ok or out == "NONE") else out


def notes_chat() -> str:
    """Заметка «Альтрон чат»: пишете вопрос в конце, говорите «ответь в заметке». ИИ отвечает, дописывает ответ после «да»."""
    if DRY:
        return "DRY"
    import mac_control
    txt = _note_text()
    if txt is None:
        mac_control.osa_args('on run argv\ntell application "Notes" to make new note with properties {name:(item 1 of argv), body:"<div>" & (item 1 of argv) & "</div><div>Пишите вопрос здесь и скажите: ответь в заметке.</div>"}\nend run', NOTE)
        return f"Создал заметку «{NOTE}». Напишите в ней вопрос и скажите «ответь в заметке»."
    parts = [p.strip() for p in re.split(r"\n+", txt) if p.strip() and p.strip() != NOTE]
    q = next((p for p in reversed(parts) if not p.startswith("Альтрон:")), "")
    if not q:
        return "В заметке нет вопроса."
    ctx = "\n".join(parts[-8:])
    try:
        ans = A.llm([{"role": "system", "content": "Ты Альтрон. Отвечай по-русски, коротко и по делу."},
                     {"role": "user", "content": f"Заметка (последние строки):\n{ctx}\n\nОтветь на последний вопрос."}], max_tokens=500)
    except Exception as e:  # noqa: BLE001
        return f"Мозг не ответил: {str(e)[:60]}."
    ans = re.sub(r"\s+", " ", ans).strip()

    def put():
        mac_control.osa_args('on run argv\ntell application "Notes"\nset n to note (item 1 of argv)\nset body of n to (body of n) & "<div><br></div><div><b>Альтрон:</b> " & (item 2 of argv) & "</div>"\nend tell\nend run',
                             NOTE, html.escape(ans))
        return "Дописал ответ в заметку."
    import guard
    return guard.ask(getattr(A, "STATE", {}), f"дописать в заметку «{NOTE}» ответ: {ans[:200]}", put, risk="medium")


# ===================================================================== хоткей для выделенного текста (712)
def hotkey_setup() -> str:
    """Создаёт config/hotkey/altron_fix_selected.sh и инструкцию. Горячую клавишу вешает macOS (Быстрая команда),
    автоматически её создать нельзя."""
    d = CONF / "hotkey"
    d.mkdir(parents=True, exist_ok=True)
    sh = d / "altron_fix_selected.sh"
    sh.write_text('#!/bin/bash\n# Запрос к локальному Альтрону: исправить выделенный текст (инструмент selected_text).\n'
                  'K="$HOME/Library/Application Support/Altron/local.token"   # 21.12 r3 #259: ключ локального доступа\n'
                  'curl -s -m 60 -X POST http://127.0.0.1:7777/api/chat -H "Content-Type: application/json" '
                  '-H "X-Altron-Local: $(cat "$K" 2>/dev/null)" '
                  '-d \'{"text":"исправь выделенное"}\' >/dev/null\n', encoding="utf-8")
    sh.chmod(0o755)
    (d / "README.txt").write_text(
        "Хоткей «исправь выделенное»:\n1. Откройте Быстрые команды → новая команда «Альтрон: исправить»; действие «Выполнить сценарий оболочки»: "
        f"{sh}\n2. В настройках команды (i) → «Добавить в меню служб» и «Сочетание клавиш» (например ⌃⌥⌘F), в «Получает» — «Нет входных данных».\n"
        "3. Либо Системные настройки → Клавиатура → Сочетания клавиш → Службы: назначьте клавишу этой команде.\n"
        "Альтрон сам скопирует выделенное, исправит и заменит (инструмент selected_text, fix). Текст и ответы остаются на этом Mac.\n"
        "Замените «исправь выделенное» в скрипте на «переведи выделенное» или «перепиши выделенное» для других хоткеев.\n", encoding="utf-8")
    return f"Готово: скрипт {sh} и инструкция {d / 'README.txt'}. Назначьте клавишу в Быстрых командах по шагам из README."


# ===================================================================== фразы
R = {
    "noise_on": re.compile(r"^(?:включи|запусти|поставь)\s+(?:белый шум|розовый шум|коричневый шум|шум дождя|звук[и]? (?:дождя|моря|ветра|леса|костра|ручья|природы)|дождь|шум (?:моря|океана|волн|леса|ветра|костра|ручья)|волны|(?:звуки )?природ\w+)(?P<rest>.*)$"),
    "noise_off": re.compile(r"^(?:выключи|останови|хватит)\s+(?:белый\s+)?(?:шум|звуки природы|дождь|фон)$"),
    "music_id": re.compile(r"^(?:что (?:это )?(?:за песня|за музыка|за трек)|распознай (?:музыку|песню|трек)|узнай песню|shazam|шазам)$"),
    "food": re.compile(r"^(?:закажи|хочу заказать|открой доставку)\s+(?P<q>.+?)(?:\s+(?:в|через|на)\s+(?P<s>wolt|волт\w*|яндекс[\w\s]*|yandex|uzum[\w\s]*|узум[\w\s]*))?$"),
    "eta": re.compile(r"^(?:сколько (?:ехать|добираться|ехать до)|время в пути)\s+(?:до\s+)?(?P<d>.+)$"),
    "route_day": re.compile(r"^маршрут дня[:\s]+(?P<p>.+)$"),
    "report": re.compile(r"^(?:отчёт по портфелю|отчет по портфелю|отчёт портфеля|как мой портфель за день)$"),
    "notes_chat": re.compile(r"^(?:ответь в заметке|чат в заметках|ответь в заметках|заметка чат)$"),
    "hotkey": re.compile(r"^(?:сделай хоткей|настрой хоткей|хоткей для (?:выделенного|текста)\w*|горячая клавиша для выделенного\w*)$"),
}
FOOD_NOUN = re.compile(r"пицц|суши|бургер|плов|лагман|шаурм|еду|еды|обед|ужин|завтрак|роллы|самс|кофе|достав")


def _m(low: str):
    low = re.sub(r"^альтрон[,.!\s]*", "", low.strip().rstrip(".!?"))
    for k, rx in R.items():
        m = rx.match(low)
        if m and (k != "food" or FOOD_NOUN.search(m.group("q"))):
            return k, m, low
    return None, None, low


_NW = {"один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "десять": 10,
       "пятнадцать": 15, "двадцать": 20, "тридцать": 30, "сорок": 40, "сорок пять": 45}


def _noise_minutes(rest: str) -> int:
    """21.12 r3: «на час» давал 30 мин, «на 1,5 часа» — 300, «на два часа» — 30."""
    r = rest.lower()
    try:   # 21.12 nb82: «двадцать пять» → 25 (общий разбор understand.words_to_digits), «час тридцать» → 90
        import understand
        r = understand.words_to_digits(r)
    except Exception:  # noqa: BLE001
        pass
    hm = re.search(r"(?:\b(\d+)\s+)?час\w*\s+(\d{1,2})(?:\s*мин\w*)?\b", r)
    if hm:
        return max(1, int(hm.group(1) or 1) * 60 + int(hm.group(2)))
    if re.search(r"полтора\s+час", r):
        return 90
    if re.search(r"пол\s*часа", r):
        return 30
    m = re.search(r"(\d+(?:[.,]\d+)?|" + "|".join(sorted(_NW, key=len, reverse=True)) + r")\s*(мин|час|сек)", r)
    if m:
        v = m.group(1)
        n = float(v.replace(",", ".")) if v[0].isdigit() else _NW[v]
        u = m.group(2)
        return max(1, round(n * 60 if u == "час" else n / 60 if u == "сек" else n))
    if re.search(r"\bна\s+(?:весь\s+|целый\s+)?час\b", r):
        return 60
    if re.search(r"на\s+(?:всю\s+)?ночь|всю\s+ночь", r):
        return 120
    return 30


def is_command(text: str) -> bool:
    return _m(text.lower())[0] is not None


def handle(t: str, low: str, state: dict) -> str | None:
    k, m, low = _m(low)
    if not k:
        return None
    try:
        if k == "noise_on":
            n = _noise_minutes(m.group("rest") or "")
            vol = re.search(r"громкость\s+(\d{1,3})", m.group("rest") or "")
            return noise_start(_pick(low) or "розовый", n, int(vol.group(1)) / 100 if vol else 0.4)
        if k == "noise_off":
            return noise_stop()
        if k == "music_id":
            return music_id()
        if k == "food":
            return food_open(m.group("q"), m.group("s") or "")
        if k == "eta":
            import web_plus
            return web_plus.travel_eta(m.group("d"))
        if k == "route_day":
            return route_day(re.split(r"\s*(?:,|→|->| потом )\s*", m.group("p")))
        if k == "report":
            return report()
        if k == "notes_chat":
            return notes_chat()
        if k == "hotkey":
            return hotkey_setup()
    except Exception as e:  # noqa: BLE001
        A.log("media_plus_error", which=k, error=str(e)[:150])
        return f"Не получилось: {str(e)[:80]}."
    return None


def specs(ToolSpec, P) -> list:  # noqa: N803
    S, N = {"type": "string"}, {"type": "number"}

    def T(name, desc, props, req, fn, **kw):
        return ToolSpec(name, desc, P(props, req), category="media", run=fn, **kw)
    return [
        T("noise_play", "Белый/розовый/коричневый шум и звуки природы слоями (дождь, ветер, море, ручей, костёр, лес) с таймером.",
          {"layers": {"type": "array", "items": S}, "minutes": N, "volume": N}, [],
          lambda layers=None, minutes=30, volume=0.4: noise_start(layers or ["розовый"], int(minutes), float(volume)), timeout_seconds=260.0),
        T("noise_stop", "Остановить шум/звуки природы.", {}, [], noise_stop),
        T("music_identify", "Распознать играющую музыку (запись 8 с микрофона, AudD/ACRCloud).", {}, [], music_id, timeout_seconds=70.0),
        T("food_search", f"Открыть поиск еды в Wolt/Яндекс Еда/Uzum. Заказ и оплата — только {OWN.name()}.", {"query": S, "service": S}, ["query"],
          lambda query, service="": food_open(query, service)),
        T("travel_time", "Сколько ехать до места на машине (OSRM, без пробок).", {"dest": S, "origin": S}, ["dest"],
          lambda dest, origin="": eta(dest, origin) or "Не смог посчитать маршрут.", timeout_seconds=60.0),
        T("route_day", "Маршрут дня по списку мест: время, км и GPX-трек.", {"places": {"type": "array", "items": S}}, ["places"], route_day, timeout_seconds=90.0),
        T("portfolio_report", "Отчёт по портфелю: итог, изменение за день и с прошлого отчёта (без сделок).", {}, [], report, timeout_seconds=60.0),
        T("notes_chat", "Ответить на вопрос в заметке «Альтрон чат» (дописывает ответ после «да»).", {}, [], notes_chat, timeout_seconds=90.0),
        T("hotkey_setup", "Создать скрипт и инструкцию для хоткея «исправь выделенное».", {}, [], hotkey_setup),
    ]


def selftest() -> bool:
    ok = True

    def chk(c, msg=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL", msg)
    cmd = noise_cmd(["дождь", "ветер"], 60, "/tmp/x.m4a")
    chk("amix=inputs=2" in " ".join(cmd) and cmd.count("-i") == 2, "noise_cmd")
    chk(_pick("включи шум дождя и ветра") == ["дождь", "ветер"], f"pick {_pick('включи шум дождя и ветра')}")
    chk(is_command("включи белый шум") and is_command("что за песня") and not is_command("что играет") and is_command("маршрут дня: офис, банк") and is_command("закажи пиццу в wolt"), "cmds")
    chk(not is_command("закажи такси") and not is_command("включи музыку") and not is_command("найди погоду"), "steal")
    chk(_fmt(5400) == "1 ч 30 мин" and _fmt(600) == "10 мин", "fmt")
    chk(noise_start("дождь", 500).startswith("DRY"), "dry")
    chk("ключ" in music_id() or DRY, "key")
    return ok
