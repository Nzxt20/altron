"""Алерты: приоритеты P1–P5, режим сна, правила по метрикам и логам, входящие webhook.

• Любое внешнее событие → classify() → P1 (критично) … P5 (мусор).
• Режим сна («режим сна» / «я сплю» / тихие часы 23–08): пробиваются только P1 (уведомление + голос);
  остальное копится → «что я пропустил» — брифинг по приоритетам (голосом, если спросили голосом).
• Правила memory/alert_rules.yaml (создаётся с примерами): метрики (диск, память, батарея) и логи
  (шаблон N раз за M минут) — проверяет тихий страж каждые 30 минут.
• Webhook: POST http://127.0.0.1:<alerts_port>/alert, заголовок X-Token: <alerts_token>, тело {"text", "source", "priority"?}.
  Включается только когда в config.yaml есть alerts_token (осталось вставить токен; снаружи — через туннель).
  Когда хозяин не у Мака (отошёл >10 мин) — P1–P2 дублируются в Telegram-бот (если бот настроен).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "memory" / "alerts_queue.jsonl"
STATE = ROOT / "memory" / "alerts_state.json"
RULES = ROOT / "memory" / "alert_rules.yaml"
P = [(1, re.compile(r"взлом|утечк|пожар|авари|упал\w* сервер|сайт не работает|списан\w* деньг|мошен|критич|emergency|"
                    r"security|breach|down\b|outage|нет места на диске", re.I)),
     (2, re.compile(r"срочно|клиент жд|дедлайн сегодня|оплат\w* не прош|ошибк\w* оплат|urgent|asap|батаре\w* \d%|failed payment", re.I)),
     (4, re.compile(r"новост|отч[её]т|дайджест|сводк|newsletter|report", re.I)),
     (5, re.compile(r"реклам|рассылк|скидк|promo|unsubscribe|акци", re.I))]
# 21.12 nb123: только команда целиком («я спать не хочу», «режим сна у мака как включить» — не команда)
SLEEP_ON = re.compile(r"^(альтрон[,\s]+)?(включи\s+)?(режим сна|режим «?не беспокоить»?|я сплю|я (иду |пошёл |пошел |ложусь )?спать|"
                      r"не беспокой(те)?( меня)?( до утра)?)([,\s]+(альтрон|пожалуйста))?[.!\s]*$", re.I)
SLEEP_OFF = re.compile(r"^(альтрон[,\s]+)?(я проснулся|я встал|режим сна выкл(ючи)?|выключи режим сна|доброе утро)"
                       r"([,\s]+(альтрон|пожалуйста))?[.!\s]*$", re.I)
MISSED = re.compile(r"^(что я пропустил|что случилось пока меня не было|какие алерты|брифинг алертов)\??$", re.I)
DEFAULT_RULES = """# Правила алертов (правь свободно). priority: 1 — будить, 5 — мусор.
- name: мало места на диске
  metric: disk_free_gb
  path: /
  below: 10
  priority: 2
- name: батарея садится
  metric: battery
  below: 10
  priority: 2
- name: мало свободной памяти
  metric: ram_free_gb
  below: 0.5
  priority: 3
- name: шторм ошибок в журнале Альтрона
  log: logs/{today}.jsonl
  pattern: '_error"'
  count: 20
  window_min: 30
  priority: 3
