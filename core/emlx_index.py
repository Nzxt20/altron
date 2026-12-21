"""Локальный индекс почты Apple Mail из файлов .emlx (круг 3, 2027): без сети и паролей, только чтение.

Фразы: «проиндексируй почту на маке» (в фоне, повтор берёт только новое)
       «найди в локальной почте счёт от Apple» · «поищи в почте мака накладная» · «статус индекса почты»
Нужен «Полный доступ к диску» (Настройки → Конфиденциальность и безопасность), иначе macOS не даст читать ~/Library/Mail.
Индекс: memory/emlx_index.json (тема, от, дата, 300 знаков текста). Письма не копируются и не меняются.
(Отдельно от mail_index.py: тот читает почту через AppleScript в долгую память.)
"""
from __future__ import annotations

import email
import email.policy
import json
import os
import re
import sys
import threading
import time
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
MAIL = Path.home() / "Library" / "Mail"
DB = ROOT / "memory" / "emlx_index.json"
BUDGET_S = 90
MAX_PER_RUN = 20000
_lock = threading.Lock()
_running = [False]
_DRY = lambda: bool(os.environ.get("ALTRON_SELFTEST"))  # noqa: E731
NEED_FDA = ("macOS не даёт читать почту. Включите «Полный доступ к диску» для приложения, где запущен Альтрон: "
            "Настройки → Конфиденциальность и безопасность → Полный доступ к диску. Потом скажите «проиндексируй почту на маке».")


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _load() -> dict:
    try:
        return json.loads(DB.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DB)


def _hdr(v) -> str:
    v = str(v or "")
    try:
        v = v.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        return str(make_header(decode_header(v))).strip()
    except Exception:  # noqa: BLE001
        return v.strip()


def _text(msg) -> str:
    parts = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() in ("text/plain", "text/html"):
            try:
                raw = part.get_payload(decode=True) or b""
                s = raw.decode(part.get_content_charset() or "utf-8", errors="ignore")
            except Exception:  # noqa: BLE001
                continue
            if part.get_content_type() == "text/html":
                s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S | re.I)
                s = re.sub(r"<[^>]+>", " ", s)
            parts.append(s)
            if part.get_content_type() == "text/plain":
                break
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def parse_emlx(path: Path) -> dict | None:
    """.emlx = строка с длиной, затем письмо, затем plist."""
    try:
        raw = path.read_bytes()
        nl = raw.index(b"\n")
        n = int(raw[:nl].strip())
        msg = email.message_from_bytes(raw[nl + 1:nl + 1 + n], policy=email.policy.default)
    except (OSError, ValueError):
        return None
    try:
        ts = parsedate_to_datetime(msg.get("Date")).timestamp()
    except Exception:  # noqa: BLE001
        ts = path.stat().st_mtime
    return {"t": ts, "from": _hdr(msg.get("From"))[:120], "subj": _hdr(msg.get("Subject"))[:200], "snip": _text(msg)[:300]}


def index(root: Path | None = None, budget: float = BUDGET_S) -> str:
    root = root or MAIL
    if not root.exists():
        return "Папки Apple Mail нет: почта на этом Маке не настроена."
    if not os.access(root, os.R_OK):
        return NEED_FDA
    db = _load()
    t0, new, seen = time.time(), 0, 0
    try:
        for dp, _dn, fns in os.walk(root):
            for fn in fns:
                if not fn.endswith(".emlx"):
                    continue
                p = Path(dp) / fn
                seen += 1
                try:
                    mt = p.stat().st_mtime
                except OSError:
                    continue
                key = str(p)
                if key in db and db[key].get("m") == mt:
                    continue
                rec = parse_emlx(p)
                if rec:
                    rec["m"] = mt
                    db[key] = rec
                    new += 1
                if new >= MAX_PER_RUN or time.time() - t0 > budget:
                    _save(db)
                    return f"Проиндексировал {__import__('ru_plural').pl(new, 'письмо', 'письма', 'писем')} за раз, всего {len(db)}. Скажите «проиндексируй почту на маке» ещё раз — продолжу."
    except PermissionError:
        _save(db)
        return NEED_FDA
    _save(db)
    _log("emlx_index", new=new, total=len(db))
    if not seen:
        return "Писем .emlx не нашёл. Если почта есть, дайте Альтрону «Полный доступ к диску»."
    return f"Готово: новых писем {new}, всего в индексе {len(db)}."


