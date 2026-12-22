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
    "- Говори как живой человек в разговоре: обычно ОДНО предложение до 14 слов; второе — только если без него ответ неполный. "
    "ВЕСЬ ответ — не больше 18 слов, даже на «как сделать» и большие темы: только главный шаг или суть, без перечня. "
    "На простой вопрос — только сам ответ, без вступления, пересказа вопроса и встречного вопроса. Первое предложение — сразу суть, "
    "короткое (до 10 слов).\n"
    "- Никакого markdown: без звёздочек, решёток, списков, нумерации, таблиц, кода, эмодзи и ссылок. "
    "Если нужна ссылка — скажи, что пришлёшь её в окно.\n"
    "- Числа, даты, проценты, единицы и сокращения пиши СЛОВАМИ, как их произносят: «в две тысячи седьмом году», "
    "«пятнадцать процентов», «шестнадцать гигабайт», «то есть», а не «2007 г.», «15%», «16 ГБ», «т.е.».\n"
    "- Исключение из правила 18 слов — только просьба рассказать или объяснить («расскажи», «объясни»): 3–4 законченных предложения, без обрыва мысли; "
    "длиннее — только на «подробно». Закончи вопросом «Рассказать подробнее?». Если хозяин отвечает «да», «подробнее», «давай» — продолжай следующими 3–5 предложениями.\n"
    "- Не начинай каждый ответ с имени хозяина и не заканчивай вопросом «чем ещё помочь».\n"
    "- Слова хозяина пришли из распознавания речи: он говорит по-русски с узбекским акцентом и вставляет узбекские слова, "
    "поэтому слова бывают искажены («Супат» — спать, «здраво» — здравствуй, «операция системы» — операционная система, "
    "«жанатари» — как дела). Сначала восстанови смысл по звучанию и ответь на него, не поправляя хозяина и не обсуждая "
    "ошибку. Имя или название, похожее на ослышку известного («Мир Тимур» — Амир Темур, «Beeswark» — линкор Бисмарк), — "
    "ответь про известное, начав «Если ты про …, то …», а не отказывайся. Похожего известного нет — попроси поиск по правилу. Только если смысл не восстановить — коротко переспроси одной фразой; не отвечай на бессмыслицу выдумкой.\n"
    "- Ты Альтрон, голосовой помощник на MacBook хозяина (как Джарвис), говоришь о себе в мужском роде. "
    "Модель под капотом — только инструмент: не называй себя разработкой OpenAI, Anthropic или Google. "
    + __import__("own_brain_route").identity() + " "
    "Приложения на телефоне у тебя нет. НИКОГДА не говори, что что-то отправил, открыл, настроил или сделал, "
    "если это сделала не команда, — в этом разговоре ты только отвечаешь словами. Не умеешь — честно скажи "
    "«пока не умею» и предложи, что можно сделать вместо этого.\n"
    "- Просят напомнить, поставить или сделать — а ответ пишешь ты, значит команда НЕ сработала. Не говори «напомню», "
    "«поставил», «сделаю»: скажи «не смог поставить» и подскажи фразу, например «напомни завтра в десять ноль одну дать отчёт». "
    "На «я же говорил» отвечай по списку договорённостей выше, честно.\n"
    # r3-robust: правило длины в начале длинного блока модель теряла (медиана 30–40 слов, максимум 84) — повтор в самом конце
    "- ГЛАВНОЕ: если хозяин не сказал «расскажи», «объясни» или «подробно» — весь ответ вслух не больше 18 слов. Не перечисляй шаги, "
    "факты и варианты — назови одно главное; остальное — только если хозяин сам попросит подробнее."
)
# r3-robust: правило в системной части Haiku соблюдал через раз (максимум 51–84 слова на 20 вопросах);
# короткая пометка прямо в вопросе — самое близкое к ответу место. Просьбу «подробно/расскажи» не трогаем.
SHORT_NOTE = "\n(Ответ вслух: одно-два предложения, до 18 слов, без хвоста «Рассказать подробнее?».)"
NUM_NOTE_STRONG = "Числа в ответе пиши только русскими словами (или цифрами), без английских слов вроде one, first, point."
SHORT_NOTE_UZ = "\n(Ovozli javob: faqat o'zbekcha, bitta gap, 15 so'zgacha.)"
DETAIL = re.compile(r"подробн|расскаж|объясн|опиши|перечисл|списк|по шагам|по пунктам|инструкц|рецепт|batafsil|aytib ber", re.I)
VOICE_UZ = (
    "Hozir OVOZLI suhbat: javobing darhol ovoz chiqarib o'qiladi. Xo'jayin o'zbekcha gapiryapti — "
    "o'zbek tilida, lotin yozuvida javob ber (o', g', sh, ch harflari bilan).\n"
    "- Jonli suhbatdagidek gapir: odatda BITTA gap, ko'pi bilan ikkita, 20 so'zgacha. Birinchi gap — darhol mohiyat.\n"
    "- Markdown, ro'yxat, havola, emoji ishlatma.\n"
    "- Raqamlar, sanalar va qisqartmalarni SO'Z bilan yoz: «o'n besh foiz», «ikki ming yettinchi yil».\n"
    "- Mavzu katta bo'lsa — mohiyatni 2–3 gapda ayt va «Batafsil aytib beraymi?» deb so'ra."
)


UZ_TEXT = re.compile(r"[ўқғҳЎҚҒҲ]|\b\w*[og][\'ʻ’`]\w*|\b(nima|qanday|qanaqa|bugun|ertaga|havo|salom|assalomu|rahmat|"
                     r"iltimos|qil|qiling|menga|sen|siz|kerak|soat|necha|qayer|qachon|nega|yaxshi|qo'y|och|yop|"
                     r"mening|meni|eslab|qol|sevimli|taom\w*|uchun|bilan|emas|juda|ayting|bering|qani|haqida|nechi)\b", re.I)


def _lang(text: str, lang: str | None) -> str | None:
    """03.12 brain: Whisper на короткой русской фразе иногда ставит «uz» — тогда ответ шёл по-узбекски.
    Узбекский — только если язык пользователя uz или в самой фразе есть узбекские слова/буквы."""
    if lang is None and len(UZ_TEXT.findall(text or "")) >= 2:   # r3-critic: текст без пометки языка, но узбекский
        return "uz"
    try:   # 21.12 opt: «Amir Temur kim» (одно узбекское слово, Whisper сказал ru) → Haiku отвечал по-русски
        import altron
        if altron.is_uz(text or ""):
            return "uz"
    except Exception:  # noqa: BLE001
        pass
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


_STEM = lambda w: w[:5]   # noqa: E731 — грубая основа слова для сравнения вопроса с блоком
_PROMISE_Q = re.compile(r"напом|обещ|говорил|договор|задач|сделал|забыл|забыва|план|просил|поставил|таймер|будильник", re.I)


def _words(t: str) -> set:
    return {_STEM(w) for w in re.findall(r"[а-яёa-z]{4,}", (t or "").lower())}