"""


def _cfg() -> dict:
    try:
        return yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def _st() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def classify(text: str, given: int | None = None) -> int:
    if given and 1 <= int(given) <= 5:
        return int(given)
    for p, rx in P:
        if rx.search(text):
            return p
    return 3


def sleeping() -> bool:
    st = _st()
    if st.get("sleep"):
        return True
    h = dt.datetime.now().hour
    return h >= 23 or h < 8


def _notify(text: str, title: str = "Альтрон · алерт") -> None:
    try:   # 21.12 r3-bugs: таймаут уведомления под нагрузкой обрывал голос и Telegram для срочных тревог
        subprocess.run(["osascript", "-e", "on run argv", "-e", f'display notification (item 1 of argv) with title "{title}"',
                        "-e", "end run", text[:240]], check=False, timeout=10)
    except (subprocess.TimeoutExpired, OSError):
        pass   # голос и Telegram ниже всё равно сработают


def _away() -> bool:
    try:
        import heartbeat
        return heartbeat.idle_seconds() > 600
    except Exception:  # noqa: BLE001
        return False


def _telegram(text: str) -> bool:
    try:
        import tg_bot
        ids = sorted(tg_bot.allowed())
        if not ids:
            return False
        tg_bot.send_text(ids[0], text)
        return True
    except Exception:  # noqa: BLE001
        return False


def deliver(text: str, source: str = "", priority: int | None = None) -> str:
    """Главный вход: событие → пробить сейчас или положить в очередь брифинга."""
    import os
    pr = classify(text, priority)
    row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "p": pr, "source": source, "text": text[:500]}
    if os.environ.get("ALTRON_SELFTEST"):
        return "queued" if sleeping() and pr > 1 else "now"
    if sleeping() and pr > 1 or pr >= 4:
        QUEUE.parent.mkdir(parents=True, exist_ok=True)
        with QUEUE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return "queued"
    _notify(f"P{pr} {source}: {text}")
    if pr <= 2:
        try:
            import tasks_sched
            tasks_sched.push_say(f"Важно: {text[:300]}")
        except Exception:  # noqa: BLE001
            pass
        if _away():
            _telegram(f"⚠️ P{pr} {source}: {text[:800]}")
    return "now"


def briefing(clear: bool = True) -> str:
    try:
        rows = [json.loads(l) for l in QUEUE.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        rows = []
    if not rows:
        return "Ничего не пропустили."
    rows.sort(key=lambda r: (r["p"], r["ts"]))
    out = [f"Пока вас не было — {__import__('ru_plural').pl(len(rows), 'событие', 'события', 'событий')}:"]
    for r in rows[:12]:
        out.append(f"P{r['p']} {r['ts'][11:16]} {r['source']}: {r['text'][:150]}")
    if len(rows) > 12:
        out.append(f"…и ещё {len(rows) - 12} мелких.")
    if clear:
        QUEUE.write_text("", encoding="utf-8")
    return "\n".join(out)


# ---------- правила по метрикам и логам ----------
def rules() -> list[dict]:
    if not RULES.exists():
        RULES.parent.mkdir(parents=True, exist_ok=True)
        RULES.write_text(DEFAULT_RULES, encoding="utf-8")
    try:
        return yaml.safe_load(RULES.read_text(encoding="utf-8")) or []
    except (OSError, yaml.YAMLError):
        return []


def _metric(r: dict) -> float | None:
    m = r.get("metric")
    try:
        if m == "disk_free_gb":
            return shutil.disk_usage(r.get("path", "/")).free / 1e9
        if m == "ram_free_gb":
            import psutil
            return psutil.virtual_memory().available / 1e9
        if m == "battery":
            import psutil
            b = psutil.sensors_battery()
            return b.percent if b and not b.power_plugged else None
    except Exception:  # noqa: BLE001
        return None
    return None


def evaluate() -> list[str]:
    st = _st()
    fired = st.setdefault("fired", {})
    now = time.time()
    out = []
    for r in rules():
        name = r.get("name", "?")
        hit = False
        if r.get("metric"):
            v = _metric(r)
            hit = v is not None and (("below" in r and v < float(r["below"])) or ("above" in r and v > float(r["above"])))
            detail = f"{name}: {v:.1f}" if v is not None else name
        elif r.get("log"):
            p = ROOT / r["log"].replace("{today}", str(dt.date.today()))
            try:
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-3000:]
            except OSError:
                lines = []
            lim = (dt.datetime.now() - dt.timedelta(minutes=int(r.get("window_min", 30)))).isoformat(timespec="seconds")
            n = sum(1 for l in lines if r.get("pattern", "") in l and (l[7:26] >= lim if l.startswith('{"t": "') else True))
            hit = n >= int(r.get("count", 1))
            detail = f"{name}: {n} за {r.get('window_min', 30)} мин"
        else:
            continue
        if hit and now - fired.get(name, 0) > 6 * 3600:
            fired[name] = now
            deliver(detail, "правило", r.get("priority", 3))
            out.append(detail)
    _save(st)
    return out


# ---------- webhook ----------
_SERVER: dict = {}


def start_server() -> str:
    cfg = _cfg()
    token, port = cfg.get("alerts_token"), int(cfg.get("alerts_port", 8790))
    if not token:
        return "webhook выключен: нет alerts_token в config.yaml"
    if _SERVER.get("on"):
        return "уже работает"
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            if self.path != "/alert" or self.headers.get("X-Token") != token:
                self.send_response(403)
                self.end_headers()
                return
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 20000)
                d = json.loads(self.rfile.read(n) or b"{}")
                try:
                    import security
                    text = security.redact(str(d.get("text", "")))[:1000]
                except Exception:  # noqa: BLE001
                    text = str(d.get("text", ""))[:1000]
                res = deliver(text, "webhook:" + str(d.get("source", ""))[:40], d.get("priority"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(res.encode())
            except Exception:  # noqa: BLE001
                self.send_response(400)
                self.end_headers()

        def log_message(self, *a):  # тихо
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _SERVER["on"] = True
    return f"webhook слушает 127.0.0.1:{port}/alert"


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if SLEEP_ON.match(t):
        st = _st()
        st["sleep"] = True
        _save(st)
        return "Режим сна: беспокою только из-за критичного (P1). Утром скажите «что я пропустил»."
    if SLEEP_OFF.match(t) and _st().get("sleep"):
        st = _st()
        st["sleep"] = False
        _save(st)
        return "Режим сна выключен. " + briefing()
    if MISSED.match(t):
        return briefing()
    return None


def selftest() -> bool:
    ok = classify("сайт не работает, outage") == 1 and classify("скидка 50% только сегодня") == 5
    ok &= classify("срочно перезвони клиенту") == 2 and classify("привет") == 3
    return ok
