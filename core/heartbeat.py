"""Тихий страж (heartbeat, как у Jarvis/OpenClaw): раз в 30 минут сам проверяет важное
и сообщает уведомлением ТОЛЬКО если что-то случилось. Вслух не говорит (хозяин просил
говорить только когда к нему обращаются). Одно и то же не повторяет 6 часов.

Команда: «что важного» / «проверь всё» / «как дела у системы» → отчёт сейчас.
Запуск фоном: core/heartbeat.py --daemon (его держит core/supervisor.py, список DAEMONS).
"""
from __future__ import annotations
import no_launch  # noqa: F401,E402 — 02.12: фон/самотест не открывает Календарь, Почту, Музыку, Контакты

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
STATE_F = ROOT / "memory" / "heartbeat.json"
PID = ROOT / "cache" / "heartbeat.pid"
EVERY = 30 * 60
REPEAT = 6 * 3600
ASK = re.compile(r"^(альтрон[, ]*)?(что важного|что случилось|проверь вс[её]|как дела у системы|статус системы|"
                 r"всё ли в порядке|все ли в порядке|chto vajnogo|proverь vs|nima gap|tizim holati)", re.I)


def load() -> dict:
    try:
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save(st: dict) -> None:
    STATE_F.parent.mkdir(parents=True, exist_ok=True)
    STATE_F.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _gb(path: str) -> float | None:
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return None   # 21.12 #321: диск недоступен — это не «места полно»


def _alive(pidfile: Path, script: str = "") -> bool:
    """Жив ли процесс из pid-файла; со script — ещё и что это именно он (21.12 #300: номер мог достаться чужому)."""
    try:
        pid = int(pidfile.read_text().strip())
        if pid == os.getpid():
            return False
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    if not script:
        return True
    try:
        return script in subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return True


def _local_hdr() -> dict:
    try:   # 21.12 audit #259: ключ локального доступа к серверу чата (пока сервер его не требует)
        import security_ops
        return security_ops.local_headers()
    except Exception:  # noqa: BLE001
        return {}