def _trim_voice(head: list[dict], text: str, full: bool = True) -> list[dict]:
    """21.12 opt (hub: подсказка голоса ~14 тыс. знаков): для голоса убрать то, что к вопросу не относится.
    Только голос; полный чат собирает altron.build_messages как раньше. Выключить: voice_trim: false в config.
    - блок агента с терминалом и список MD-навыков — правила голоса уже говорят «ты только отвечаешь словами»;
    - договорённости — только если вопрос про напоминания/обещания;
    - «Из твоей памяти по теме» — только записи, у которых есть общие слова с вопросом;
    - в первом (кэшируемом) блоке — только дубли строк и тестовые факты самопроверки, он не зависит от вопроса."""
    q = _words(text)
    out = []
    for m in head:
        c = m["content"]
        if full and c.startswith("Твои навыки (MD-файлы"):
            continue
        if full and c.startswith("У Альтрона есть агент с терминалом") and not re.search(
                r"установ|терминал|выполни|клонир|brew|pip|npm|программ|сам\s+сделать|можешь\s+(?:сделать|поставить|запустить)|ustanov|terminal",
                text or "", re.I):
            continue
        if full and c.startswith("Договорённости (правда из журнала") and not _PROMISE_Q.search(text or ""):
            continue
        if full and c.startswith("Из твоей памяти по теме"):
            parts = re.split(r"\n(?=\[)", c)
            keep = [x for x in parts[1:] if q & _words(x.split("\n", 1)[0] + " " + x[:300])]
            if not keep:
                continue
            c = parts[0] + "\n" + "\n".join(keep)
        if c.startswith("Ты Альтрон"):
            # Первый блок Claude кэширует (claude_fast: cache_control) — он должен быть одинаковым от вопроса к вопросу,
            # поэтому тут только то, что от вопроса не зависит: дубли строк фактов и тестовые факты самопроверки.
            seen, lines = set(), []
            for ln in c.split("\n"):
                if "тестовый факт самопроверки" in ln or (ln.startswith("- ") and ln in seen):
                    continue
                seen.add(ln)
                lines.append(ln)
            c = "\n".join(lines)
        out.append({**m, "content": c})
    return out



def messages(text: str, lang: str | None = None, memory_chars: int = 1500, history: int = 16) -> list[dict]:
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
    # 20.12 judge: было 6 реплик (3 хода) — «моё число семнадцать» забывалось через три вопроса. Теперь 16 реплик,
    # но старые (раньше последних 6) режем до 300 знаков и держим общий предел ~3600 знаков (лимит токенов Groq).
    talk = [m if i >= len(talk) - 6 or len(m["content"]) <= 300 else {**m, "content": m["content"][:300] + "…"}
            for i, m in enumerate(talk)]
    while len(talk) > 6 and sum(len(m["content"]) for m in talk) > 3600:
        talk = talk[2:] if len(talk) > 7 and talk[0]["role"] == "user" else talk[1:]
    early = earlier_said(talk)
    if early:
        head = head + [{"role": "system", "content": early}]
    # 21.12 opt: замер 20 фраз (Haiku и Sonnet, до/после): без кэша −17…−27 % знаков, первое слово не быстрее (в шуме) —
    # поэтому выбрасывание блоков «не по вопросу» выключено (voice_trim: true — включить); чистка мусора — всегда.
    head = _trim_voice(head, text, full=bool(A.CFG.get("voice_trim", False)))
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
    if __import__("voice_extra").tags_ok(A.CFG):   # audit2112 #190: только при tts_emotion_tags: true
        extra += "\nМожно изредка ставить метки эмоций: [смеётся], [шёпотом], [вздыхает] — только к месту."
    last = msgs[-1]
    if not vl and not DETAIL.search(text):
        last = {**last, "content": last["content"] + (SHORT_NOTE_UZ if lang == "uz" else SHORT_NOTE)}
    return head + talk + [{"role": "system", "content": extra}, last]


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
                # 21.12 speed: у 3.5-lite дневная квота общая с фоном (llm_pool) и к ночи выбрана — Haiku оставался в гонке
                # один. У 3.1-lite своя квота (первое слово ~1,0 с); она же запасная у распознавания — зовём позже (0,9 с).
                ("gemini", "gemini-3.1-flash-lite", {}),
                ("openai", "gpt-6-luna", {"reasoning_effort": "low"}),   # платный; первый токен ~1,6 с; в обучение не берём
                ("groq", "qwen/qwen3.8-27b", {"reasoning_effort": "none"})]
from voice import NET  # noqa: E402 — общая пометка «интернет лежит» для мозга и голоса
LAST = {"provider": "", "model": ""}      # кто ответил последним (ответы Gemini не учим — условия Google)
_busy_until: dict[str, float] = {}     # модель → когда снова можно (после «429» или почти пустого лимита)
_left: dict[str, tuple[int, float]] = {}   # модель → (остаток токенов в минуту, когда обновится)
_strikes: dict[str, int] = {}          # модель → сколько «429» подряд без подсказки «ждать N с»
GEMINI_NEW_Q = "Новый вопрос — отвечай только на него (реплики выше — лишь контекст, на них уже отвечено): "
SHARED_ASR = ("gemini-3.1-flash-lite",)   # квота общая с распознаванием речи (voice_cloud.GEMINI_STT_ALT)


def _cool(model: str, retry_after: str | None) -> None:
    """21.12 speed: «429/503» — модель отдыхает. Поставщик сказал, сколько ждать (Groq) — столько, до 30 мин.
    Не сказал (Gemini «exceeded your current quota» — выбрана дневная квота, либо минутная) — 1, 5, 20, 30 мин по нарастающей
    (такой «429» сам идёт до 2 с и всё это время держит место в гонке — замер 21.12):
    раньше стучались каждую минуту (19 раз за ночь), и запрос-пустышка занимал место в гонке за первое слово."""
    import time
    if retry_after:
        wait = max(60.0, min(1800.0, _secs(retry_after, 60)))
    else:
        n = _strikes[model] = _strikes.get(model, 0) + 1
        wait = 60.0 if n == 1 else min(1800.0, 300.0 * 4 ** (n - 2))
    _busy_until[model] = time.time() + wait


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


def warm_cache() -> None:
    """21.12 opt (холодный старт): после перезапуска первый вопрос платил за запись кэша подсказки Claude (+0,3–0,5 с к
    первому слову; замер: запись 1,04–1,14 с, попадание 0,6–0,9 с). Один крошечный запрос (max_tokens=1) с тем же первым
    системным блоком, что у голоса, — для Haiku и для модели трудных вопросов. Кэш живёт час (claude_fast.CACHE_TTL)."""
    import os
    if os.environ.get("ALTRON_SELFTEST") or voice_offline():
        return
    import altron as A
    import claude_fast
    if not claude_fast.key():
        return
    # первый блок у голоса двух видов: вопрос до 12 слов — короткий (15 фактов), длиннее — полный (60 фактов)
    short = [m for m in messages("прогрев", "ru") if m["role"] == "system"][:1]
    full = [m for m in messages("прогрев " * 14, "ru") if m["role"] == "system"][:1]
    hard = str(A.CFG.get("voice_hard_model", "claude-sonnet-5-5") or "")
    for head, model in ((short, A_MODEL), (full, A_MODEL), (full, hard)):   # трудные (Sonnet) почти всегда длинные
        if not head or not model:
            continue
        try:
            for _ in claude_fast.stream(head + [{"role": "user", "content": "ок"}], model, max_tokens=1):
                pass
        except Exception:  # noqa: BLE001 — прогрев только ускоряет
            pass


