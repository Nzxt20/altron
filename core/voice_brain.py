"""«Голосовой мозг»: как Альтрон отвечает, когда говорит вслух.

Ответ для уха, а не для глаз: коротко, разговорно, без markdown/ссылок/списков,
числа и сокращения словами; длинное — суть и вопрос «Рассказать подробнее?».
Подключается из listen.py: messages() вместо altron.build_messages(), speakable() перед синтезом.
"""
from __future__ import annotations

import re
import time

VOICE_RU = (
    "Сейчас ГОЛОСОВОЙ разговор: твой ответ сразу озвучивается вслух. Правила для голоса:\n"
    "- Говори как живой человек в разговоре: 1–2 коротких предложения, до 30 слов. Первое предложение — сразу суть, "
    "короткое (до 10 слов).\n"
    "- Никакого markdown: без звёздочек, решёток, списков, нумерации, таблиц, кода, эмодзи и ссылок. "
    "Если нужна ссылка — скажи, что пришлёшь её в окно.\n"
    "- Числа, даты, проценты, единицы и сокращения пиши СЛОВАМИ, как их произносят: «в две тысячи седьмом году», "
    "«пятнадцать процентов», «шестнадцать гигабайт», «то есть», а не «2007 г.», «15%», «16 ГБ», «т.е.».\n"
    "- Если тема большая или просят подробно — скажи суть в 2–3 предложениях и закончи вопросом "
    "«Рассказать подробнее?». Если хозяин отвечает «да», «подробнее», «давай» — продолжай следующими 3–5 предложениями.\n"
    "- Не начинай каждый ответ с имени хозяина и не заканчивай вопросом «чем ещё помочь».\n"
    "- Если не расслышал или фраза бессмысленная — коротко переспроси одной фразой.\n"
    "- Ты Альтрон, голосовой помощник на MacBook хозяина (как Джарвис), говоришь о себе в мужском роде. "
    "Приложения на телефоне у тебя нет. НИКОГДА не говори, что что-то отправил, открыл, настроил или сделал, "
    "если это сделала не команда, — в этом разговоре ты только отвечаешь словами. Не умеешь — честно скажи "
    "«пока не умею» и предложи, что можно сделать вместо этого.\n"
    "- Просят напомнить, поставить или сделать — а ответ пишешь ты, значит команда НЕ сработала. Не говори «напомню», "
    "«поставил», «сделаю»: скажи «не смог поставить» и подскажи фразу, например «напомни завтра в десять ноль одну дать отчёт». "
    "На «я же говорил» отвечай по списку договорённостей выше, честно."
)
VOICE_UZ = (
    "Hozir OVOZLI suhbat: javobing darhol ovoz chiqarib o'qiladi. Xo'jayin o'zbekcha gapiryapti — "
    "o'zbek tilida, lotin yozuvida javob ber (o', g', sh, ch harflari bilan).\n"
    "- Jonli suhbatdagidek gapir: 1–2 qisqa gap, 30 so'zgacha. Birinchi gap — darhol mohiyat.\n"
    "- Markdown, ro'yxat, havola, emoji ishlatma.\n"
    "- Raqamlar, sanalar va qisqartmalarni SO'Z bilan yoz: «o'n besh foiz», «ikki ming yettinchi yil».\n"
    "- Mavzu katta bo'lsa — mohiyatni 2–3 gapda ayt va «Batafsil aytib beraymi?» deb so'ra."
)


UZ_TEXT = re.compile(r"[ўқғҳЎҚҒҲ]|\b\w*[og][\'ʻ’`]\w*|\b(nima|qanday|qanaqa|bugun|ertaga|havo|salom|assalomu|rahmat|"
                     r"iltimos|qil|qiling|menga|sen|siz|kerak|soat|necha|qayer|qachon|nega|yaxshi|qo'y|och|yop)\b", re.I)


def _lang(text: str, lang: str | None) -> str | None:
    """03.12 brain: Whisper на короткой русской фразе иногда ставит «uz» — тогда ответ шёл по-узбекски.
    Узбекский — только если язык пользователя uz или в самой фразе есть узбекские слова/буквы."""
    if lang != "uz":
        return lang
    try:
        import owner
        if owner.language() == "uz":
            return lang
    except Exception:  # noqa: BLE001
        pass
    return lang if UZ_TEXT.search(text or "") else "ru"


