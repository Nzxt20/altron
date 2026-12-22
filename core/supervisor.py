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
    f = ROOT / "cache" / "wake_health.json"
    t0 = time.time()
    try:
        r = subprocess.run(["nice", "-n", "10", str(PY), "tools/wake_bench.py", "--quick"], cwd=ROOT,
                           capture_output=True, text=True, timeout=600)
        rc, err = r.returncode, (r.stderr or r.stdout or "")
    except (subprocess.TimeoutExpired, OSError) as e:
        rc, err = "таймаут/ошибка", str(e)
    try:   # 21.12 #297: только результат ЭТОГО прогона; стенд упал — это «не проверен», а не «слух хуже»
        h = json.loads(f.read_text()) if f.stat().st_mtime >= t0 - 1 else None
    except (OSError, ValueError):
        h = None
    if not isinstance(h, dict):
        tail = " | ".join(err.strip().splitlines()[-3:])[-300:]
        log(f"слух: проверка не запустилась (код {rc}): {tail}")
        notify(f"Проверка слуха не запустилась (код {rc}) — слух сегодня не проверен. Подробности: logs/supervisor.log")
        return
    log(f"слух: услышал {h.get('pos', 0) - h.get('miss', 0)}/{h.get('pos', 0)}, ложных {h.get('false')}/{h.get('neg')}")
    if not h.get("ok"):
        notify(f"Слух хуже обычного: пропусков {h.get('miss')}, ложных {h.get('false')}. Не прошли: "
               + ", ".join(h.get("bad", []))[:150])


def self_improve_run() -> None:
    r = subprocess.run(["nice", "-n", "10", str(PY), "core/self_improve.py", "--night"], cwd=ROOT,
                       capture_output=True, text=True, timeout=3 * 3600)
    log("самоулучшение:", (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1][:200])


def notify(text: str) -> None:
    try:   # 21.12 r3-bugs: под нагрузкой osascript не успевал за 10 с → исключение, Telegram и остальные напоминания терялись
        subprocess.run(["osascript", "-e", "on run argv", "-e",
                        'display notification (item 1 of argv) with title "Альтрон" sound name "Glass"',
                        "-e", "end run", text[:240]], check=False, timeout=10)
    except (subprocess.TimeoutExpired, OSError) as e:
        log("уведомление не показалось:", e)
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
    try:
        r = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=10)
        lines = r.stdout.splitlines()
    except subprocess.TimeoutExpired:   # 21.12 r3-bugs: под нагрузкой ps не успевал → весь круг сторожа пропускался
        import psutil
        lines = []
        for pr in psutil.process_iter(["pid", "cmdline"]):
            try:
                lines.append(f"{pr.info['pid']} {' '.join(pr.info['cmdline'] or [])}")
            except Exception:  # noqa: BLE001 — процесс исчез
                continue
    out = []
    for line in lines:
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


LOG_MAX = 10 * 1024 * 1024


def start(d: dict) -> int:
    lf = ROOT / "logs" / f"{d['name']}.log"
    try:   # 21.12 #311: журнал демона больше 10 МБ → .1 (демон сейчас не работает, файл свободен)
        if lf.stat().st_size > LOG_MAX:
            lf.replace(lf.with_name(lf.name + ".1"))
    except OSError:
        pass
    with open(lf, "a") as logf:   # 21.12 #332: у дочернего процесса своя копия дескриптора, сторож свою закрывает
        p = subprocess.Popen(["nice", "-n", "10", str(PY), "-u", d["script"], *d.get("args", [])], cwd=ROOT,
                             stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    return p.pid


def _exists(p: int) -> bool:
    try:   # своего завершившегося потомка забираем, иначе зомби выглядит живым
        os.waitpid(p, os.WNOHANG)
    except (ChildProcessError, OSError):
        pass
    try:
        import psutil
        return psutil.Process(p).status() != psutil.STATUS_ZOMBIE
    except Exception:  # noqa: BLE001 — нет psutil / процесса нет
        try:
            os.kill(p, 0)
            return True
        except OSError:
            return False


def stop(pids: list[int], wait: float = 20.0) -> list[int]:
    """21.12 #323: TERM, ждать завершения до wait с, потом KILL. Возвращает тех, кто так и не завершился."""
    for p in pids:
        try:
            os.kill(p, 15)
        except OSError:
            pass
    end = time.time() + wait
    left = [p for p in pids if _exists(p)]
    while left and time.time() < end:
        time.sleep(0.3)
        left = [p for p in left if _exists(p)]
    for p in left:
        try:
            os.kill(p, 9)
        except OSError:
            pass
    if left:
        time.sleep(0.5)
    return [p for p in left if _exists(p)]


# 21.12 #305: метка «я жив» — демон раз в минуту трогает cache/alive/<имя>; метка старше STALE → завис, перезапуск.
# Демоны без меток проверяются, как раньше, только по наличию процесса. <имя>.busy — «занят, код не перезагружать».
ALIVE_DIR = ROOT / "cache" / "alive"
STALE = 30 * 60
RELOAD_SKIP = {"yt_channel"}   # 21.12 #329: загрузчик посреди выкладки не прерываем ради новой версии кода


def beat(name: str) -> None:
    try:
        ALIVE_DIR.mkdir(parents=True, exist_ok=True)
        (ALIVE_DIR / name).touch()
    except OSError:
        pass


def nap(name: str, secs: float) -> None:
    """21.12 #305: долгий сон демона кусками ≤60 с с меткой «я жив» (сон 30 мин без метки сторож счёл бы зависанием)."""
    end = time.time() + secs
    while True:
        beat(name)
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(60.0, left))


