"""Единый сторож демонов + планировщик (как у Jarvis: всё фоновое живёт само).

Почему: launch.sh — shell-скрипт; список BG читается один раз при входе в macOS, поэтому новые
демоны (yt_channel, heartbeat) не поднимались после pkill, пока Мак не перезагрузят.
Сторож перечитывает список каждые 30 с (DAEMONS + memory/daemons.json), поднимает упавшие,
при частых падениях делает паузу и шлёт одно уведомление.

Ещё он:
  • доставляет напоминания, если голос (listen.py) не забрал их за 60 с (Альтрон спит / микрофон выключен);
  • раз в сутки в заданное время шлёт сводку (memory/brief_at.txt, «присылай сводку в 9:00»).

  • ночью в 04:40 наводит порядок в памяти о хозяине (memory_tidy).
  • ночью с 03:30 — самоулучшение (self_improve: провалы за сутки → правки с тестами), в 8:00+ — отчёт хозяину.

Команды: «верни как было» (откат ночной правки), «статус демонов» / «какие процессы работают», «перезапусти <имя>», «выключи демон <имя>»,
«включи демон <имя>», «присылай сводку в 9:00», «не присылай сводку».
Запуск: core/supervisor.py --daemon (launch.sh держит его живым, heartbeat — тоже).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / "venv" / "bin" / "python"
PID = ROOT / "cache" / "supervisor.pid"
STATUS = ROOT / "cache" / "supervisor.json"
EXTRA = ROOT / "memory" / "daemons.json"      # [{"name": "x", "script": "core/x.py", "args": ["--daemon"]}]
OFF_DIR = ROOT / "memory" / "daemons_off"     # файл <имя> = демон выключен хозяином
BRIEF_AT = ROOT / "memory" / "brief_at.txt"   # «09:00» = ежедневная сводка
EVERY = 30
MAX_RESTARTS = 5            # за WINDOW секунд → пауза PAUSE
WINDOW = 30 * 60
PAUSE = 60 * 60

DAEMONS = [  # (имя, скрипт, аргументы). nice 10 у всех: голос важнее.
    ("youtube_school", "core/youtube_school.py", ["--daemon"]),
    ("news_reader", "core/news_reader.py", ["--daemon"]),
    ("ai_teachers", "core/ai_teachers.py", ["--daemon"]),
    ("price_watch", "core/price_watch.py", ["--daemon"]),
    ("competitors", "core/competitors.py", ["--daemon"]),
    ("yt_channel", "core/yt_channel.py", ["--daemon"]),
    ("heartbeat", "core/heartbeat.py", ["--daemon"]),
    ("tasks_sched", "core/tasks_sched.py", ["--daemon"]),   # задачи по расписанию с действием
    ("tg_bot", "core/tg_bot.py", ["--daemon"]),             # Telegram-бот: задачи с iPhone (без токена спит)
]
NAMES = {"ютуб": "yt_channel", "канал": "yt_channel", "автопилот": "yt_channel", "страж": "heartbeat",
         "новост": "news_reader", "цен": "price_watch", "конкурент": "competitors", "школ": "youtube_school",
         "учител": "ai_teachers", "телеграм-бот": "tg_bot", "телеграм бот": "tg_bot"}


def log(*a) -> None:
    print(dt.datetime.now().strftime("%F %T"), *a, flush=True)


def hearing_check() -> None:
    """tools/wake_bench.py --quick: 6 записей с «Альтрон» и 6 без. Плохо — одно уведомление."""
    r = subprocess.run(["nice", "-n", "10", str(PY), "tools/wake_bench.py", "--quick"], cwd=ROOT,
                       capture_output=True, text=True, timeout=600)
    try:
        h = json.loads((ROOT / "cache" / "wake_health.json").read_text())
    except Exception:  # noqa: BLE001
        h = {"ok": False, "bad": [r.stderr[-200:]]}
    log(f"слух: услышал {h.get('pos', 0) - h.get('miss', 0)}/{h.get('pos', 0)}, ложных {h.get('false')}/{h.get('neg')}")
    if not h.get("ok"):
        notify(f"Слух хуже обычного: пропусков {h.get('miss')}, ложных {h.get('false')}. Не прошли: "
               + ", ".join(h.get("bad", []))[:150])


def self_improve_run() -> None:
    r = subprocess.run(["nice", "-n", "10", str(PY), "core/self_improve.py", "--night"], cwd=ROOT,
                       capture_output=True, text=True, timeout=3 * 3600)
    log("самоулучшение:", (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1][:200])


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e",
                    'display notification (item 1 of argv) with title "Альтрон" sound name "Glass"',
                    "-e", "end run", text[:240]], check=False, timeout=10)
    try:   # то же — в Telegram-бот (если подключён): хозяин может быть не у Мака
        import tg_bot
        tg_bot.push(text)
    except Exception:  # noqa: BLE001
        pass


def daemons() -> list[dict]:
    out = [{"name": n, "script": s, "args": a} for n, s, a in DAEMONS]
    try:
        for d in json.loads(EXTRA.read_text(encoding="utf-8")):
            if isinstance(d, dict) and d.get("name") and d.get("script"):
                out = [x for x in out if x["name"] != d["name"]] + [{"args": [], **d}]
    except (OSError, ValueError):
        pass
    return [d for d in out if (ROOT / d["script"]).exists()]


def procs() -> list[tuple[int, str]]:
    r = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=10)
    out = []
    for line in r.stdout.splitlines():
        pid, _, cmd = line.strip().partition(" ")
        if pid.isdigit() and "python" in cmd and int(pid) != os.getpid():
            out.append((int(pid), cmd))
    return out


def running(d: dict, ps: list[tuple[int, str]] | None = None) -> list[int]:
    """PID-ы демона: процесс python, в команде есть core/<скрипт> и его аргументы (не shell-циклы)."""
    script = d["script"].split("/")[-1]
    return [p for p, c in (ps if ps is not None else procs())
            if re.search(rf"(^|[ /]){re.escape(script)}( |$)", c) and all(a in c for a in d.get("args", []))
            and not c.lstrip().startswith(("/bin/sh", "sh ", "zsh", "bash"))]


def start(d: dict) -> int:
    logf = open(ROOT / "logs" / f"{d['name']}.log", "a")  # noqa: SIM115 — держит дочерний процесс
    p = subprocess.Popen(["nice", "-n", "10", str(PY), "-u", d["script"], *d.get("args", [])], cwd=ROOT,
                         stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    return p.pid


def load_status() -> dict:
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_status(st: dict) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATUS)


def is_off(name: str) -> bool:
    return (OFF_DIR / name).exists() or not configured(name)


def _yaml(name: str) -> dict:
    try:
        import yaml
        return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


NEEDS = {   # 03.12: демоны под чужую нишу не крутятся у нового человека — только если он сам заполнил список
    "competitors": lambda: bool(_yaml("competitors.yaml").get("channels")),
    "price_watch": lambda: bool(_yaml("price_watch.yaml").get("shops")),
}


def configured(name: str) -> bool:
    f = NEEDS.get(name)
    try:
        return f() if f else True
    except Exception:  # noqa: BLE001
        return False


def night_self_improve() -> bool:
    """Ночное самоулучшение кода — только если включено в config.yaml (self_improve_night: true)."""
    return bool(_yaml("config.yaml").get("self_improve_night", False))


def hearing_bench_ready() -> bool:
    """Стенд слуха: записи хозяина / Piper, у новичка wake_bench --quick сам берёт голоса macOS (say)."""
    return any((ROOT / "voice" / "piper").glob("ru_RU-*-medium.onnx")) or Path("/usr/bin/say").exists()   # без Piper — голоса macOS (--quick сам)


def check(st: dict) -> list[str]:
    """Один проход: поднять упавших. Возвращает имена перезапущенных."""
    now = time.time()
    ps = procs()
    started = []
    ds = st.setdefault("daemons", {})
    for d in daemons():
        s = ds.setdefault(d["name"], {"restarts": []})
        pids = running(d, ps)
        s["pids"] = pids
        if pids or is_off(d["name"]):
            s["state"] = "off" if (is_off(d["name"]) and not pids) else "ok"
            continue
        if now < s.get("paused_until", 0):
            s["state"] = "paused"
            continue
        s["restarts"] = [t for t in s.get("restarts", []) if now - t < WINDOW]
        if len(s["restarts"]) >= MAX_RESTARTS:
            s["paused_until"] = now + PAUSE
            s["state"] = "paused"
            log(f"{d['name']}: падает {MAX_RESTARTS} раз за 30 мин — пауза на час")
            notify(f"Демон {d['name']} постоянно падает — пауза на час. Лог: logs/{d['name']}.log")
            continue
        pid = start(d)
        s["restarts"].append(now)
        s["state"] = "started"
        s["last_start"] = now
        started.append(d["name"])
        log(f"{d['name']}: не работал — запустил (pid {pid})")
    st["last"] = now
    return started


# ---------- напоминания и сводка ----------
def reminders_fallback() -> list[str]:
    """Напоминания, которые голос не сказал за 60 с (спит / микрофон выключен / занят) → уведомление со звуком.
    Из списка не удаляются: голос скажет их, как только сможет («пока меня не было…»)."""
    import skills
    late = skills.fallback_due(grace=60)
    for what in late:
        log("напоминание:", what)
        notify(f"Напоминаю: {what}")
    return late


def brief_time() -> str | None:
    try:
        t = BRIEF_AT.read_text().strip()
        return t if re.fullmatch(r"\d{1,2}:\d{2}", t) else None
    except OSError:
        return None


def brief() -> str:
    parts = []
    try:
        import heartbeat
        parts.append(heartbeat.report().replace("\n", " "))
    except Exception as e:  # noqa: BLE001
        parts.append(f"страж: {e}")
    try:
        import skills
        r = skills.list_reminders()
        if not r.startswith("Напоминаний нет"):
            parts.append(r)
    except Exception:  # noqa: BLE001
        pass
    bad = [n for n, s in load_status().get("daemons", {}).items() if s.get("state") == "paused"]
    if bad:
        parts.append("На паузе: " + ", ".join(bad))
    return " ".join(parts)


def brief_due(st: dict) -> bool:
    t = brief_time()
    if not t:
        return False
    h, m = map(int, t.split(":"))
    now = dt.datetime.now()
    today = now.strftime("%F")
    if st.get("brief_day") == today or (now.hour, now.minute) < (h, m) or now.hour > h + 3:
        return False
    st["brief_day"] = today
    return True


# ---------- команды ----------
ASK = re.compile(r"(статус|состояние)\s+(демон|процесс|фон)|как(ие)?\s+(демоны|процессы)\s+(работают|живы)|"
                 r"что\s+работает\s+(в\s+)?фон", re.I)


def find_name(text: str) -> str | None:
    low = text.lower()
    for d in daemons():
        if d["name"] in low.replace(" ", "_"):
            return d["name"]
    return next((v for k, v in NAMES.items() if k in low), None)


def report() -> str:
    st = load_status()
    alive = time.time() - st.get("last", 0) < 3 * EVERY
    ps = procs()
    lines = ["Сторож: " + ("работает." if alive else "НЕ работает (запущу).")]
    for d in daemons():
        pids = running(d, ps)
        s = st.get("daemons", {}).get(d["name"], {})
        mark = "✅" if pids else ("⏸" if is_off(d["name"]) or s.get("state") == "paused" else "❌")
        extra = f", перезапусков за 30 мин: {len(s.get('restarts', []))}" if s.get("restarts") else ""
        lines.append(f"{mark} {d['name']}" + (" (выключен)" if is_off(d['name']) else "") + extra)
    if not alive:
        ensure()
    t = brief_time()
    lines.append(f"Сводка: каждый день в {t}." if t else "Ежедневная сводка выключена.")
    return "\n".join(lines)


def command(text: str) -> str | None:
    t = text.strip()
    low = t.lower()
    if re.match(r"^\s*урок\s*[:,—-]", low):   # ответ хозяина на утренний вопрос: «урок: …»
        import self_grow
        return self_grow.take_lesson(t)
    if re.search(r"(верни|откати|отмени)\w*\s+(как было|ночн\w+\s+правк\w*|самоулучшени\w*|что\s+ночью\s+починил)", low):
        import self_improve   # «верни как было» — откат ночной правки из бэкапа
        if re.search(r"ночн|самоулучш", low) or self_improve.has_applied():   # просто «верни как было» про сайт и т.п. — не наше
            return self_improve.rollback()
    if ASK.search(low):
        return report()
    m = re.search(r"(присылай|отправляй|делай|включи)\s+(утреннюю\s+|ежедневную\s+)?сводку\s+(каждый день\s+)?(в|к)\s+(\d{1,2})(?::|\.|\s)?(\d{2})?", low)
    if m:
        h, mi = int(m.group(5)), int(m.group(6) or 0)
        if h > 23 or mi > 59:
            return "Не понял время сводки."
        BRIEF_AT.parent.mkdir(parents=True, exist_ok=True)
        BRIEF_AT.write_text(f"{h:02d}:{mi:02d}")
        return f"Хорошо, каждый день в {h:02d}:{mi:02d} пришлю сводку уведомлением."
    if re.search(r"(не присылай|выключи|отключи)\s+(утреннюю\s+|ежедневную\s+)?сводку", low):
        BRIEF_AT.unlink(missing_ok=True)
        return "Ежедневную сводку выключил."
    m = re.match(r"^(перезапусти|перезагрузи|подними)\s+(демон\w*\s+)?(.+)", low)
    if m and (m.group(2) or find_name(m.group(3))) and not re.search(r"мак|компьютер|себя|чат", m.group(3)):
        name = find_name(m.group(3))
        if not name:
            return "Не нашёл такого демона. Скажите «статус демонов»."
        d = next(x for x in daemons() if x["name"] == name)
        for p in running(d):
            try:
                os.kill(p, 15)
            except OSError:
                pass
        time.sleep(1.5)
        (OFF_DIR / name).unlink(missing_ok=True)
        pid = start(d)
        return f"Перезапустил {name} (pid {pid})."
    m = re.match(r"^(выключи|останови|включи)\s+демон\w*\s+(.+)", low)
    if m:
        name = find_name(m.group(2))
        if not name:
            return "Не нашёл такого демона. Скажите «статус демонов»."
        if m.group(1) == "включи":
            (OFF_DIR / name).unlink(missing_ok=True)
            return f"Включил {name}, сторож поднимет его за 30 секунд."
        OFF_DIR.mkdir(parents=True, exist_ok=True)
        (OFF_DIR / name).write_text(dt.datetime.now().isoformat(timespec="seconds"))
        for p in running(next(x for x in daemons() if x["name"] == name)):
            try:
                os.kill(p, 15)
            except OSError:
                pass
        return f"Выключил {name}. Включить: «включи демон {name}»."
    return None


# ---------- запуск ----------
def alive() -> bool:
    try:
        os.kill(int(PID.read_text()), 0)
        return True
    except (OSError, ValueError):
        return False


def ensure() -> bool:
    """Поднять сторожа, если он не работает (вызывают heartbeat и команды). True = запускали."""
    if alive():
        return False
    start({"name": "supervisor", "script": "core/supervisor.py", "args": ["--daemon"]})
    return True


def daemon() -> None:
    if alive():
        return
    PID.parent.mkdir(parents=True, exist_ok=True)
    PID.write_text(str(os.getpid()))
    log("сторож: старт")
    while True:
        st = load_status()
        try:
            check(st)
        except Exception as e:  # noqa: BLE001
            log("check error:", e)
        try:
            reminders_fallback()
        except Exception as e:  # noqa: BLE001
            log("reminders error:", e)
        try:
            if brief_due(st):
                notify(brief())
                log("сводка отправлена")
        except Exception as e:  # noqa: BLE001
            log("brief error:", e)
        try:   # ночная уборка памяти (дубли/противоречия), в отдельном потоке — проверка демонов не ждёт
            now = dt.datetime.now()
            if (now.hour, now.minute) >= (4, 40) and now.hour < 7 and st.get("tidy_day") != now.strftime("%F"):
                st["tidy_day"] = now.strftime("%F")
                import threading
                import memory_tidy
                threading.Thread(target=lambda: log("память:", memory_tidy.tidy()), daemon=True).start()
        except Exception as e:  # noqa: BLE001
            log("tidy error:", e)
        try:   # раз в сутки (с 04:50, или как только Mac проснётся): «слышит ли меня Альтрон» — стенд из 12 записей
            now = dt.datetime.now()
            if hearing_bench_ready() and (now.hour, now.minute) >= (4, 50) and st.get("hearing_day") != now.strftime("%F"):
                st["hearing_day"] = now.strftime("%F")
                import threading
                threading.Thread(target=hearing_check, daemon=True).start()
        except Exception as e:  # noqa: BLE001
            log("hearing error:", e)
        try:   # ночное самоулучшение (core/self_improve.py): с 03:30 до 09:00, раз в сутки, отдельным процессом
            now = dt.datetime.now()
            if night_self_improve() and (now.hour, now.minute) >= (3, 30) and now.hour < 9 and st.get("si_day") != now.strftime("%F"):
                st["si_day"] = now.strftime("%F")
                import threading
                threading.Thread(target=self_improve_run, daemon=True).start()
            if (ROOT / "cache" / "self_improve_watch.json").exists() and time.time() - st.get("si_watch", 0) > 900:
                st["si_watch"] = time.time()   # 03.12: правки под наблюдением 2–6 ч — ошибок больше, чем было, → сам откат
                import threading
                threading.Thread(target=lambda: subprocess.run(
                    ["nice", "-n", "10", str(PY), "core/self_improve.py", "--watch-once"], cwd=ROOT,
                    capture_output=True, text=True, timeout=600), daemon=True).start()
            if now.hour >= 8:   # утром — короткий отчёт, что сам починил (один раз)
                import self_improve
                txt = self_improve.morning_due()
                if txt:
                    notify(txt)
                    log("самоулучшение: отчёт отправлен")
        except Exception as e:  # noqa: BLE001
            log("self_improve error:", e)
        save_status(st)
        time.sleep(EVERY)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "core"))
    if "--daemon" in sys.argv:
        daemon()
    else:
        print(report())
