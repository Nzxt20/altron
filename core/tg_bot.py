"""Telegram-бот Альтрона: задачи с iPhone, когда хозяин не у Мака.

Не путать с core/tg.py (вход от аккаунта хозяина через Telethon). Здесь — обычный бот (Bot API).

  • текст и голосовые → та же цепочка, что и чат (POST /api/send на 127.0.0.1:7777);
  • голос: Groq Whisper (voice_cloud, узбекский тоже), без сети — локальный Whisper сервера (/api/transcribe);
  • ответ + файлы/видео из ответа (готовые шортсы) приходят обратно; «да / нет» — кнопками;
  • отвечает ТОЛЬКО на chat_id из белого списка; остальным — тишина;
  • push(text, files) — любой модуль кладёт сообщение в очередь, бот доставит (без сети в момент вызова).

Токен: keys/Telegram/bot_token.txt (chmod 600). Его создаёт сам хозяин в @BotFather.
Привязка телефона: venv/bin/python core/tg_bot.py pair → код на 10 минут → в боте: /start <код>.
Запуск: core/tg_bot.py --daemon (держит supervisor). Токен в логи не пишется.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))

KEYDIR = Path(str(OWN.api_dir() / 'Telegram'))
TOKEN_FILE = KEYDIR / "bot_token.txt"
ALLOW_FILE = KEYDIR / "allowed_chat_ids.txt"
CACHE = ROOT / "cache"
STATE = CACHE / "tg_bot_state.json"
PAIR = CACHE / "tg_bot_pair.json"
OUTBOX = CACHE / "tg_outbox"
SERVER = "http://127.0.0.1:7777"
OUTBOX_TRIES = 6
MAX_UPLOAD = 49 * 1024 * 1024          # Bot API: до 50 МБ
CONFIRM = re.compile(r"«да»|делать\?|точно\?|отправить\?|удалить\?|подтверди|скажи .?да|\(да/нет\)", re.I)
PATH_RE = re.compile(r"(~?/[^\s«»\"'`<>|]+?\.(?:mp4|mov|m4v|webm|jpg|jpeg|png|gif|webp|pdf|md|txt|csv|json|"
                     r"mp3|wav|m4a|ogg|zip|docx|xlsx|pptx|srt|ass))(?=[\s,.;:!?)»\"'`]|$)", re.I)
VIDEO = {".mp4", ".mov", ".m4v", ".webm"}
PHOTO = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO = {".mp3", ".m4a", ".wav", ".ogg"}
SECRET_PARTS = {"api", "private", "config", ".ssh", "keychains", "secrets"}
RESULT_DIRS = {"reports", "videos", "shorts", "exams", "inbox"}   # #262: из папки Альтрона — только результаты
SECRET_NAME = re.compile(r"token|secret|password|passwd|api_key|\.key$|\.env|cookie|session", re.I)

_token: dict = {"v": None}


# ---------- токен, белый список, привязка ----------
def token() -> str | None:
    if _token["v"] is None:
        for f in (TOKEN_FILE, KEYDIR / "api_key.txt"):
            try:
                t = f.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if re.fullmatch(r"\d{5,}:[\w-]{30,}", t):
                if f.stat().st_mode & 0o077:
                    os.chmod(f, 0o600)
                _token["v"] = t
                break
    return _token["v"]


def hide(text: str) -> str:
    """Убрать токен из любой строки (ошибки httpx содержат URL с токеном)."""
    t = _token["v"]
    s = str(text)
    if t:
        s = s.replace(t, "<token>")
    return re.sub(r"bot\d{5,}:[\w-]{30,}", "bot<token>", s)


def allowed() -> set[int]:
    try:
        return {int(x) for x in re.findall(r"-?\d+", ALLOW_FILE.read_text(encoding="utf-8"))}
    except OSError:
        return set()


def allow(chat_id: int) -> None:
    ids = allowed() | {int(chat_id)}
    KEYDIR.mkdir(parents=True, exist_ok=True)
    ALLOW_FILE.write_text("\n".join(map(str, sorted(ids))) + "\n", encoding="utf-8")
    os.chmod(ALLOW_FILE, 0o600)


def new_pair_code() -> str:
    code = f"{secrets.randbelow(10**6):06d}"
    CACHE.mkdir(parents=True, exist_ok=True)
    PAIR.write_text(json.dumps({"h": hashlib.sha256(code.encode()).hexdigest(), "exp": time.time() + 600}))
    os.chmod(PAIR, 0o600)
    return code


def check_pair(code: str) -> bool:
    try:
        p = json.loads(PAIR.read_text())
    except (OSError, ValueError):
        return False
    if p.get("exp", 0) < time.time():
        PAIR.unlink(missing_ok=True)
        return False
    ok = secrets.compare_digest(p.get("h", ""), hashlib.sha256(code.strip().encode()).hexdigest())
    if ok:
        PAIR.unlink(missing_ok=True)
    else:                                   # #287: 5 неверных попыток — код сгорает
        p["fails"] = int(p.get("fails", 0)) + 1
        if p["fails"] >= 5:
            PAIR.unlink(missing_ok=True)
            log("tg_pair_burned")
        else:
            PAIR.write_text(json.dumps(p))
    return ok


# ---------- состояние ----------
def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_name(f"{STATE.stem}.{os.getpid()}.{threading.get_ident()}.tmp")   # #288: свой .tmp у потока
    tmp.write_text(json.dumps(st, ensure_ascii=False))
    tmp.replace(STATE)


def chat_cid(st: dict) -> str:
    """Один чат Альтрона на день (история не растёт бесконечно); /new — новый."""
    day = time.strftime("%Y%m%d")
    if not st.get("cid") or st.get("day") != day:
        st.update(cid=f"tg-{day}-{int(time.time())}", day=day)
        save_state(st)
    return st["cid"]


def log(kind: str, **kw) -> None:
    print(time.strftime("%F %T"), kind, hide(json.dumps(kw, ensure_ascii=False))[:400], flush=True)


# ---------- Bot API (в тестах подменяется) ----------
_http: dict = {"c": None}


def api(method: str, data: dict | None = None, files: dict | None = None, timeout: float = 30) -> dict:
    import httpx
    if _http["c"] is None:
        _http["c"] = httpx.Client(timeout=httpx.Timeout(60, connect=10))
    try:
        if files:
            r = _http["c"].post(f"https://api.telegram.org/bot{token()}/{method}", data=data or {}, files=files,
                                timeout=max(timeout, 300))
        else:
            r = _http["c"].post(f"https://api.telegram.org/bot{token()}/{method}", json=data or {}, timeout=timeout)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        _failed(method)
        raise RuntimeError(hide(f"{type(e).__name__}: {e}")) from None
    if not j.get("ok"):
        _failed(method)
        raise RuntimeError(hide(f"{method}: {j.get('description')}"))
    return j.get("result") or {}


def _failed(method: str) -> None:
    try:
        import tg_extra
        tg_extra.note_fail(method)
    except Exception:  # noqa: BLE001
        pass


def _thread_of(chat):
    """Тема форума (message_thread_id), в которой нас позвали (tg_extra)."""
    try:
        import tg_extra
        return tg_extra.THREAD.get(chat)
    except Exception:  # noqa: BLE001
        return None


def download(file_id: str, dest: Path) -> Path:
    import httpx
    info = api("getFile", {"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{token()}/{info['file_path']}"
    try:
        dest.write_bytes(httpx.get(url, timeout=60).content)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(hide(str(e))) from None
    return dest


# ---------- отправка ----------
YES_NO = {"inline_keyboard": [[{"text": "✅ Да", "callback_data": "yes"}, {"text": "❌ Нет", "callback_data": "no"}]]}


def send_text(chat: int, text: str, buttons: bool = False, thread=None, reply_to=None) -> None:
    text = text.strip() or "…"
    parts = []
    while len(text) > 3900:                     # режем по абзацу/строке, не посреди слова
        cut = max(text.rfind("\n\n", 0, 3900), text.rfind("\n", 0, 3900), text.rfind(" ", 0, 3900))
        cut = cut if cut > 1500 else 3900
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    parts.append(text)
    thread = thread or _thread_of(chat)
    for i, p in enumerate(parts):
        d = {"chat_id": chat, "text": p, "disable_web_page_preview": True}
        if thread:
            d["message_thread_id"] = thread
        if reply_to and i == 0:
            d["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        if buttons and i == len(parts) - 1:
            d["reply_markup"] = YES_NO
        api("sendMessage", d)


def safe_file(p: str) -> Path | None:
    """Путь из ответа → файл, который можно отправить (существует, не секрет, в домашней папке или на SSD)."""
    f = Path(os.path.expanduser(p))
    try:
        f = f.resolve()
    except OSError:
        return None
    if not f.is_file() or not (str(f).startswith(str(Path.home())) or str(f).startswith(OWN.ext_disk() or str(OWN.ROOT))):
        return None
    if {x.lower() for x in f.parts} & SECRET_PARTS or SECRET_NAME.search(f.name):
        return None
    # #262: скрытые папки (~/.claude.json, ~/.docker, ~/.config), ~/Library и служебное Альтрона — не отправляем
    if any(x.startswith(".") for x in f.parts) or "library" in {x.lower() for x in f.parts}:
        return None
    try:
        rel = f.relative_to(ROOT.resolve())
        if rel.parts[0] not in RESULT_DIRS:
            return None
    except ValueError:
        pass
    return f


def files_in(text: str) -> list[Path]:
    out: list[Path] = []
    for m in PATH_RE.finditer(text or ""):
        f = safe_file(m.group(1))
        if f and f not in out:
            out.append(f)
    return out[:5]


def send_file(chat: int, f: Path) -> None:
    size = f.stat().st_size
    if size > MAX_UPLOAD:
        send_text(chat, f"Файл большой ({size // 2**20} МБ), Telegram-бот берёт до 50 МБ. Лежит на Маке: {f}")
        return
    ext = f.suffix.lower()
    method, field = ("sendVideo", "video") if ext in VIDEO else ("sendPhoto", "photo") if ext in PHOTO and size < 10 * 2**20 \
        else ("sendAudio", "audio") if ext in AUDIO else ("sendDocument", "document")
    data = {"chat_id": str(chat), "caption": f.name[:200]}
    if _thread_of(chat):
        data["message_thread_id"] = str(_thread_of(chat))
    if method == "sendVideo":
        data["supports_streaming"] = "true"
    with f.open("rb") as fh:
        api(method, data, files={field: (f.name, fh)})


def deliver(chat: int, reply: str, thread=None, reply_to=None) -> None:
    send_text(chat, reply, buttons=bool(CONFIRM.search(reply or "")), thread=thread, reply_to=reply_to)
    if int(chat) < 0:          # #262: в группы файлы сами не уходят
        if files_in(reply):
            send_text(chat, "Файлы в группу сам не отправляю — попросите в личке.", thread=thread)
        return
    for f in files_in(reply):
        try:
            send_file(chat, f)
        except Exception as e:  # noqa: BLE001
            log("tg_file_error", file=f.name, error=str(e)[:200])
            send_text(chat, f"Не смог отправить {f.name}: {hide(str(e))[:150]}")


def push(text: str, files: list[str] | None = None) -> bool:
    """Положить сообщение хозяину в очередь (бот доставит). Без сети, можно звать из любого демона."""
    if not token() or not allowed():
        return False
    OUTBOX.mkdir(parents=True, exist_ok=True)
    f = OUTBOX / f"{time.time():.6f}-{secrets.token_hex(3)}.json"
    f.write_text(json.dumps({"text": text, "files": files or []}, ensure_ascii=False), encoding="utf-8")
    return True


def flush_outbox() -> None:
    if not OUTBOX.exists():
        return
    for f in sorted(OUTBOX.glob("*.json"))[:20]:
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            f.unlink(missing_ok=True)
            continue
        done = set(m.get("done") or [])          # #278: кому уже дошло — повторно не шлём
        try:
            for chat in allowed():
                if chat in done:
                    continue
                deliver(chat, (m.get("text") or "") + "".join(f"\n{p}" for p in m.get("files") or []))
                done.add(chat)
            f.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001 — нет сети: попробуем позже
            log("tg_outbox_error", error=str(e)[:200])
            m["done"], m["tries"] = sorted(done), int(m.get("tries", 0)) + 1
            if m["tries"] >= OUTBOX_TRIES:          # #278: застрявшее — в failed, очередь идёт дальше
                (OUTBOX / "failed").mkdir(exist_ok=True)
                f.replace(OUTBOX / "failed" / f.name)
                log("tg_outbox_failed", file=f.name)
                continue
            f.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
            if re.search(r"Connect|Timeout|Network|nodename", str(e)):
                return                              # нет сети — остальные тоже не уйдут


def _local_headers() -> dict:
    """#259: ключ локального доступа к серверу (security_ops.local_token)."""
    try:
        import security_ops
        return security_ops.local_headers()
    except Exception:  # noqa: BLE001
        return {}