def checks() -> list[tuple[str, str, bool]]:
    """(ключ, текст, важно ли). Важное уходит уведомлением; остальное — только в отчёт по просьбе."""
    out: list[tuple[str, str, bool]] = []
    # демоны: сторож жив? кто на паузе из-за падений?
    try:
        import supervisor
        if supervisor.ensure():
            out.append(("sup_down", "Сторож демонов не работал — запустил заново.", False))
        for n, s in supervisor.load_status().get("daemons", {}).items():
            if s.get("state") == "paused":
                out.append((f"paused_{n}", f"Демон {n} постоянно падает (пауза), лог logs/{n}.log.", True))
    except Exception as e:  # noqa: BLE001
        out.append(("sup_err", f"сторож: {e}", False))
    try:   # 21.12 аудит #368: цены/конкуренты/заказы простаивали сутками незаметно
        import bg_health
        for x in bg_health.idle():
            out.append(("idle:" + x.split(" не работает")[0], x[:1].upper() + x[1:] + ".", True))
    except Exception:  # noqa: BLE001
        pass
    # диски
    for path, name, low in (("/", "диске Mac", 15),) + ((OWN.ext_disk(), "внешнем диске", 20),) * bool(OWN.ext_disk()):
        free = _gb(path)
        if free is None:
            out.append((f"disk_na:{path}", f"Не могу прочитать {name} ({path}) — отключён или недоступен.", True))
        elif free < low:
            out.append((f"disk:{path}", f"На {name} осталось {free:.0f} ГБ.", True))
    # батарея
    try:
        import psutil
        b = psutil.sensors_battery()
        if b and not b.power_plugged and b.percent <= 15:
            out.append(("battery", f"Батарея {b.percent:.0f}% — поставь на зарядку.", True))
    except Exception:  # noqa: BLE001
        pass
    # автовыкладка YouTube
    ap = ROOT / "memory" / "youtube" / "autopost.json"
    if ap.exists():
        try:
            st = json.loads(ap.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            st = {}
        on = (st.get("approved_until") or 0) > time.time()
        alive = _alive(ROOT / "cache" / "yt_autopost.pid", "yt_autopost") or bool(
            subprocess.run(["pgrep", "-f", "yt_autopost.py --worker"], capture_output=True).stdout)
        if on and not alive:
            out.append(("autopost_dead", "Автовыкладка YouTube включена, но не работает. Скажи «статус выкладки».", True))
        posted = st.get("posted") or []
        today = dt.date.today().isoformat()
        n = sum(1 for p in posted if str(p.get("at", "")).startswith(today))
        if n:
            out.append(("autopost_today", f"Сегодня в очередь YouTube ушло шортсов: {n}.", False))
        log = ROOT / "logs" / "yt_autopost.log"
        # 21.12 r3-bugs: ошибку из журнала показываем, только если выкладка включена и журнал свежий (<1 сут);
        # раньше 429 от 02.12 напоминался каждые 4 ч до 21.12, хотя выкладка давно выключена.
        if on and log.exists() and time.time() - log.stat().st_mtime < 86400:
            tail = log.read_text(encoding="utf-8", errors="ignore")[-6000:].splitlines()
            ok_at = max((i for i, x in enumerate(tail) if re.search(r"загружено|uploaded", x)), default=-1)
            errs = [x for x in tail[ok_at + 1:] if re.search(r"ошибк|error|traceback|не удалось|failed", x, re.I)]   # после удачной выкладки старые ошибки не в счёт
            if errs:
                last = errs[-1].strip()[:160]
                out.append((f"autopost_err:{last[:60]}", f"Автовыкладка: {last}", True))
    # ошибки чата/мозга за последние 30 минут
    jl = ROOT / "logs" / f"{dt.date.today():%Y-%m-%d}.jsonl"
    if jl.exists():
        since = time.time() - EVERY
        bad = 0
        try:
            for line in jl.read_text(encoding="utf-8", errors="ignore").splitlines()[-3000:]:
                if '"test"' in line:   # 21.12 #298: записи самопроверок — не настоящие сбои (ложная тревога «кончились лимиты»)
                    continue
                # настоящие виды: llm_error и итоговый провал голосового ответа (не каждая модель гонки), «Мозг недоступен»
                if ('"kind": "llm_error"' in line or ('"kind": "voice_llm_error"' in line and '"model": "fallback"' in line)
                        or "Мозг недоступен" in line):
                    try:
                        t = json.loads(line).get("t") or json.loads(line).get("ts")
                        ts = float(t) if isinstance(t, (int, float)) else dt.datetime.fromisoformat(str(t)).timestamp()
                    except Exception:  # noqa: BLE001
                        ts = time.time()
                    bad += ts >= since
        except OSError:
            pass
        if bad >= 3:
            out.append(("brain_errors", f"За полчаса {__import__('ru_plural').pl(bad, 'ошибка', 'ошибки', 'ошибок')} мозга в чате — возможно, кончились лимиты.", True))
    # чат-сервер
    try:
        import httpx
        httpx.get("http://127.0.0.1:7777/api/status", timeout=5, headers=_local_hdr())   # 21.12 audit #259
    except Exception:  # noqa: BLE001
        out.append(("server_down", "Окно чата не отвечает (сторож перезапустит само).", False))
    return out


def notify(text: str) -> None:
    try:   # 21.12 #320: зависший osascript не должен останавливать стража
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                        "-e", "end run", text], check=False, timeout=10)
    except (subprocess.TimeoutExpired, OSError) as e:
        print("уведомление не показалось:", e, flush=True)