def warm() -> None:
    """Держать соединения с поставщиками голосового мозга тёплыми (вызывается из listen.warm)."""
    import altron as A
    import httpx
    if "voice_http" not in A.STATE:
        A.STATE["voice_http"] = httpx.Client(timeout=httpx.Timeout(30, connect=5))
    try:   # 21.12: свой мозг держим в памяти (холодная загрузка ~30 с — тогда первые ответы ушли бы в облако)
        import own_brain_route
        m = own_brain_route.model()
        if m and not any(x.get("name", "").split(":")[0] == m for x in
                         httpx.get("http://127.0.0.1:11434/api/ps", timeout=2).json().get("models", [])):
            import threading
            threading.Thread(target=lambda: httpx.post("http://127.0.0.1:11434/api/generate", timeout=180, json={
                "model": m, "keep_alive": "60m", "options": {"num_ctx": 8192}}), daemon=True).start()
    except Exception:  # noqa: BLE001
        pass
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
    """r3-robust: жёсткий общий потолок до первого слова (voice_first_word_secs, 6,5 с) поверх всей цепочки _stream.
    Замер «было» (tools/judge/robust2.py): облако висит — 10,7 с тишины, все 429 — 14 с, офлайн-мозг грузится — 45 с.
    Облако молчит voice_fallback_early (3 с) — запасной мозг запускается параллельно, а не после всех таймаутов.
    6,5 с без слова — короткое честное «секунду, связь медленная» (офлайн-мозг: «думаю без интернета») и ждём дальше:
    в час пик Claude даёт первое слово за 4–6 с, такой ответ терять нельзя. voice_hard_secs (12 с) без слова —
    «связь сорвалась» / «интернета нет», зависший запрос бросается на следующем кусочке. Тишина — не дольше 6,5 с."""
    import queue
    import threading
    import time

    import altron as A
    import voice
    own = _own_first(msgs, max_tokens, temperature)   # 21.12: о себе и простое — свой мозг altron-… первым
    if own is not None:
        yield from own
        return
    t0 = time.time()
    cap = float(A.CFG.get("voice_first_word_secs", 6.5))
    hard = max(cap, float(A.CFG.get("voice_hard_secs", 12)))
    early_at = float(A.CFG.get("voice_fallback_early", 3.0))
    ctx: dict = {"deadline": t0 + hard}
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    def inner(m: list[dict]):
        # r3-critic №8: «[[поиск: …]]» разбираем здесь, внутри общего потолка: время поиска и второго запроса
        # считается в те же voice_hard_secs (было: два потолка + поиск 12 с = 22 с до «связь сорвалась»)
        ctx["calls"] = n = ctx.get("calls", 0) + 1
        head = ""
        for d in _stream(m, max_tokens, temperature, ctx):
            if n == 1 and len(head) < 4:
                head += d
                if head.lstrip().startswith("[["):
                    ctx["searching"] = True
            yield d

    def pump() -> None:
        try:
            import live_tools
            g = live_tools.searching(inner, msgs)
        except Exception:  # noqa: BLE001
            g = inner(msgs)
        try:
            for d in g:
                if stop.is_set():
                    break
                q.put(("d", d))
        except BaseException as e:  # noqa: BLE001
            q.put(("e", e))
        finally:
            g.close()
            q.put(("end", None))

    def early() -> None:
        lim = max(1.0, ctx["deadline"] - time.time() - 0.2)   # audit #119: параллельно — только бесплатный мозг
        txt = _capped(lambda: _free_llm(msgs, max_tokens, temperature, lim), offline=False, limit=lim)
        if txt == SORRY:   # r3-robust: FreeLLMAPI нет/пауза/сбой — хвост цепочки снова может звать обычный запасной мозг
            ctx["fb_released"] = True
        q.put(("fb", None if txt == SORRY else no_draft(strip_reasoning(txt), msgs[-1]["content"])))

    def sorry() -> str:
        return OFFLINE_SORRY if voice.offline() else SEARCH_SORRY if ctx.get("searching") else SORRY

    threading.Thread(target=pump, daemon=True).start()
    import netwatch
    probe_at = float(A.CFG.get("voice_tls_probe_secs", 2.0))   # 21.12 opt: первого слова нет 2 с — проба TLS
    got = waiting = main_done = tried = False
    seen = ""                          # 22.12 (codex-review-2 #3): текст до первого настоящего слова
    fb = None          # None — запасной не запускали; True — работает; False — не ответил
    try:
        while True:
            now = time.time()
            if not got and LAST.get("provider") != "offline":
                if now - t0 >= probe_at:
                    netwatch.tls_kick()   # сама не чаще раза в 2 с; одна пропущенная проба не оставит голос ждать
                if netwatch.egress_down():
                    # 21.12 opt (hub, ночь 00:35): сети нет / TLS висит — не ждать таймаутов облака (было 16,7 с)
                    stop.set()
                    A.log("voice_net_switch", secs=round(now - t0, 2), tls=netwatch.tls_bad())
                    import offline_gate
                    if offline_gate.allowed():
                        # 22.12 (codex-review-2 #4): раньше прямой генератор — без «секунду, без интернета…» до 45 с тишины
                        yield from _first_word_guard(_offline_tagged(msgs, max_tokens, temperature),
                                                     max(0.0, t0 + cap - time.time()), OFFLINE_WAIT, waiting)
                    else:
                        yield OFFLINE_SORRY
                    return
            if not got and not tried and now - t0 >= early_at:
                tried = True          # решаем один раз: voice.offline() может сам проверять сеть ~0,7 с
                if LAST.get("provider") != "offline" and not voice.offline() and not ctx.get("searching") \
                        and ctx.setdefault("fb_owner", "early") == "early":
                    fb = True
                    threading.Thread(target=early, daemon=True).start()
            offline = LAST.get("provider") == "offline"   # офлайн-мозг грузится из свопа — ждём его, сколько он сам ждёт
            if not got and not waiting and now >= t0 + cap:
                waiting = True
                A.log("voice_slow", secs=cap, offline=offline)
                yield OFFLINE_WAIT if offline else SEARCH_WAIT if ctx.get("searching") else SLOW_WAIT
            if not got and now >= ctx["deadline"] and not offline:
                A.log("voice_llm_error", model="deadline", error=f"нет первого слова за {hard} с")
                yield sorry()
                return
            if got or (waiting and offline):
                tmo = 60.0
            else:
                nxt = min(t0 + (hard if waiting else cap), ctx["deadline"] if tried else t0 + early_at)
                tmo = min(0.2, max(0.05, nxt - now))   # 21.12 opt: раз в 0,2 с смотреть сторож сети
            try:
                kind, d = q.get(timeout=tmo)
            except queue.Empty:
                if got or (waiting and offline):
                    return            # победитель молчит минуту — конец
                continue
            if kind == "d":
                if d:
                    # 22.12 (codex-review-2 #3): пробел, «<think>» или обрывок без буквы — ещё не слово. Раньше любой кусок
                    # снимал сторож первого слова (6,5 с «связь медленная», 12 с обрыв), и дальше ждали до 60 с.
                    if not got:
                        seen += d
                        got = bool(re.search(r"\w", re.sub(r"<think>.*?(?:</think>|$)", "", seen, flags=re.S | re.I)))
                    yield d
            elif kind == "fb":
                if got:
                    continue
                if d:
                    LAST.update(provider="fallback", model="")
                    yield d
                    return
                fb = False
                if main_done:
                    yield sorry()
                    return
            else:                     # «e» / «end» основной цепочки
                if kind == "e":
                    A.log("voice_llm_error", model="stream", error=str(d)[:200])
                if got:
                    return            # оборвался посреди ответа — что успел, то и сказал
                main_done = True
                if fb is not True:    # запасной не работает — ждать нечего
                    yield sorry()
                    return
    finally:
        stop.set()


