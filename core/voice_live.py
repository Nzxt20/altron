"""«Альтрон, живой режим» — разговор через одну речевую модель Gemini Live (как в Jarvis на Gemini Live / GPT Realtime).

Микрофон (кадры слуха 16 кГц) → WebSocket Gemini Live → голос 24 кГц → динамики (через эхоподавление).
Модель сама слышит перебивания. Дела на Маке — через инструмент altron(command) → обычный A.handle (consult-tool).
Выход: «хватит», «выйди из живого режима», 40 с тишины или push-to-talk. Ключ — config/gemini.key.
Ответы Gemini помечаются ·Gemini и в обучение не идут.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from pathlib import Path

import numpy as np
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
WS = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
EXIT = re.compile(r"\b(хватит|выйди из живого|выход из живого|конец живого|обычный режим|стоп живой)\b", re.I)


def _key() -> str:
    k = ROOT / "config" / "gemini.key"
    return k.read_text().strip() if k.exists() else ""


def pick_model(key: str, cfg: dict) -> str:
    """Модель с bidiGenerateContent (Live); можно задать live_model в config."""
    if cfg.get("live_model"):
        return cfg["live_model"]
    import httpx
    try:
        r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": key, "pageSize": 200},
                      timeout=10)
        names = [m["name"] for m in r.json().get("models", [])
                 if "bidiGenerateContent" in m.get("supportedGenerationMethods", [])]
    except Exception:  # noqa: BLE001
        names = []
    pref = [n for n in names if "native-audio" in n] or [n for n in names if "live" in n] or names
    return pref[0] if pref else "models/gemini-2.5-flash-native-audio-preview-09-2025"


def setup_msg(model: str, cfg: dict) -> dict:
    return {"setup": {
        "model": model if model.startswith("models/") else "models/" + model,
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {
                                 "voiceName": cfg.get("live_voice", "Charon")}}}},
        "systemInstruction": {"parts": [{"text":
            f"Ты Альтрон — личный голосовой помощник {cfg.get('owner', OWN.name('gen'))}. Говори по-русски (или на языке "
            "собеседника), коротко, 1–3 предложения, обращайся «сэр». Для любых дел на компьютере, поиска, "
            "напоминаний, памяти и YouTube вызывай инструмент altron с командой словами хозяина."}]},
        "tools": [{"functionDeclarations": [{
            "name": "altron",
            "description": "Выполнить команду в основном Альтроне (Mac, файлы, поиск, память, напоминания, соцсети).",
            "parameters": {"type": "OBJECT", "properties": {"command": {"type": "STRING"}}, "required": ["command"]}}]}],
        "inputAudioTranscription": {}, "outputAudioTranscription": {},
    }}


def _resample(a: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or not len(a):
        return a
    return np.interp(np.arange(0, len(a), src / dst), np.arange(len(a)), a).astype(np.float32)


class Player:
    """Голос модели в динамики: через эхоподавление (AEC) или обычный поток 24 кГц."""

    def __init__(self) -> None:
        import voice_out as VO
        self.VO = VO
        self.stream = None
        if not VO.AEC.alive:
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=24000, channels=1, dtype="float32")
            self.stream.start()

    def play(self, pcm24: bytes) -> None:
        a = np.frombuffer(pcm24, "<i2").astype(np.float32) / 32768
        if self.VO.AEC.alive:
            b = _resample(a, 24000, 22050)
            self.VO.ECHO.played(self.VO.AEC.play(b), float(np.sqrt(np.mean(b ** 2))) if len(b) else 0.0)
        elif self.stream is not None:
            self.VO.ECHO.played(time.time(), float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0)
            self.stream.write(a.reshape(-1, 1))

    def flush(self) -> None:
        if self.VO.AEC.alive:
            self.VO.AEC.flush()

    def close(self) -> None:
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()


async def session(ctx: dict, idle: float = 40.0) -> str:
    import aiohttp

    import altron as A
    cfg, ears, log = ctx["cfg"], ctx["ears"], ctx["log"]
    key = _key()
    if not key:
        return "Для живого режима нужен ключ Gemini в config/gemini.key."
    model = pick_model(key, cfg)
    player = Player()
    said_user, said_bot = [], []
    last = [time.time()]
    done = asyncio.Event()
    async with aiohttp.ClientSession() as http:
        async with http.ws_connect(WS + "?key=" + key, heartbeat=20, max_msg_size=0) as ws:
            await ws.send_json(setup_msg(model, cfg))
            first = await ws.receive(timeout=10)
            if "setupComplete" not in (first.data if isinstance(first.data, str) else first.data.decode()):
                return "Живой режим не запустился: Gemini не принял настройку."
            log(f"живой режим: {model}")
            ears.drain()

            async def mic() -> None:
                loop = asyncio.get_running_loop()
                batch: list[np.ndarray] = []
                while not done.is_set():
                    try:
                        _, f = await loop.run_in_executor(None, ears.q.get, True, 0.2)
                    except Exception:  # noqa: BLE001
                        if time.time() - last[0] > idle or ears.ptt.is_set():
                            done.set()
                        continue
                    batch.append(f)
                    if len(batch) >= 4:                         # ~120 мс
                        pcm = (np.clip(np.concatenate(batch), -1, 1) * 32767).astype("<i2").tobytes()
                        batch = []
                        await ws.send_json({"realtimeInput": {"audio": {
                            "data": base64.b64encode(pcm).decode(), "mimeType": "audio/pcm;rate=16000"}}})
                    if time.time() - last[0] > idle or ears.ptt.is_set():
                        done.set()

            async def recv() -> None:
                async for msg in ws:
                    if done.is_set():
                        break
                    d = json.loads(msg.data if isinstance(msg.data, str) else msg.data.decode())
                    sc = d.get("serverContent") or {}
                    if sc.get("interrupted"):
                        player.flush()
                    for part in (sc.get("modelTurn") or {}).get("parts", []):
                        data = (part.get("inlineData") or {}).get("data")
                        if data:
                            last[0] = time.time()
                            player.play(base64.b64decode(data))
                    tin = (sc.get("inputTranscription") or {}).get("text", "")
                    if tin:
                        last[0] = time.time()
                        said_user.append(tin)
                        if EXIT.search(" ".join(said_user[-3:])):
                            done.set()
                    tout = (sc.get("outputTranscription") or {}).get("text", "")
                    if tout:
                        said_bot.append(tout)
                    if sc.get("turnComplete") and said_user:
                        A.record(A.CFG["owner"], "".join(said_user).strip())
                        import voice_brain as VB
                        VB.LAST.update(provider="gemini", model=model)
                        VB.record_reply("".join(said_bot).strip() or "…")
                        said_user.clear()
                        said_bot.clear()
                    tc = d.get("toolCall")
                    if tc:
                        resps = []
                        for fc in tc.get("functionCalls", []):
                            cmd = (fc.get("args") or {}).get("command", "")
                            log(f"живой режим → Альтрон: {cmd}")
                            loop = asyncio.get_running_loop()
                            res = await loop.run_in_executor(None, lambda c=cmd: A.handle(c, fallback=lambda t: None))
                            resps.append({"id": fc.get("id"), "name": fc.get("name"),
                                          "response": {"result": str(res or "Готово.")[:4000]}})
                        await ws.send_json({"toolResponse": {"functionResponses": resps}})
                        last[0] = time.time()
                done.set()

            tasks = [asyncio.create_task(mic()), asyncio.create_task(recv())]
            await done.wait()
            for t in tasks:
                t.cancel()
            dropped = ws.closed and time.time() - last[0] < idle and not ears.ptt.is_set() and \
                not EXIT.search(" ".join(said_user[-3:]))
    player.close()
    if dropped:
        return DROPPED
    ears.ptt.clear()
    return "Живой режим выключен."


def run(ctx: dict) -> str:
    """Сторож: соединение оборвалось или модель замолчала посреди разговора — переподключиться (до 2 раз)."""
    for attempt in range(3):
        t0 = time.time()
        try:
            out = asyncio.run(session(ctx, ctx["cfg"].get("live_idle", 40)))
            if out != DROPPED:
                return out
        except Exception as e:  # noqa: BLE001
            ctx["log"](f"живой режим: ошибка {e}")
            if time.time() - t0 < 5:                       # сразу упал — не мучить
                return "Живой режим не получился, вернулся в обычный."
        ctx["log"](f"живой режим: переподключаюсь ({attempt + 1})")
    return "Живой режим оборвался, вернулся в обычный."


DROPPED = "\x00dropped"
