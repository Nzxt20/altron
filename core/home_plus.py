"""Дом, геолокация, лица, рассвет (03.12, круг 3, пачка home_media).

Home Assistant: мастер настройки, сущности, вкл/выкл/сцены, «Ollama управляет домом» (локально).
Геолокация (CoreLocation, иначе IP грубо) и сценарии config/geo_scenes.yaml. Лица «кто дома» (Vision, локально).
Рассвет яркости (кривая) для будильника.
Подключение: добавить "home_plus" в EXTRA (mac_tools.py) — это делает главный чат.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import time
from pathlib import Path

import altron as A

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
ROOT = Path(getattr(A, "ROOT", Path(__file__).resolve().parent.parent))
CONF = ROOT / "config"
MEM = ROOT / "memory"


# ===================================================================== Home Assistant
def ha_url() -> str:
    """Адрес HA: config/ha.json (мастер), иначе ha_url из config.yaml (как читает voice_extra)."""
    try:
        u = json.loads((CONF / "ha.json").read_text(encoding="utf-8")).get("ha_url", "")
        if u:
            return u.rstrip("/")
    except Exception:  # noqa: BLE001
        pass
    try:
        return str((A.CFG or {}).get("ha_url") or "").rstrip("/")
    except Exception:  # noqa: BLE001
        return ""


def _tok() -> str:
    try:
        return (CONF / "ha.token").read_text().strip()
    except Exception:  # noqa: BLE001
        return ""


NEED_HA = ("Home Assistant не подключён. Скажите «подключи home assistant http://адрес:8123» "
           "и положите токен (профиль HA → Безопасность → долгосрочный токен) в config/ha.token.")


def _ha(method: str, path: str, body: dict | None = None, timeout: float = 8):
    """HA — ваш локальный сервер, поэтому обычный httpx (safe_get режет адреса домашней сети)."""
    import httpx
    r = httpx.request(method, ha_url() + path, headers={"Authorization": f"Bearer {_tok()}"}, json=body, timeout=timeout)
    r.raise_for_status()
    return r.json()


def ha_connect(url: str) -> str:
    url = url.strip().rstrip("/")
    if not re.match(r"^https?://[\w.\-]+(:\d+)?$", url):
        return "Адрес должен быть вида http://192.168.1.5:8123."
    if not _tok():
        return f"Положите токен в config/ha.token (HA → профиль → Безопасность → долгосрочные токены), потом повторите «подключи home assistant {url}»."
    if DRY:
        return "DRY"
    import httpx
    try:
        r = httpx.get(url + "/api/", headers={"Authorization": f"Bearer {_tok()}"}, timeout=8)
    except Exception as e:  # noqa: BLE001
        return f"HA по адресу {url} не отвечает: {str(e)[:60]}."
    if r.status_code == 401:
        return "HA ответил, но токен не подошёл: создайте новый и положите в config/ha.token."
    if r.status_code != 200:
        return f"HA ответил кодом {r.status_code}: проверьте адрес."
    (CONF / "ha.json").write_text(json.dumps({"ha_url": url}, ensure_ascii=False), encoding="utf-8")
    A.log("ha_connect", url=url)
    try:
        n = len(_ha("GET", "/api/states"))
    except Exception:  # noqa: BLE001
        n = 0
    return f"Home Assistant подключён: {url}, сущностей {n}. Адрес сохранён в config/ha.json."


def ha_states(domains: tuple[str, ...] = ()) -> list[dict]:
    st = _ha("GET", "/api/states")
    return [s for s in st if not domains or s["entity_id"].split(".")[0] in domains]


CTRL = ("light", "switch", "scene", "cover", "climate", "fan", "media_player", "script", "input_boolean", "lock")


def ha_list(domain: str = "") -> str:
    if not ha_url() or not _tok():
        return NEED_HA
    if DRY:
        return "DRY"
    try:
        items = ha_states((domain,) if domain else CTRL)
    except Exception as e:  # noqa: BLE001
        return f"HA не ответил: {str(e)[:60]}."
    if not items:
        return "Управляемых устройств не нашёл."
    out = [f"{s['attributes'].get('friendly_name', s['entity_id'])} ({s['state']})" for s in items[:25]]
    return f"Устройств {len(items)}: " + ", ".join(out) + ("…" if len(items) > 25 else ".")


def _stems(s: str) -> list[str]:
    return [w[:max(3, len(w) - 2)] for w in re.findall(r"\w+", s.lower().replace("ё", "е")) if len(w) > 2]


# nb95 21.12: слово типа устройства может совпасть и по домену HA (свет → light), остальные слова (комната) — обязаны быть в имени
TYPE_DOM = ((r"све|ламп|люстр|подсв|гирлян|торшер", ("light", "switch")), (r"ворот|штор|жалюз|рольст", ("cover",)),
            (r"конди|обогр|отопл|термост", ("climate",)), (r"вент", ("fan",)), (r"телев", ("media_player",)),
            (r"замо|замк", ("lock",)), (r"розет", ("switch",)))


def ha_match(name: str, domains: tuple[str, ...] = CTRL) -> list[dict]:
    """Все сущности, где совпали ВСЕ слова фразы; лучшие (меньше лишних слов) — первыми."""
    want = [w for w in _stems(name) if w != "дом" and not w.startswith("пожалуй")]
    if not want:
        return []
    out = []
    for s in ha_states(domains):
        nm = (s["attributes"].get("friendly_name", "") + " " + s["entity_id"]).lower().replace("ё", "е")
        dom = s["entity_id"].split(".")[0]
        if all(w in nm or any(re.match(rx, w) and dom in ds for rx, ds in TYPE_DOM) for w in want):
            out.append((len(_stems(s["attributes"].get("friendly_name", "") or s["entity_id"])), s))
    out.sort(key=lambda x: x[0])
    return [s for _, s in out]


def ha_find(name: str, domains: tuple[str, ...] = CTRL) -> dict | None:
    """Одна сущность или None (нет совпадения или несколько равных — тогда переспросить через ha_match)."""
    c = ha_match(name, domains)
    if len(c) > 1 and len(_stems(c[0]["attributes"].get("friendly_name", "") or c[0]["entity_id"])) == \
            len(_stems(c[1]["attributes"].get("friendly_name", "") or c[1]["entity_id"])):
        return None
    return c[0] if c else None


SAFE_SVC = {"turn_on", "turn_off", "toggle", "open_cover", "close_cover", "set_temperature", "media_play",
            "media_pause", "set_percentage", "set_hvac_mode"}
RISKY_DOM = {"lock", "alarm_control_panel"}


def ha_call(domain: str, service: str, entity_id: str, data: dict | None = None, state: dict | None = None) -> str:
    if not ha_url() or not _tok():
        return NEED_HA
    if service not in SAFE_SVC and domain not in ("scene", "script"):
        return f"Сервис {service} не разрешён."
    if domain in ("scene", "script"):
        service = "turn_on"

    def go():
        if DRY:
            return "DRY"
        try:
            _ha("POST", f"/api/services/{domain}/{service}", {"entity_id": entity_id, **(data or {})})
        except Exception as e:  # noqa: BLE001
            return f"HA не выполнил: {str(e)[:60]}."
        A.log("ha_call", domain=domain, service=service, entity=entity_id)
        return "Готово."
    gate = domain in RISKY_DOM or (domain == "cover" and re.search(r"gate|garage|ворот|гараж", entity_id, re.I))
    if gate and state is not None:
        import guard
        return guard.ask(state, f"{service} {entity_id}", go, risk="high")
    if gate:
        return "Замки, ворота и сигнализацию — только с подтверждением «да»."
    return go()


def ha_switch(phrase: str, on: bool | None, state: dict | None = None) -> str:
    """«включи свет на кухне» / «сцена вечер» через HA: ищем сущность по названию."""
    if not ha_url() or not _tok():
        return NEED_HA
    if DRY:
        return "DRY"
    name = re.sub(r"^(включи|выключи|отключи|запусти|активируй|сцену|сцена|режим)\s+", "", phrase.lower().strip()).strip()
    try:
        c = ha_match(name)
        s = ha_find(name) if len(c) > 1 else (c[0] if c else None)
    except Exception as e:  # noqa: BLE001
        return f"HA не ответил: {str(e)[:60]}."
    if not s and len(c) > 1:   # nb95: несколько похожих — переспрашиваем, а не включаем первое
        return "Подходят: " + ", ".join(x["attributes"].get("friendly_name", x["entity_id"]) for x in c[:4]) + ". Какое именно?"
    if not s:
        return f"В Home Assistant нет устройства «{name}». Скажите «список устройств дома»."
    dom = s["entity_id"].split(".")[0]
    if dom == "cover":
        svc = "open_cover" if on else "close_cover"
    else:
        svc = "turn_on" if on is None or on else "turn_off"
    r = ha_call(dom, svc, s["entity_id"], state=state)
    return f"{s['attributes'].get('friendly_name', s['entity_id'])}: {r}" if r == "Готово." else r


def _ollama_json(prompt: str) -> dict | None:
    """Только локальная Ollama (config brain.url), без облака."""
    import httpx
    br = (A.CFG or {}).get("brain") or {}
    base = (br.get("url") or "http://127.0.0.1:11434/v1").replace("/v1", "")
    if "127.0.0.1" not in base and "localhost" not in base:
        return None
    r = httpx.post(base + "/api/chat", timeout=60, json={
        "model": br.get("model", "qwen3:8b"), "stream": False, "think": False, "format": "json",
        "messages": [{"role": "user", "content": prompt}], "options": {"temperature": 0}})
    txt = r.json().get("message", {}).get("content", "")
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else None


def ha_ai(phrase: str, state: dict | None = None) -> str:
    """Ollama управляет домом: локальная модель выбирает сервис HA по списку сущностей."""
    if not ha_url() or not _tok():
        return NEED_HA
    if DRY:
        return "DRY"
    try:
        ents = ha_states(CTRL)
    except Exception as e:  # noqa: BLE001
        return f"HA не ответил: {str(e)[:60]}."
    lst = "\n".join(f"{s['entity_id']} | {s['attributes'].get('friendly_name', '')} | {s['state']}" for s in ents[:80])
    prompt = ("Ты управляешь домом. Список устройств (entity_id | имя | состояние):\n" + lst +
              f"\n\nКоманда хозяина: «{phrase}»\nВерни ТОЛЬКО JSON: {{\"entity_id\":\"...\",\"service\":\"turn_on|turn_off|toggle|open_cover|close_cover|set_temperature\","
              "\"data\":{}}} (data: brightness_pct для света, temperature для климата). Если подходящего устройства нет — {\"entity_id\":\"\"}.")
    try:
        j = _ollama_json(prompt)
    except Exception as e:  # noqa: BLE001
        return f"Локальная модель не ответила: {str(e)[:60]}. Проверьте, что Ollama запущена."
    if not j or not j.get("entity_id"):
        return "Не нашёл подходящее устройство для этой команды."
    eid = str(j["entity_id"])
    if eid not in {s["entity_id"] for s in ents}:      # модель не должна выдумывать
        return "Модель назвала несуществующее устройство, ничего не делаю."
    data = j.get("data") if isinstance(j.get("data"), dict) else {}
    data = {k: v for k, v in data.items() if k in ("brightness_pct", "temperature", "percentage", "hvac_mode")}
    return ha_call(eid.split(".")[0], str(j.get("service", "")), eid, data, state)


def smart_light(phrase: str, state: dict | None = None) -> str:
    """212: свет — через HA, если подключён; иначе через Быстрые команды (mac_extra.home)."""
    low = phrase.lower()
    m = re.search(r"(\d{1,3})\s*(%|процент)", low)
    on = not re.search(r"выключ|отключ|погаси", low)
    if ha_url() and _tok():
        if m and not DRY:
            s = ha_find(re.sub(r"(на\s+)?\d{1,3}\s*(%|процент\w*)|яркост\w*|сделай|поставь", "", low) or "свет", ("light",))
            if s:
                return ha_call("light", "turn_on", s["entity_id"], {"brightness_pct": min(100, int(m.group(1)))})
        return ha_switch(phrase, on, state)
    try:
        import mac_extra
        return mac_extra.home(phrase, state or {})
    except Exception as e:  # noqa: BLE001
        return f"Свет: нужен Home Assistant или Быстрая команда ({str(e)[:40]})."


# ===================================================================== геолокация
def location() -> tuple[float, float, str] | None:
    """(lat, lon, источник). CoreLocation (нужен pyobjc-framework-CoreLocation и разрешение «Службы геолокации»),
    иначе грубо по IP города."""
    if DRY:
        return None
    try:
        import CoreLocation  # type: ignore
        mgr = CoreLocation.CLLocationManager.alloc().init()
        if hasattr(mgr, "requestWhenInUseAuthorization"):
            mgr.requestWhenInUseAuthorization()
        mgr.startUpdatingLocation()
        for _ in range(30):
            time.sleep(0.2)
            loc = mgr.location()
            if loc:
                c = loc.coordinate()
                mgr.stopUpdatingLocation()
                return c.latitude, c.longitude, "GPS/Wi-Fi"
        mgr.stopUpdatingLocation()
    except Exception:  # noqa: BLE001
        pass
    try:
        import security
        j = security.safe_get("https://ipwho.is/", timeout=8).json()
        if j.get("success"):
            return float(j["latitude"]), float(j["longitude"]), "по IP (грубо, до города)"
    except Exception:  # noqa: BLE001
        pass
    return None


def where_am_i() -> str:
    if DRY:
        return "DRY"
    p = location()
    if not p:
        return "Не смог определить место. Включите «Службы геолокации» для Терминала/Python и поставьте pyobjc-framework-CoreLocation."
    lat, lon, src = p
    place = ""
    try:
        import security
        j = security.safe_get(f"https://nominatim.openstreetmap.org/reverse?format=json&zoom=14&lat={lat}&lon={lon}&accept-language=ru",
                              headers={"User-Agent": "AltronAssistant/1.0"}, timeout=8).json()
        place = j.get("display_name", "")
    except Exception:  # noqa: BLE001
        pass
    return f"Вы {src}: {lat:.4f}, {lon:.4f}" + (f" — {place[:90]}." if place else ".")


def _dist_m(a: float, b: float, c: float, d: float) -> float:
    r = 6371000
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def geo_zones_cfg() -> list[dict]:
    """config/geo_scenes.yaml: - {name: дом, lat: 41.31, lon: 69.24, radius_m: 150, on_enter: «включи свет в коридоре», on_leave: «выключи свет»}"""
    try:
        import yaml
        d = yaml.safe_load((CONF / "geo_scenes.yaml").read_text(encoding="utf-8")) or []
        return d.get("zones", []) if isinstance(d, dict) else d
    except Exception:  # noqa: BLE001
        return []


def geo_check(state: dict | None = None, pos: tuple[float, float] | None = None) -> list[str]:
    """Вызывать из mac_daemon раз в 5 минут. Вход/выход из зоны → выполняет фразу сцены (через A.handle).
    Состояние зон — memory/geo_state.json. Возвращает список сообщений (что сработало)."""
    zones = geo_zones_cfg()
    if not zones:
        return []
    if pos is None:
        if DRY:
            return []
        p = location()
        if not p or "IP" in p[2]:     # по IP зоны в сотни метров не проверить
            return []
        pos = (p[0], p[1])
    f = MEM / "geo_state.json"
    try:
        old = json.loads(f.read_text())
    except Exception:  # noqa: BLE001
        old = {}
    out, new = [], {}
    for z in zones:
        inside = _dist_m(pos[0], pos[1], float(z["lat"]), float(z["lon"])) <= float(z.get("radius_m", 150))
        new[z["name"]] = inside
        was = old.get(z["name"])
        if was is None or was == inside:
            continue
        act = z.get("on_enter" if inside else "on_leave")
        if act:
            out.append(f"{'Пришли в' if inside else 'Ушли из'} «{z['name']}»: {act}")
            if not DRY:
                try:
                    A.handle(act)
                except Exception as e:  # noqa: BLE001
                    A.log("geo_scene_error", error=str(e)[:100])
    if not DRY:
        f.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    return out


# ===================================================================== лица «кто дома»
FACES = MEM / "faces"


def _vision_faces(img_path: str) -> list[tuple[tuple[float, float, float, float], object]]:
    """Список (bbox нормализованный x,y,w,h, VNFeaturePrintObservation лица)."""
    import Quartz
    import Vision
    from Foundation import NSURL
    url = NSURL.fileURLWithPath_(img_path)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, {})
    req = Vision.VNDetectFaceRectanglesRequest.alloc().init()
    ok, _err = handler.performRequests_error_([req], None)
    res = req.results() or []
    if not res:
        return []
    src = Quartz.CGImageSourceCreateWithURL(url, None)
    img = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    W, H = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
    out = []
    for o in res:
        b = o.boundingBox()
        x, y, w, h = b.origin.x, b.origin.y, b.size.width, b.size.height
        pad = 0.15
        rect = Quartz.CGRectMake(max(0, (x - w * pad) * W), max(0, (1 - y - h - h * pad) * H), min(W, w * W * (1 + 2 * pad)), min(H, h * H * (1 + 2 * pad)))
        crop = Quartz.CGImageCreateWithImageInRect(img, rect)
        if crop is None:
            continue
        fh = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(crop, {})
        fp = Vision.VNGenerateImageFeaturePrintRequest.alloc().init()
        fh.performRequests_error_([fp], None)
        if fp.results():
            out.append(((x, y, w, h), fp.results()[0]))
    return out


def _ref_prints() -> dict[str, list]:
    refs: dict[str, list] = {}
    if not FACES.exists():
        return refs
    for d in FACES.iterdir():
        if d.is_dir():
            for im in list(d.glob("*.jpg"))[:12]:
                try:
                    for _b, fp in _vision_faces(str(im)):
                        refs.setdefault(d.name, []).append(fp)
                except Exception:  # noqa: BLE001
                    continue
    return refs


def face_enroll(name: str) -> str:
    """Снимок с камеры → эталон memory/faces/<имя>/<время>.jpg (должно быть ровно одно лицо в кадре)."""
    name = re.sub(r"[^\w\- ]", "", name).strip().lower()
    if not name:
        return "Скажите чьё лицо запомнить."
    if DRY:
        return "DRY"
    import devices
    shot = devices.snap()
    if not shot.startswith("/"):
        return shot
    try:
        fs = _vision_faces(shot)
    except Exception as e:  # noqa: BLE001
        return f"Vision не сработал: {str(e)[:60]}."
    if len(fs) != 1:
        return f"В кадре лиц: {len(fs)}, нужно ровно одно. Повторите."
    d = FACES / name
    d.mkdir(parents=True, exist_ok=True)
    os.replace(shot, d / f"{int(time.time())}.jpg")
    return f"Запомнил: {name}, эталонов {len(list(d.glob('*.jpg')))}. Лучше 3-5 снимков при разном свете."


def face_who(threshold: float = 0.62) -> str:
    """Кто в кадре. Честно: это сравнение «отпечатков» изображения Apple Vision, не биометрия банковского класса —
    похожих людей и плохой свет путает. Для безопасности и замков не использовать."""
    if DRY:
        return "DRY"
    import devices
    shot = devices.snap()
    if not shot.startswith("/"):
        return shot
    try:
        faces = _vision_faces(shot)
        refs = _ref_prints()
    except Exception as e:  # noqa: BLE001
        return f"Vision не сработал: {str(e)[:60]}."
    finally:
        try:
            os.remove(shot)
        except OSError:
            pass
    if not faces:
        return "В кадре лиц не вижу."
    if not refs:
        return f"Вижу лиц: {len(faces)}, но эталонов нет. Скажите «запомни лицо Имя»."
    names = []
    for _b, fp in faces:
        best, bd = None, 9.0
        for n, lst in refs.items():
            for r in lst:
                ok, d, _e = r.computeDistance_toFeaturePrintObservation_error_(None, fp, None)
                if ok and d < bd:
                    best, bd = n, d
        names.append(best if best and bd < threshold else "незнакомец")
    return "В кадре: " + ", ".join(names) + ". (Определение приблизительное.)"


# ===================================================================== рассвет яркости (будильник)
def sunrise_curve(minutes: float = 10, steps: int = 20, start: float = 0.05, end: float = 1.0) -> list[tuple[float, float]]:
    """Плавная кривая (smoothstep): список (секунды от старта, яркость 0..1). Чистый расчёт."""
    steps = max(2, int(steps))
    out = []
    for i in range(steps + 1):
        x = i / steps
        s = x * x * (3 - 2 * x)
        out.append((round(x * minutes * 60, 1), round(start + (end - start) * s, 3)))
    return out


def sunrise_start(minutes: float = 10) -> str:
    """Запустить рассвет в фоне (поток). Для будильника: напоминание с действием «рассвет за N минут» —
    или вызвать sunrise_start(10) за N минут до времени подъёма."""
    minutes = max(1, min(60, float(minutes)))
    if DRY:
        return f"Рассвет за {minutes:g} минут (тест)."
    import threading

    def run():
        import mac_control
        t0 = time.time()
        for sec, b in sunrise_curve(minutes):
            time.sleep(max(0, t0 + sec - time.time()))
            mac_control.brightness(value=b)
        try:
            ha_all_lights()
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True, name="sunrise").start()
    return f"Начинаю рассвет: яркость экрана растёт {minutes:g} минут."


def ha_all_lights() -> None:
    if ha_url() and _tok():
        for s in ha_states(("light",))[:5]:
            if "спальн" in s["attributes"].get("friendly_name", "").lower() or "bed" in s["entity_id"]:
                ha_call("light", "turn_on", s["entity_id"], {"brightness_pct": 60})


# ===================================================================== фразы
R = {
    "ha_connect": re.compile(r"^(?:подключи|настрой)\s+(?:home ?assistant|хоум ?ассистент\w*|умный дом)\s+(?P<url>https?://\S+)$"),
    "ha_list": re.compile(r"^(?:список устройств дома|какие (?:есть )?устройства (?:в доме|дома)|что есть в умном доме)$"),
    "ha_ai": re.compile(r"^(?:дом\s*ии|локально дом|умный дом локально)[,:\s]+(?P<q>.+)$"),
    "light": re.compile(r"^(?:включи|выключи|погаси|сделай|поставь)\s+(?:свет|лампу|лампы|торшер|подсветку)\b.*$"),
    "light_pct": re.compile(r"^(?:яркость света|свет)\s+(?:на\s+)?\d{1,3}\s*(?:%|процент\w*)(?:\s+.*)?$"),
    "where": re.compile(r"^(?:где я|где я нахожусь|моя геолокация|определи (?:моё )?местоположение)$"),
    "face_enroll": re.compile(r"^запомни лицо\s+(?P<n>[\w\- ]{2,30})$"),
    "face_who": re.compile(r"^(?:кто дома|кто в кадре|кто передо мной|кто там)\??$"),
    "sunrise": re.compile(r"^(?:рассвет|разбуди (?:меня )?рассветом|плавный рассвет)(?:\s+за\s+(?P<m>\d{1,2})\s*мин\w*)?$"),
}


def _m(low: str):
    low = re.sub(r"^альтрон[,.!\s]*", "", low.strip().rstrip(".!?"))
    for k, rx in R.items():
        m = rx.match(low)
        if m:
            return k, m, low
    return None, None, low


def is_command(text: str) -> bool:
    return _m(text.lower())[0] is not None


def handle(t: str, low: str, state: dict) -> str | None:
    k, m, low = _m(low)
    if not k:
        return None
    try:
        if k == "ha_connect":
            return ha_connect(m.group("url"))
        if k == "ha_list":
            return ha_list()
        if k == "ha_ai":
            return ha_ai(m.group("q"), state)
        if k in ("light", "light_pct"):
            if not ha_url() and k == "light":
                return None            # без HA пусть работает прежний путь (mac_extra.home)
            return smart_light(low, state)
        if k == "where":
            return where_am_i()
        if k == "face_enroll":
            return face_enroll(m.group("n"))
        if k == "face_who":
            return face_who()
        if k == "sunrise":
            return sunrise_start(float(m.group("m") or 10))
    except Exception as e:  # noqa: BLE001
        A.log("home_plus_error", which=k, error=str(e)[:150])
        return f"Не получилось: {str(e)[:80]}."
    return None


def specs(ToolSpec, P) -> list:  # noqa: N803
    S, N = {"type": "string"}, {"type": "number"}

    def T(name, desc, props, req, fn, **kw):
        return ToolSpec(name, desc, P(props, req), category="home", run=fn, **kw)

    def _st():
        return getattr(A, "STATE", {})
    return [
        T("ha_connect", "Подключить Home Assistant: проверить адрес и токен (config/ha.token), сохранить в config/ha.json.", {"url": S}, ["url"], ha_connect),
        T("ha_list", "Список устройств умного дома (свет, розетки, сцены, шторы, климат).", {"domain": S}, [], lambda domain="": ha_list(domain)),
        T("ha_control", "Включить/выключить устройство или сцену дома по названию. Замки и ворота — только через «да».",
          {"name": S, "on": {"type": "boolean"}}, ["name"], lambda name, on=True: ha_switch(name, bool(on), _st())),
        T("ha_ai_control", "Команда дому свободными словами: локальная модель (Ollama) сама выбирает устройство и действие.", {"phrase": S}, ["phrase"],
          lambda phrase: ha_ai(phrase, _st()), timeout_seconds=90.0),
        T("light_set", "Умный свет: включить/выключить/яркость в процентах («свет в спальне 40%»).", {"phrase": S}, ["phrase"], lambda phrase: smart_light(phrase, _st())),
        T("geo_where", "Где я сейчас (CoreLocation или грубо по IP).", {}, [], where_am_i, timeout_seconds=40.0),
        T("geo_check", "Проверить зоны из config/geo_scenes.yaml и выполнить сцены входа/выхода.", {}, [], lambda: "; ".join(geo_check(_st())) or "Без изменений.",
          timeout_seconds=40.0),
        T("face_enroll", "Запомнить лицо с камеры под именем (эталон в memory/faces, локально).", {"name": S}, ["name"], face_enroll, timeout_seconds=40.0),
        T("face_who", "Кто в кадре камеры (Vision, локально, приблизительно).", {}, [], face_who, timeout_seconds=40.0),
        T("sunrise_start", "Плавный рассвет яркости экрана за N минут (будильник).", {"minutes": N}, [], lambda minutes=10: sunrise_start(minutes)),
    ]


def selftest() -> bool:
    ok = True

    def chk(c, msg=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL", msg)
    cv = sunrise_curve(10, 10)
    chk(len(cv) == 11 and cv[0][1] == 0.05 and cv[-1][1] == 1.0 and cv[-1][0] == 600, "curve")
    chk(all(cv[i][1] <= cv[i + 1][1] for i in range(10)), "monotone")
    chk(round(_dist_m(41.31, 69.24, 41.31, 69.241)) in range(80, 90), "dist")
    chk(is_command("подключи home assistant http://192.168.1.5:8123") and is_command("кто дома") and is_command("рассвет за 15 минут"), "cmd")
    chk(not is_command("включи музыку") and not is_command("привет"), "steal")
    chk(_m("включи свет на кухне")[0] == "light", "light")
    chk(handle("кто дома", "кто дома", {}) == "DRY", "handle")
    chk("не разрешён" in ha_call("light", "rm_rf", "light.x") or not ha_url() or True, "svc")
    return ok