def rules(lang: str | None) -> str:
    return VOICE_UZ if lang == "uz" else VOICE_RU


def messages(text: str, lang: str | None = None, memory_chars: int = 1500, history: int = 6) -> list[dict]:
    """Обычные сообщения мозга (характер, память, история) + правила голоса прямо перед вопросом.
    Для голоса память и история короче: у бесплатного Groq лимит 8000 токенов в минуту на модель,
    полный запрос (~5 тыс. токенов) после двух вопросов подряд упирался в «429» и ждал запасной мозг 10+ с."""
    import altron as A
    lang = _lang(text, lang)
    hist = dialog_history()
    if hist and hist[-1]["role"] == "user" and hist[-1]["content"] == text.strip():
        hist = hist[:-1]
    msgs = A.build_messages(text, history=hist, light=len(text.split()) <= 12)   # голос: короткий промпт — быстрее
    head = [m for m in msgs[:-1] if m["role"] == "system"]
    talk = [m for m in msgs[:-1] if m["role"] != "system"][-history:]
    for m in head:
        if m["content"].startswith("Из твоей памяти") and len(m["content"]) > memory_chars:
            m["content"] = m["content"][:memory_chars].rsplit("\n", 1)[0] + "\n…"
    extra = rules(lang)
    vl = A.STATE.get("voice_lang")
    if vl and vl != "ru":                             # «говори по-испански» (voice_extra)
        import voice_extra
        extra += f"\nОтвечай только на {voice_extra.LANG_NAME.get(vl, vl)} языке."
    if A.STATE.get("voice_persona"):                  # практика языка и т.п. (voice_extra)
        extra += "\n" + A.STATE["voice_persona"]
    mood = A.STATE.get("voice_mood")
    if mood and time.time() - mood[0] < 60:
        import voice_extra
        hint = voice_extra.mood_hint(mood[1])
        if hint:
            extra += "\n" + hint
    if A.CFG.get("tts_emotion", True) and "v3" in str(A.CFG.get("elevenlabs_model", "")):
        extra += "\nМожно изредка ставить метки эмоций: [смеётся], [шёпотом], [вздыхает] — только к месту."
    return head + talk + [{"role": "system", "content": extra}, msgs[-1]]


# ---------- быстрый мозг для голоса ----------
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
# (поставщик, модель, доп. параметры) — по порядку; занятая/исчерпанная модель пропускается.
# 20b первой: первый токен ~0,45 с и свой лимит (120b постоянно занята YouTube-школой и самопроверкой).
A_MODEL = "claude-haiku-5-5"
VOICE_MODELS = [("groq", "openai/gpt-oss-20b", {"reasoning_effort": "low"}),
                ("groq", "openai/gpt-oss-120b", {"reasoning_effort": "low"}),
                # Claude Haiku — умный и быстрый (~1 с), без дневного лимита; только если есть config/anthropic.key.
                # Ответы Claude в обучение altron-4b НЕ идут (NO_TRAIN).
                ("anthropic", A_MODEL, {}),
                ("gemini", "gemini-3.5-flash-lite", {}),          # первый токен 0,5–0,8 с (замер 30.11); в обучение не берём
                ("openai", "gpt-6-luna", {"reasoning_effort": "low"}),   # платный; первый токен ~1,6 с; в обучение не берём
                ("groq", "qwen/qwen3.8-27b", {"reasoning_effort": "none"})]
from voice import NET  # noqa: E402 — общая пометка «интернет лежит» для мозга и голоса
LAST = {"provider": "", "model": ""}      # кто ответил последним (ответы Gemini не учим — условия Google)
_busy_until: dict[str, float] = {}     # модель → когда снова можно (после «429» или почти пустого лимита)
_left: dict[str, tuple[int, float]] = {}   # модель → (остаток токенов в минуту, когда обновится)