# ---------- мозг и голос ----------
def ask(text: str, cid: str, on_status=None, on_delta=None, public: bool = False) -> str:
    """Та же цепочка, что и чат: POST /api/send (SSE). Ответ целиком. public — группа: без личной памяти."""
    import httpx
    out, status = "", ""
    try:
        with httpx.stream("POST", f"{SERVER}/api/send", json={"text": text, "chat_id": cid, "speak": False, "public": public},
                          headers=_local_headers(),
                          timeout=httpx.Timeout(1800, connect=5)) as r:
            if r.status_code != 200:   # nb #58: 401/500 — честно об ошибке, не «До связи.»
                return (f"Альтрон ответил ошибкой {r.status_code}"
                        + (" — нет доступа (ключ локального доступа)." if r.status_code in (401, 403) else ". Попробуй ещё раз."))
            for line in r.iter_lines():
                if not line.startswith("data: "):
                    continue
                try:
                    e = json.loads(line[6:])
                except ValueError:
                    continue
                if e.get("delta"):
                    out += e["delta"]
                    if on_delta:
                        on_delta(out)
                elif e.get("status") and e["status"] != status and on_status:
                    status = e["status"]
                    on_status(status, e.get("secs", 0))
    except httpx.ConnectError:
        return "Альтрон на Маке сейчас не отвечает (чат 127.0.0.1:7777 не запущен). Сторож поднимет его — попробуй через минуту."
    except Exception as e:  # noqa: BLE001
        return f"Ошибка связи с Альтроном: {type(e).__name__}"
    return out.strip() or "Не понял, повторите."   # nb #58: пустой ответ — не прощание