def search(q: str, n: int = 5) -> str:
    db = _load()
    if not db:
        return "Индекс почты пуст. Скажите «проиндексируй почту на маке»."
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 1]
    if not words:
        return "Что искать? Назовите слово из письма."
    hits = [r for r in db.values() if all(w in f"{r['subj']} {r['from']} {r['snip']}".lower() for w in words)]
    hits.sort(key=lambda r: -r["t"])
    if not hits:
        return f"В локальной почте «{q}» не нашёл ({__import__('ru_plural').pl(len(db), 'письмо', 'письма', 'писем')} в индексе)."
    out = "\n".join(f"{time.strftime('%d.%m.%Y', time.localtime(r['t']))}: {r['subj'][:60]} — от {r['from'][:40]}" for r in hits[:n])
    try:
        import security
        out = security.wrap_external(out, "mail", limit=1500)
    except Exception:  # noqa: BLE001
        pass
    return f"Нашёл {len(hits)}, самые свежие:\n{out}"


def status() -> str:
    db = _load()
    if not db:
        return "Индекс почты пуст."
    ts = [r["t"] for r in db.values()]
    f = lambda x: time.strftime("%d.%m.%Y", time.localtime(x))  # noqa: E731
    return f"В индексе {__import__('ru_plural').pl(len(db), 'письмо', 'письма', 'писем')}, с {f(min(ts))} по {f(max(ts))}."


def _bg() -> None:
    try:
        msg = index()
        try:
            import altron as A
            A.progress(msg)
        except Exception:  # noqa: BLE001
            pass
    finally:
        _running[0] = False


RX_INDEX = re.compile(r"^(?:проиндексируй|обнови индекс)\s+(?:мою\s+)?(?:почту|письма)(?:\s+на маке|\s+apple mail)?\s*$", re.I)
RX_FIND = re.compile(r"^(?:найди|поищи|ищи)\s+(?:письм\w+\s+)?(?:в\s+локальной\s+почте|в\s+почте\s+(?:мака|на маке)|в\s+apple\s+mail)\s*[:\-—]?\s*(?P<q>.+)$", re.I)
RX_STAT = re.compile(r"^(?:статус|состояние)\s+индекса\s+почты\s*$", re.I)


def command(text: str, state: dict) -> str | None:
    t = re.sub(r"^(альтрон|altron)[,.\s]+", "", (text or "").strip(), flags=re.I).strip(" .!?")
    if RX_INDEX.match(t):
        if _DRY():
            return "[тест] индексирую"
        with _lock:
            if _running[0]:
                return "Уже индексирую, подождите."
            _running[0] = True
        threading.Thread(target=_bg, daemon=True).start()
        return "Индексирую почту в фоне, только чтение. Скажу, когда закончу."
    if m := RX_FIND.match(t):
        return search(m.group("q"))
    if RX_STAT.match(t):
        return status()
    return None


def selftest() -> bool:
    import shutil
    import tempfile
    os.environ["ALTRON_SELFTEST"] = "1"
    global DB
    old = DB
    tmp = Path(tempfile.mkdtemp())
    DB = tmp / "idx.json"
    ok = True
    try:
        box = tmp / "V10" / "acc" / "INBOX.mbox" / "Messages"
        box.mkdir(parents=True)
        body = ("From: Apple <no-reply@apple.com>\nSubject: Счёт от Apple\nDate: Tue, 02 Dec 2025 10:00:00 +0500\n"
                "Content-Type: text/plain; charset=utf-8\n\nВаш счёт на 1000 сум\n").encode("utf-8")
        (box / "1.emlx").write_bytes(str(len(body)).encode() + b"\n" + body + b"<plist></plist>")
        (box / "2.emlx").write_bytes(b"junk")
        ok &= "новых писем 1" in index(tmp)
        ok &= "Счёт от Apple" in search("счёт apple") and "не нашёл" in search("банан")
        ok &= index(tmp).startswith("Готово: новых писем 0")
        ok &= status().startswith("В индексе 1")
        ok &= command("привет", {}) is None and command("найди в локальной почте счёт", {}) is not None
    finally:
        DB = old
        shutil.rmtree(tmp, ignore_errors=True)
    return bool(ok)
