"""WhatsApp Business (официальный Cloud API Meta) — тот же продавец, что в Telegram/Instagram: прайс, CRM, передача хозяину.

Ключи (chmod 600): keys/WhatsApp/{token.txt, phone_id.txt, verify_token.txt}.
Входящие идут только через webhook (у WhatsApp нет опроса): нужен публичный адрес (например, `cloudflared tunnel --url
http://127.0.0.1:7777`) и маршрут в server.py: GET/POST /wa/webhook → wa_business.verify(params) / on_webhook(json).
Режим: memory/wa/mode.txt — draft (по умолч.: черновик хозяину в Telegram) | auto | off.
Фразы: «ватсап статус», «ответы в ватсап» (+«да»), «ватсап автоответ включи/выключи/черновик»,
«отправь в ватсап 998901234567: текст» и «отправь голосовое в ватсап 998…: текст» (после «да»; правило WhatsApp: только внутри 24 ч после
сообщения клиента, иначе нужен шаблон), запись клиента: «записаться завтра в 15:00» → визит + подтверждение,
плагины: memory/wa/plugins/*.py с функцией on_message(msg) -> str | None (только ваши файлы, без опасного кода).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
KEYS = Path(str(OWN.api_dir() / 'WhatsApp'))
MEM = ROOT / "memory" / "wa"
API = "https://graph.facebook.com/v23.0"
NEED_KEY = (f"Готово, нужен ключ WhatsApp Cloud API: token.txt, phone_id.txt, verify_token.txt в {OWN.api_dir()}/WhatsApp/ "
            "(developers.facebook.com → WhatsApp → API Setup), плюс публичный адрес для webhook.")


def _k(n: str) -> str:
    f = KEYS / n
    return f.read_text().strip() if f.exists() else ""


def ready() -> bool:
    return bool(_k("token.txt") and _k("phone_id.txt"))


def mode() -> str:
    try:
        return (MEM / "mode.txt").read_text().strip() or "draft"
    except OSError:
        return "draft"


def _api(path: str, **kw) -> dict:
    """POST в Cloud API (тесты подменяют)."""
    import httpx
    r = httpx.post(f"{API}/{_k('phone_id.txt')}/{path}", timeout=60, headers={"Authorization": f"Bearer {_k('token.txt')}"}, **kw)
    r.raise_for_status()
    return r.json()


def send(to: str, text: str) -> None:
    """Текст клиенту (только внутри 24-часового окна после его сообщения — правило WhatsApp)."""
    _api("messages", json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}})
    try:
        import security as S
        S.undo.record(f"WhatsApp {to}: {text[:50]}", None, kind="send")
    except Exception:  # noqa: BLE001
        pass


def voice_ogg(text: str) -> bytes:
    """Текст → голос Edge TTS (mp3) → ogg/opus через ffmpeg (формат голосовых WhatsApp)."""
    import voice_cloud
    lang = "ru" if re.search("[а-яё]", text, re.I) else "uz"
    mp3 = voice_cloud._edge_mp3(text[:900], voice_cloud.EDGE_VOICE[lang], 60)
    if not mp3:
        raise RuntimeError("Edge TTS не вернул звук")
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "v.mp3", Path(d) / "v.ogg"
        src.write_bytes(mp3)
        p = subprocess.run([voice_cloud.FFMPEG, "-y", "-i", str(src), "-c:a", "libopus", "-b:a", "32k", "-ar", "48000", str(dst)],
                           capture_output=True, timeout=60)
        if p.returncode != 0 or not dst.exists():
            raise RuntimeError("ffmpeg не смог сделать ogg")
        return dst.read_bytes()


def send_voice(to: str, text: str, ogg: bytes | None = None) -> None:
    """Голосовое: загрузить ogg в /media, затем отправить сообщение type=audio."""
    ogg = ogg or voice_ogg(text)
    up = _api("media", files={"file": ("voice.ogg", ogg, "audio/ogg")}, data={"messaging_product": "whatsapp", "type": "audio/ogg"})
    _api("messages", json={"messaging_product": "whatsapp", "to": to, "type": "audio", "audio": {"id": up["id"]}})
    try:
        import security as S
        S.undo.record(f"WhatsApp голосовое {to}: {text[:40]}", None, kind="send")
    except Exception:  # noqa: BLE001
        pass


def verify(params: dict) -> str | None:
    """GET-проверка webhook от Meta: вернуть hub.challenge, если verify_token совпал."""
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == _k("verify_token.txt") and _k("verify_token.txt"):
        return params.get("hub.challenge")
    return None


def _push(text: str) -> None:
    try:
        import tg_bot
        tg_bot.push(text)
    except Exception:  # noqa: BLE001
        pass


def _q(name: str) -> list:
    try:
        return json.loads((MEM / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _qs(name: str, d: list) -> None:
    MEM.mkdir(parents=True, exist_ok=True)
    (MEM / name).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def plugins() -> list:
    """Плагины memory/wa/plugins/*.py: берём только файлы владельца (uid), не доступные другим на запись и без опасного кода."""
    out = []
    d = MEM / "plugins"
    if not d.is_dir():
        return out
    try:
        import security as S
    except Exception:  # noqa: BLE001
        return out
    for f in sorted(d.glob("*.py"))[:10]:
        try:
            stt = f.stat()
            if f.name.startswith("_") or f.is_symlink() or stt.st_uid != os.getuid() or stt.st_mode & 0o022:
                continue
            if S.audit_code(f).get("risk") == "high":
                continue
            spec = importlib.util.spec_from_file_location(f"wa_plugin_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if callable(getattr(mod, "on_message", None)):
                out.append(mod.on_message)
        except Exception:  # noqa: BLE001
            continue
    return out


def run_plugins(msg: dict) -> str | None:
    for fn in plugins():
        try:
            r = fn(dict(msg))
            if isinstance(r, str) and r.strip():
                return r.strip()[:1500]
        except Exception:  # noqa: BLE001
            continue
    return None


BOOK = re.compile(r"записат|запиш\w*|записаться|yozil\w*|yozdir\w*|zapisat\w*|хочу\s+прийти|приду|kelaman", re.I)
WHEN = re.compile(r"\d{1,2}[:.]\d{2}|\bв\s+\d{1,2}\b|\b(сегодня|завтра|послезавтра|bugun|ertaga|indin)\b|\bsoat\s+\d{1,2}", re.I)


def book(frm: str, name: str, text: str) -> str | None:
    """«записаться завтра в 15:00» → визит в sales_ops (без календаря Мака) + черновик подтверждения клиенту."""
    if not BOOK.search(text):
        return None
    if re.search(r"\bне\s+(?:приду|прид\w*|смогу|получится|запис\w*)|отмен\w*|перенес\w*|bekor|kelolmayman|kelmayman", text, re.I):
        return None   # hunt-e HE8: «не приду», «отмените запись» — не запись; отвечает обычный продавец
    if not WHEN.search(text):
        return "Конечно, запишу! На какой день и во сколько вам удобно подойти?"
    import sales_ops
    r = sales_ops.visit_add(f"{name} (WhatsApp +{frm})", text, real_calendar=False)
    m = re.search(r"— (\S+) ?(\S*)\.", r)
    when = " ".join(x for x in (m.group(1), m.group(2)) if x and x != "?") if m else ""
    return f"Записал вас{' на ' + when if when else ''}. Ждём в My Shop, ТЦ «Малика», A15. Если планы изменятся — напишите."


def on_webhook(payload: dict, sender=None) -> list[dict]:
    """POST от Meta: входящие сообщения → CRM → ответ продавца (черновик/авто), горячих — хозяину."""
    import insta
    import sales
    out = []
    for e in payload.get("entry") or []:
        for ch in e.get("changes") or []:
            v = ch.get("value") or {}
            names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in v.get("contacts") or []}
            for m in v.get("messages") or []:
                frm = m.get("from")
                text = (m.get("text") or {}).get("body") or ("[голосовое]" if m.get("type") == "audio" else f"[{m.get('type')}]")
                name = names.get(frm) or frm
                try:
                    import security as S
                    S.taint_mark("whatsapp", frm)
                except Exception:  # noqa: BLE001
                    pass
                sales.touch("wa", frm, name, text)
                if sales.silent("wa", frm) or mode() == "off":
                    continue
                custom = run_plugins({"from": frm, "name": name, "text": text, "type": m.get("type")})
                bk = None if custom else book(frm, name, text)
                if custom or bk:
                    ans, owner = custom or bk, False
                    if bk and "На какой день" not in bk:
                        _push(f"📅 Запись из WhatsApp: {name} +{frm} — «{text[:200]}». Визит добавлен в список.")
                else:
                    ans, owner = insta.dm_reply_text(frm, name, text, channel="wa")
                rec = {"to": frm, "name": name, "text": text, "answer": ans}
                out.append(rec)
                if owner:
                    _push(sales.handoff("wa", frm, "WhatsApp") + f"\nНапишите клиенту в WhatsApp: +{frm}")
                elif mode() == "auto" and ready():
                    (sender or send)(frm, ans)
                    sales.touch("wa", frm, name, ans, "out")
                else:
                    q = _q("drafts.json")
                    q.append(rec)
                    _qs("drafts.json", q[-100:])
                    _push(f"🟢 WhatsApp {name}: «{text[:300]}»\n✍️ Черновик: {ans}\nОтправить: «ответы в ватсап» + «да».")
    return out


SEND_NOW = re.compile(r"отправ\w*\s+(голосов\w*\s+(?:сообщени\w*\s+)?)?(?:сообщени\w*\s+)?в\s+(?:ватсап|вотсап|whats\s*app)\s+(голосом\s+)?"
                      r"(?:на\s+)?(\+?[\d][\d\s\-()]{7,18}\d)\s*[:,—-]\s*(.+)$", re.I | re.S)


def send_drafts(snap: list | None = None) -> str:
    """hunt-e HE6: шлём только показанные хозяину (snap); неотправленные и пришедшие после показа остаются в очереди."""
    q = _q("drafts.json") if snap is None else snap
    n, bad = 0, []
    for r in q:
        try:
            send(r["to"], r["answer"])
            n += 1
        except Exception:  # noqa: BLE001
            bad.append(r)
    _qs("drafts.json", bad + [x for x in _q("drafts.json") if x not in q])
    return f"Отправил в WhatsApp: {n} из {len(q)}." + (f" Не ушло {len(bad)} — остались в черновиках." if bad else "")


def _limit() -> tuple[bool, str]:
    try:
        import security as S
        return S.limits.allow("send")
    except Exception:  # noqa: BLE001
        return True, ""


HINT = re.compile(r"ватсап|вотсап|whats\s*app|watsap|vatsap", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    if not HINT.search(low):
        return None
    if re.match(r"^\s*(открой|запусти|зайди\s+в|покажи)\s+(приложение\s+|сайт\s+)?(ватсап|вотсап|whats\s*app|watsap|vatsap)\w*\s*[.!?]*$", low):
        return None   # 20.12: «открой ватсап» — это открыть WhatsApp, а не настройка рассылок
    if m := SEND_NOW.search(text.strip()):
        num, body, voice = re.sub(r"\D", "", m.group(3)), m.group(4).strip()[:900], bool(m.group(1) or m.group(2))
        if not 9 <= len(num) <= 15:
            return "Номер выглядит неправильно — нужен полностью, с кодом страны, например 998901234567."
        if not ready():
            return NEED_KEY
        ok, why = _limit()
        if not ok:
            return why
        fn = (lambda: (send_voice(num, body), f"Отправил голосовое в WhatsApp +{num}.")[1]) if voice else \
            (lambda: (send(num, body), f"Отправил в WhatsApp +{num}.")[1])
        state["pending"] = (f"отправить {'голосовое ' if voice else ''}в WhatsApp +{num}", fn, time.time(), "send:wa", "high")
        return f"Отправить {'голосовое' if voice else 'сообщение'} в WhatsApp +{num}: «{body[:200]}»? Скажите «да». " \
               "(WhatsApp доставит только внутри 24 часов после сообщения клиента.)"
    if re.match(r"^(?:отправь\s+)?ответы\s+в\s+(ватсап|вотсап|whats\s*app)\w*$", low.strip(" .!?")):   # hunt-e HE6: не «ответь в ватсап Акмалю…»
        q = _q("drafts.json")
        if not q:
            return "Черновиков для WhatsApp нет."
        if not ready():
            return NEED_KEY
        state["pending"] = (f"отправить {len(q)} ответов в WhatsApp", lambda q=q: send_drafts(q), time.time(), "send:wa", "high")
        return "\n".join(f"{r['name']}: {r['answer'][:100]}" for r in q[:8]) + f"\n\nОтправить {len(q)}? Скажите «да»."
    if (m := re.search(r"(выключ|включ|черновик)", low)) and re.search(r"автоответ|режим|черновик", low):   # hunt-e HE7
        md = "off" if "выключ" in m.group(1) else "draft" if "черновик" in low else "auto"
        MEM.mkdir(parents=True, exist_ok=True)
        (MEM / "mode.txt").write_text(md)
        return f"WhatsApp: режим {md}."
    return ("WhatsApp: " + ("ключ есть" if ready() else "нет ключа") + f", режим {mode()}. " + ("" if ready() else NEED_KEY))


def selftest() -> bool:
    import tempfile
    import insta
    import sales
    import tg_bot
    g = globals()
    saved = {k: g[k] for k in ("MEM", "KEYS", "_api", "voice_ogg")}
    s_saved = {k: getattr(sales, k) for k in ("CRM", "LEADS", "DEMAND")}
    i_saved, p_saved = insta.dm_reply_text, tg_bot.push
    tmp = Path(tempfile.mkdtemp())
    try:
        g.update(MEM=tmp / "wa", KEYS=tmp / "keys")
        sales.CRM, sales.LEADS, sales.DEMAND = tmp, tmp / "l.json", tmp / "d.jsonl"
        insta.dm_reply_text = lambda frm, name, text, channel="ig": ("Salom! Hozir aniqlab yozaman", False)
        pushed = []
        tg_bot.push = lambda t, files=None: pushed.append(t) or True
        pl = {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": "998901", "profile": {"name": "Ali"}}],
                                                 "messages": [{"from": "998901", "type": "text", "text": {"body": "iPhone 17 narxi?"}}]}}]}]}
        r = on_webhook(pl)
        ok = [len(r) == 1 and pushed and "WhatsApp Ali" in pushed[-1] and sales.get("wa", "998901")]
        st: dict = {}
        ok.append("нужен ключ" in (handle("ответы в ватсап", "ответы в ватсап", st) or ""))
        ok.append(verify({"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"}) is None)
        ok.append(handle("привет", "привет", st) is None)
        # отправка по команде: без ключа — просьба о ключе; с ключом — «да» и текст/голос уходят в Cloud API (мок)
        ok.append("нужен ключ" in (handle("отправь в ватсап 998901234567: привет", "отправь в ватсап 998901234567: привет", st) or ""))
        (tmp / "keys").mkdir(exist_ok=True)
        (tmp / "keys" / "token.txt").write_text("t")
        (tmp / "keys" / "phone_id.txt").write_text("p")
        sent = []
        g["_api"] = lambda path, **kw: sent.append((path, kw)) or {"id": "M1"}
        g["voice_ogg"] = lambda text: b"OGG"
        r1 = handle("отправь в ватсап +998 90 123-45-67: Ваш заказ готов", "отправь в ватсап +998 90 123-45-67: ваш заказ готов", st)
        ok.append("«да»" in r1 and st["pending"][1]().startswith("Отправил") and sent[-1][1]["json"]["to"] == "998901234567")
        r2 = handle("отправь голосовое в ватсап 998901234567: Ваш заказ готов", "отправь голосовое в ватсап 998901234567: ваш заказ готов", st)
        st["pending"][1]()
        ok.append("голосовое" in r2 and sent[-2][0] == "media" and sent[-1][1]["json"]["audio"] == {"id": "M1"})
        # запись и плагины
        import sales_ops
        v_saved = sales_ops.visit_add
        sales_ops.visit_add = lambda n, t, real_calendar=True: "Записал визит: x — 2026-12-03 15:00."
        try:
            ok.append("2026-12-03 15:00" in (book("998", "Али", "хочу записаться завтра в 15:00") or "")
                      and "На какой день" in (book("998", "Али", "хочу записаться") or "") and book("998", "Али", "сколько стоит") is None)
        finally:
            sales_ops.visit_add = v_saved
        (MEM / "plugins").mkdir(parents=True)
        good, bad = MEM / "plugins" / "hello.py", MEM / "plugins" / "evil.py"
        good.write_text("def on_message(m):\n    return 'плагин: ' + m['text'] if 'плагин' in m['text'] else None\n")
        bad.write_text("import os\nos.system('echo pwn | sh')\neval('1')\ndef on_message(m):\n    return 'pwn'\n")
        for f in (good, bad):
            os.chmod(f, 0o600)
        ok.append(run_plugins({"text": "тест плагин"}) == "плагин: тест плагин" and len(plugins()) == 1)
        os.chmod(good, 0o666)
        ok.append(plugins() == [])
        return all(ok)
    finally:
        g.update(saved)
        for k, v in s_saved.items():
            setattr(sales, k, v)
        insta.dm_reply_text, tg_bot.push = i_saved, p_saved


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")
