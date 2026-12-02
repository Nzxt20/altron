"""Телефония и голос в каналах (перенос из Jarvis: бизнес-голосовые агенты, звонки по брифу, Discord).

Звонки — Twilio (нужен аккаунт и номер): config/twilio.json {"sid": "...", "token": "...", "from": "+1..."}.
- call(to, brief) — исходящий звонок: Альтрон говорит бриф (голос Twilio, русский), записывает ответ, затем
  fetch_answers() забирает расшифровку записи (Whisper на Маке) → memory/calls/<дата>.md;
- голосом звонок идёт через connectors.py («позвони через Twilio на …: …») — там подтверждение «да»;
  call() отсюда вызывать только после такого подтверждения;
- inbound_twiml() — TwiML для входящих: приветствие, запись сообщения (поставить вебхуком номера, нужен публичный адрес).
Discord: config/discord.token + pip discord.py[voice] — бот заходит в голосовой канал хозяина и озвучивает ответ
(discord_say). Приём речи из Discord в discord.py официально не поддерживается — только озвучка.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config" / "twilio.json"
CALLS = ROOT / "memory" / "calls"


def conf() -> dict:
    try:
        return json.loads(CONF.read_text())
    except (OSError, ValueError):
        return {}


def ready() -> bool:
    c = conf()
    return bool(c.get("sid") and c.get("token") and c.get("from"))


def twiml(brief: str, ask: bool = True) -> str:
    """Сценарий звонка: сказать бриф, (по желанию) записать ответ до 60 с."""
    say = f'<Say language="ru-RU" voice="Polly.Maxim">{escape(brief)}</Say>'
    rec = ('<Say language="ru-RU" voice="Polly.Maxim">Пожалуйста, ответьте после сигнала.</Say>'
           '<Record maxLength="60" playBeep="true" trim="trim-silence"/>') if ask else ""
    return f"<Response>{say}{rec}<Say language=\"ru-RU\">Спасибо, до свидания.</Say></Response>"


def inbound_twiml(owner: str = OWN.name()) -> str:
    return (f'<Response><Say language="ru-RU" voice="Polly.Maxim">Здравствуйте, это помощник {escape(owner)}. '
            'Оставьте сообщение после сигнала, я передам.</Say><Record maxLength="120" playBeep="true"/></Response>')


def normalize(num: str) -> str:
    d = re.sub(r"[^\d+]", "", num)
    if d.startswith("8") and len(d) == 11:
        d = "+7" + d[1:]
    if not d.startswith("+") and len(d) == 9:          # узбекский номер без кода
        d = "+998" + d
    return d if d.startswith("+") else "+" + d


def call(to: str, brief: str, ask: bool = True) -> str:
    """Исходящий звонок. Вернёт SID звонка или текст ошибки."""
    c = conf()
    if not ready():
        return "нет ключа: config/twilio.json (sid, token, from)"
    import httpx
    r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Calls.json", auth=(c["sid"], c["token"]),
                   data={"To": normalize(to), "From": c["from"], "Twiml": twiml(brief, ask)}, timeout=20)
    if r.status_code >= 300:
        return f"ошибка Twilio {r.status_code}: {r.text[:120]}"
    sid = r.json().get("sid", "")
    CALLS.mkdir(parents=True, exist_ok=True)
    with (CALLS / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
        f.write(f"- {dt.datetime.now():%H:%M} звонок {normalize(to)} ({sid}): {brief}\n")
    return sid


def fetch_answers(call_sid: str, cfg: dict) -> str:
    """Запись ответа по звонку → текст (Whisper на Маке)."""
    c = conf()
    if not ready():
        return ""
    import httpx
    import numpy as np
    r = httpx.get(f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Recordings.json",
                  params={"CallSid": call_sid}, auth=(c["sid"], c["token"]), timeout=20)
    out = []
    for rec in r.json().get("recordings", []):
        wav = httpx.get(f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Recordings/{rec['sid']}.wav",
                        auth=(c["sid"], c["token"]), timeout=60).content
        p = ROOT / "cache" / f"call_{rec['sid']}.wav"
        p.write_bytes(wav)
        import voice_extra as VX
        a = VX.load_audio(p)
        out.append(VX.transcribe(a.astype(np.float32), cfg))
    text = " ".join(out).strip()
    if text:
        with (CALLS / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
            f.write(f"  - ответ ({call_sid}): {text}\n")
    return text


def contacts_number(name: str) -> str:
    """Номер из Контактов macOS по имени (AppleScript, только чтение)."""
    import subprocess
    s = (f'tell application "Contacts" to get value of first phone of (first person whose name contains "{name}")')
    try:
        return subprocess.run(["osascript", "-e", s], capture_output=True, text=True, timeout=8).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


# ---------- Discord: озвучка в голосовом канале ----------
def discord_say(text: str, cfg: dict, channel_id: int | None = None) -> str:
    """Бот заходит в голосовой канал (discord_voice_channel в config) и проигрывает ответ голосом Альтрона."""
    tok = ROOT / "config" / "discord.token"
    if not tok.exists():
        return "нет ключа: config/discord.token"
    try:
        import discord
    except ImportError:
        return "нет библиотеки: venv/bin/pip install 'discord.py[voice]'"
    import asyncio

    import voice_extra as VX
    ogg = ROOT / "cache" / "discord_say.ogg"
    if not VX.tts_ogg(text, cfg, ogg):
        return "не вышла озвучка"
    ch_id = channel_id or int(cfg.get("discord_voice_channel", 0))
    intents = discord.Intents.default()
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():  # noqa: ANN202
        ch = client.get_channel(ch_id)
        vc = await ch.connect()
        vc.play(discord.FFmpegOpusAudio(str(ogg)))
        while vc.is_playing():
            await asyncio.sleep(0.2)
        await vc.disconnect()
        await client.close()
    client.run(tok.read_text().strip(), log_handler=None)
    return "сказал в Discord"