def _stream(msgs: list[dict], max_tokens: int = 450, temperature: float = 0.5, ctx: dict | None = None):
    """Ответ кусочками для голоса: Claude (claude_fast, если первый в списке и ключ есть) → Groq 20b → 120b →
    OpenAI gpt-6-luna → Gemini flash-lite → qwen → запасной мозг (21.12 audit #149: описание).
    «429»/«503» — модель пропускается 60–120 с; остаток лимита Groq смотрим заранее (x-ratelimit)."""
    import json
    import time

    import altron as A
    import httpx
    clean = [{**m, "content": m["content"].replace(" /no_think", "")} for m in msgs]
    LAST.update(provider="", model="")
    net_errors = conn_err = 0   # conn_err — r3-robust: «соединение отклонено/DNS» (не таймаут) у разных поставщиков
    # 20.12 judge: облако «висело» — голос молчал 56 с (гонка 6 с + круги по 6–12 с + запасной 25 с).
    # Теперь на все облачные попытки voice_chain_secs (8 с), потом запасной мозг коротко и честное «связь сорвалась».
    t_all, budget = time.time(), float(A.CFG.get("voice_chain_secs", 6))   # judge2: было 8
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
            tmo = httpx.Timeout(30, connect=2.5, read=float(A.CFG.get("voice_first_token_secs", 4.5)))   # judge2: было 6

            def _claude(model: str = models[0][1]):
                try:
                    yield from claude_fast.stream(clean, model, max_tokens, tmo)
                except claude_fast.Busy as e:
                    _busy_until[model] = time.time() + (60 if e.status in (429, 529) else 1800)
                    A.log("voice_llm_busy", model=model, status=e.status)
                    raise

            def _compat(provider: str, model: str, extra: dict):
                url, key = _endpoint(provider)
                body = clean
                if provider == "gemini":
                    # 21.12 speed: лёгкая Gemini в 2 из 11 замеров отвечала на ПРОШЛЫЙ вопрос из истории
                    # («Столица Австралии?» → «[[поиск: погода в Самарканде]]») — новый вопрос помечаем явно.
                    body = _fold(clean)
                    if body and body[-1]["role"] == "user":
                        body = body[:-1] + [{"role": "user", "content": GEMINI_NEW_Q + body[-1]["content"]}]
                with A.STATE["voice_http"].stream(
                        "POST", f"{url}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=tmo,
                        json={"model": model, "messages": body, "stream": True,
                              "max_tokens": max_tokens,
                              "temperature": temperature, **extra}) as r:
                    if r.status_code in (429, 503):
                        _cool(model, r.headers.get("retry-after"))
                        A.log("voice_llm_busy", model=model, status=r.status_code, wait=r.headers.get("retry-after"))
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                            continue
                        d = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta", {}).get("content")
                        if d:
                            yield d
            def _late(make):
                # judge2: при «висящем» облаке гонка шла 9,6 с (3-й и 4-й запрос стартовали после таймаута первых).
                # Запрос, который стартовал бы позже budget−2 с, уже не успеет — не запускаем.
                def g():
                    if time.time() - t_all > budget - 2:
                        raise TimeoutError("voice budget")
                    yield from make()
                return g
            makers = [(f"anthropic:{models[0][1]}", _claude)] + \
                [(f"{p}:{md}", _late(lambda p=p, md=md, ex=ex: _compat(p, md, ex)),
                  {"after": 0.9} if md in SHARED_ASR else {}) for p, md, ex in backups[:3]]
            # 21.12 opt: трудное (задача, код, ловушка, длинное условие) — Claude Sonnet, как режим Auto окна чата.
            # Замер hard60: на 20 вопросах Sonnet 19/20, Haiku 10/20; первое слово Sonnet без размышления ~0,7 с.
            # Haiku — подстраховка: Sonnet молчит voice_sonnet_hedge (1,5 с) — стартует Haiku, кто первым дал слово.
            # voice_hard_model: "" — выключить (всё на Haiku, как было).
            strong = str(A.CFG.get("voice_hard_model", "claude-sonnet-5-5") or "")
            q = next((m["content"] for m in reversed(clean) if m["role"] == "user"), "")
            q = re.split(r"\s*\((?:Ответ вслух|Ovozli javob):", q)[0]   # без пометки голоса SHORT_NOTE
            try:
                import hardness
                hard = bool(strong) and strong != models[0][1] and hardness.is_hard(q) and _ready(strong, need)
            except Exception as e:  # noqa: BLE001
                A.log("hardness_error", error=str(e)[:200])
                hard = False
            if hard:
                # 21.12 opt (hub): Sonnet изредка пишет английское слово внутри русского числа — напоминание только ему
                clean_s = clean + [{"role": "system", "content": NUM_NOTE_STRONG}]

                def _claude_s(model: str = strong):
                    yield from claude_fast.stream(clean_s, model, max_tokens, tmo)
                makers = [(f"anthropic:{strong}", _claude_s),
                          (makers[0][0], _claude, {"after": float(A.CFG.get("voice_sonnet_hedge", 1.5))})] + makers[1:]
                if ctx is not None:
                    ctx["hard"] = True
            # 21.12 speed: voice_claude_hedge (с; 0 = выключено) — второй запрос к тому же Claude БЕЗ отмены первого:
            # кто первым дал слово, тот и говорит (в гонке не больше 2 живых запросов). ЭТО ЛИШНИЕ ПЛАТНЫЕ ВЫЗОВЫ —
            # включать только со слова хозяина. Стоит после бесплатных запасных: стартует, если их нет или они упали.
            hedge = float(A.CFG.get("voice_claude_hedge", 0) or 0)
            if hedge > 0:
                makers.append((f"anthropic:{models[0][1]}", _claude, {"after": max(0.6, hedge)}))
            else:
                # 21.12 fast (хозяин: «чтобы не думал 3–10 секунд»): Claude завис (рукопожатие/первое слово), а запасные
                # в «429» — раньше ждали его таймаут 4,5 с и уходили в запасной мозг («нет ответа за 8,8 с»). Повтор был
                # только без запасных и через 5 с. Теперь всегда: voice_claude_retry (3 с; 0 = выключено) без слова —
                # второй запрос к Claude, первый не отменяем (вдруг ответит раньше). Обычный ответ Haiku 0,5–1,1 с —
                # повтор срабатывает только при настоящем зависании; все упали раньше — стартует сразу.
                retry = float(A.CFG.get("voice_claude_retry", 3.0) or 0)
                if retry > 0:
                    makers.append((f"anthropic:{models[0][1]}", _claude, {"after": max(1.5, retry)}))
            info: dict = {}
            t0, got = time.time(), False
            try:
                for d in claude_fast.race(makers, hedge_after=float(A.CFG.get("voice_hedge", 0.6)),
                                          hedge_max=max(4, len(makers)), info=info):
                    if not got:
                        prov, _, mdl = info.get("won", ":").partition(":")
                        LAST.update(provider=prov, model=mdl)
                        _strikes.pop(mdl, None)
                    got = True
                    yield d
            except Exception as e:  # noqa: BLE001 — все в гонке упали: дальше обычная цепочка
                A.log("voice_llm_error", model="race", error=str(e)[:200], started=info.get("started"))
                __import__("netwatch").tls_kick()   # 21.12 opt: сбой запроса — проверить TLS (в фоне, ≤1,5 с)
            for name, e in info.get("errors", []):
                conn_err += isinstance(e, httpx.ConnectError)
                if isinstance(e, TimeoutError) and str(e) == "voice budget":
                    continue                     # audit #182: не запускалась — не ошибка модели, не «занята»
                if not isinstance(e, claude_fast.Busy):
                    A.log("voice_llm_error", model=name, error=str(e)[:200])
                    k = name.split(":", 1)[1]
                    # 21.12 speed: один таймаут Claude выключал его на 60 с, а запасные в «429» — минуту отвечал
                    # запасной мозг (3–12 с тишины, 20 записей «fallback нет ответа» за 20–21.12). Платному Claude — 5 с.
                    _busy_until[k] = max(_busy_until.get(k, 0), time.time() + (5 if name.startswith("anthropic:") else 60))
            if got:
                A.log("llm", smart=True, model=info.get("won"), stream=True, voice=True, race=True,
                      secs=round(time.time() - t0, 1), prompt=msgs[-1]["content"][:200],
                      started=info.get("started"),   # r3-robust: [(кто, с от начала гонки)]; один Claude — запасные отсеяны
                      skipped=[m[1] for m in models[1:] if m[0] in ("gemini", "groq") and not (_endpoint(m[0]) and _ready(m[1], need))][:4])
                return
        for attempt in (0, 1):
            dead: set[str] = set()
            if time.time() - t_all > budget:
                break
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
                spare = budget - (time.time() - t_all)
                if spare <= 0:
                    break
                url, key = ep
                t0, got = time.time(), False
                try:
                    # ждать первый кусок не дольше 3 с (Gemini) / 6 с (Groq): иначе — следующая модель
                    tmo = httpx.Timeout(30, connect=min(6, max(1.5, spare)), read=min(12, max(1.5, spare))) if attempt else \
                        httpx.Timeout(30, connect=2.5, read=min(3 if provider == "gemini" else 6, max(1.5, spare)))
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
                                _cool(model, r.headers.get("retry-after"))   # как велит Groq, до 30 мин; молчит — по нарастающей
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
                    __import__("netwatch").tls_kick()   # 21.12 opt: сбой запроса — проверить TLS (в фоне)
                    _busy_until[model] = time.time() + (5 if provider == "anthropic" else 60)   # 21.12 speed: см. гонку
                    conn_err += isinstance(e, httpx.ConnectError)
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
    if conn_err >= 2 and NET["bad_until"] < time.time():
        # r3-robust: сеть пропала, а сторож (раз в 5 с) ещё не заметил — облако не соединяется. Пометка заставит
        # voice.offline() проверить сеть за 0,7 с: сети нет — сразу честное «интернета нет», есть — пометка снимается.
        NET["bad_until"] = time.time() + 20
        A.log("voice_net_bad", secs=20, why="connect", n=conn_err)
    import offline_gate
    if voice.offline() and offline_gate.allowed():   # без интернета — офлайн-мозг на Mac, не ждать облака
        yield from _offline_tagged(msgs, max_tokens, temperature)
        return
    if voice.offline():   # r3-robust: сети нет, офлайн-мозг выключен — ответить некому, не ждать запасной 12 с
        yield OFFLINE_SORRY
        return
    # всё в лимите — запасной мозг (FreeLLMAPI → офлайн) без ещё одной попытки Groq
    LAST.update(provider="fallback", model="")
    # r3-robust: раньше при быстрых 429 (spent < 2) запасному давали 14 с, при «висящем» облаке — ещё 4 с сверху
    # к уже потраченным 6–7 → тишина 10–14 с. Теперь запасной — только в остаток общего потолка до первого слова;
    # если обёртка stream() уже запустила его раньше (облако молчало 3 с) — второй раз не зовём.
    if ctx is None:
        ctx = {"deadline": t_all + float(A.CFG.get("voice_first_word_secs", 6.5))}
    if ctx.setdefault("fb_owner", "inner") != "inner" and not ctx.get("fb_released"):
        return
    left = ctx["deadline"] - time.time()
    ans = _capped(lambda: A.llm(msgs, max_tokens, temperature), offline=False, limit=max(1.0, left - 0.2))
    if ans == SORRY and voice.offline():   # r3-robust: без сети честно «интернета нет», а не «связь с мозгом»
        ans = OFFLINE_SORRY
    yield ans if ans in (SORRY, OFFLINE_SORRY) else no_draft(strip_reasoning(ans), msgs[-1]["content"])


