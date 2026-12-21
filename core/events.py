"""Шина событий, надёжная очередь, хуки из конфига, BOOT.md, горячая перезагрузка настроек.

События: boot, phrase, answer, agent_done, tool_error — events.emit("phrase", text=...).
Хуки: config/phrase_hooks.yaml  (событие: [фраза, фраза]) — фразы идут в A.handle.
BOOT: config/BOOT.md — строки выполняются один раз при старте: events.boot().
  Вызывать boot() должен core/listen.py (или server.py) один раз после загрузки Альтрона.
Очередь: events.enqueue(kind, payload) → memory/queue.jsonl; events.process({kind: fn}) — повторы с паузой
  растущей вдвое, после max_tries — memory/queue_dead.jsonl. Одна и та же ошибка >5 раз за 10 мин → одно
  сообщение, потом тишина 30 мин.
Команды: «какие хуки», «очередь задач событий», «перечитай настройки», «статус приёма», «что изменилось в коде».
Круг 3 (03.12): надёжный приём (wrap_handle/intake_*: фраза пишется в memory/intake.json до обработки и снимается после;
  при старте недоигранные повторяются безопасно), события phrase/answer/error/reset из altron.handle, ответы хуков
  (phrase_hooks.yaml → match:), триггеры воркфлоу по событиям, слежение за кодом (watch_code).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
CONF = ROOT / "config"
QUEUE = MEM / "queue.jsonl"
DEAD = MEM / "queue_dead.jsonl"
HOOKS = CONF / "phrase_hooks.yaml"
BOOT_MD = CONF / "BOOT.md"
BROKEN = ROOT / "cache" / "broken"
STANDARD = ("boot", "phrase", "answer", "error", "reset", "agent_done", "tool_error", "email", "payment", "code_saved", "line")
INTAKE = MEM / "intake.json"
QDONE = MEM / "queue_done.json"

_lock = threading.RLock()
_subs: dict[str, list] = {}
_hooks_cache = {"mtime": None, "data": {}}
_booted = False
_storm: dict[str, dict] = {}   # ключ ошибки → {"times": [...], "muted_until": t}


def _A():
    import altron as A
    return A


def _log(_k, **d):
    try:
        _A().log(_k, **d)
    except Exception:  # noqa: BLE001
        pass


# ---------- утилиты файлов ----------
def atomic_write(path, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_json_safe(path, default=None, broken_dir=None):
    """Читает JSON; битый файл уносит в cache/broken/ и возвращает default."""
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        bd = Path(broken_dir) if broken_dir else BROKEN
        try:
            bd.mkdir(parents=True, exist_ok=True)
            os.replace(p, bd / f"{p.name}.{int(time.time())}")
        except Exception:  # noqa: BLE001
            pass
        _log("broken_file", path=str(p), error=str(e)[:150])
        return default


def watch(path, on_change, interval: float = 2.0):
    """Опрашивает mtime файла; при изменении зовёт on_change(path). Возвращает функцию stop()."""
    p = Path(path)
    stop = threading.Event()

    def mt():
        try:
            return p.stat().st_mtime
        except OSError:
            return None
    last = [mt()]

    def loop():
        while not stop.wait(interval):
            cur = mt()
            if cur != last[0]:
                last[0] = cur
                try:
                    on_change(p)
                except Exception as e:  # noqa: BLE001
                    _log("watch_error", path=str(p), error=str(e)[:150])
    threading.Thread(target=loop, daemon=True, name="events-watch").start()
    return stop.set


# ---------- шина ----------
def on(event: str, fn) -> None:
    with _lock:
        _subs.setdefault(event, []).append(fn)


def off(event: str, fn) -> None:
    with _lock:
        if fn in _subs.get(event, []):
            _subs[event].remove(fn)


def emit(event: str, **data) -> int:
    """Вызывает подписчиков и хуки из конфига. Никогда не бросает. Возвращает число отработавших."""
    n = 0
    with _lock:
        fns = list(_subs.get(event, []))
    for fn in fns:
        try:
            fn(**data)
            n += 1
        except Exception as e:  # noqa: BLE001
            _log("event_handler_error", event=event, error=str(e)[:200])
    try:
        n += _run_hooks(event, data)
    except Exception as e:  # noqa: BLE001
        _log("event_hook_error", event=event, error=str(e)[:200])
    if not os.environ.get("ALTRON_SELFTEST"):
        try:   # триггеры воркфлоу по событию (email/payment/…): в отдельном потоке
            import workflows
            # 04.12 night: была несуществующая workflows.trigger → 84 event_wf_error
            n += workflows.fire_event(event, data)
        except Exception as e:  # noqa: BLE001
            _log("event_wf_error", event=event, error=str(e)[:200])
    return n


# ---------- хуки из конфига ----------
_match_cache: list = []


def load_hooks(force: bool = False) -> dict:
    try:
        mt = HOOKS.stat().st_mtime
    except OSError:
        _hooks_cache.update(mtime=None, data={})
        _match_cache.clear()
        return {}
    if force or mt != _hooks_cache["mtime"]:
        try:
            import yaml
            raw = yaml.safe_load(HOOKS.read_text(encoding="utf-8")) or {}
            raw = raw if isinstance(raw, dict) else {}
            _match_cache[:] = [m for m in (raw.get("match") or []) if isinstance(m, dict) and m.get("pattern")]
            d = {str(k): ([v] if isinstance(v, str) else [str(x) for x in (v or [])])
                 for k, v in raw.items() if k != "match" and isinstance(v, (str, list))}
        except Exception as e:  # noqa: BLE001
            _log("hooks_bad", error=str(e)[:150])
            d = _hooks_cache["data"]
        _hooks_cache.update(mtime=mt, data=d)
    return _hooks_cache["data"]


def hook_answer(text: str) -> str | None:
    """phrase_hooks.yaml → match: [{pattern: "^сброс$", say: "Готово"}] или {pattern, run: "другая фраза"}.
    Свой хук отвечает на команду (830). None — не совпало."""
    load_hooks()
    t = (text or "").strip()
    for m in list(_match_cache):
        try:
            if re.search(str(m["pattern"]), t, flags=re.I):
                if m.get("say"):
                    return str(m["say"])
                if m.get("run"):
                    return str(_A().handle(str(m["run"])) or "")
        except Exception as e:  # noqa: BLE001
            _log("hook_match_error", pattern=str(m.get("pattern"))[:60], error=str(e)[:100])
    return None


_in_hook = threading.local()


def _run_hooks(event: str, data: dict) -> int:
    if os.environ.get("ALTRON_SELFTEST") and not getattr(_run_hooks, "allow", False):
        return 0
    if getattr(_in_hook, "on", False):      # хук, порождающий события, не зацикливается
        return 0
    phrases = load_hooks().get(event, [])
    if not phrases:
        return 0
    _in_hook.on = True
    n = 0
    try:
        A = _A()
        for ph in phrases:
            try:
                A.handle(ph)
                n += 1
            except Exception as e:  # noqa: BLE001
                _log("hook_phrase_error", event=event, phrase=ph[:80], error=str(e)[:150])
    finally:
        _in_hook.on = False
    return n


# ---------- BOOT ----------
def boot(force: bool = False) -> list[str]:
    """Один раз за запуск: строки config/BOOT.md (пустые и # — пропуск) идут в A.handle; затем событие boot."""
    global _booted
    if _booted and not force:
        return []
    _booted = True
    done = []
    if BOOT_MD.exists() and not os.environ.get("ALTRON_SELFTEST"):
        A = _A()
        for line in BOOT_MD.read_text(encoding="utf-8").splitlines():
            line = line.strip().lstrip("-*").strip()
            if not line or line.startswith("#"):
                continue
            try:
                _skip.on = True
                A.handle(line)
                done.append(line)
            except Exception as e:  # noqa: BLE001
                _log("boot_line_error", line=line[:80], error=str(e)[:150])
            finally:
                _skip.on = False
    if not os.environ.get("ALTRON_SELFTEST"):
        for fn in (replay_intake, watch_code):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                _log("boot_part_error", part=fn.__name__, error=str(e)[:150])
    emit("boot")
    return done


# ---------- очередь ----------
def _read_q() -> list[dict]:
    if not QUEUE.exists():
        return []
    out = []
    for ln in QUEUE.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _write_q(items: list[dict]) -> None:
    atomic_write(QUEUE, "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def _done_keys() -> dict:
    d = load_json_safe(QDONE, {}) or {}
    now = time.time()
    return {k: v for k, v in d.items() if now - v < 3600}


def enqueue(kind: str, payload=None, max_tries: int = 5, key: str | None = None) -> str:
    """key — ключ идемпотентности: такая же задача уже ждёт или сделана за час → второй раз не ставится (706)."""
    with _lock:
        items = _read_q()
        if key:
            for it in items:
                if it.get("key") == key:
                    return it["id"]
            if key in _done_keys():
                return "dup:" + key
        item = {"id": f"{int(time.time()*1000)}-{len(items)}", "kind": kind, "payload": payload,
                "tries": 0, "max_tries": max_tries, "at": time.time(), "error": ""}
        if key:
            item["key"] = key
        items.append(item)
        _write_q(items)
    return item["id"]


def _mark_done(key: str) -> None:
    d = _done_keys()
    d[key] = time.time()
    d = dict(sorted(d.items(), key=lambda kv: kv[1])[-500:])
    atomic_write(QDONE, json.dumps(d))


def _storm_alert(err: str, kind: str) -> None:
    """Одна и та же ошибка >5 раз за 10 мин → одно сообщение, потом тишина 30 мин."""
    key = f"{kind}:{re.sub(r'[0-9]+', '#', err)[:80]}"
    now = time.time()
    s = _storm.setdefault(key, {"times": [], "muted_until": 0})
    s["times"] = [t for t in s["times"] if now - t < 600] + [now]
    if len(s["times"]) > 5 and now >= s["muted_until"]:
        s["muted_until"] = now + 1800
        try:
            _A().progress(f"Задача «{kind}» всё время падает: {err[:100]}. Пока не мешаю, 30 минут молчу.")
        except Exception:  # noqa: BLE001
            pass
        _log("queue_storm", kind=kind, error=err[:150])


def process(handlers: dict, now: float | None = None) -> dict:
    """Один проход по очереди. handlers: {kind: fn(payload)}. Возвращает {ok, retry, dead}."""
    now = time.time() if now is None else now
    res = {"ok": 0, "retry": 0, "dead": 0}
    with _lock:
        items = _read_q()
        keep, dead = [], []
        for it in items:
            if it.get("next_at", 0) > now:
                keep.append(it)
                continue
            fn = handlers.get(it["kind"])
            if fn is None:
                keep.append(it)
                continue
            try:
                fn(it.get("payload"))
                res["ok"] += 1
                if it.get("key"):
                    _mark_done(it["key"])
                continue
            except Exception as e:  # noqa: BLE001
                it["tries"] = it.get("tries", 0) + 1
                it["error"] = str(e)[:200]
                _storm_alert(it["error"], it["kind"])
                if it["tries"] >= it.get("max_tries", 5):
                    dead.append(it)
                    res["dead"] += 1
                else:
                    it["next_at"] = now + min(3600, 2 ** it["tries"] * 5)   # 10, 20, 40, 80 с…
                    keep.append(it)
                    res["retry"] += 1
        _write_q(keep)
        if dead:
            with open(DEAD, "a", encoding="utf-8") as f:
                for d in dead:
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
    if not os.environ.get("ALTRON_SELFTEST"):
        tick_extras()
    return res


def queue_status() -> dict:
    q = _read_q()
    dead = 0
    if DEAD.exists():
        dead = sum(1 for _ in DEAD.read_text(encoding="utf-8").splitlines())
    return {"waiting": len(q), "dead": dead}


# ---------- надёжный приём (454, 483, 577, 706) ----------
_skip = threading.local()            # внутренние вызовы (BOOT-строки, повтор) не пишутся в приём
SIDE = re.compile(r"\b(отправ|напиши|ответь|удал|сотри|перевед|оплат|купи|закаж|выложи|опубликуй|запост|созда|сдела|постав|"
                  r"перенес|скопиру|переимен|останов|выключ|включи|запусти|скача|установи|очист|заверш|убей|закро|"
                  r"перезагруз|заблокир|добавь|запиши|отмет|позвони|сохрани|загрузи|перезапусти|отмени|напомни|"
                  r"скин|пересл|переш|пошли|отпиш|переда|звон|заброн|отключ|сбрось|сброс|почист|освобод|забудь|забуд)\w*", re.I)
# 21.12 nb #128: сами (без «да») после перезапуска повторяем только явно безопасное — вопросы и справки;
# короткие подтверждения («да, давай», «ага», «делай», «yes») — без исходного вопроса бессмысленны, выбрасываем
_SAFE_REPLAY = re.compile(r"\?\s*$|^(?:альтрон\w*[,\s]+)?(?:что|как|какой|какая|какое|какие|каков\w*|сколько|когда|где|кто|"
                          r"почему|зачем|который|расскажи|объясни|подскажи)\b", re.I)
_CW = (r"(?:да|нет|ага|угу|ок|окей|ok|okay|yes|no|ха|xa|ha|делай|давай|конечно|не|надо|отмена|стоп|хорошо|ладно|"
       r"подтверждаю|выполняй|mayli|всегда|никогда|пожалуйста)")
_CONFIRM_ONLY = re.compile(rf"^{_CW}(?:\s+{_CW}){{0,3}}$", re.I)
INTAKE_TTL = 20 * 60


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()


def _ikey(text: str) -> str:
    return hashlib.sha1(_norm(text).encode("utf-8")).hexdigest()[:12]


def _iload() -> dict:
    return load_json_safe(INTAKE, {}) or {}


def _isave(d: dict) -> None:
    atomic_write(INTAKE, json.dumps(d, ensure_ascii=False))


def is_risky(text: str) -> bool:
    """Команда с побочным эффектом (отправить, удалить, создать…) — без «да» не повторяем."""
    return bool(SIDE.search(text or ""))


def intake_note(src: str, chat, text: str) -> str | None:
    """Приём записал сообщение ДО обработки (TG кладёт сюда до очереди). Никогда не бросает."""
    try:
        if not (text or "").strip() or os.environ.get("ALTRON_SELFTEST"):
            return None
        with _lock:
            d = _iload()
            rid = f"{int(time.time()*1000)}-{_ikey(text)[:4]}"
            d[rid] = {"key": _ikey(text), "text": text[:2000], "src": src, "chat": chat, "at": time.time(),
                      "started": False, "tries": 0}
            _isave(d)
        return rid
    except Exception:  # noqa: BLE001
        return None


def intake_begin(text: str, src: str = "voice") -> tuple[str | None, bool]:
    """→ (id записи, дубль?). Дубль: то же сообщение из TG уже выполняется (706)."""
    key = _ikey(text)
    with _lock:
        d = _iload()
        now = time.time()
        for rid, r in d.items():   # принять записанное intake_note
            if r["key"] == key and not r.get("started"):
                r["started"] = True
                _isave(d)
                return rid, False
        if src != "voice":
            for r in d.values():
                if r["key"] == key and r.get("started") and now - r["at"] < 30:
                    return None, True
        parts = [rid for rid, r in d.items() if not r.get("started") and r["src"] == "tg"
                 and _norm(r["text"]) and _norm(r["text"]) in _norm(text)]
        if parts:   # склеенные сообщения TG: записанное по частям принимаем по вхождению (лишние снимаем)
            for rid in parts[1:]:
                d.pop(rid, None)
            d[parts[0]]["started"] = True
            _isave(d)
            return parts[0], False
        rid = f"{int(now*1000)}-{key[:4]}"
        d[rid] = {"key": key, "text": text[:2000], "src": src, "chat": None, "at": now, "started": True, "tries": 0}
        _isave(d)
        return rid, False


def intake_ack(rid: str | None) -> None:
    if not rid:
        return
    with _lock:
        d = _iload()
        if d.pop(rid, None) is not None:
            _isave(d)


def _answered_in_dialog(text: str, at: float) -> bool:
    """Повторная проверка исходной команды: в журнале разговора после неё уже есть ответ Альтрона?"""
    try:
        import datetime as dt
        day = dt.date.fromtimestamp(at)
        f = MEM / "dialogs" / f"{day}.md"
        if not f.exists():
            return False
        blocks = [b for b in f.read_text(encoding="utf-8").split("\n\n") if b.strip()]
        want = _norm(text)
        for i, b in enumerate(blocks):
            m = re.match(r"\*\*(\d\d):(\d\d):(\d\d) ([^:]+):\*\* (.*)", b, flags=re.S)
            if m and _norm(m.group(5)) == want and i + 1 < len(blocks):
                ts = dt.datetime.combine(day, dt.time(int(m.group(1)), int(m.group(2)), int(m.group(3)))).timestamp()
                if abs(ts - at) < 120 and re.match(r"\*\*\d\d:\d\d:\d\d Альтрон:", blocks[i + 1]):
                    return True
    except Exception:  # noqa: BLE001
        pass
    return False


def replay_intake(now: float | None = None, run=None, say=None) -> dict:
    """При старте: недоигранные сообщения. Безопасные (без побочных эффектов) — повторить; с побочным эффектом —
    не выполнять сами, спросить «да»; уже отвеченные, протухшие и уже повторявшиеся — выбросить."""
    now = time.time() if now is None else now
    res = {"replayed": 0, "asked": 0, "dropped": 0}
    with _lock:
        d = _iload()
        _isave({})
    for rid, r in d.items():
        text = r.get("text", "")
        if (now - r.get("at", 0) > INTAKE_TTL or r.get("tries", 0) >= 1 or _norm(text) in ("да", "нет", "стоп", "")
                or _CONFIRM_ONLY.match(_norm(text)) or _answered_in_dialog(text, r.get("at", 0))):
            res["dropped"] += 1
            continue
        r["tries"] = r.get("tries", 0) + 1
        if is_risky(text) or not _SAFE_REPLAY.search(text.strip()):
            res["asked"] += 1
            _replay_ask(rid, r, say)
        else:
            res["replayed"] += 1
            if run:
                _replay_one(r, run, say)
            else:
                threading.Thread(target=_replay_one, args=(r, None, say), daemon=True).start()
    if any(res.values()):
        _log("intake_replay", **res)
    return res


def _tell(r: dict, msg: str, say=None) -> None:
    if say:
        say(msg)
    elif r.get("src") == "tg" and r.get("chat"):
        import tg_bot
        tg_bot.send_text(r["chat"], msg)
    else:
        _A().progress(msg)


def _replay_one(r: dict, run=None, say=None) -> None:
    try:
        _skip.on = True
        ans = (run or _A().handle)(r["text"])
        if ans:
            _tell(r, f"После перезапуска доделал: «{r['text'][:80]}». {str(ans)[:300]}", say)
    except Exception as e:  # noqa: BLE001
        _log("intake_replay_error", error=str(e)[:150])
    finally:
        _skip.on = False


def _replay_ask(rid: str, r: dict, say=None) -> None:
    text = r["text"]
    if r.get("src") == "tg":    # у чата Telegram нет общего «да» в состоянии: просто сообщаем
        _tell(r, f"Перезапустился и не успел выполнить: «{text[:100]}». Если ещё нужно — напишите ещё раз.", say)
        return
    try:
        import guard
        A = _A()
        q = guard.ask(A.STATE, f"повторить после перезапуска: «{text[:100]}»", lambda: _replay_one(r) or "Повторил.",
                      key=f"replay:{rid}", risk="medium")
        _tell(r, "Перед перезапуском не дошла команда. " + q, say)
    except Exception as e:  # noqa: BLE001
        _log("intake_ask_error", error=str(e)[:150])


_RESET = re.compile(r"^(сброс|сбрось контекст|начни сначала|забудь (наш )?разговор|новый разговор)$", re.I)


def wrap_handle(text: str, fallback, inner):
    """Вокруг A._handle (один хук в altron.handle). Приём → события phrase/reset → хук-ответ / триггер воркфлоу →
    обработка → ack → событие answer. Любая внутренняя ошибка не мешает ответу."""
    A = _A()
    st = A.STATE
    top = (st.get("_hdepth", 0) == 1 and not st.get("_routing") and not st.get("_agent")
           and not getattr(_in_hook, "on", False) and not getattr(_skip, "on", False)
           and not os.environ.get("ALTRON_SELFTEST") and (text or "").strip())
    if not top:
        return inner(text, fallback)
    rid = None
    try:
        rid, dup = intake_begin(text, st.get("_src", "voice"))
        if dup:
            _log("intake_dup", text=text[:80])
            return None
        emit("phrase", text=text)
        if _RESET.match(text.strip()):
            emit("reset", text=text)
        ans = hook_answer(text)
        if ans is None:
            import workflows
            ans = workflows.phrase_answer(text, st)
        if ans is not None:
            intake_ack(rid)
            emit("answer", text=text, answer=ans)
            return ans
    except Exception as e:  # noqa: BLE001
        _log("intake_error", error=str(e)[:150])
    try:
        r = inner(text, fallback)
    except Exception as e:
        intake_ack(rid)
        emit("error", text=text, error=str(e)[:200])
        raise
    intake_ack(rid)
    try:
        emit("answer", text=text, answer=r)
        import dialog_tools
        dialog_tools.note_answer(text, r)
        if st.get("chat_mode") and r is None:
            r = dialog_tools.autolinks(text, st)
    except Exception as e:  # noqa: BLE001
        _log("intake_after_error", error=str(e)[:150])
    return r


# ---------- слежение за кодом (531) ----------
CODE_DIR = ROOT / "core"
_code = {"snap": None, "pending": {}, "last_told": 0.0, "thread": None}


def _scan_code() -> dict:
    out = {}
    for p in CODE_DIR.glob("*.py"):
        try:
            out[p.name] = p.stat().st_mtime
        except OSError:
            pass
    return out


def _code_poll() -> list[str]:
    """Сравнивает с прошлым снимком; возвращает изменённые файлы."""
    cur = _scan_code()
    old = _code["snap"]
    _code["snap"] = cur
    if old is None:
        return []
    return sorted(n for n, m in cur.items() if old.get(n) != m)


def _code_notify(now: float | None = None, quiet: float = 20.0) -> str | None:
    """Хозяину — одно предложение, когда правки утихли на quiet секунд. Сам НЕ перезапускает."""
    now = time.time() if now is None else now
    pend = _code["pending"]
    if not pend or now - max(pend.values()) < quiet or now - _code["last_told"] < 60:
        return None
    names = sorted(pend)
    _code["pending"] = {}
    _code["last_told"] = now
    msg = ("Код обновился: " + ", ".join(names[:4]) + (f" и ещё {len(names)-4}" if len(names) > 4 else "") +
           ". Чтобы подхватить, скажите «перезапусти чат».")
    _log("code_saved", files=names[:20])
    emit("code_saved", files=names)
    try:
        _A().progress(msg)
    except Exception:  # noqa: BLE001
        pass
    return msg


def watch_code(interval: float = 5.0):
    """Один поток-сторож по core/*.py. Возвращает stop()."""
    if _code["thread"]:
        return _code["thread"]
    stop = threading.Event()
    _code["snap"] = _scan_code()

    def loop():
        while not stop.wait(interval):
            try:
                for n in _code_poll():
                    _code["pending"][n] = time.time()
                _code_notify()
            except Exception as e:  # noqa: BLE001
                _log("watch_code_error", error=str(e)[:150])
    threading.Thread(target=loop, daemon=True, name="events-code-watch").start()
    _code["thread"] = stop.set
    return stop.set


_extras_at = [0.0]


def tick_extras() -> None:
    """Из process(): триггеры воркфлоу по расписанию, слежение за логами, подсказки об автоматизации. Раз в 30 с."""
    now = time.time()
    if now - _extras_at[0] < 30:
        return
    _extras_at[0] = now
    try:
        import workflows
        workflows.tick(now)
    except Exception as e:  # noqa: BLE001
        _log("tick_extras_error", error=str(e)[:150])


# ---------- команды ----------
def command(text: str, state: dict) -> str | None:
    t = (text or "").strip().lower().rstrip(".!?")
    if re.match(r"^какие (у (меня|тебя) )?хуки$|^покажи хуки$", t):
        h = load_hooks(force=True)
        if not h:
            return "Хуков нет. Их можно описать в config/phrase_hooks.yaml."
        return "Хуки: " + "; ".join(f"{e} — {', '.join(p)}" for e, p in h.items())
    if re.match(r"^(очередь задач событий|статус очереди событий)$", t):
        s = queue_status()
        return f"В очереди ждёт {s['waiting']}, в архиве неудач {s['dead']}."
    if re.match(r"^(статус приёма|что не дошло|не дошедшие сообщения)$", t):
        d = _iload()
        return f"Не снято с приёма: {len(d)}." + (" Последнее: «" + list(d.values())[-1]["text"][:60] + "»." if d else "")
    if re.match(r"^что изменилось в коде$", t):
        return ("Правки кода ждут: " + ", ".join(sorted(_code["pending"])) + ". Скажите «перезапусти чат».") if _code["pending"] \
            else "С запуска код не менялся (или я уже сказал об этом)."
    if re.match(r"^перечитай настройки$", t):
        h = load_hooks(force=True)
        return f"Перечитал. Хуков: {sum(len(v) for v in h.values())}."
    return None


def selftest() -> bool:
    global QUEUE, DEAD, HOOKS, BOOT_MD, BROKEN
    saved = (QUEUE, DEAD, HOOKS, BOOT_MD, BROKEN, dict(_hooks_cache))
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        QUEUE, DEAD, HOOKS, BOOT_MD, BROKEN = d / "q.jsonl", d / "dead.jsonl", d / "phrase_hooks.yaml", d / "BOOT.md", d / "broken"
        subs_saved = {k: list(v) for k, v in _subs.items()}   # 04.12 night: тест не трогает боевых подписчиков
        _subs.clear()
        try:
            got = []
            on("phrase", lambda text="": got.append(text))
            on("phrase", lambda **k: 1 / 0)      # падающий обработчик не ломает шину
            assert emit("phrase", text="x") == 1 and got == ["x"]
            # очередь: падает → повтор → мёртвое письмо
            enqueue("bad", {"a": 1}, max_tries=2)
            enqueue("good", 5)
            seen = []
            h = {"bad": lambda p: 1 / 0, "good": lambda p: seen.append(p)}
            r = process(h, now=1e12)
            assert r == {"ok": 1, "retry": 1, "dead": 0} and seen == [5], r
            r = process(h, now=2e12)
            assert r["dead"] == 1 and DEAD.exists() and not _read_q()
            # шторм: одно сообщение
            sent = []
            import altron as A
            old = A.progress
            A.progress = lambda t: sent.append(t)
            try:
                _storm.clear()
                for _ in range(9):
                    _storm_alert("same err", "k")
            finally:
                A.progress = old
            assert len(sent) == 1, sent
            # хуки + горячая перезагрузка
            HOOKS.write_text("boot:\n  - как там мак\n", encoding="utf-8")
            assert load_hooks(force=True) == {"boot": ["как там мак"]}
            calls = []
            old_h = A.handle
            A.handle = lambda ph, fallback=None: calls.append(ph)
            try:
                _run_hooks.allow = True
                emit("boot")
                _run_hooks.allow = False
            finally:
                A.handle = old_h
            assert calls == ["как там мак"], calls
            # битый json → карантин
            bad = d / "x.json"
            bad.write_text("{oops", encoding="utf-8")
            assert load_json_safe(bad, {"k": 1}) == {"k": 1} and not bad.exists() and any(BROKEN.iterdir())
            atomic_write(d / "a.txt", "hi")
            assert (d / "a.txt").read_text() == "hi"
            assert command("какие хуки", {}) and command("привет", {}) is None
            assert _selftest_r3(d)
            return True
        finally:
            _run_hooks.allow = False
            QUEUE, DEAD, HOOKS, BOOT_MD, BROKEN = saved[:5]
            _hooks_cache.update(saved[5])
            _subs.clear()   # 04.12 night: тестовые (в т.ч. «1/0») — убрать, боевые — вернуть (было: «division by zero» ×69 в логе)
            _subs.update(subs_saved)


def _selftest_r3(d: Path) -> bool:
    """Приём, повтор, дедупликация, ответы хуков, слежение за кодом — во временной папке."""
    global INTAKE, QDONE, MEM, CODE_DIR
    saved = (INTAKE, QDONE, MEM, CODE_DIR, dict(_code), list(_match_cache))
    INTAKE, QDONE, MEM, CODE_DIR = d / "intake.json", d / "qdone.json", d, d / "core"
    CODE_DIR.mkdir(exist_ok=True)
    try:
        # приём: begin → ack
        rid, dup = intake_begin("какая погода")
        assert rid and not dup and len(_iload()) == 1
        intake_ack(rid)
        assert not _iload()
        # рестарт: безопасное — повторяется, опасное — спрашивает, дубль «да» и протухшее — выброшены
        told, ran = [], []
        for ph in ("какая погода", "отправь письмо Ивану", "да"):
            intake_begin(ph)
        rid_old, _ = intake_begin("старое дело")
        dd = _iload()
        dd[rid_old]["at"] = 1.0
        _isave(dd)
        import guard
        A = _A()
        st0 = dict(A.STATE)
        res = replay_intake(run=lambda t: ran.append(t) or "ответ", say=told.append)
        assert res == {"replayed": 1, "asked": 1, "dropped": 2}, res
        assert ran == ["какая погода"], ran                 # отправка письма НЕ выполнена
        assert any("отправь письмо" in x for x in told) and not _iload()
        A.STATE.clear(); A.STATE.update(st0)
        # заметка TG принимается тем же handle (без двойной записи); дубль из TG гасится
        intake_note("tg", 5, "привет мир")
        r1, d1 = intake_begin("привет мир", "tg")
        assert not d1 and len(_iload()) == 1 and _iload()[r1]["started"]
        assert intake_begin("привет мир", "tg")[1] is True
        intake_ack(r1)
        # идемпотентность очереди
        a = enqueue("k", 1, key="x1")
        assert enqueue("k", 1, key="x1") == a
        process({"k": lambda p: None}, now=1e12)
        assert enqueue("k", 1, key="x1").startswith("dup:")
        # хук отвечает на команду
        HOOKS.write_text('match:\n  - {pattern: "^сброс$", say: "Сбросил."}\nboot: [a]\n', encoding="utf-8")
        load_hooks(force=True)
        assert hook_answer("сброс") == "Сбросил." and hook_answer("привет") is None and load_hooks() == {"boot": ["a"]}
        # код: правка → одно предложение после тишины, без авто-перезапуска
        f = CODE_DIR / "m.py"
        f.write_text("x=1")
        _code.update(snap=_scan_code(), pending={}, last_told=0.0)
        time.sleep(0.01)
        f.write_text("x=2")
        os.utime(f, (time.time() + 5, time.time() + 5))
        assert _code_poll() == ["m.py"]
        _code["pending"]["m.py"] = 100.0
        old = _A().progress
        said = []
        _A().progress = said.append
        try:
            assert _code_notify(now=105.0) is None            # правки ещё идут
            msg = _code_notify(now=130.0)
        finally:
            _A().progress = old
        assert msg and "перезапусти чат" in msg and said and _code_notify(now=140.0) is None
        assert command("статус приёма", {}) and is_risky("удали файл") and not is_risky("какая погода")
        return True
    finally:
        INTAKE, QDONE, MEM, CODE_DIR = saved[:4]
        _code.clear()
        _code.update(saved[4])
        _match_cache[:] = saved[5]


if __name__ == "__main__":
    print(selftest())