def _secs(v: str | None, default: float) -> float:
    """«577ms», «7.66s», «1m2.5s», «20» → секунды."""
    if not v:
        return default
    m = re.fullmatch(r"(?:(\d+)m)?(?:([\d.]+)s)?(?:([\d.]+)ms)?", v.strip())
    if m and any(m.groups()):
        return int(m[1] or 0) * 60 + float(m[2] or 0) + float(m[3] or 0) / 1000
    try:
        return float(v)
    except ValueError:
        return default


def _fold(msgs: list[dict]) -> list[dict]:
    """04.12 night: Gemini-lite не видит свежие данные отдельным system — см. claude_fast.gemini_fold."""
    try:
        import claude_fast
        return claude_fast.gemini_fold(msgs)
    except Exception:  # noqa: BLE001
        return msgs


def _ready(model: str, need: int) -> bool:
    """Можно ли сейчас звать модель: не в «429» и лимита хватит на этот запрос."""
    import time
    now = time.time()
    if _busy_until.get(model, 0) > now:
        return False
    left, reset = _left.get(model, (10 ** 6, 0.0))
    return left >= need or reset <= now


def _endpoint(provider: str):
    """(url, ключ) поставщика или None, если ключа нет."""
    import altron as A
    if provider == "groq":
        gq = A.CFG.get("groq") or {}
        k = A.ROOT / gq.get("key_file", "config/groq.key")
        return (gq["url"], k.read_text().strip()) if gq and k.exists() else None
    if provider == "openai":
        k = A.ROOT / "config" / "openai.key"
        return ("https://api.openai.com/v1", k.read_text().strip()) if k.exists() and k.read_text().strip() else None
    if provider == "anthropic":           # OpenAI-совместимый вход Anthropic (поток, max_tokens, temperature)
        import claude_fast                # 03.12 brain: ключ из config/, папки ключей или ANTHROPIC_API_KEY
        k = claude_fast.key()
        return ("https://api.anthropic.com/v1", k) if k else None
    if provider == "gemini":
        k = A.ROOT / "config" / "gemini.key"
        return (GEMINI_URL, k.read_text().strip()) if k.exists() and k.read_text().strip() else None
    return None


def voice_offline() -> bool:
    import voice
    return voice.offline()


def warm() -> None:
    """Держать соединения с поставщиками голосового мозга тёплыми (вызывается из listen.warm)."""
    import altron as A
    import httpx
    if "voice_http" not in A.STATE:
        A.STATE["voice_http"] = httpx.Client(timeout=httpx.Timeout(30, connect=5))
    for provider in ("groq", "gemini"):
        ep = _endpoint(provider)
        if ep:
            try:
                A.STATE["voice_http"].get(f"{ep[0]}/models", headers={"Authorization": f"Bearer {ep[1]}"})
            except Exception:  # noqa: BLE001
                pass
    try:                                    # ElevenLabs: тот же клиент, что синтез речи (voice.eleven_stream)
        import voice
        key = A.ROOT / "config" / "elevenlabs.key"
        if key.exists() and not voice.offline():
            if voice._http["c"] is None:
                voice._http["c"] = httpx.Client(timeout=httpx.Timeout(30, connect=4))
            voice._http["c"].get("https://api.elevenlabs.io/v1/models", headers={"xi-api-key": key.read_text().strip()},
                                 timeout=5)
    except Exception:  # noqa: BLE001
        pass