def _started(pids: list[int]) -> float | None:
    try:
        import psutil
        return min(psutil.Process(p).create_time() for p in pids)
    except Exception:  # noqa: BLE001
        return None


def hung(name: str, pids: list[int], now: float) -> bool:
    try:
        age = now - (ALIVE_DIR / name).stat().st_mtime
    except OSError:
        return False
    st = _started(pids)
    return age > STALE and st is not None and now - st > STALE


def stale_code(d: dict, pids: list[int], now: float) -> bool:
    """21.12 #329: скрипт демона правили после его запуска (и правка улеглась 5 мин) → перезапустить в спокойный момент."""
    if d["name"] in RELOAD_SKIP or (ALIVE_DIR / f"{d['name']}.busy").exists():
        return False
    try:
        mt = (ROOT / d["script"]).stat().st_mtime
    except OSError:
        return False
    st = _started(pids)
    return now - mt > 300 and st is not None and mt > st + 5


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


def owner_talking(minutes: int = 10) -> bool:
    """Хозяин говорил с Альтроном меньше minutes минут назад (диалог дня недавно менялся)."""
    try:
        return time.time() - (ROOT / "memory" / "dialogs" / f"{dt.date.today()}.md").stat().st_mtime < minutes * 60
    except OSError:
        return False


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
        reload = False
        if pids and not is_off(d["name"]) and hung(d["name"], pids, now):   # 21.12 #305
            log(f"{d['name']}: завис (метка «жив» старше {STALE // 60} мин) — перезапуск")
            notify(f"Демон {d['name']} завис — перезапускаю. Лог: logs/{d['name']}.log")
            pids = stop(pids)
        elif pids and not is_off(d["name"]) and stale_code(d, pids, now):   # 21.12 #329
            log(f"{d['name']}: код обновлён после запуска — перезапускаю на новую версию")
            pids = stop(pids)
            reload = not pids
        s["pids"] = pids
        if pids or is_off(d["name"]):
            s["state"] = "off" if (is_off(d["name"]) and not pids) else "ok"
            continue
        if now < s.get("paused_until", 0) and not reload:
            s["state"] = "paused"
            continue
        s["restarts"] = [t for t in s.get("restarts", []) if now - t < WINDOW]
        if len(s["restarts"]) >= MAX_RESTARTS and not reload:
            s["paused_until"] = now + PAUSE
            s["state"] = "paused"
            log(f"{d['name']}: падает {MAX_RESTARTS} раз за 30 мин — пауза на час")
            notify(f"Демон {d['name']} постоянно падает — пауза на час. Лог: logs/{d['name']}.log")
            continue
        pid = start(d)
        if not reload:   # перезапуск ради новой версии кода — не падение, в счётчик пауз не идёт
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
    return True   # 21.12 #325: день отмечает daemon() после отправки — сбой не теряет сводку за день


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
    # 21.12 opt №139: «не присылай сводку в 9» находило «присылай сводку в 9» внутри и ВКЛЮЧАЛО сводку
    m = None if re.search(r"\bне\s+(присылай|отправляй|делай|включай)", low) else re.search(r"(присылай|отправляй|делай|включи)\s+(утреннюю\s+|ежедневную\s+)?сводку\s+(каждый день\s+)?(в|к)\s+(\d{1,2})(?::|\.|\s)?(\d{2})?(?:\s*(?:час\w*\s*)?(утра|дня|вечера|ночи))?", low)
    if m:
        h, mi = int(m.group(5)), int(m.group(6) or 0)
        if m.group(7):   # nb #67: «сводку в 9 вечера» → 21:00 (было 09:00)
            from when import part_hour
            h = part_hour(h, m.group(7))
        if h > 23 or mi > 59:
            return "Не понял время сводки."
        BRIEF_AT.parent.mkdir(parents=True, exist_ok=True)
        BRIEF_AT.write_text(f"{h:02d}:{mi:02d}")
        return f"Хорошо, каждый день в {h:02d}:{mi:02d} пришлю сводку уведомлением."
    if re.search(r"(не\s+(?:присылай|отправляй|делай|включай)|выключи|отключи)\s+(?:мне\s+)?(утреннюю\s+|ежедневную\s+)?сводку", low):
        BRIEF_AT.unlink(missing_ok=True)
        return "Ежедневную сводку выключил."
    m = re.match(r"^(перезапусти|перезагрузи|подними)\s+(демон\w*\s+)?(.+)", low)
    if m and (m.group(2) or find_name(m.group(3))) and not re.search(r"мак|компьютер|себя|чат", m.group(3)):
        name = find_name(m.group(3))
        if not name:
            return "Не нашёл такого демона. Скажите «статус демонов»."
        d = next(x for x in daemons() if x["name"] == name)
        left = stop(running(d))   # 21.12 #323: ждём завершения старого (до 20 с, потом KILL) — иначе два экземпляра
        if left:
            return f"Не смог остановить {name} (pid {', '.join(map(str, left))}) — второй не запускаю."
        (OFF_DIR / name).unlink(missing_ok=True)
        if running(d):   # сторож успел поднять сам
            return f"Перезапустил {name}."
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
def pid_alive(pidfile: Path, script: str) -> bool:
    """21.12 #300: процесс из pid-файла жив И это именно наш скрипт (после перезагрузки номер мог достаться чужому)."""
    try:
        pid = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001 — не смогли проверить: считаем живым, как раньше
        return True
    return script in cmd