def tick() -> list[str]:
    """Одна проверка: новые важные события → уведомление. Возвращает отправленное."""
    st = load()
    seen: dict = st.get("seen", {})
    now = time.time()
    sent = []
    for key, text, important in checks():
        if important and now - seen.get(key, 0) > REPEAT:
            seen[key] = now
            sent.append(text)
    try:   # 02.12 jarvis-core: очередь событий, ночная работа, цели, проактивные проверки почты/календаря (jx.tick)
        import jx
        for s in jx.tick():
            k = "jx:" + s[:60]
            if now - seen.get(k, 0) > REPEAT:
                seen[k] = now
                sent.append(s)
    except Exception:  # noqa: BLE001
        pass
    if sent:
        notify(" ".join(sent)[:240])
    st["seen"] = {k: v for k, v in seen.items() if now - v < 3 * 86400}
    st["last"] = dt.datetime.now().isoformat(timespec="seconds")
    st["alerts"] = (st.get("alerts", []) + [{"t": st["last"], "text": s} for s in sent])[-50:]
    save(st)
    return sent


# ---------- LLM-heartbeat по чек-листу HEARTBEAT.md (OpenClaw, moltis) ----------
CHECKLIST = ROOT / "memory" / "HEARTBEAT.md"
LLM_EVERY = 2 * 3600          # не чаще раза в 2 часа (экономим бесплатный пул)
ACTIVE = (9, 22)              # тихие часы: вне 9:00–22:00 молчим
BUSY_MIN = 10                 # хозяин говорил с Альтроном < 10 мин назад — не мешаем
DEFAULT_CHECKLIST = """# Чек-лист тихого стража (правь свободно)
Раз в пару часов посмотри на данные ниже и реши, стоит ли сказать хозяину ОДНУ полезную вещь.
- Долгая цель без движения 3+ дня → предложи маленький следующий шаг.
- Нарушенная договорённость или пропущенное напоминание → скажи честно.
- Важная проблема системы (диск, батарея, демон упал) → коротко.
- Ты задал вопрос, а хозяин не ответил → мягко напомни вопрос одной фразой.
- Просроченное обещание хозяина кому-то → напомни.
- Иначе молчи: ответь ровно NO_REPLY.
"""


LOCAL_MODELS = ("qwen3:1.7b", "qwen3:4b", "gemma3:4b", "llama3.2:3b", "qwen2.5:3b")


def _local(msgs: list[dict]) -> str:
    """Сначала бесплатная локальная маленькая модель Ollama (если есть), потом облачный пул."""
    try:
        import httpx
        tags = [m["name"] for m in httpx.get("http://127.0.0.1:11434/api/tags", timeout=3).json().get("models", [])]
        model = next((m for m in LOCAL_MODELS if m in tags), None)
        if not model:
            return ""
        r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=90, json={"model": model, "messages": msgs, "stream": False,
                                                                           "think": False, "options": {"num_predict": 120, "temperature": 0.2}})
        return r.json().get("message", {}).get("content", "")
    except Exception:  # noqa: BLE001
        return ""


def pause_summary() -> str | None:
    """Сводка дня после паузы: хозяин отошёл >2 ч, а сегодня было 10+ реплик с прошлой сводки → итог «на сейчас»."""
    p = ROOT / "memory" / "dialogs" / f"{dt.date.today()}.md"
    if not p.exists() or idle_seconds() < 7200:
        return None
    st = load()
    n = p.read_text(encoding="utf-8").count("\n**")
    if n - st.get("pause_n", 0) < 10 or time.time() - p.stat().st_mtime < 7200:
        return None
    st["pause_n"] = n
    save(st)
    try:
        import memory_tidy
        f = memory_tidy.DAYS / f"{dt.date.today()}.txt"
        f.unlink(missing_ok=True)   # частичный итог дня пересчитывается
        return memory_tidy.day_summary(str(dt.date.today()))[:200]
    except Exception:  # noqa: BLE001
        return None


def _owner_busy() -> bool:
    p = ROOT / "memory" / "dialogs" / f"{dt.date.today()}.md"
    try:
        return time.time() - p.stat().st_mtime < BUSY_MIN * 60
    except OSError:
        return False


