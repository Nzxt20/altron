"""Глаза Альтрона на экране — только по команде.

«что на экране», «прочитай это», «что за ошибка на экране», «нажми на <надпись>».
Снимок → локальный OCR (Apple Vision, 0,3 с) → если на экране пароли/банк — в облако НЕ отправляем →
иначе Claude Sonnet → Haiku (платно) → Gemini flash-lite → OpenRouter :free → локальная gemma3 (только если хватает ОЗУ).
Снимок живёт только во время ответа и сразу удаляется.
"""
from __future__ import annotations

import base64
import re
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_URL = "https://api.anthropic.com/v1"     # Claude (платно, умнее) — первым, ~3 с
CLAUDE = ("claude-sonnet-5-5", "claude-haiku-5-5")
GEMINI = "gemini-3.5-flash-lite"
OR_FREE = "google/gemma-4-26b-a4b-it:free"
LOCAL = "gemma3:4b"
SHORT = "Отвечай только по-русски, коротко: 2–4 предложения, без списков и markdown."

ASK = {
    "look": "Что сейчас на экране? Главное, без мелочей.",
    "read": "Прочитай главный текст на экране (в активном окне): перескажи суть, важные цифры и имена — дословно.",
    "error": "Найди на экране ошибку или предупреждение. Скажи, что за ошибка, почему она скорее всего возникла и что сделать.",
}

# «что на экране», «посмотри на экран», «прочитай это», «что за ошибка на экране»…
LOOK = re.compile(r"(посмотри|глянь|взгляни|что)\b.{0,15}(экран|на экране)|^(что|опиши) (ты )?видишь")
READ = re.compile(r"^(прочитай|прочти|зачитай)\s+(это|вот это|экран|с экрана|что на экране|текст на экране|окно)\b")
ERROR = re.compile(r"(что|какая)( это)?( за)? ошибк\w*.{0,15}(экран|тут|здесь|окн)|ошибк\w* на экране|"
                   r"почему ошибка$|что за ошибка$")
CLICK = re.compile(r"^(нажми|кликни|щ[её]лкни|жми|ткни)\s+(на\s+)?(кнопку\s+|ссылку\s+|пункт\s+)?[«\"']?(.+?)[»\"']?[.!]?$")

# Признаки паролей и банков: такое в облако не уходит
_SECRET_WORDS = re.compile(
    r"парол|password|passcode|passwort|код из смс|одноразов\w* код|one-time code|\b2fa\b|cvv|cvc|"
    r"номер карты|card number|срок действия карты|iban|\bpin\b|пин-код|"
    r"банк|bank|uzcard|humo|kapital|payme|сбер|тинькофф|т-банк|visa\b|mastercard|"
    r"seed phrase|recovery phrase|сид-фраз|private key|api[ _-]?key|secret key|•{4,}|\*{6,}|"
    r"verification code|security code|код подтвержд\w*|tasdiqlash kodi|\b(code|код|kod)\b\D{0,20}\b\d{4,8}\b", re.I)


class _SecretRx:
    """#271: слова-признаки + номер карты (13–19 цифр, проверка Луна). Интерфейс как у re: .search(text)."""
    pattern = _SECRET_WORDS.pattern

    def search(self, text):
        t = str(text or "")
        m = _SECRET_WORDS.search(t)
        if m:
            return m
        try:
            from security import CARD_RX, luhn_ok
        except Exception:  # noqa: BLE001
            return None
        return next((c for c in CARD_RX.finditer(t) if luhn_ok(c.group(0))), None)


SECRET = _SecretRx()
SECRET_APPS = ("passwords", "пароли", "keychain", "связка ключей", "1password", "bitwarden", "lastpass", "kapital", "payme")
RISKY_CLICK = re.compile(r"удал|delete|remove|отправ|send|опубликов|publish|post\b|купи|оплат|pay|buy|order|заказ|"
                         r"подтверд|confirm|перевед|transfer|выйти|sign out|log ?out|стереть|erase|format|сброс|reset|"
                         # #252: диалоги подтверждения, установка, корзина, питание, подписки, узбекский
                         r"submit|allow|разреш|install|установ|^\s*ok\s*$|\bок\b|trash|корзин|shut ?down|выключ|"
                         r"restart|перезагр|accept|принять|принима|subscribe|подписат|checkout|оформ|share|поделит|"
                         r"замен|replace|не сохран|don.?t save|discard|yubor|o.?chir|to.?la|tasdiq|sotib ol|"
                         r"ruxsat|o.?rnat", re.I)


def _log(kind: str, **kw) -> None:
    try:
        import altron
        altron.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


# ---------- снимок ----------
def _front_app() -> str:
    try:
        from AppKit import NSWorkspace
        return str(NSWorkspace.sharedWorkspace().frontmostApplication().localizedName() or "")
    except Exception:  # noqa: BLE001
        return ""