def own_pid(pidfile: Path) -> None:
    """Записать свой pid и убрать файл при выходе (в том числе по SIGTERM)."""
    import atexit
    import signal
    pidfile.parent.mkdir(parents=True, exist_ok=True)
    pidfile.write_text(str(os.getpid()))

    def _rm() -> None:
        try:
            if pidfile.read_text().strip() == str(os.getpid()):
                pidfile.unlink()
        except OSError:
            pass
    atexit.register(_rm)
    try:
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    except ValueError:   # не главный поток
        pass


def alive() -> bool:
    return pid_alive(PID, "supervisor.py")


def ensure() -> bool:
    """Поднять сторожа, если он не работает (вызывают heartbeat и команды). True = запускали."""
    if alive():
        return False
    start({"name": "supervisor", "script": "core/supervisor.py", "args": ["--daemon"]})
    return True


def daemon() -> None:
    if alive():
        log(f"сторож: уже работает (pid {PID.read_text().strip()}) — второй не запускаю")
        return
    own_pid(PID)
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
                st["brief_day"] = dt.datetime.now().strftime("%F")
                log("сводка отправлена")
        except Exception as e:  # noqa: BLE001
            log("brief error:", e)
        try:   # ночная уборка памяти (дубли/противоречия), в отдельном потоке — проверка демонов не ждёт
            now = dt.datetime.now()
            # 21.12 #299: без верхней границы (ночью Мак спит) — с 04:40 или как только проснётся, но не во время разговора
            if (now.hour, now.minute) >= (4, 40) and st.get("tidy_day") != now.strftime("%F") and not owner_talking():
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
        try:   # 21.12 hub: дообучение слуха (tools/asr_train.py night) — раз в сутки с 22:50 (в 23:00 берёт замок GPU раньше own_brain_r2); сам ждёт зарядку ≥90 Вт и свободный GPU
            now = dt.datetime.now()
            if _yaml("config.yaml").get("asr_train_night", True) and (now.hour, now.minute) >= (22, 50) \
                    and st.get("asr_night_day") != now.strftime("%F") and (ROOT / "cache" / "asr_train" / "index.jsonl").exists():
                st["asr_night_day"] = now.strftime("%F")
                with (ROOT / "cache" / "asr_train" / "night.out").open("a") as fh:
                    subprocess.Popen(["nice", "-n", "10", str(PY), "tools/asr_train.py", "night", "07:00"], cwd=ROOT,
                                     stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
                log("слух: ночное дообучение запущено (ждёт зарядку и GPU)")
        except Exception as e:  # noqa: BLE001
            log("asr_train error:", e)
        try:   # 22.12 учусь на каждом запросе: ночной урок своего мозга (tools/learn_night.py) — с 23:05, после слуха;
            now = dt.datetime.now()   # мало уроков — только замер; иначе ждёт зарядку и замок GPU, включает, только если не хуже
            if _yaml("config.yaml").get("learn_night", True) and (now.hour, now.minute) >= (23, 5) \
                    and st.get("learn_night_day") != now.strftime("%F"):
                st["learn_night_day"] = now.strftime("%F")
                (ROOT / "cache" / "own-brain" / "learn").mkdir(parents=True, exist_ok=True)
                with (ROOT / "cache" / "own-brain" / "learn" / "night.out").open("a") as fh:
                    subprocess.Popen(["nice", "-n", "10", str(PY), "tools/learn_night.py", "night", "07:00"], cwd=ROOT,
                                     stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
                log("свой мозг: ночной урок запущен (ждёт зарядку и GPU)")
        except Exception as e:  # noqa: BLE001
            log("learn_night error:", e)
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