def idle_seconds() -> float:
    """Сколько секунд хозяин не трогал клавиатуру/мышь (HIDIdleTime) — «отошёл»."""
    try:
        out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'"HIDIdleTime" = (\d+)', out)
        return int(m.group(1)) / 1e9 if m else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def unanswered_question(min_minutes: int = 20, max_hours: int = 6) -> str | None:
    """Альтрон задал вопрос, а хозяин так и не ответил (таймер ожидания)."""
    p = ROOT / "memory" / "dialogs" / f"{dt.date.today()}.md"
    try:
        txt = p.read_text(encoding="utf-8")
        age = time.time() - p.stat().st_mtime
    except OSError:
        return None
    last = list(re.finditer(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", txt, flags=re.S))[-1:]
    if not last or not min_minutes * 60 < age < max_hours * 3600:
        return None
    who, said = last[0].group(1), last[0].group(2).strip()
    if who == "Альтрон" and said.rstrip().endswith("?") and len(said) < 400:
        return said[-200:]
    return None


def llm_context() -> str:
    parts = []
    q = unanswered_question()
    if q:
        parts.append("Ты задал хозяину вопрос и он не ответил:\n" + q)
    try:
        import entities
        od = entities.overdue()
        if od:
            parts.append("Просроченные обещания хозяина:\n" + "\n".join(od[:5]))
    except Exception:  # noqa: BLE001
        pass
    try:
        import goals
        st = goals.stale()
        gb = goals.brief(4)
        if gb:
            parts.append("Цели:\n" + gb + (f"\nБез движения {goals.STALE_DAYS}+ дня: " + ", ".join(r["title"] for r in st) if st else ""))
    except Exception:  # noqa: BLE001
        pass
    try:
        import promises
        d = promises.digest()
        if d:
            parts.append("Договорённости:\n" + d[:900])
    except Exception:  # noqa: BLE001
        pass
    # 21.12 #319: то, о чём tick() уже уведомил (за последние 6 ч), модели не даём — иначе та же проблема
    # приходит вторым уведомлением другими словами через несколько секунд
    seen = load().get("seen", {})
    now = time.time()
    imp = [t for k, t, i in checks() if i and now - seen.get(k, 0) > REPEAT]
    if imp:
        parts.append("Система:\n" + "\n".join(imp))
    return "\n\n".join(parts)


ORDER = re.compile(r"^(мягко\s+|коротко\s+|честно\s+)?(напомни|предложи|скажи|сообщи)(\s+(хозяину|ему|хозяину|вопрос\w*|"
                   r"(о|про)\s+\w+|маленький следующий шаг|одной фразой)){0,3}\s*:\s*", re.I)


def clean_reply(out: str) -> str:
    """21.12 #318: модель иногда повторяет строку чек-листа («Мягко напомни вопрос: "…"») — указание отрезаем,
    оставляем саму фразу хозяину; одно указание без фразы или дословная строка чек-листа → пусто (молчим)."""
    out = re.sub(r"\s+", " ", out or "").strip(" \"«»")
    m = ORDER.match(out)
    if m:
        out = out[m.end():].strip(" \"«»")
    try:
        lines = (CHECKLIST.read_text(encoding="utf-8") if CHECKLIST.exists() else DEFAULT_CHECKLIST).lower()
    except OSError:
        lines = DEFAULT_CHECKLIST.lower()
    if out and out.lower()[:40] in lines:
        return ""
    return out


def llm_tick(force: bool = False) -> str | None:
    """Мозг смотрит чек-лист и данные; NO_REPLY — молчим. Только пул open_brain «notes», не Groq."""
    st = load()
    now = time.time()
    h = dt.datetime.now().hour
    if not force and (now - st.get("llm_at", 0) < LLM_EVERY or not ACTIVE[0] <= h < ACTIVE[1] or _owner_busy()
                      or idle_seconds() > 1800):   # хозяин отошёл больше чем на 30 мин — подождём его
        return None
    st["llm_at"] = now
    save(st)
    if not CHECKLIST.exists():
        CHECKLIST.parent.mkdir(parents=True, exist_ok=True)
        CHECKLIST.write_text(DEFAULT_CHECKLIST, encoding="utf-8")
    ctx = llm_context()
    if not ctx:
        return None
    try:
        import open_brain
        msgs = [{"role": "system", "content": CHECKLIST.read_text(encoding="utf-8")[:3000] +
                 "\nОтвет: одна короткая фраза хозяину по-русски (до 160 символов) или ровно NO_REPLY."},
                {"role": "user", "content": f"Сейчас {dt.datetime.now():%d.%m %H:%M}.\n{ctx}\n/no_think"}]
        out = _local(msgs) or open_brain.chat("notes", msgs, max_tokens=120, temperature=0.2, timeout=60)[0]
    except Exception:  # noqa: BLE001 — пул занят: молчим
        return None
    out = clean_reply(out)
    if not out or "NO_REPLY" in out.upper() or out.upper() in ("OK", "ОК", "HEARTBEAT_OK") or len(out) < 8:
        return None
    seen = st.get("llm_seen", {})
    key = re.sub(r"\W+", "", out.lower())[:60]
    if now - seen.get(key, 0) < REPEAT:
        return None
    seen[key] = now
    st = load()
    st["llm_seen"] = {k: v for k, v in seen.items() if now - v < 3 * 86400}
    st["alerts"] = (st.get("alerts", []) + [{"t": dt.datetime.now().isoformat(timespec="seconds"), "text": out}])[-50:]
    save(st)
    notify(out[:240])   # только уведомлением — вслух не говорим без обращения
    return out


def report() -> str:
    items = checks()
    imp = [t for _, t, i in items if i]
    info = [t for _, t, i in items if not i]
    lines = (["Важное:"] + [f"• {t}" for t in imp]) if imp else ["Всё в порядке: диски, батарея, выкладка и мозг без проблем."]
    lines += [f"• {t}" for t in info]
    return "\n".join(lines)


def command(text: str) -> str | None:
    return report() if ASK.search(text.strip()) else None


def daemon() -> None:
    if _alive(PID, "heartbeat.py"):   # 21.12 #300: чужой процесс с тем же номером не мешает запуску
        print(dt.datetime.now().strftime("%F %T"), "страж уже работает — второй не запускаю", flush=True)
        return
    import supervisor
    supervisor.own_pid(PID)   # pid-файл удаляется при выходе
    supervisor.beat("heartbeat")
    time.sleep(120)   # дать системе подняться после запуска
    last_full = 0.0
    try:   # входящие webhook-алерты (только если в config.yaml есть alerts_token)
        import alerts
        print(alerts.start_server(), flush=True)
    except Exception as e:  # noqa: BLE001
        print("alerts server:", e, flush=True)
    while True:
        supervisor.beat("heartbeat")   # 21.12 #305: метка «я жив» для сторожа
        try:   # лента экрана (если хозяин включил) — раз в 5 минут, отдельного демона нет
            import life_log
            life_log.tick()
        except Exception as e:  # noqa: BLE001
            print("life_log error:", e, flush=True)
        try:   # 03.12: напоминания «когда окажусь в другой сети (дома)»
            import wifi_remind
            wifi_remind.tick()
        except Exception as e:  # noqa: BLE001
            print("wifi_remind error:", e, flush=True)
        if time.time() - last_full < EVERY:
            time.sleep(60)
            continue
        last_full = time.time()
        for name, fn in (("alerts", lambda: __import__("alerts").evaluate()), ("mail", lambda: __import__("mail_index").refresh(40)),
                         ("docs", lambda: __import__("docs_rag").refresh(50)), ("vault", lambda: __import__("vault").import_notes()),
                         ("alarm", lambda: __import__("owner_reach").tick()), ("pause", pause_summary),
                         ("standup", lambda: (lambda q: q and notify(q))(__import__("standup").evening_prompt()))):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                print(f"{name} error:", e, flush=True)
        try:
            sent = tick()
            if sent:
                print(dt.datetime.now().strftime("%F %T"), "→", " | ".join(sent), flush=True)   # 21.12 #322: с датой
            said = llm_tick()
            if said:
                print(dt.datetime.now().strftime("%F %T"), "LLM →", said, flush=True)
        except Exception as e:  # noqa: BLE001
            print("heartbeat error:", e, flush=True)
        time.sleep(60)


if __name__ == "__main__":
    if "--daemon" in sys.argv:
        daemon()
    else:
        print(report())