def capture() -> Path | None:
    """Снимок главного экрана во временный файл (удалить через forget)."""
    fd, name = tempfile.mkstemp(prefix="altron-screen-", suffix=".png", dir=ROOT / "cache")
    import os
    os.close(fd)
    p = Path(name)
    subprocess.run(["screencapture", "-x", "-C", "-m", str(p)], check=False, timeout=10)
    if not p.exists() or p.stat().st_size < 1000:
        forget(p)
        return None
    try:   # 03.12: пустой (одноцветный/чёрный) кадр — как «нет доступа к записи экрана»
        import mac_hands
        if mac_hands.is_blank(p):
            _log("screen_blank_frame")
            forget(p)
            return None
    except Exception:  # noqa: BLE001
        pass
    return p


def forget(*paths: Path | None) -> None:
    for p in paths:
        try:
            if p:
                p.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass


def ocr(p: Path) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Локальный OCR (Apple Vision): [(текст, (x, y, w, h) в долях, начало — левый верх)]."""
    try:
        import Vision
        from Foundation import NSURL
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(0)               # точный: ~0,3 с, кириллица читается
        req.setRecognitionLanguages_(["ru-RU", "en-US"])
        req.setUsesLanguageCorrection_(False)
        h = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(p)), None)
        h.performRequests_error_([req], None)
        out = []
        for r in req.results() or []:
            b = r.boundingBox()
            out.append((str(r.topCandidates_(1)[0].string()),
                        (b.origin.x, 1 - b.origin.y - b.size.height, b.size.width, b.size.height)))
        return out
    except Exception as e:  # noqa: BLE001
        _log("screen_ocr_error", error=str(e)[:200])
        return []


def secret_reason(text: str, app: str = "") -> str:
    """Почему экран нельзя отправлять в облако ('' — можно)."""
    try:   # 03.12 jarvis-security: пауза сенсоров (режим приватности) и приватные окна (банк, пароли, кошельки)
        import security, security_ops
        if security_ops._state().get("privacy"):
            return "включён режим приватности"
        if security.is_private(app, text[:300]):
            return f"приватное окно «{app}»"
    except Exception:  # noqa: BLE001
        pass
    if any(a in app.lower() for a in SECRET_APPS):
        return f"открыто «{app}»"
    m = SECRET.search(text)
    if not m:
        return ""
    if re.search(r"\d{4}", m.group(0)):     # #271/#270: номер карты и коды не повторяем в ответе
        return "на экране номер карты или код"
    word = re.match(r"[\w•*-]*", text[m.start():]).group(0) or m.group(0)
    return f"на экране «{word[:30]}»"


def _small_jpeg(p: Path) -> Path:
    j = p.with_suffix(".jpg")
    subprocess.run(["sips", "-Z", "1280", "-s", "format", "jpeg", "-s", "formatOptions", "60", str(p), "--out", str(j)],
                   capture_output=True, check=False, timeout=10)
    return j if j.exists() else p


# ---------- зрение ----------
def _cloud(img: Path, prompt: str) -> tuple[str, str]:
    import llm_pool as P
    b = base64.b64encode(img.read_bytes()).decode()
    mime = "image/jpeg" if img.suffix == ".jpg" else "image/png"
    content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b}"}}]
    last = ""
    claude = P._key("anthropic.key")
    for url, key, model, timeout in ((CLAUDE_URL, claude, CLAUDE[0], 10), (CLAUDE_URL, claude, CLAUDE[1], 10),
                                     (P.GEMINI_URL, P._key("gemini.key"), GEMINI, 12),
                                     (P.OR_URL, P._key("openrouter.key"), OR_FREE, 20)):
        if not key:
            continue
        body = {"model": model, "max_tokens": 300, "messages": [{"role": "user", "content": content}]}
        if not model.startswith("claude"):          # новые Claude не принимают temperature
            body["temperature"] = 0.2
        try:
            r = httpx.post(f"{url}/chat/completions", timeout=timeout, headers={"Authorization": f"Bearer {key}"},
                           json=body)
            if r.status_code == 200:
                out = (r.json()["choices"][0]["message"].get("content") or "").strip()
                if out:
                    return out, model
            last = f"{model}: {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = f"{model}: {e}"
    raise RuntimeError(last or "нет ключей")


def _free_ram_gb() -> float:
    try:
        vm = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
        page = int(re.search(r"page size of (\d+)", vm).group(1))
        n = sum(int(re.search(rf"{k}:\s+(\d+)", vm).group(1)) for k in ("Pages free", "Pages inactive", "Pages speculative"))
        return n * page / 2**30
    except Exception:  # noqa: BLE001
        return 0.0


def _local(img: Path, prompt: str) -> str:
    """Локальные глаза — только если хватает памяти; модель сразу выгружается."""
    if _free_ram_gb() < 5:
        raise RuntimeError("мало свободной памяти для локальной модели")
    import altron
    r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=120, json={
        "model": altron.CFG.get("vision", LOCAL), "stream": False, "keep_alive": 0,
        "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(img.read_bytes()).decode()]}]})
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def see(kind: str = "look", question: str = "") -> str:
    """Снимок → ответ. kind: look | read | error."""
    t0 = time.time()
    try:   # 03.12 release: распознавание 5–7 с — первое слово сразу
        import altron
        altron.progress("Смотрю на экран.")
    except Exception:  # noqa: BLE001
        pass
    shot = capture()
    if not shot:
        return "Не вижу экран: дайте Альтрону доступ в Настройки → Конфиденциальность → Запись экрана."
    small = None
    try:
        app = _front_app()
        lines = ocr(shot)
        text = "\n".join(s for s, _ in lines)
        prompt = (f"Вопрос хозяина: {question}\n" if question else "") + ASK.get(kind, ASK["look"]) + \
            (f" Активное приложение: {app}." if app else "") + "\n" + SHORT
        why = secret_reason(text, app)
        small = _small_jpeg(shot)
        if why:
            try:
                ans, via = _local(small, prompt), "local"
            except Exception:  # noqa: BLE001
                _log("screen", what=kind, private=why, sec=round(time.time() - t0, 2))
                return f"В облако экран не отправляю: {why} — похоже на пароли или банк. Закройте это окно и спросите ещё раз."
        else:
            try:
                ans, via = _cloud(small, prompt)
            except Exception as e:  # noqa: BLE001
                try:
                    ans, via = _local(small, prompt), "local"
                except Exception:  # noqa: BLE001
                    if kind == "read" and text:
                        return "Глаза в облаке недоступны, читаю как есть: " + " ".join(text.split())[:600]
                    return f"Глаза сейчас недоступны ({str(e)[:80]})."
        ans = re.sub(r"[*#`_]+", "", ans).strip()
        _log("screen", what=kind, via=via, sec=round(time.time() - t0, 2), answer=ans[:200])
        return ans
    finally:
        forget(shot, small)


# ---------- «нажми на …» ----------
def find_text(lines, target: str):
    """Лучшее совпадение надписи на экране: (строка, рамка) или None."""
    want = " ".join(re.sub(r"[^\w ]+", " ", target.lower().replace("ё", "е")).split())
    best, score = None, 0.0
    from difflib import SequenceMatcher
    for s, box in lines:
        have = " ".join(re.sub(r"[^\w ]+", " ", s.lower().replace("ё", "е")).split())
        if not have:
            continue
        if have == want:
            sc = 3.0
        elif re.search(rf"(^|\s){re.escape(want)}(\s|$)", have):
            sc = 2.0 + len(want) / max(len(have), 1)       # короче строка — вероятнее кнопка
        else:
            sc = SequenceMatcher(None, want, have).ratio()
            if sc < 0.75:
                continue
        if sc > score:
            best, score = (s, box), sc
    return best


def _click_at(x: float, y: float) -> None:
    import Quartz
    tok = None
    try:   # 03.12: не кликать по своему окну/под перекрытием; сверка цели до/после
        import mac_hands
        tok = mac_hands.pre_click(x, y)
        if tok is None:
            return
    except Exception:  # noqa: BLE001
        pass
    pt = Quartz.CGPointMake(x, y)
    for ev in (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
        e = Quartz.CGEventCreateMouseEvent(None, ev, pt, Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, e)
        time.sleep(0.03)
    if tok:
        try:
            mac_hands.post_click(tok)
        except Exception:  # noqa: BLE001
            pass


def click(target: str, state: dict, ax: bool = True) -> str:
    """02.12: сначала дерево Accessibility (mac_ax, AXPress с проверкой «до/после»), OCR — запасной путь."""
    import mac_ui
    if not mac_ui.trusted():
        return mac_ui.NEED_AX
    if ax:
        try:
            import mac_ax
            return mac_ax.press(target, state, fallback=True)
        except Exception as e:  # noqa: BLE001
            _log("ax_click_error", error=str(e)[:200])
    shot = capture()
    if not shot:
        return "Не вижу экран: нужен доступ «Запись экрана» для Альтрона."
    try:
        hit = find_text(ocr(shot), target)
    finally:
        forget(shot)
    if not hit:
        return f"Не нашёл на экране «{target}»."
    s, (x, y, w, h) = hit
    from AppKit import NSScreen
    fr = NSScreen.mainScreen().frame()
    px, py = fr.origin.x + (x + w / 2) * fr.size.width, (y + h / 2) * fr.size.height
    _log("screen_click", target=target, found=s, x=round(px), y=round(py))
    if RISKY_CLICK.search(s) or RISKY_CLICK.search(target):
        import guard
        return guard.ask(state, f"нажать «{s}» на экране", lambda: (_click_at(px, py), "Нажал.")[1], risk="high")
    _click_at(px, py)
    return f"Нажал «{s[:40]}»."


def handle(t: str, low: str, state: dict) -> str | None:
    low = low.strip(" .!?")
    import mac_extra   # 02.12: выделенный текст, камера, меню приложения, «что тут можно нажать»
    r = mac_extra.early(t, low, state)
    if r:
        return r
    if ERROR.search(low):
        return see("error", t)
    if READ.search(low):
        return see("read", t)
    m = CLICK.match(low)
    if m:
        import mac_ui
        what = m.group(4).strip(" .")
        if m.group(3) is None and what in mac_ui.SAY_KEY:      # «нажми enter» — это клавиша
            return None
        return click(t[m.start(4):m.end(4)].strip(" .«»\"'") or what, state)
    if LOOK.search(low):
        return see("look", t)
    return None