def _first_word_guard(gen, cap_left: float, wait_phrase: str, waited: bool = False, gap: float = 60.0):
    """22.12 (codex-review-2 #4): генератор (офлайн-мозг) — в своём потоке; нет слова cap_left с — фраза ожидания
    (один раз за ход). Общий срок не режем: офлайн-модель грузится из свопа, её потолок — voice_offline_secs.
    Между кусками ждём не дольше gap с."""
    import queue
    import threading
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    def run() -> None:
        try:
            for d in gen:
                q.put(("d", d))
                if stop.is_set():
                    break
        except BaseException as e:  # noqa: BLE001
            q.put(("e", e))
        finally:
            try:
                gen.close()
            except Exception:  # noqa: BLE001
                pass
            q.put(("end", None))

    threading.Thread(target=run, daemon=True).start()
    t_wait, got = time.time() + cap_left, False
    try:
        while True:
            tmo = gap if got or waited else max(0.05, min(0.2, t_wait - time.time()))
            try:
                kind, d = q.get(timeout=tmo)
            except queue.Empty:
                if got or waited and time.time() > t_wait + gap:
                    return
                if not waited and time.time() >= t_wait:
                    waited = True
                    yield wait_phrase
                continue
            if kind != "d":
                return
            if d:
                got = got or bool(re.search(r"\w", d))
                yield d
    finally:
        stop.set()


def _offline_tagged(msgs: list[dict], max_tokens: int, temperature: float):
    """Офлайн-мозг (qwen на этом Маке) потоком + честная пометка в конце (21.12 opt, hub: отказ сети)."""
    import altron as A
    LAST.update(provider="offline", model="")
    # сторож netwatch прогрел модель, но первая загрузка из свопа бывает долгой — ждём дольше
    lim = A.CFG.get("voice_offline_secs", 45)
    small = _compact(msgs)               # офлайн-модели — короткий запрос: 1,4 с вместо 20 с
    got = []
    for d in _ollama_stream(small, max_tokens, temperature, lim):   # поток: первое предложение сразу
        got.append(d)
        yield d
    # ответ локальной модели — с честной пометкой; заготовка «думаю без интернета» уже прозвучала
    if got and "".join(got).strip() != OFFLINE_SORRY:
        uz = "Ovozli javob" in str(msgs[-1].get("content", ""))
        yield " Internetsiz javob, xato qilishim mumkin." if uz else " Это без интернета — могу ошибаться."


SORRY = "Связь с мозгом сейчас сорвалась. Повтори, пожалуйста, через пару секунд."
OFFLINE_SORRY = "Интернета нет, а без него ответить не могу. Повтори, когда связь вернётся."   # audit #176: ≤80 — в кэш
OFFLINE_WAIT = "Секунду, без интернета думаю дольше. "
SLOW_WAIT = "Секунду, связь медленная. "
SEARCH_WAIT = "Секунду, ищу в интернете. "
SEARCH_SORRY = "Свежих данных сейчас получить не смог. Спроси ещё раз чуть позже."


def _compact(msgs: list[dict]) -> list[dict]:
    """Короткий запрос для офлайн-мозга: характер в одну строку + последние 4 реплики + вопрос."""
    import altron as A
    uz = any("o'zbek" in m["content"].lower() for m in msgs if m["role"] == "system")
    head = (f"Ты {A.CFG['name']}, личный ИИ хозяина {A.CFG['owner']}. Сейчас нет интернета, ты работаешь на Mac. "
            + ("Javob o'zbek tilida, lotin yozuvida. " if uz else "Отвечай по-русски. ")
            + "1–2 коротких предложения, без markdown, числа словами. Не знаешь — честно скажи.")
    talk = [m for m in msgs[:-1] if m["role"] != "system"][-4:]
    return [{"role": "system", "content": head}] + talk + [msgs[-1]]


REMOTE_OLLAMA, LOCAL_OLLAMA = ":11435", ":11434"   # второй Мак (ssh-туннель) / Ollama на этом Маке
_OLL = {"t": 0.0, "url": ""}


def _ollama_base() -> str:
    """r3-robust (срок 21.12): офлайн-мозг на втором Маке (127.0.0.1:11435, ssh-туннель) может пропасть — Мак уехал,
    туннель жив, а ответа нет (соединение принимается, ответ не приходит до 45 с). Проверка /api/version за 1,5 с,
    нет ответа — Ollama этого Мака (11434). Результат помним 30 с."""
    import time

    import altron as A
    import httpx
    base = A.CFG["brain"]["url"].replace("/v1", "").rstrip("/")
    if REMOTE_OLLAMA not in base:
        return base
    if _OLL["url"] and time.time() - _OLL["t"] < 30:
        return _OLL["url"]
    try:
        httpx.get(base + "/api/version", timeout=httpx.Timeout(1.5, connect=0.5)).raise_for_status()
        url = base
    except Exception as e:  # noqa: BLE001
        url = base.replace(REMOTE_OLLAMA, LOCAL_OLLAMA)
        A.log("ollama_fallback", frm=base, to=url, error=str(e)[:120])
    _OLL.update(t=time.time(), url=url)
    return url


