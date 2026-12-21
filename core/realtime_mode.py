"""Быстрый разговор (21.12): голос в голос через OpenAI Realtime API, с перебиванием.

Включается голосом («Альтрон, быстрый режим» / «обычный режим») или пунктом в меню пилюли — флаг
cache/realtime.flag. По умолчанию выключен. Пока режим включён, слух (listen.py) отдаёт микрофон сюда:
кадры 16 кГц → 24 кГц pcm16 → websocket; ответ 24 кГц → 22 050 Гц → эхоподавление (VO.AEC) или колонка.
Команды Мака, отправки и память — инструмент `altron` → обычный altron._handle. Отправки и опасное — только
после «да» хозяина (проверяется по расшифровке его речи, а не по словам модели).
Защита: ≤ realtime.max_session_min минут за сеанс, дневной лимит realtime.daily_usd, нет сети — обычный режим.
Ключ config/openai.key не печатается и не пишется в журналы. Аналог на Gemini — voice_live.py («живой режим»).

CLI: --test (без сети, заглушки) · --live WAV[@сек]… (реальный API, без колонок и без отправок: задержка,
перебивание, переход в инструменты) · --cost (цена минуты).
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import json
import re
import socket
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FLAG = ROOT / "cache" / "realtime.flag"
USAGE = ROOT / "cache" / "realtime_usage.json"
KEY_F = ROOT / "config" / "openai.key"
URL = "wss://api.openai.com/v1/realtime?model="
IN_SR = OUT_SR = 24000
EST_MIN = 0.05            # $/мин до первых замеров (gpt-realtime-1.5: аудио $32/$64 за 1M, 10 ток/с вход, 20 ток/с выход)
# $ за 1M токенов: text_in, text_cached, text_out, audio_in, audio_cached, audio_out (developers.openai.com, 21.12.2026)
PRICES = {
    "gpt-realtime-1.5": (4, 0.4, 16, 32, 0.4, 64),
    "gpt-realtime": (4, 0.4, 16, 32, 0.4, 64),
    "gpt-realtime-mini": (0.6, 0.06, 2.4, 10, 0.3, 20),
}
ON_RE = re.compile(r"^(?:включи\s+|давай\s+|перейди\s+в\s+)?(?:быстр\w+\s+(?:режим|разговор)|режим\s+быстр\w+(?:\s+разговора)?)"
                   r"(?:\s+включи)?$", re.I)
OFF_RE = re.compile(r"(?:^|\b)(?:обычн\w+\s+режим|выключи\s+быстр\w+\s+(?:режим|разговор)|выйди\s+из\s+быстр\w+\s+режима"
                    r"|oddiy\s+rejim)\b", re.I)
RISKY = re.compile(r"отправ|напиш|скин|перешл|позвон|набери|удали|сотри|очист|забуд|оплат|купи|закаж|переведи\s+\d|"
                   r"выключи\s+(?:мак|компьютер)|перезагруз|выйди\s+из\s+систем|опубликуй|загрузи\s+на\s+ютуб|"
                   r"yubor|o'chir|sotib", re.I)
YES = re.compile(r"^(?:да|ага|угу|давай|конечно|верно|подтверждаю|отправляй|делай|ha|xa|mayli|yes)\b", re.I)
PRIVATE = re.compile(r"\d{5,}|парол|карт[аыу]|паспорт|адрес|телефон|здоров|болез|диагноз|лекарств|банк|долг|зарплат|"
                     r"кредит|@|пин-?код", re.I)
STATE: dict = {"running": False, "last_user": "", "last_user_t": 0.0}


# ---------- режим и деньги ----------
def cfg_of(cfg: dict | None) -> dict:
    d = {"model": "gpt-realtime-1.5", "voice": "cedar", "max_session_min": 15, "daily_usd": 2.0,
         "transcribe": "gpt-4o-mini-transcribe", "eagerness": "high"}
    d.update((cfg or {}).get("realtime") or {})
    return d


def wanted() -> bool:
    return FLAG.exists()


def set_on(on: bool, why: str = "") -> None:
    FLAG.parent.mkdir(parents=True, exist_ok=True)
    if on:
        FLAG.write_text(f"{time.time():.0f} {why}", encoding="utf-8")
    else:
        FLAG.unlink(missing_ok=True)


def command(text: str) -> str:
    """Голосом: «быстрый режим» → on, «обычный режим» → off, иначе ""."""
    t = " ".join(re.sub(r"[«»\"]", "", text or "").lower().split()).strip(" .!?")
    t = re.sub(r"^(?:альтрон|altron)[,\s]+", "", t).strip(" .!?,")
    if ON_RE.match(t):
        return "on"
    if OFF_RE.search(t) and len(t.split()) <= 5:
        return "off"
    return ""


def usage() -> dict:
    try:
        u = json.loads(USAGE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        u = {}
    today = dt.date.today().isoformat()
    if u.get("day") != today:
        u.update(day=today, usd=0.0, secs=0.0)
    u.setdefault("all_usd", 0.0)
    u.setdefault("all_secs", 0.0)
    return u


def _save_usage(u: dict) -> None:
    try:
        tmp = USAGE.with_suffix(".tmp")
        tmp.write_text(json.dumps(u, ensure_ascii=False), encoding="utf-8")
        tmp.replace(USAGE)
    except OSError:
        pass


def per_min(u: dict | None = None) -> float:
    u = u or usage()
    if u.get("all_secs", 0) >= 60 and u.get("all_usd", 0) > 0:
        return u["all_usd"] / (u["all_secs"] / 60)
    return EST_MIN


def menu_title() -> str:
    u = usage()
    rate = f"≈${per_min(u):.2f}/мин".replace(".", ",")
    today = f"сегодня ${u['usd']:.2f}".replace(".", ",")
    return ("✓ " if wanted() else "") + f"Быстрый разговор ({rate}, {today})"


def cost(model: str, usage_ev: dict) -> float:
    """Цена одного response.done по его usage."""
    p = PRICES.get(model) or PRICES["gpt-realtime-1.5"]
    i, o = usage_ev.get("input_token_details") or {}, usage_ev.get("output_token_details") or {}
    cd = i.get("cached_tokens_details") or {}
    c_t, c_a = cd.get("text_tokens", 0), cd.get("audio_tokens", 0)
    t_in = max(0, i.get("text_tokens", 0) - c_t)
    a_in = max(0, i.get("audio_tokens", 0) - c_a)
    return (t_in * p[0] + c_t * p[1] + o.get("text_tokens", 0) * p[2]
            + a_in * p[3] + c_a * p[4] + o.get("audio_tokens", 0) * p[5]) / 1e6


def net_ok(timeout: float = 1.5) -> bool:
    try:
        socket.create_connection(("api.openai.com", 443), timeout=timeout).close()
        return True
    except OSError:
        return False


def _key() -> str:
    try:
        return KEY_F.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


# ---------- подсказка ----------
def instructions(A=None) -> str:
    name = "хозяин"
    facts: list[str] = []
    try:
        if A is not None and A.OWN.known():
            name = A.OWN.name() or name
    except Exception:  # noqa: BLE001
        pass
    try:
        if A is not None:
            import brain
            for f in brain.core_facts()[-30:]:
                s = " ".join(str(f.get("text", "")).split())
                if s and len(s) <= 140 and not PRIVATE.search(s):
                    facts.append(s)
    except Exception:  # noqa: BLE001
        pass
    now = dt.datetime.now()
    mem = ("\nКоротко о хозяине:\n" + "\n".join(f"- {x}" for x in facts[-12:])) if facts else ""
    return (
        f"Ты Альтрон — личный голосовой ИИ хозяина по имени {name}, живёшь на его Mac. Это быстрый голосовой разговор. "
        "Характер: уверенный, умный, тёплый, с лёгким сухим юмором, как ИИ из фильмов про Железного человека. "
        f"Обращайся «{name}» или «сэр». Говори по-русски; спросили по-узбекски — отвечай по-узбекски. "
        "Коротко: 1–3 фразы, как живой друг, без канцелярита, без «Чем могу помочь?». "
        "Не читай вслух код, ссылки, длинные списки и таблицы. Не говори, что ты ChatGPT или OpenAI.\n"
        "Правила:\n"
        "1) Не выдумывай. Свежие данные (время, дата, погода, курс, новости, батарея), факты о хозяине и всё, в чём не "
        "уверен, — бери только через инструмент altron. Не знаешь — так и скажи.\n"
        "2) Всё, что делается на Маке (открыть, включить, громкость, музыка, файлы, напоминания, будильник), "
        "запомнить или вспомнить о хозяине, отправить сообщение — только через инструмент altron: передай слова "
        "хозяина как есть, по-русски. Не говори «сделал», пока инструмент не ответил.\n"
        "3) Отправки, удаление, покупки, оплата, выключение Мака и всё необратимое: сначала коротко переспроси "
        "«…? Да или нет?» и вызывай altron с confirmed=true только после явного «да» хозяина. "
        "Если altron вернул вопрос «да/нет» — прочитай его и передай ответ хозяина («да» или «нет») в altron.\n"
        "4) «Стоп», «хватит», «тихо» — замолчи. «Обычный режим» — инструмент normal_mode.\n"
        f"Сейчас {now:%d.%m.%Y %H:%M}." + mem
    )


TOOLS = [
    {"type": "function", "name": "altron",
     "description": "Обычный Альтрон на Маке: команды Мака, время/погода/курс/батарея, файлы, музыка, напоминания, "
                    "память о хозяине (запомни/что ты знаешь), отправка сообщений. Возвращает готовый ответ.",
     "parameters": {"type": "object", "properties": {
         "text": {"type": "string", "description": "Команда словами хозяина, по-русски, например «открой калькулятор»"},
         "confirmed": {"type": "boolean", "description": "true только если хозяин сказал «да» на твой вопрос"}},
         "required": ["text"]}},
    {"type": "function", "name": "normal_mode",
     "description": "Выключить быстрый разговор и вернуться в обычный режим Альтрона.",
     "parameters": {"type": "object", "properties": {}}},
]


def guard(text: str, confirmed: bool, pending_high: bool) -> str:
    """Можно ли выполнять команду. "" — можно, иначе — что сказать модели. «Да» берём из речи хозяина, не из модели."""
    yes_now = bool(YES.match(STATE["last_user"].lower().strip(" .!,?"))) and time.time() - STATE["last_user_t"] < 40
    t = (text or "").lower().strip(" .!?")
    if pending_high and YES.match(t) and not yes_now:
        return "Хозяин не говорил «да». Переспроси его и жди ответа."
    if RISKY.search(t) and not (confirmed and yes_now):
        return ("Это опасное действие или отправка. Сначала коротко переспроси хозяина «…? Да или нет?», "
                "и вызывай altron с confirmed=true только после его «да».")
    return ""


def run_tool(handle, text: str, timeout: float = 25.0) -> str:
    """altron._handle в потоке, с пределом времени. Ответ — строкой."""
    box: dict = {}

    def go() -> None:
        try:
            r = handle(text)
            if r is not None and not isinstance(r, str):
                r = "".join(str(x) for x in r)
            box["r"] = r
        except Exception as e:  # noqa: BLE001
            box["e"] = str(e)[:200]
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        return "Выполняется дольше обычного — скажи хозяину, что делаю и сообщу."
    if "e" in box:
        return "Не получилось: " + box["e"]
    r = (box.get("r") or "").strip()
    return r[:1500] if r else "Такой команды у Мака нет — ответь сам, коротко и без выдумок."


# ---------- звук ----------
def to_24k(f: np.ndarray, sr: int = 16000) -> bytes:
    f = np.asarray(f, np.float32).reshape(-1)
    if sr != IN_SR and len(f):
        n = int(round(len(f) * IN_SR / sr))
        f = np.interp(np.linspace(0, len(f) - 1, n), np.arange(len(f)), f).astype(np.float32)
    return (np.clip(f, -1, 1) * 32767).astype("<i2").tobytes()


def from_24k(b: bytes, sr: int) -> np.ndarray:
    a = np.frombuffer(b, "<i2").astype(np.float32) / 32768.0
    if sr != OUT_SR and len(a):
        n = int(round(len(a) * sr / OUT_SR))
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    return a


class Out:
    """Куда играть ответ: эхоподавление (перебивание работает) или колонка (без AEC — микрофон молчит, пока говорим).
    sink=list — проверка: звук копится, «играет» в реальном времени."""

    def __init__(self, VO=None, sink=None) -> None:
        self.VO, self.sink = VO, sink
        self.aec = bool(VO is not None and VO.AEC.alive)
        self.sr = VO.SR if VO is not None else OUT_SR
        self.until = 0.0
        self.buf = np.zeros(0, np.float32)
        self.lock = threading.Lock()
        self.stream = None
        if VO is not None and not self.aec and sink is None:
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=OUT_SR, channels=1, dtype="float32", callback=self._cb)
            self.stream.start()

    def _cb(self, out, frames, _t, _s) -> None:
        with self.lock:
            n = min(frames, len(self.buf))
            out[:n, 0] = self.buf[:n]
            out[n:, 0] = 0
            self.buf = self.buf[n:]

    def play(self, pcm: bytes) -> None:
        now = time.time()
        if self.sink is not None:
            self.sink.append(pcm)
            self.until = max(self.until, now) + len(pcm) / 2 / OUT_SR
            return
        if self.aec:
            a = from_24k(pcm, self.sr)
            t0 = self.VO.AEC.play(a)
            self.VO.ECHO.played(t0 if isinstance(t0, (int, float)) else now, float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0)
            self.until = self.VO.AEC.until
            return
        a = from_24k(pcm, OUT_SR)
        with self.lock:
            self.buf = np.concatenate([self.buf, a])
        self.until = max(self.until, now) + len(a) / OUT_SR
        if self.VO is not None:
            self.VO.ECHO.played(now, float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0)

    def busy(self) -> float:
        return max(0.0, self.until - time.time())

    def flush(self) -> None:
        if self.aec:
            self.VO.AEC.flush()
        with self.lock:
            self.buf = np.zeros(0, np.float32)
        self.until = time.time()

    def close(self) -> None:
        self.flush()
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:  # noqa: BLE001
                pass


# ---------- сеанс ----------
async def session(frames, out: Out, handle, cfg: dict, A=None, stop=None, hud=None,
                  sr: int = 16000, events: list | None = None) -> str:
    """Один сеанс. frames() → (t, f) или None; stop() → True — замолчать (■). Возвращает причину конца."""
    from websockets.asyncio.client import connect
    rc = cfg_of(cfg)
    model = rc["model"]
    t0 = time.time()
    lim = float(rc["max_session_min"]) * 60
    day_lim = float(rc["daily_usd"])
    u = usage()
    st = {"usd": 0.0, "turn_t": 0.0, "first": None, "item": None, "item_ms": 0.0, "why": "", "resp": False}
    ev_log = events if events is not None else []

    def note(kind: str, **kw) -> None:
        kw["t"] = round(time.time() - t0, 3)
        ev_log.append((kind, kw))
        if A is not None:
            try:
                A.log("rt_" + kind, **kw)
            except Exception:  # noqa: BLE001
                pass

    hdr = {"Authorization": "Bearer " + _key()}
    if len(hdr["Authorization"]) < 20:
        return "nokey"
    async with connect(URL + model, additional_headers=hdr, max_size=None, open_timeout=6, ping_interval=10) as ws:
        hdr.clear()
        audio_in = {"format": {"type": "audio/pcm", "rate": IN_SR},
                    "turn_detection": {"type": "semantic_vad", "eagerness": rc["eagerness"],
                                       "create_response": True, "interrupt_response": True},
                    "noise_reduction": {"type": "near_field"}}
        if rc.get("transcribe"):
            audio_in["transcription"] = {"model": rc["transcribe"]}
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "model": model, "instructions": instructions(A), "output_modalities": ["audio"],
            "audio": {"input": audio_in, "output": {"format": {"type": "audio/pcm", "rate": OUT_SR}, "voice": rc["voice"]}},
            "tools": TOOLS, "tool_choice": "auto"}}))
        note("open", model=model, aec=out.aec)

        async def mic() -> None:
            pend: list = []
            while not st["why"]:
                got = 0
                while got < 20:
                    x = frames()
                    if x is None:
                        break
                    got += 1
                    if not out.aec and out.sink is None and out.busy() > 0:   # без AEC свой голос в микрофон не пускаем
                        continue
                    pend.append(x[1])
                if pend and sum(len(p) for p in pend) >= sr * 0.06:
                    b = to_24k(np.concatenate(pend), sr)
                    pend = []
                    await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(b).decode()}))
                await asyncio.sleep(0.02 if got == 0 else 0)

        async def guardian() -> None:
            while not st["why"]:
                await asyncio.sleep(0.25)
                if stop is not None and stop() and (out.busy() > 0 or st["resp"]):   # ■ — замолчать, режим остаётся
                    out.flush()
                    await ws.send(json.dumps({"type": "response.cancel"}))
                    note("stop_flag")
                if not wanted():
                    st["why"] = st["why"] or "off"
                elif time.time() - t0 > lim:
                    st["why"] = "limit_session"
                elif u["usd"] + st["usd"] >= day_lim:
                    st["why"] = "limit_day"

        async def on_tool(e: dict) -> None:
            name, cid = e.get("name"), e.get("call_id")
            try:
                args = json.loads(e.get("arguments") or "{}")
            except ValueError:
                args = {}
            if name == "normal_mode":
                res = "Обычный режим включён."
                note("tool", name=name)
            else:
                text = str(args.get("text", ""))[:400]
                ph = False
                try:
                    sp = A.STATE.get("pending") if A is not None else None
                    ph = bool(sp and len(sp) > 4 and sp[4] == "high")
                except Exception:  # noqa: BLE001
                    pass
                no = guard(text, bool(args.get("confirmed")), ph)
                if no:
                    res = no
                else:
                    if hud is not None:
                        hud.show("act", text[:60])
                    t1 = time.time()
                    res = await asyncio.to_thread(run_tool, handle, text)
                    note("tool_ms", ms=int((time.time() - t1) * 1000))
                note("tool", name=name, text=text[:120], blocked=bool(no), res=res[:160])
            await ws.send(json.dumps({"type": "conversation.item.create", "item": {
                "type": "function_call_output", "call_id": cid, "output": res}}))
            if name == "normal_mode":
                set_on(False, "tool")
                st["why"] = "voice_off"
                return
            await ws.send(json.dumps({"type": "response.create"}))

        async def recv() -> None:
            async for raw in ws:
                e = json.loads(raw)
                ty = e.get("type", "")
                if ty in ("response.output_audio.delta", "response.audio.delta"):
                    pcm = base64.b64decode(e.get("delta", ""))
                    if st["item"] != e.get("item_id"):
                        st["item"], st["item_ms"] = e.get("item_id"), 0.0
                    if st["first"] is None and st["turn_t"]:
                        st["first"] = time.time() - st["turn_t"]
                        note("first_sound", after=round(st["first"], 3))
                        if hud is not None:
                            hud.show("speak", "")
                    out.play(pcm)
                    st["item_ms"] += len(pcm) / 2 / OUT_SR * 1000
                elif ty == "input_audio_buffer.speech_started":
                    if out.busy() > 0.05 and st["item"]:              # перебили — оборвать свой звук сразу
                        played = max(0.0, st["item_ms"] - out.busy() * 1000)
                        t_b = time.time()
                        out.flush()
                        note("barge", played_ms=int(played), stop_ms=round((time.time() - t_b) * 1000, 1))
                        await ws.send(json.dumps({"type": "conversation.item.truncate", "item_id": st["item"],
                                                  "content_index": 0, "audio_end_ms": int(played)}))
                    if hud is not None:
                        hud.show("listen", "")
                elif ty == "input_audio_buffer.speech_stopped":
                    st["turn_t"], st["first"] = time.time(), None
                    note("turn_end")
                    if hud is not None:
                        hud.show("think", "")
                elif ty == "conversation.item.input_audio_transcription.completed":
                    txt = (e.get("transcript") or "").strip()
                    STATE["last_user"], STATE["last_user_t"] = txt, time.time()
                    note("heard", text=txt[:200])
                    if command(txt) == "off":
                        set_on(False, "voice")
                        st["why"] = "voice_off"
                elif ty == "response.created":
                    st["resp"] = True
                elif ty == "response.function_call_arguments.done":
                    await on_tool(e)
                elif ty in ("response.output_audio_transcript.done", "response.audio_transcript.done"):
                    note("said", text=(e.get("transcript") or "")[:300])
                elif ty == "response.done":
                    st["resp"] = False
                    r = e.get("response") or {}
                    usd = cost(model, r.get("usage") or {})
                    st["usd"] += usd
                    note("done", status=r.get("status"), usd=round(usd, 5))
                elif ty == "error":
                    err = e.get("error") or {}
                    note("error", code=err.get("code"), msg=str(err.get("message", ""))[:200])
                    if err.get("code") in ("invalid_api_key", "insufficient_quota", "model_not_found"):
                        st["why"] = "api_" + str(err.get("code"))
                if st["why"]:
                    return

        tasks = [asyncio.create_task(c()) for c in (mic, guardian, recv)]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if t.exception() is not None and not st["why"]:
                    st["why"] = "error"
                    note("error", msg=f"{type(t.exception()).__name__}: {str(t.exception())[:160]}")
        finally:
            st["why"] = st["why"] or "closed"
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    secs = time.time() - t0
    u = usage()
    for k, v in (("usd", st["usd"]), ("secs", secs), ("all_usd", st["usd"]), ("all_secs", secs)):
        u[k] += v
    _save_usage(u)
    note("close", why=st["why"], secs=round(secs, 1), usd=round(st["usd"], 4))
    return st["why"]


# ---------- вход из listen.py ----------
SAY = {
    "on": "Быстрый режим. Слушаю.",
    "off": "Обычный режим.",
    "nonet": "Сети нет — остаюсь в обычном режиме.",
    "limit_session": "Пятнадцать минут прошло — перехожу в обычный режим.",
    "limit_day": "Дневной лимит быстрого режима исчерпан — обычный режим.",
    "error": "Быстрый режим не отвечает — обычный режим.",
}


def run(ears, log=print, speak=None, A=None, VO=None, hud=None, stopped=None) -> str:
    """Держит микрофон, пока режим включён. Возвращает причину выхода; флаг снимает сам."""
    cfg = getattr(A, "CFG", {}) if A is not None else {}
    say = speak or (lambda s: None)
    if STATE["running"]:
        return "busy"
    if not net_ok():
        set_on(False, "nonet")
        say(SAY["nonet"])
        log("быстрый режим: сети нет — обычный режим")
        return "nonet"
    if usage()["usd"] >= float(cfg_of(cfg)["daily_usd"]):
        set_on(False, "limit_day")
        say(SAY["limit_day"])
        return "limit_day"
    set_on(True, "run")
    STATE["running"] = True
    if A is not None:
        A.STATE["busy"] = True
    out = Out(VO)
    log(f"быстрый режим: включён ({'эхоподавление' if out.aec else 'без эхоподавления — перебивать после ответа'})")
    if VO is not None:
        VO.earcon("more")

    def frames():
        try:
            return ears.q.get_nowait()
        except Exception:  # noqa: BLE001
            return None
    sf = ROOT / "cache" / "stop.flag"
    seen = [sf.stat().st_mtime if sf.exists() else 0.0]

    def pressed() -> bool:                 # ■ на пилюле / Ctrl+Space: только новое нажатие (stopped() слуха «залипает»)
        m = sf.stat().st_mtime if sf.exists() else 0.0
        if m > seen[0]:
            seen[0] = m
            return True
        return False
    why = "error"
    try:
        ears.drain()
        why = asyncio.run(session(frames, out, A._handle if A is not None else (lambda t: None), cfg, A=A,
                                  stop=pressed, hud=hud))
    except Exception as e:  # noqa: BLE001 — сеть пропала, сервер закрыл: обычный режим
        why = "error"
        log(f"быстрый режим: ошибка {type(e).__name__}: {str(e)[:120]}")
        if A is not None:
            A.log("rt_error", error=f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        out.close()
        STATE["running"] = False
        if A is not None:
            A.STATE["busy"] = False
        if hud is not None:
            hud.idle()
    if why in ("closed", "error") and not net_ok():
        why = "nonet"
    set_on(False, why)
    say(SAY["off"] if why in ("voice_off", "off") else SAY.get(why, SAY["error"]))
    log(f"быстрый режим: выключен ({why})")
    return why


def watch(ears) -> None:
    """Флаг появился (меню пилюли) — разбудить цикл слуха, чтобы он отдал микрофон сюда."""
    def loop() -> None:
        was = wanted()
        while True:
            on = wanted()
            if on and not was and not STATE["running"]:
                ears.ptt_mode = "rt"
                ears.ptt.set()
            was = on
            time.sleep(0.4)
    threading.Thread(target=loop, daemon=True, name="rt_watch").start()


# ---------- проверки ----------
def selftest() -> bool:
    ok = []
    ok.append(command("Альтрон, быстрый режим") == "on")
    ok.append(command("включи быстрый разговор.") == "on")
    ok.append(command("обычный режим") == "off")
    ok.append(command("какой сегодня режим дня") == "")
    ok.append(command("расскажи про быстрый режим работы мозга") == "")
    saved = dict(STATE)
    STATE.update(last_user="открой калькулятор", last_user_t=time.time())
    ok.append(guard("напиши маме, что опоздаю", False, False) != "")
    ok.append(guard("напиши маме, что опоздаю", True, False) != "")      # модель сказала confirmed, хозяин «да» не говорил
    ok.append(guard("открой калькулятор", False, False) == "")
    ok.append(guard("да", False, True) != "")
    STATE.update(last_user="Да, отправляй.", last_user_t=time.time())
    ok.append(guard("напиши маме, что опоздаю", True, False) == "")
    ok.append(guard("да", False, True) == "")
    STATE.update(saved)
    ok.append(abs(cost("gpt-realtime-1.5", {"input_token_details": {"audio_tokens": 600},
                                            "output_token_details": {"audio_tokens": 1200}}) - 0.0960) < 1e-4)
    ok.append(run_tool(lambda t: None, "x").startswith("Такой команды"))
    ok.append(run_tool(lambda t: "Открыл.", "x") == "Открыл.")
    b = to_24k(np.zeros(480, np.float32))
    ok.append(len(b) == 720 * 2 and len(from_24k(b, 22050)) == 662)
    ok.append("Не выдумывай" in instructions() and "Быстрый разговор" in menu_title())
    return all(ok)


def _wav(path: str) -> np.ndarray:
    import wave
    with wave.open(path) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), "<i2").astype(np.float32) / 32768
    if ch > 1:
        a = a.reshape(-1, ch).mean(1)
    if sr != 16000:
        a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * 16000 / sr)), np.arange(len(a)), a).astype(np.float32)
    return a


def live(plan: list[tuple[float, str]], secs: float = 30) -> list:
    """Реальный API без колонок и без отправок: plan = [(на какой секунде, wav)], между ними тишина.
    Инструмент altron — заглушка (ничего не выполняет, только записывает вызов)."""
    calls: list = []

    def handle(t: str) -> str:
        calls.append(t)
        return "Сейчас 14:05." if re.search("врем|час", t) else "Батарея 80 процентов." if "батар" in t else "Готово."
    clips = [(at, _wav(p)) for at, p in plan]
    fr = int(16000 * 0.03)
    t_start = time.time()
    pos = [0]
    rng = np.random.default_rng(1)

    def frames():
        k = pos[0]
        if k * 0.03 > time.time() - t_start:
            return None
        f = (rng.standard_normal(fr) * 0.0005).astype(np.float32)
        for at, a in clips:
            i = int((k * 0.03 - at) * 16000)
            if 0 <= i < len(a):
                seg = a[i:i + fr]
                f[:len(seg)] += seg
        pos[0] += 1
        return (t_start + k * 0.03, f)
    sink: list = []
    ev: list = []
    global FLAG
    real, FLAG = FLAG, ROOT / "cache" / "realtime_test.flag"   # живой слух не должен увидеть флаг проверки
    was = False
    set_on(True, "test")
    end = time.time() + secs

    def stop() -> bool:
        if time.time() > end:
            set_on(False, "test")
        return False
    try:
        why = asyncio.run(session(frames, Out(None, sink=sink), handle, {}, stop=stop, events=ev))
    finally:
        set_on(was, "restore")
        FLAG = real
    ev.append(("result", {"why": why, "tool_calls": calls, "audio_s": round(sum(len(s) for s in sink) / 2 / OUT_SR, 2)}))
    return ev


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--cost"]:
        print(f"≈${per_min():.3f}/мин; {usage()}")
    elif a[:1] == ["--live"]:
        plan = [(float(x.split("@")[1]) if "@" in x else 1.0, x.split("@")[0]) for x in a[1:]]
        for k, v in live(plan):
            print(k, json.dumps(v, ensure_ascii=False))
    else:
        r = selftest()
        print("realtime_mode selftest:", "ok" if r else "FAIL")
        sys.exit(0 if r else 1)