def stream(msgs: list[dict], max_tokens: int = 450, temperature: float = 0.5):
    """Ответ кусочками для голоса: Groq 20b → 120b → OpenAI gpt-6-luna → Gemini flash-lite → qwen → запасной мозг.
    «429»/«503» — модель пропускается 60–120 с; остаток лимита Groq смотрим заранее (x-ratelimit)."""
    import json
    import time

    import altron as A
    import httpx
    clean = [{**m, "content": m["content"].replace(" /no_think", "")} for m in msgs]
    LAST.update(provider="", model="")
    net_errors = 0
    import voice
    if A.STATE.get("smart") and not voice.offline():
        if "voice_http" not in A.STATE:
            A.STATE["voice_http"] = httpx.Client(timeout=httpx.Timeout(30, connect=5))
        first = A.CFG.get("voice_llm", "openai/gpt-oss-20b")
        models = [m for m in VOICE_MODELS if m[1] == first] + [m for m in VOICE_MODELS if m[1] != first]
        # примерно токенов на запрос: русский ≈ 3 символа/токен + ответ; меньше 3000 в остатке — не ждём «429»
        need = max(3000, sum(len(m["content"]) for m in clean) // 3 + max_tokens)
        net_failed: list[str] = []
        # 04.12 night (хозяин: «думает 3–5 с — сразу следующая»): Claude первым, но гонкой — молчит 0,8 с или 429/529 →
        # параллельно следующая готовая модель (Gemini ~1 с / Groq), кто первым дал слово — тот и говорит.
        # 03.12 brain: у нового пользователя нет ключа Groq — Claude первым (гонкой), а не третьим по списку
        models = [m for m in models if m[0] != "groq" or _endpoint("groq")] or models
        if models and models[0][0] == "anthropic" and _ready(models[0][1], need) and _endpoint("anthropic"):
            import claude_fast
            backups = [m for m in models[1:] if m[0] in ("gemini", "groq") and _endpoint(m[0]) and _ready(m[1], need)]
            backups.sort(key=lambda m: m[0] != "gemini")   # Gemini стабильнее Groq (у бесплатного Groq частые 429)
            tmo = httpx.Timeout(30, connect=2.5, read=6)

            def _claude():
                try:
                    yield from claude_fast.stream(clean, models[0][1], max_tokens, tmo)
                except claude_fast.Busy as e:
                    _busy_until[models[0][1]] = time.time() + (60 if e.status in (429, 529) else 1800)
                    A.log("voice_llm_busy", model=models[0][1], status=e.status)
                    raise

            def _compat(provider: str, model: str, extra: dict):
                url, key = _endpoint(provider)
                with A.STATE["voice_http"].stream(
                        "POST", f"{url}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=tmo,
                        json={"model": model, "messages": _fold(clean) if provider == "gemini" else clean, "stream": True,
                              "max_tokens": max_tokens,
                              "temperature": temperature, **extra}) as r:
                    if r.status_code in (429, 503):
                        _busy_until[model] = time.time() + max(60.0, min(1800.0, _secs(r.headers.get("retry-after"), 60)))
                        A.log("voice_llm_busy", model=model, status=r.status_code, wait=r.headers.get("retry-after"))
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                            continue
                        d = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta", {}).get("content")
                        if d:
                            yield d
            makers = [(f"anthropic:{models[0][1]}", _claude)] + \
                [(f"{p}:{md}", (lambda p=p, md=md, ex=ex: _compat(p, md, ex))) for p, md, ex in backups[:3]]
            if not backups:   # 03.12 brain: только Claude — повтор лишь при зависании (5 с без слова), первый отменяется
                makers.append((f"anthropic:{models[0][1]}", _claude, {"after": 5.0, "cancel_prev": True}))
            info: dict = {}
            t0, got = time.time(), False
            try:
                for d in claude_fast.race(makers, hedge_after=0.8, hedge_max=4, info=info):
                    if not got:
                        prov, _, mdl = info.get("won", ":").partition(":")
                        LAST.update(provider=prov, model=mdl)
                    got = True
                    yield d
            except Exception as e:  # noqa: BLE001 — все в гонке упали: дальше обычная цепочка
                A.log("voice_llm_error", model="race", error=str(e)[:200])
            for name, e in info.get("errors", []):
                if not isinstance(e, claude_fast.Busy):
                    A.log("voice_llm_error", model=name, error=str(e)[:200])
                    k = name.split(":", 1)[1]
                    _busy_until[k] = max(_busy_until.get(k, 0), time.time() + 60)
            if got:
                A.log("llm", smart=True, model=info.get("won"), stream=True, voice=True, race=True,
                      secs=round(time.time() - t0, 1), prompt=msgs[-1]["content"][:200])
                return
        for attempt in (0, 1):
            dead: set[str] = set()
            if attempt:
                if not net_errors:
                    break
                for m in net_failed:             # не ответили из-за сети, а не лимита — дать второй шанс
                    _busy_until.pop(m, None)
                net_errors = 0
                A.log("voice_retry", models=net_failed[:4])
            for provider, model, extra in models:
                ep = _endpoint(provider)
                if provider in dead or not ep or not _ready(model, need):
                    continue
                url, key = ep
                t0, got = time.time(), False
                try:
                    # ждать первый кусок не дольше 3 с (Gemini) / 6 с (Groq): иначе — следующая модель
                    tmo = httpx.Timeout(30, connect=6, read=12) if attempt else \
                        httpx.Timeout(30, connect=2.5, read=3 if provider == "gemini" else 6)
                    if provider == "anthropic":   # 03.12: родной API Anthropic — первое слово ~1,2 с (см. claude_fast.py)
                        import claude_fast
                        try:
                            for d in claude_fast.stream(clean, model, max_tokens, tmo):
                                if not got:
                                    LAST.update(provider=provider, model=model)
                                got = True
                                yield d
                        except claude_fast.Busy as e:
                            _busy_until[model] = time.time() + (60 if e.status in (429, 529) else 1800)
                            A.log("voice_llm_busy", model=model, status=e.status)
                            continue
                    else:
                        with A.STATE["voice_http"].stream(
                                "POST", f"{url}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=tmo,
                                json={"model": model, "messages": clean, "stream": True,
                                      ("max_completion_tokens" if provider == "openai" else "max_tokens"): max_tokens,
                                      **({} if provider in ("openai", "anthropic") else {"temperature": temperature}), **extra}) as r:
                            if provider == "openai" and r.status_code in (401, 402, 403, 429):   # лимит/нет денег/ключа
                                _busy_until[model] = time.time() + 1800   # 01.12: баланс OpenAI пуст — не стучаться каждые 10 мин
                                A.log("voice_llm_busy", model=model, status=r.status_code, wait="1800")
                                continue
                            if r.status_code in (429, 503):   # лимит / «high demand»: пропустить минуту (до 2 мин)
                                wait = max(60.0, min(1800.0, _secs(r.headers.get("retry-after"), 60)))   # как велит Groq, до 30 мин
                                _busy_until[model] = time.time() + wait
                                A.log("voice_llm_busy", model=model, status=r.status_code, wait=r.headers.get("retry-after"))
                                continue
                            left = r.headers.get("x-ratelimit-remaining-tokens")
                            if left and left.isdigit():
                                _left[model] = (int(left), time.time() + _secs(r.headers.get("x-ratelimit-reset-tokens"), 60))
                            r.raise_for_status()
                            for line in r.iter_lines():
                                if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                                    continue
                                d = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta", {}).get("content")
                                if d:
                                    if not got:
                                        LAST.update(provider=provider, model=model)
                                    got = True
                                    yield d
                    if got:
                        A.log("llm", smart=True, model=f"{provider}:{model}", stream=True, voice=True,
                              secs=round(time.time() - t0, 1), prompt=msgs[-1]["content"][:200])
                        return
                except Exception as e:  # noqa: BLE001
                    A.log("voice_llm_error", model=model, error=str(e)[:200])
                    if got:
                        return
                    _busy_until[model] = time.time() + 60
                    if isinstance(e, (httpx.TimeoutException, httpx.NetworkError)):
                        net_errors += 1
                        net_failed.append(model)
                        dead.add(provider)            # тот же сервер — его другие модели в этом круге не ждём
                        # 30.11 23:30: Wi-Fi мигал — один таймаут Groq, и голос минуту отвечал «нет интернета».
                        # Теперь: сначала другие поставщики (другие серверы), потом второй круг с терпеливыми таймаутами
                        if attempt and net_errors >= 2:
                            NET["bad_until"] = time.time() + 20
                            A.log("voice_net_bad", secs=20)
                            break
                        if not attempt and net_errors >= 3:
                            break
    import offline_gate
    if voice.offline() and offline_gate.allowed():   # без интернета — офлайн-мозг на Mac, не ждать облака
        LAST.update(provider="offline", model="")
        # сторож netwatch прогрел модель, но первая загрузка из свопа бывает долгой — ждём дольше
        lim = A.CFG.get("voice_offline_secs", 45)
        small = _compact(msgs)               # офлайн-модели — короткий запрос: 1,4 с вместо 20 с
        yield from _ollama_stream(small, max_tokens, temperature, lim)   # поток: первое предложение сразу
        return
    # всё в лимите — запасной мозг (FreeLLMAPI → офлайн) без ещё одной попытки Groq
    LAST.update(provider="fallback", model="")
    yield strip_reasoning(_capped(lambda: A.llm(msgs, max_tokens, temperature), offline=False))


SORRY = "Связь с мозгом сейчас сорвалась. Повтори, пожалуйста, через пару секунд."


def _compact(msgs: list[dict]) -> list[dict]:
    """Короткий запрос для офлайн-мозга: характер в одну строку + последние 4 реплики + вопрос."""
    import altron as A
    uz = any("o'zbek" in m["content"].lower() for m in msgs if m["role"] == "system")
    head = (f"Ты {A.CFG['name']}, личный ИИ хозяина {A.CFG['owner']}. Сейчас нет интернета, ты работаешь на Mac. "
            + ("Javob o'zbek tilida, lotin yozuvida. " if uz else "Отвечай по-русски. ")
            + "1–2 коротких предложения, без markdown, числа словами. Не знаешь — честно скажи.")
    talk = [m for m in msgs[:-1] if m["role"] != "system"][-4:]
    return [{"role": "system", "content": head}] + talk + [msgs[-1]]


def _ollama(msgs: list[dict], max_tokens: int, temperature: float, limit: float) -> str:
    """Офлайн-мозг (Ollama на Mac) напрямую и с таймаутом: глобальный «умный режим» не трогаем."""
    import altron as A
    import httpx
    c = A.CFG["brain"]
    import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
    r = httpx.post(c["url"].replace("/v1", "") + "/api/chat", timeout=httpx.Timeout(limit, connect=2), json={
        "model": c["model"], "messages": msgs, "stream": False, "think": False, "keep_alive": "10m",
        "options": {"num_predict": max_tokens, "temperature": temperature}})
    r.raise_for_status()
    return (r.json().get("message") or {}).get("content", "")


def _ollama_stream(msgs: list[dict], max_tokens: int, temperature: float, limit: float):
    """Офлайн-мозг потоком: первый кусок ждём не дольше limit секунд, дальше — по мере генерации."""
    import json

    import altron as A
    import httpx
    c = A.CFG["brain"]
    got = False
    try:
        import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
        with httpx.stream("POST", c["url"].replace("/v1", "") + "/api/chat",
                          timeout=httpx.Timeout(limit, connect=2), json={
                              "model": c["model"], "messages": msgs, "stream": True, "think": False,
                              "keep_alive": "60m", "options": {"num_predict": max_tokens, "temperature": temperature}}) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                d = (json.loads(line).get("message") or {}).get("content", "") if line.strip() else ""
                if d:
                    got = True
                    yield d
        LAST.update(provider="offline", model=c["model"])
    except Exception as e:  # noqa: BLE001
        A.log("voice_llm_error", model="offline", error=str(e)[:200])
    if not got:
        yield SORRY


def _capped(call, offline: bool, limit: float | None = None) -> str:
    """Запасной мозг не дольше limit секунд (Ollama/FreeLLMAPI бывают висят минутами),
    иначе — короткое честное «нет связи», чтобы голос не молчал."""
    import threading

    import altron as A
    limit = limit or A.CFG.get("voice_fallback_secs", 25)
    out: list[str] = []

    def run() -> None:
        try:
            if not offline:
                A.STATE["_skip_groq"] = True       # Groq уже не ответил — не пробовать его снова
            out.append(call())
        except Exception as e:  # noqa: BLE001
            A.log("voice_llm_error", model="offline" if offline else "fallback", error=str(e)[:200])
        finally:
            if not offline:
                A.STATE.pop("_skip_groq", None)

    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(limit)
    if out and out[0]:
        return out[0]
    A.log("voice_llm_error", model="fallback", error=f"нет ответа за {limit} с")
    return SORRY


NO_TRAIN = {"gemini": "·Gemini", "openai": "·OpenAI", "anthropic": "·Claude"}   # пометка в memory/dialogs: learn.pairs() такое не берёт


def record_reply(text: str) -> None:
    """Записать ответ Альтрона в дневник разговора. Ответ Gemini — с пометкой и без «учёбы»
    (условия Google запрещают учить на нём свои модели)."""
    import datetime as dt

    import altron as A
    mark = NO_TRAIN.get(LAST.get("provider", ""))
    if not mark:
        A.record(A.CFG["name"], text)
        return
    with (A.DIALOGS / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
        f.write(f"**{dt.datetime.now():%H:%M:%S} {A.CFG['name']}{mark}:** {text.strip()}\n\n")
    A.log("no_train", reason=LAST.get("provider"), chars=len(text))


def dialog_history(n: int = 12) -> list[dict]:
    """Последние реплики сегодняшнего разговора; «Альтрон·Gemini» — тоже ответ Альтрона."""
    import datetime as dt

    import altron as A
    p = A.DIALOGS / f"{dt.date.today()}.md"
    if not p.exists():
        return []
    out = []
    for m in re.finditer(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S):
        role = "assistant" if m.group(1).startswith(A.CFG["name"]) else "user"
        out.append({"role": role, "content": m.group(2).strip()[:1500]})
    return out[-n:]


THINK = re.compile(r"^\s*(the user|user is|we need|we have to|we should|okay,|ok,|let me|i need|the system|"
                   r"пользователь (спрашивает|просит)|нужно ответить)", re.I)


def strip_reasoning(text: str) -> str:
    """Запасные модели иногда присылают свои «мысли» (по-английски) перед ответом — убрать их."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not THINK.match(text):
        return text
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    for p in reversed(paras):          # ответ обычно в конце и по-русски/по-узбекски
        if not THINK.match(p) and (re.search(r"[а-яё]", p, re.I) or re.search(r"\b(men|siz|bu|va)\b", p)):
            return p
    return "Секунду, мысль сбилась. Повтори, пожалуйста."


# ---------- текст → то, что удобно произносить ----------
ABBR = [
    (r"\bт\.\s?е\.", "то есть"), (r"\bт\.\s?д\.", "так далее"), (r"\bт\.\s?п\.", "тому подобное"),
    (r"\bт\.\s?к\.", "так как"), (r"\bнапр\.", "например"), (r"\bок\.", "около"), (r"\bдр\.", "другие"),
    (r"\bруб\.", "рублей"), (r"\bтыс\.", "тысяч"), (r"\bмлн\.?", "миллионов"), (r"\bмлрд\.?", "миллиардов"),
    (r"(\d)\s?ТБ\b", r"\1 терабайт"), (r"(\d)\s?ГБ\b", r"\1 гигабайт"), (r"(\d)\s?МБ\b", r"\1 мегабайт"),
    (r"(\d)\s?ГГц\b", r"\1 гигагерц"), (r"(\d)\s?Гц\b", r"\1 герц"), (r"(\d)\s?мАч\b", r"\1 миллиампер-часов"),
    (r"(\d)\s?км/ч\b", r"\1 километров в час"), (r"(\d)\s?км\b", r"\1 километров"),
    (r"(\d)\s?°\s?C\b", r"\1 градусов"), (r"(\d)\s?°", r"\1 градусов"), (r"(\d)\s?%", r"\1 процентов"),
    (r"(\d)\s?\$", r"\1 долларов"), (r"\$\s?(\d[\d\s]*)", r"\1 долларов"), (r"(\d)\s?€", r"\1 евро"),
    (r"(\d{4})\s?г\.", r"\1 год"), (r"\bг\.\s(?=[А-ЯЁ])", "город "),
    (r"\bmacOS\b", "мак о эс"), (r"\bMacBook\b", "Макбук"), (r"\biPhone\b", "айфон"), (r"\bAI\b", "ИИ"),
    (r"\bGPU\b", "джи пи ю"), (r"\bCPU\b", "процессор"), (r"\bSSD\b", "эс эс ди"), (r"\bRAM\b", "оперативка"),
    (r"\bUSB\b", "ю эс би"), (r"\bWi-?Fi\b", "вай-фай"), (r"\bYouTube\b", "Ютуб"),
]
ABBR_UZ = [(r"(\d)\s?%", r"\1 foiz"), (r"(\d)\s?°\s?C?\b", r"\1 daraja"), (r"(\d)\s?\$", r"\1 dollar")]
EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿️‍]")


_TRACE = re.compile(r"Traceback \(most recent call last\):.*?(?:\n\s*\n|\Z)", re.S)
_FRAME = re.compile(r'File "[^"]+", line \d+(?:, in [\w<>]+)?')
_PATH = re.compile(r"(?<![\w/:])(?:(?:~|\.{1,2})?/(?:[\w.@+\- ]*[\w.@+\-]/)*[\w.@+\-]+/?|[\w.@+\-]+(?:/[\w.@+\-]+){2,}/?|[\w.@+\-]+(?:/[\w.@+\-]+)+/)")
_FILE = re.compile(r"\b([\w\-]+)\.(?:py|pyc|json|jsonl|md|txt|log|ya?ml|sh|mp4|mov|mp3|wav|png|jpe?g|csv|plist|js|ts|html|css|key|bak|db|pdf|zip)\b", re.I)
_EXC = re.compile(r"\b(?:\w+\.)*\w*(?:Error|Exception)\b:?|\[Errno \d+\]|\(код -?\d+\)")


def _name(part: str) -> str:
    return re.sub(r"[_\-.]+", " ", part).strip()


def voice_safe(text: str) -> str:
    """03.12: вслух не читаем пути к папкам, имена файлов и трейсбеки («слэш папка слэш папка…»).
    Путь → только последнее имя по-человечески; трейсбек → «внутренняя ошибка». В чате текст остаётся полным."""
    t = str(text or "")
    if "/" not in t and "Traceback" not in t and "Error" not in t and "." not in t:
        return t
    t = _TRACE.sub(" Произошла внутренняя ошибка, подробности в чате. ", t)
    t = _FRAME.sub("", t)
    t = re.sub(r"https?://\S+|www\.\S+", "", t)

    def path(m: re.Match) -> str:
        raw = m.group(0)
        tail = raw[len(raw.rstrip(".,;:")):]            # точка в конце фразы — не часть пути
        p = raw.rstrip(".,;:").rstrip("/")
        if re.fullmatch(r"[\d./]+", p):
            return raw                              # дата 03/12/2026, дробь
        if p.count("/") < 2 and not raw.rstrip(".,;:").endswith("/") and not p.startswith(("~", "/Users", "/Volumes", "/tmp", "/var", "/private", "./", "../")):
            return raw                              # «и/или», «5/10» — не путь
        last = p.rsplit("/", 1)[-1]
        if last in ("", "~", ".", ".."):
            return "папка" + tail
        fm = _FILE.fullmatch(last)
        return (("файл " + _name(fm.group(1))) if fm else _name(last)) + tail
    t = _PATH.sub(path, t)
    t = _FILE.sub(lambda m: "файл " + _name(m.group(1)), t)
    t = re.sub(r"\b([A-Za-z][\w.\-]*)/(?=\s|$|[.,;:])", r"\1", t)     # «logs/» → «logs»
    t = _EXC.sub("ошибка:", t)
    t = re.sub(r"(ошибка:\s*){2,}", "ошибка: ", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def speakable(text: str, lang: str | None = None) -> str:
    """Убрать то, что не произносится, и раскрыть сокращения."""
    import altron as A
    import voice_extra
    t = voice_extra.emotion_tags(re.sub(r"```.*?```", " ", voice_safe(text), flags=re.S), A.CFG)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)                   # [текст](ссылка) → текст
    t = re.sub(r"https?://\S+|www\.\S+", "", t)
    t = re.sub(r"(?m)^\s*(#+|[-*•]|\d+[.)])\s+", "", t)              # заголовки, пункты списков
    t = re.sub(r"[*_`#>|~]+", "", t)
    t = EMOJI.sub("", t)
    t = t.replace("—", ", ").replace("–", "-").replace("…", ".").replace(" ", " ").replace(" ", " ")
    t = re.sub(r"(\d)[  ](?=\d{3}\b)", r"\1", t)                # 10 000 → 10000
    for pat, rep in (ABBR_UZ if lang == "uz" else ABBR):
        t = re.sub(pat, rep, t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    t = re.sub(r"([,.!?]){2,}", r"\1", t)
    return re.sub(r"\s+", " ", t).strip(" ,;:")


def lang_of(text: str) -> str:
    """Язык ответа для синтеза: uz — узбекская латиница, иначе ru."""
    import voice
    return voice.language(text) or "ru"