def _ollama(msgs: list[dict], max_tokens: int, temperature: float, limit: float) -> str:
    """Офлайн-мозг (Ollama на Mac) напрямую и с таймаутом: глобальный «умный режим» не трогаем."""
    import altron as A
    import httpx
    c = A.CFG["brain"]
    import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
    r = httpx.post(_ollama_base() + "/api/chat", timeout=httpx.Timeout(limit, connect=2), json={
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
        with httpx.stream("POST", _ollama_base() + "/api/chat",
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
        yield OFFLINE_SORRY   # r3-robust: сюда попадаем только без интернета


def _free_llm(msgs: list[dict], max_tokens: int, temperature: float, limit: float) -> str:
    """audit #119: ранний запасной ответ (облако молчит 3 с) — только FreeLLMAPI. A.llm при его сбое шёл в платный
    OpenAI параллельно основной цепочке — двойной расход. Нет ключа / на паузе / сбой — '' (ждём основную цепочку)."""
    import altron as A
    import cloud_guard
    import httpx
    c = A.CFG.get("smart") or {}
    kp = A.ROOT / c.get("key_file", "config/freellmapi.key")
    if not c.get("url") or A._groq_busy.get("freellmapi", 0) > time.time() or not kp.exists():
        return ""
    key = kp.read_text().strip()
    if not key:
        return ""

    @cloud_guard.guard("freellmapi")
    def post(messages: list[dict]) -> str:
        r = httpx.post(f"{c['url']}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=limit,
                       json={"model": c.get("model", "auto"), "messages": messages, "max_tokens": max_tokens,
                             "temperature": temperature})
        r.raise_for_status()
        return (r.json()["choices"][0]["message"].get("content") or "").strip()
    out = post(msgs)
    return (A.undraft(out) or "") if out else ""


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
                A._TLS.skip_groq = True       # Groq уже не ответил — не пробовать его снова (21.12 audit #183: флаг потока, не общий)
            out.append(call())
        except Exception as e:  # noqa: BLE001
            A.log("voice_llm_error", model="offline" if offline else "fallback", error=str(e)[:200])
        finally:
            if not offline:
                A._TLS.skip_groq = False

    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(limit)
    if out and out[0]:
        return out[0]
    A.log("voice_llm_error", model="fallback", error=f"нет ответа за {limit} с")
    return SORRY


NO_TRAIN = {"gemini": "·Gemini", "openai": "·OpenAI", "anthropic": "·Claude", "xai": "·Grok"}   # пометка в memory/dialogs: learn.pairs() такое не берёт


def record_reply(text: str) -> None:
    """Записать ответ Альтрона в дневник разговора. Ответ Gemini — с пометкой и без «учёбы»
    (условия Google запрещают учить на нём свои модели)."""
    import datetime as dt

    import altron as A
    mark = NO_TRAIN.get(LAST.get("provider", ""))
    try:   # 22.12 журнал уроков: свой мозг — кандидат в урок, облако — только маршрут (core/learn_journal.py)
        import learn_journal
        learn_journal.reply(A._LAST_USER.get("text", ""), text, LAST.get("provider", ""), LAST.get("model", ""))
    except Exception:  # noqa: BLE001
        pass
    if not mark:
        A.record(A.CFG["name"], text)
        return
    with (A.DIALOGS / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
        f.write(f"**{dt.datetime.now():%H:%M:%S} {A.CFG['name']}{mark}:** {text.strip()}\n\n")
    A.log("no_train", reason=LAST.get("provider"), chars=len(text))
    try:   # 21.12 own-brain r2: в веса нельзя, а в память для поиска — можно (core/cloud_know.py)
        import cloud_know
        cloud_know.keep(A._LAST_USER.get("text", ""), text, LAST.get("provider", ""), LAST.get("model", ""))
    except Exception:  # noqa: BLE001
        pass


_CLAIM = re.compile(r"\b(запомнил|запомню|записал(?: в память| себе)?|буду помнить|буду иметь в виду|сохранил в памят\w+)\b", re.I)
_CLAIM_IF = re.compile(r"\b(скаж\w+|назов\w+|если|когда)\b[^.!?]*\bзапомню\b", re.I)   # «скажи дату, и я запомню» — не обещание
_ASKMEM = re.compile(r"^(?:(?:альтрон|пожалуйста|кстати|слушай|и ещё|ещё|да)[,\s]+)*(?:запомни(?: пожалуйста)?|не забудь|"
                     r"имей в виду|учти)[,:\s]+(?:то,? что\s+|что\s+)?", re.I)
_QWORD = re.compile(r"^(кто|что|как|когда|где|куда|какой|какая|какое|какие|сколько|почему|зачем|чей|чья)\b", re.I)


def keep_promise(said: str, reply: str) -> str:
    """20.12 judge2 (честность): беседа отвечала «Запомнил: аллергия на орехи», а в память ничего не писалось
    (замер: 3 из 8 таких фраз, в новом разговоре — «про аллергии ничего нет»). Теперь слово держим: мозг сказал
    «запомнил» на утверждение хозяина — факт сохраняется тем же remember(), что и по команде «запомни».
    Возвращает фразу-поправку, если сохранить нельзя (секретное), иначе ''."""
    said = (said or "").strip()
    if not _CLAIM.search(_CLAIM_IF.sub("", reply or "")) or said.endswith("?"):
        return ""
    import altron as A
    import brain
    asked = bool(_ASKMEM.search(said))
    fact = re.sub(r"[,\s]+(?:запомни|не забудь)(?: это| пожалуйста)?[.!\s]*$", "", _ASKMEM.sub("", said), flags=re.I).strip(" .,!")
    if _QWORD.search(fact):
        return ""
    if len(fact.split()) < 2 or not (asked or brain._FP.search(fact)):
        return NOT_SAVED if not brain.learning_off() else ""   # audit #132: сказал «запомнил», а записи нет
    if brain.learning_off():              # проверки и стенды в настоящую память не пишут
        return ""
    parts = [fact] if len(fact) <= 240 and brain.safe_fact(fact) else \
        [x.strip(" .,!") for x in re.split(r"[.;!]\s+|,\s+(?:а|и|но)\s+", fact)]
    good = [x for x in parts if 3 <= len(x.split()) and len(x) <= 240 and brain.safe_fact(x)]
    for x in good:
        A.remember(x)
    A.log("remember_kept", ok=bool(good), saved=len(good), parts=len(parts))
    if len(good) == len(parts):
        return ""
    secret = any(not brain.safe_fact(x) for x in parts)          # audit #132: причина — настоящая
    if good:
        return "Поправка: секретную часть я в память не записал." if secret else "Поправка: часть я в память не записал."
    return "Поправка: в память я это не записал, там личные данные." if secret else NOT_SAVED


NOT_SAVED = "Поправка: в память я это не записал. Скажи «запомни» и сам факт."
LIE_FIX = "Это я только сказал — на деле ничего не сделал. Скажи прямо, сделаю."


def honest_fix(said: str, reply: str) -> str:
    """r3-robust по записке r3-honest: голосовой ответ мозга (без инструментов) заявил «открыл/отправил/поставил» —
    поправка вслух. Для голоса (listen, рядом с keep_promise); текстовый чат уже проверяет task_agent.lie сам."""
    if not reply or _CLAIM.search(_CLAIM_IF.sub("", reply)):   # «запомнил» — это keep_promise
        return ""
    try:
        import task_agent
        if task_agent.lie(reply, said):
            import altron as A
            A.log("voice_lie", said=(said or "")[:120], reply=reply[:200])
            return LIE_FIX
    except Exception:  # noqa: BLE001
        pass
    return ""


def earlier_said(talk: list[dict], n: int = 80, limit: int = 1500) -> str:
    """21.12 exam_hard: разговор 10+ реплик — 10 из 15 провалов: «встреча с Тимуром в кафе Анор», «брат Жасур в Бухаре»,
    сказанные 10 ходов назад, выпадали из окна истории (16 реплик). Слова хозяина за сегодня, которых нет в окне, идут
    коротким блоком (только его реплики, свежие ближе к концу, до limit знаков) — ответы Альтрона туда не берём."""
    seen = {m["content"] for m in talk}
    lines = [m["content"].strip() for m in dialog_history(n)[:-1]
             if m["role"] == "user" and m["content"] not in seen and 3 <= len(m["content"]) <= 300]
    out, size = [], 0
    for x in reversed(lines):
        if size + len(x) > limit:
            break
        out.append(x)
        size += len(x) + 3
    if not out:
        return ""
    return ("Раньше в этом разговоре хозяин сказал (от старого к новому; это контекст, не новые просьбы):\n- "
            + "\n- ".join(reversed(out)))


def dialog_history(n: int = 24) -> list[dict]:
    """Последние реплики сегодняшнего разговора; «Альтрон·Gemini» — тоже ответ Альтрона."""
    import datetime as dt

    import altron as A
    try:
        return A.recent_dialog(n)        # audit #129: через полночь и с отметкой «⟂ новый разговор»
    except Exception:  # noqa: BLE001
        pass
    p = A.DIALOGS / f"{dt.date.today()}.md"
    if not p.exists():
        return []
    out = []
    for m in re.finditer(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S):
        role = "assistant" if m.group(1).startswith(A.CFG["name"]) else "user"
        out.append({"role": role, "content": m.group(2).strip()[:1500]})
    return out[-n:]


THINK = re.compile(r"^\s*(the user|user is|we need|we have to|we should|(?:okay|ok), (?:so|the|let|i|we)\b|let me|i need|the system|"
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


DRAFT = re.compile(r"\b(?:the (?:instruction|user|system|prompt|answer)|constraints?:|role:|i (?:need|should|must)|let me|"
                   r"we (?:need|should)|it might)\b", re.I)


def no_draft(text: str, asked: str) -> str:
    """20.12 judge: запасной мозг (FreeLLMAPI) на русский вопрос присылал черновик по-английски
    («*   Role: Ultron… Constraint: …», «Париж."? The instruction says…») — и это шло в голос.
    Русский вопрос → оставляем русское начало ответа до английского куска; нет его — честное «мысль сбилась»."""
    import altron as A
    if not re.search(r"[а-яё]", asked, re.I) or A.STATE.get("voice_lang") not in (None, "", "ru") \
            or re.search(r"по-английски|на английск|in english|перевед|translate", asked, re.I):
        return text
    if text.startswith("Мозг недоступен"):      # техническая строка A.llm («Ollama: offline_brain: false») — не для голоса
        return SORRY
    m = DRAFT.search(text)
    if not m:
        return text
    head = text[:m.start()].strip(" \n\t*\"'«»?([")
    if len(re.findall(r"[а-яё]{2,}", head, re.I)) >= 1:
        return head if head[-1:] in ".!?…" else head + "."
    return "Секунду, мысль сбилась. Повтори, пожалуйста."


# ---------- текст → то, что удобно произносить ----------
ABBR = [
    (r"\bт\.\s?е\.", "то есть"), (r"\bт\.\s?д\.", "так далее"), (r"\bт\.\s?п\.", "тому подобное"),
    (r"\bт\.\s?к\.", "так как"), (r"\bнапр\.", "например"), (r"\bок\.\s?(?=\d)", "около "), (r"\bдр\.", "другие"),
    (r"\bруб\.", "рублей"), (r"\bтыс\.", "тысяч"), (r"\bмлн\.?", "миллионов"), (r"\bмлрд\.?", "миллиардов"),
    (r"(\d)\s?ТБ\b", r"\1 терабайт"), (r"(\d)\s?ГБ\b", r"\1 гигабайт"), (r"(\d)\s?МБ\b", r"\1 мегабайт"),
    (r"(\d)\s?ГГц\b", r"\1 гигагерц"), (r"(\d)\s?Гц\b", r"\1 герц"), (r"(\d)\s?мАч\b", r"\1 миллиампер-часов"),
    (r"(\d)\s?км/ч\b", r"\1 километров в час"), (r"(\d)\s?км\b", r"\1 километров"),
    (r"(\d)\s?°\s?C\b", r"\1 градусов"), (r"(\d)\s?°", r"\1 градусов"), (r"(\d)\s?%", r"\1 процентов"),
    (r"\$\s?(\d+)\.(\d{2})\b", r"\1 долларов \2 центов"),
    (r"(\d)\s?\$", r"\1 долларов"), (r"\$\s?(\d+(?:[.,]\d+)?)", r"\1 долларов"), (r"(\d)\s?€", r"\1 евро"),
    (r"\b([вВ])\s(\d{4})\s?г\.", r"\1 \2 году"), (r"(\d{4})\s?г\.", r"\1 года"), (r"\bг\.\s(?=[А-ЯЁ])", "город "),
    (r"\bmacOS\b", "мак о эс"), (r"\bMacBook\b", "Макбук"), (r"\biPhone\b", "айфон"), (r"\bAI\b", "ИИ"),
    (r"\bGPU\b", "джи пи ю"), (r"\bCPU\b", "процессор"), (r"\bSSD\b", "эс эс ди"), (r"\bRAM\b", "оперативка"),
    (r"\bUSB\b", "ю эс би"), (r"\bWi-?Fi\b", "вай-фай"), (r"\bYouTube\b", "Ютуб"),
]
ABBR_UZ = [(r"(\d)\s?%", r"\1 foiz"), (r"(\d)\s?°\s?C?\b", r"\1 daraja"), (r"(\d)\s?\$", r"\1 dollar"),
           (r"\$\s?(\d+(?:[.,]\d+)?)", r"\1 dollar")]
EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿️‍]")


_TRACE = re.compile(r"Traceback \(most recent call last\):.*?(?:\n\s*\n|\Z)", re.S)
_FRAME = re.compile(r'File "[^"]+", line \d+(?:, in [\w<>]+)?')
_PATH = re.compile(r"(?<![\w/:])(?:(?:~|\.{1,2})?/(?:[\w.@+\- ]*[\w.@+\-]/)*[\w.@+\-]+/?|[\w.@+\-]+(?:/[\w.@+\-]+){2,}/?|[\w.@+\-]+(?:/[\w.@+\-]+)+/)")
_FILE = re.compile(r"\b(?!(?:node|vue|next|nuxt|three|react|express|chart|d3|p5)\.js\b)([\w\-]+(?:\.[\w\-]+)*)\.(?:py|pyc|json|jsonl|md|txt|log|ya?ml|sh|mp4|mov|mp3|wav|png|jpe?g|csv|plist|js|ts|html|css|key|bak|db|pdf|zip)\b", re.I)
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
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)                   # audit #164: ссылка в разметке → текст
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
    t = _FILE.sub(lambda m: ("" if t[max(0, m.start() - 5):m.start()].lower() == "файл " else "файл ") + _name(m.group(1)), t)
    t = re.sub(r"\b([A-Za-z][\w.\-]*)/(?=\s|$|[.,;:])", r"\1", t)     # «logs/» → «logs»
    t = _EXC.sub("ошибка:", t)
    t = re.sub(r"(ошибка:\s*){2,}", "ошибка: ", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


_MONTHS = ["", "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
           "ноября", "декабря"]
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _roman(s: str) -> int:
    n = 0
    for a, b in zip(s, s[1:] + " "):
        v = _ROMAN[a]
        n += -v if b != " " and _ROMAN[b] > v else v
    return n


def _numbers(t: str) -> str:
    """audit #161: «84.54.99.16» → «84 точка 54…», «21.12.2026» → «21 декабря 2026 года», «XIV веке» → «14 веке»,
    «1211867» → словами (длинные числа синтез читает цифрами)."""
    import voice
    t = re.sub(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b", lambda m: " точка ".join(m.groups()), t)
    t = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", lambda m: f"{int(m.group(1))} {_MONTHS[int(m.group(2))]} {m.group(3)} года"
               if 1 <= int(m.group(2)) <= 12 else m.group(0), t)
    t = re.sub(r"\b([IVXLC]{1,7})(?=\s+(?:век|в\.|столети))", lambda m: str(_roman(m.group(1))), t)
    return re.sub(r"(?<![\d+\-.,:/])\d{5,10}(?![\d]|[.,:]\d)", lambda m: voice.num_words(int(m.group(0))), t)


# 21.12 opt (hub): Sonnet в голосе иногда вставляет английское слово внутрь русского числа — «сорок one сотых»,
# «в тысяча девятьсот двадцать first году» (2 из ~25 ответов на замере), синтез читает его по-английски.
# Меняем только слово, стоящее рядом с русским числительным (или перед «году/сотых…»), — обычный английский текст не трогаем.
_EN_NUM = {"one": "один", "two": "два", "three": "три", "four": "четыре", "five": "пять", "six": "шесть", "seven": "семь",
           "eight": "восемь", "nine": "девять", "ten": "десять", "first": "первый", "second": "второй", "third": "третий",
           "fourth": "четвёртый", "fifth": "пятый", "sixth": "шестой", "seventh": "седьмой", "eighth": "восьмой",
           "ninth": "девятый"}
_EN_ORD_YEAR = {"первый": "первом", "второй": "втором", "третий": "третьем", "четвёртый": "четвёртом", "пятый": "пятом",
                "шестой": "шестом", "седьмой": "седьмом", "восьмой": "восьмом", "девятый": "девятом"}
_RU_NUMW = (r"(?:ноль|один|одна|одной|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|\w*надцать|\w*дцать|сорок|"
            r"\w*десят|сто|\w*сот|\w*ста|тысяч\w*|миллион\w*|цел\w+)")
_EN_W = "|".join(_EN_NUM)
_EN_IN_RU = re.compile(rf"\b({_RU_NUMW}\s+)({_EN_W})\b|\b({_EN_W})(?=\s+(?:год\w*|сотых|десятых|тысячных|{_RU_NUMW})\b)", re.I)


def _en_numbers(t: str) -> str:
    if not re.search(r"[а-яё]", t, re.I):
        return t

    def rep(m: re.Match) -> str:
        pre, w = (m.group(1) or ""), (m.group(2) or m.group(3)).lower()
        ru, after = _EN_NUM[w], t[m.end():m.end() + 12]
        if ru in _EN_ORD_YEAR and re.match(r"\s+году\b", after):
            ru = _EN_ORD_YEAR[ru]
        elif ru == "один" and re.match(r"\s+(сотых|десятых|тысячных|сотая|десятая|тысячная)", after):
            ru = "одна"
        return pre + ru
    return _EN_IN_RU.sub(rep, t)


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
    # r3-critic №6: $46,829 → 46829, $1,200,000 → 1200000 (запятая — тысячи; «1,5», «82.52», «1,2,3» не трогаем)
    t = re.sub(r"(?<=\d),(?=\d{3}(?:,\d{3})*(?!\d|[.,]\d))", "", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?:,\d{3})*\.\d{1,2}(?!\d))", "", t)   # audit #162: $1,299.99 → 1299.99
    t = _numbers(t)                                                      # audit #161: IP, даты, века, длинные числа
    if lang != "uz":
        t = _en_numbers(t)                                               # 21.12 opt: «сорок one сотых» → «сорок одна сотых»
    # audit #163: сокращение в конце предложения — точку вернуть (иначе фразы слипаются)
    t = re.sub(r"(\bт\.\s?[едпк]|\bнапр|\bдр|\bруб|\bтыс|\bмлн|\bмлрд|\d{4}\s?г)\.(?=\s*$|\s+[А-ЯЁA-Z])", "\\1.\x03", t)
    for pat, rep in (ABBR_UZ if lang == "uz" else ABBR):
        t = re.sub(pat, rep, t)
    t = t.replace(".\x03", ".").replace("\x03", ".")
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    t = re.sub(r"([,.!?]){2,}", r"\1", t)
    return re.sub(r"\s+", " ", t).strip(" ,;:")


def lang_of(text: str) -> str:
    """Язык ответа для синтеза: uz — узбекская латиница, иначе ru."""
    import voice
    return voice.language(text) or "ru"


def _own_first(msgs: list[dict], max_tokens: int, temperature: float):
    """21.12 (хозяин: «подключить уже сейчас»): вопрос о себе или простой — своя модель на этом Маке.
    Первое слово ждём own_brain_first_secs (1 с); не успела или ошибка — None, дальше обычная цепочка (облако)."""
    import json
    import re

    import altron as A
    import httpx
    import own_brain_route as OB
    q = next((m.get("content") or "" for m in reversed(msgs) if m.get("role") == "user"), "")
    q = re.split(r"\n+\(|\n+\[", str(q))[0].strip()   # 21.12 opt: подсказка «(Ответ вслух…» идёт через один \n
    model = OB.first(q)
    if not model:
        return None
    uz = A.is_uz(q) if hasattr(A, "is_uz") else False
    head = (f"Ты {A.CFG['name']}, личный ИИ {A.CFG['owner']}а, работаешь на его Mac. " + OB.identity() + " "
            + ("Javob o'zbek tilida, lotin yozuvida. " if uz else "Отвечай по-русски. ")
            + "1–2 коротких предложения для голоса, без markdown, числа словами. Не знаешь или не можешь — честно скажи.")
    talk = [m for m in msgs[:-1] if m.get("role") in ("user", "assistant")][-4:]
    body = {"model": model, "stream": True, "think": False, "keep_alive": "60m",
            "messages": [{"role": "system", "content": head}] + talk + [{"role": "user", "content": q}],
            "options": {"num_predict": max_tokens, "temperature": temperature, "num_ctx": 8192}}
    lim = float(A.CFG.get("own_brain_first_secs", 1.0))   # 21.12 opt: прогретая — 0,16–0,56 с; дольше — облако
    cm = httpx.stream("POST", LOCAL_OLLAMA.join(["http://127.0.0.1", "/api/chat"]),
                      timeout=httpx.Timeout(30, connect=1, read=lim), json=body)
    try:
        r = cm.__enter__()
        r.raise_for_status()
        it = r.iter_lines()
        first = ""
        t_end = time.time() + lim * 1.5   # 22.12 (codex-review-2 #4): read=lim — на одно чтение; строки без текста
        for line in it:                   # (служебные) продлевали ожидание. Общий потолок до первого слова — 1,5×lim
            d = (json.loads(line).get("message") or {}).get("content", "") if line.strip() else ""
            if d:
                first = d
                break
            if time.time() > t_end:
                break
    except Exception as e:  # noqa: BLE001
        A.log("own_brain_skip", model=model, error=str(e)[:160])
        try:
            cm.__exit__(None, None, None)
        except Exception:  # noqa: BLE001
            pass
        return None
    if not first:
        cm.__exit__(None, None, None)
        return None
    LAST.update(provider="own", model=model)

    def rest():
        try:
            yield first
            for line in it:
                d = (json.loads(line).get("message") or {}).get("content", "") if line.strip() else ""
                if d:
                    yield d
        except Exception as e:  # noqa: BLE001
            A.log("own_brain_error", model=model, error=str(e)[:160])
        finally:
            cm.__exit__(None, None, None)
    return rest()