def to_audio(path: Path):
    import numpy as np
    import voice_cloud
    r = subprocess.run([voice_cloud.FFMPEG, "-nostdin", "-loglevel", "error", "-i", str(path), "-ac", "1",
                        "-ar", "16000", "-f", "s16le", "-"], capture_output=True, timeout=60)
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768


def transcribe(path: Path) -> tuple[str, str]:
    """Голосовое → (текст, язык). Как у Альтрона: Groq Whisper (узбекский — по-узбекски), без сети — Whisper на Маке."""
    import voice_asr
    import voice_cloud
    audio = to_audio(path)
    if len(audio) < 4000:
        return "", "ru"
    r = voice_cloud.stt(audio, None, prompt=voice_asr.PROMPT.get("ru", ""), timeout=15)
    if r and r["text"]:
        lang = r.get("lang") or ""
        if lang in ("uzbek", "kazakh", "uz", "kk", "tatar", "turkish") or voice_asr.KZ_CYR.search(r["text"]) \
                or voice_asr.uz_text(r["text"]):
            r2 = voice_cloud.stt(audio, "uz", prompt=voice_asr.PROMPT.get("uz", ""), timeout=15)
            if r2 and r2["text"]:
                return voice_asr.fix_words(r2["text"]), "uz"
        return voice_asr.fix_words(r["text"]), "ru" if lang in ("russian", "ru", "") else lang[:2]
    import httpx   # офлайн / лимит Groq: локальный Whisper в процессе чата (модели там уже в памяти)
    try:
        with path.open("rb") as fh:
            j = httpx.post(f"{SERVER}/api/transcribe", files={"file": (path.name, fh)}, timeout=180,
                           headers=_local_headers()).json()
        return (j.get("text") or "").strip(), j.get("lang") or "ru"
    except Exception:  # noqa: BLE001
        return "", "ru"


# ---------- обработка ----------
JOBS: "queue.Queue[tuple[int, str]]" = queue.Queue()
BOT_NAME = {"v": ""}      # @username бота (из getMe) — для упоминаний в группах
DEBOUNCE = 1.5            # склейка быстрых сообщений хозяина (сек)
VOICE_IN: dict = {}       # chat → язык: последнее было голосовым → ответим и голосом
_draft = {"ok": True}     # sendMessageDraft (живой черновик) поддерживается?


def react(chat: int, mid, emoji: str = "👀") -> None:
    if not mid:
        return
    try:
        api("setMessageReaction", {"chat_id": chat, "message_id": mid, "reaction": [{"type": "emoji", "emoji": emoji}]}, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def live_draft(chat: int):
    """Живой черновик: Bot API sendMessageDraft — текст «печатается» по мере ответа. Не умеет — молча выключаемся."""
    st = {"t": 0.0, "id": int(time.time() * 1000) % 2_000_000_000 or 1}

    def upd(text: str) -> None:
        if not _draft["ok"] or time.time() - st["t"] < 1.2 or not text.strip():
            return
        st["t"] = time.time()
        try:
            api("sendMessageDraft", {"chat_id": chat, "draft_id": st["id"], "text": text[-4000:]}, timeout=10)
        except Exception:  # noqa: BLE001
            _draft["ok"] = False
    return upd


def speak_back(chat: int, reply: str) -> None:
    """Голос на голос: короткая озвучка ответа (Edge TTS → ogg/opus → sendVoice)."""
    lg = VOICE_IN.pop(chat, None)
    if not lg:
        return
    txt = re.sub(r"```.*?```", "", reply or "", flags=re.S)
    txt = re.sub(r"(~?/\S+)|https?://\S+|[*_`#>]", "", txt).strip()[:700]
    if not txt:
        return
    try:
        import voice_cloud as V
        mp3 = V._edge_mp3(txt, V.EDGE_VOICE["uz" if lg == "uz" else "ru"], 20)
        if not mp3:
            return
        with tempfile.TemporaryDirectory(dir=CACHE) as d:
            a, o = Path(d) / "a.mp3", Path(d) / "a.ogg"
            a.write_bytes(mp3)
            subprocess.run([V.FFMPEG, "-nostdin", "-loglevel", "error", "-i", str(a), "-c:a", "libopus", "-b:a", "32k", str(o)],
                           check=True, timeout=60)
            api("sendVoice", {"chat_id": chat}, files={"voice": o.read_bytes()})
    except Exception as e:  # noqa: BLE001
        log("tg_voice_out_error", error=str(e)[:200])


def typing(chat: int, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            api("sendChatAction", {"chat_id": chat, "action": "typing"}, timeout=10)
        except Exception:  # noqa: BLE001
            pass
        stop.wait(5)


def run_job(chat: int, text: str) -> None:
    st = load_state()
    stop = threading.Event()
    threading.Thread(target=typing, args=(chat, stop), daemon=True).start()
    told = {"n": 0}

    def on_status(s: str, secs: int) -> None:   # долгие задачи: одно «⏳ …», чтобы было видно, что работает
        if told["n"] == 0 and (secs >= 6 or s != "Думаю…"):
            told["n"] = 1
            try:
                send_text(chat, f"⏳ {s}")
            except Exception:  # noqa: BLE001
                pass
    group = chat < 0   # 21.12 r3 приватность: в группе ответ видят все — свой чат, без личной памяти, без живого черновика
    try:
        if group:
            reply = ask(text, f"tgg-{-chat}-{time.strftime('%Y%m%d')}", on_status, None, public=True)
            try:
                import brain
                if brain.private_hits(reply):
                    reply = "Это личное — напишу тебе в личку."
            except Exception as e:  # noqa: BLE001
                log("private_hits_error", error=str(e)[:200])
                reply = "Это личное — напишу тебе в личку."   # не смогли проверить — не рискуем
        else:
            reply = ask(text, chat_cid(st), on_status, live_draft(chat))
    finally:
        stop.set()
    try:
        import tg_extra
        rt = tg_extra.reply_to(chat)
    except Exception:  # noqa: BLE001
        tg_extra, rt = None, None
    deliver(chat, reply, reply_to=rt)
    if tg_extra:
        tg_extra.after_reply(chat, reply)
    speak_back(chat, reply)
    log("tg_reply", chars=len(reply))


def enqueue(chat: int, text: str) -> None:
    """Задача в очередь; копия на диске (cache/tg_jobs.json) — переживёт перезапуск."""
    try:
        __import__("events").intake_note("tg", chat, text)       # 03.12 r3: запись до очереди
    except Exception:  # noqa: BLE001
        pass
    try:
        import tg_extra
        tg_extra.persist_add(chat, text)
    except Exception:  # noqa: BLE001
        pass
    JOBS.put((chat, text))


def worker() -> None:
    while True:
        chat, text = JOBS.get()
        parts = [text]
        if text not in ("да", "нет", "стоп"):             # склейка: ещё сообщения того же чата за DEBOUNCE с
            more, end = [], time.time() + DEBOUNCE
            while time.time() < end:
                try:
                    c2, t2 = JOBS.get(timeout=max(0.05, end - time.time()))
                except queue.Empty:
                    break
                if c2 == chat and t2 not in ("да", "нет", "стоп"):
                    more.append(t2)
                    end = time.time() + DEBOUNCE
                else:
                    JOBS.put((c2, t2))
                    break
            if more:
                parts += more
                text = "\n".join([text, *more])
        try:
            run_job(chat, text)
        except Exception as e:  # noqa: BLE001
            log("tg_job_error", error=str(e)[:300])
            try:
                send_text(chat, f"Ошибка: {hide(str(e))[:200]}")
            except Exception:  # noqa: BLE001
                pass
        try:
            import tg_extra
            tg_extra.persist_done(chat, parts)
        except Exception:  # noqa: BLE001
            pass


def handle_update(u: dict, run=None) -> str | None:
    """Один апдейт Telegram. Возвращает текст, ушедший Альтрону (для тестов), или None.
    run(chat, text) — куда отдать задачу (по умолчанию очередь воркера)."""
    run = run or enqueue
    try:                                   # tg_extra: правки, реакции, группы, my_chat_member, кнопки меню/действий
        import tg_extra
        done, res = tg_extra.on_update(u, run)
        if done:
            return res
    except Exception as e:  # noqa: BLE001
        log("tg_extra_error", error=str(e)[:200])
    if u.get("business_connection") or u.get("business_message"):   # Telegram Business: клиенты магазина
        import tg_business
        if u.get("business_connection"):
            tg_business.on_connection(u["business_connection"])
        else:
            tg_business.on_message(u["business_message"])
        return None
    cb = u.get("callback_query")
    if cb:
        chat = ((cb.get("message") or {}).get("chat") or {}).get("id")
        if chat not in allowed():
            return None
        if (cb.get("data") or "").startswith("bz:"):
            import tg_business
            tg_business.on_button(cb)
            return None
        if (cb.get("data") or "").startswith("fl:"):     # Альтрон-фрилансер: взять заказ / отправить клиенту
            import freelance
            freelance.on_button(cb)
            return None
        text = "да" if cb.get("data") == "yes" else "нет"
        try:
            api("answerCallbackQuery", {"callback_query_id": cb["id"], "text": text})
            api("editMessageReplyMarkup", {"chat_id": chat, "message_id": cb["message"]["message_id"],
                                           "reply_markup": {"inline_keyboard": []}})
        except Exception:  # noqa: BLE001
            pass
        run(chat, text)
        return text
    m = u.get("message") or {}
    chat = (m.get("chat") or {}).get("id")
    ctype = (m.get("chat") or {}).get("type")
    if chat is not None and ctype in ("group", "supergroup"):
        # группы: только хозяин из белого списка и только когда зовут бота (@имя, «Альтрон», ответ на сообщение бота)
        gt = (m.get("text") or m.get("caption") or "").strip()
        sender = (m.get("from") or {}).get("id")
        called = (BOT_NAME["v"] and f"@{BOT_NAME['v']}".lower() in gt.lower()) or re.match(r"^(альтрон|altron)\b", gt, re.I) \
            or ((m.get("reply_to_message") or {}).get("from") or {}).get("is_bot")
        if sender in allowed() and called and gt:
            gt = re.sub(rf"@{re.escape(BOT_NAME['v'] or 'x')}|^(альтрон|altron)[,\s]*", "", gt, flags=re.I).strip()
            log("tg_group_task", chars=len(gt))
            run(chat, gt)
            return gt
        return None
    if chat is None or ctype != "private":
        return None
    text = (m.get("text") or m.get("caption") or "").strip()
    if chat not in allowed():
        import tg_business
        if tg_business.boss_start(m):
            return None
        mm = re.fullmatch(r"/start\s+(\S+)", text)       # #287: любая попытка считается
        if mm and check_pair(mm.group(1)):
            allow(chat)
            send_text(chat, "Привязал. Теперь пиши или говори мне задачи — передам Альтрону на Маке.")
            log("tg_paired")
        else:
            log("tg_foreign", chat=chat)    # чужим — тишина
        return None
    if text.startswith("/clients") or m.get("reply_to_message"):
        import tg_business
        if tg_business.owner_text(m):
            return None
    if text in ("/start", "/help"):
        send_text(chat, "Я — Альтрон в Telegram. Пиши или шли голосовое (русский/узбекский). "
                        "Опасное — только после кнопки «Да». /new — новый разговор, /stop — стоп.")
        return None
    if text == "/new":
        st = load_state()
        st.update(cid=f"tg-{time.strftime('%Y%m%d')}-{int(time.time())}", day=time.strftime("%Y%m%d"))
        save_state(st)
        send_text(chat, "Новый разговор.")
        return None
    if text == "/stop":
        text = "стоп"
    v = m.get("voice") or m.get("audio") or m.get("video_note")
    if v:
        with tempfile.TemporaryDirectory(dir=CACHE) as d:
            try:
                heard, lang = transcribe(download(v["file_id"], Path(d) / "voice.ogg"))
            except Exception as e:  # noqa: BLE001
                log("tg_voice_error", error=str(e)[:200])
                heard, lang = "", "ru"
        if not heard:
            send_text(chat, "Не расслышал голосовое, повтори или напиши текстом.")
            return None
        send_text(chat, f"🎙 {heard}")
        text = heard
        VOICE_IN[chat] = lang
    try:
        import tg_extra
        if not v:
            text = tg_extra.owner_media(m) or text                 # фото/документ/видео/стикер
        text = tg_extra.forwarded(m, text) or text                 # пересланное → «Пересланное от …»
    except Exception as e:  # noqa: BLE001
        log("tg_extra_error", error=str(e)[:200])
    if not text:
        send_text(chat, "Пока понимаю текст, голосовые, фото, файлы и видео.")
        return None
    try:
        import tg_extra
        tg_extra.note_task(chat, m.get("message_id"))
        if tg_extra.owner_command(chat, text, m, run):             # /menu, группы, диагностика, сводки, действия над чатами
            return None
        if tg_extra.route(chat, text):                             # чат привязан к агенту sales/content
            return text
    except Exception as e:  # noqa: BLE001
        log("tg_extra_error", error=str(e)[:200])
    log("tg_task", chars=len(text))
    react(chat, m.get("message_id"))
    run(chat, text)
    return text


def daemon() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    said = False
    import supervisor   # 21.12 audit #305: метка «я жив» для сторожа
    while not token():
        supervisor.beat("tg_bot")
        if not said:
            log("tg_wait_token", hint=str(TOKEN_FILE))
            said = True
        time.sleep(60)
    wait = 10
    while True:   # 21.12 r3-bugs: без сети getMe падал → процесс умирал (traceback), сторож мог поставить бота на паузу
        try:
            me = api("getMe")
            break
        except Exception as e:  # noqa: BLE001
            log("tg_start_wait", error=str(e)[:160], retry_in=wait)
            supervisor.beat("tg_bot")
            time.sleep(wait)
            wait = min(wait * 2, 300)
    BOT_NAME["v"] = me.get("username") or ""
    log("tg_bot_up", bot=me.get("username"), allowed=len(allowed()))
    threading.Thread(target=worker, daemon=True).start()
    try:
        import tg_extra
        tg_extra.set_commands()                      # меню команд (один раз на старт)
        n = tg_extra.restore_jobs(JOBS.put)          # задачи, не доделанные до перезапуска (младше 30 мин)
        if n:
            log("tg_jobs_restored", n=n)
    except Exception as e:  # noqa: BLE001
        log("tg_extra_error", error=str(e)[:200])
    st = load_state()
    offset = st.get("offset", 0)
    while True:
        supervisor.beat("tg_bot")   # 21.12 audit #305
        try:
            import sales
            sales.tick()                 # вечерняя сводка лидов, аналитика постов, комменты Instagram, тренды
        except Exception as e:  # noqa: BLE001
            log("tg_tick_error", error=str(e)[:200])
        try:
            import tg_extra
            tg_extra.tick()              # клиенты без ответа > 2 ч — раз в сутки на чат
        except Exception as e:  # noqa: BLE001
            log("tg_tick_error", error=str(e)[:200])
        try:
            flush_outbox()
            ups = api("getUpdates", {"offset": offset, "timeout": 25,
                                     "allowed_updates": ["message", "callback_query", "business_connection", "business_message",
                                                         "edited_message", "edited_business_message", "deleted_business_messages",
                                                         "message_reaction", "my_chat_member"]}, timeout=40)
            try:
                import tg_extra
                tg_extra.note_poll()
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001 — сеть пропала: ждём
            log("tg_poll_error", error=str(e)[:200])
            time.sleep(10)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            try:
                handle_update(u)
            except Exception as e:  # noqa: BLE001
                log("tg_update_error", error=str(e)[:300])
        if ups:
            st = load_state()
            st["offset"] = offset
            save_state(st)


def selftest() -> bool:
    """Без сети: подменяем api/ask/transcribe/белый список и гоняем апдейты."""
    g = globals()
    saved = {k: g[k] for k in ("api", "ask", "transcribe", "download", "ALLOW_FILE", "PAIR", "STATE", "OUTBOX")}
    sent: list[tuple[str, dict]] = []
    tmp = Path(tempfile.mkdtemp())
    vid = Path(tempfile.mkdtemp(dir=Path.home() / "Movies" if (Path.home() / "Movies").exists() else None)) / "short.mp4"
    vid.write_bytes(b"\0" * 1024)
    try:
        g.update(ALLOW_FILE=tmp / "allow.txt", PAIR=tmp / "pair.json", STATE=tmp / "st.json", OUTBOX=tmp / "out",
                 api=lambda m, d=None, files=None, timeout=30: sent.append((m, d or {})) or {},
                 ask=lambda text, cid, on_status=None, on_delta=None: f"Готово: {vid}" if text == "сделай шортс" else "Выключить Wi-Fi? Скажи «да».",
                 transcribe=lambda p: ("salom altron", "uz"),
                 download=lambda fid, dest: dest)
        _token["v"] = "123456:" + "A" * 35
        ok = []
        ran: list = []
        run = lambda c, t: ran.append((c, t))  # noqa: E731
        msg = lambda cid, **kw: {"message": {"chat": {"id": cid, "type": "private"}, **kw}}  # noqa: E731
        ok.append(handle_update(msg(999, text="выключи вайфай"), run) is None and not sent and not ran)  # чужой: тишина
        code = new_pair_code()
        handle_update(msg(42, text="/start 000000" if code != "000000" else "/start 111111"), run)
        ok.append(allowed() == set())                                   # неверный код
        handle_update(msg(42, text=f"/start {code}"), run)
        ok.append(allowed() == {42} and oct(ALLOW_FILE.stat().st_mode)[-3:] == "600")
        sent.clear()
        ok.append(handle_update(msg(42, text="выключи вайфай"), run) == "выключи вайфай")
        run_job(42, "выключи вайфай")
        ok.append(any(m == "sendMessage" and d.get("reply_markup") == YES_NO for m, d in sent))   # кнопки да/нет
        ok.append(handle_update({"callback_query": {"id": "1", "data": "no", "message": {"message_id": 5, "chat": {"id": 42}}}}, run) == "нет")
        ok.append(handle_update({"callback_query": {"id": "2", "data": "yes", "message": {"message_id": 5, "chat": {"id": 7}}}}, run) is None)
        sent.clear()
        ok.append(handle_update(msg(42, voice={"file_id": "x"}), run) == "salom altron" and VOICE_IN.get(42) == "uz")
        VOICE_IN.pop(42, None)
        sent.clear()
        handle_update(msg(42, text="салом", message_id=9), run)
        ok.append(any(m == "setMessageReaction" for m, _ in sent))      # 👀
        g["ask"] = lambda text, cid, on_status=None, on_delta=None: (on_delta and on_delta("черновик…")) or "ok"
        sent.clear()
        run_job(42, "привет")
        ok.append(any(m == "sendMessageDraft" for m, _ in sent))        # живой черновик
        g["ask"] = lambda text, cid, on_status=None, on_delta=None: f"Готово: {vid}" if text == "сделай шортс" else "ok"
        sent.clear()
        run_job(42, "сделай шортс")
        ok.append(any(m == "sendVideo" for m, _ in sent))                  # видео из ответа уходит файлом
        ok.append(files_in(f"ключ {OWN.api_dir()}/Telegram/bot_token.txt") == [])
        ok.append("A" * 35 not in hide(f"https://api.telegram.org/bot{_token['v']}/getMe"))
        sent.clear()
        ok.append(push("напоминание: тест") and (flush_outbox() or True) and any(d.get("text") == "напоминание: тест" for _, d in sent))
        ok.append(handle_update({"message": {"chat": {"id": 42, "type": "group"}, "text": "x"}}, run) is None)
        ok.append(handle_update({"message": {"chat": {"id": -5, "type": "group"}, "from": {"id": 42}, "text": "Альтрон, привет"}}, run) == "привет"
                  and handle_update({"message": {"chat": {"id": -5, "type": "group"}, "from": {"id": 999}, "text": "Альтрон, привет"}}, run) is None)
        return all(ok)
    finally:
        g.update(saved)
        _token["v"] = None
        vid.unlink(missing_ok=True)
        vid.parent.rmdir()


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--daemon":
        daemon()
    elif arg == "pair":
        if not token():
            print(f"Нет токена. Положи его в {TOKEN_FILE} (chmod 600).")
        else:
            print(f"Код привязки (10 минут): {new_pair_code()}\nОтправь боту: /start <код>")
    elif arg == "test":
        print("OK" if selftest() else "FAIL")
    else:
        print(__doc__)
