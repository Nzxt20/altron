"""Распознавание речи для голоса Альтрона (mlx-whisper на GPU Mac).

Почему свой модуль: mlx_whisper.transcribe держит в памяти только ОДНУ модель —
если чередовать base/small/turbo, каждая фраза заново грузит веса с диска (1–10 с).
Здесь модели кэшируются, а короткая фраза распознаётся за один проход энкодера
(язык определяется в том же проходе).

Порядок: small (≈0,2 с) → если не уверен или язык похож на узбекский — large-v3-turbo.
"""
from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "cache" / "hf"))


def _cached(repo: str) -> bool:
    """Модель скачана ЦЕЛИКОМ: есть config и веса, нет недокачанных блобов (critics Н1: прерванная загрузка
    включала офлайн навсегда, и слух падал)."""
    base = Path(os.environ["HF_HOME"]) / "hub" / ("models--" + repo.replace("/", "--"))
    try:
        if any((base / "blobs").glob("*.incomplete")):
            return False
        for snap in (base / "snapshots").iterdir():
            names = {p.name for p in snap.iterdir()}
            if "config.json" in names and any(n.endswith((".safetensors", ".npz")) for n in names):
                return True
    except OSError:
        pass
    return False


def _online() -> None:
    """Разрешить скачивание (модель не докачана / нет на диске)."""
    os.environ["HF_HUB_OFFLINE"] = "0"
    try:
        import huggingface_hub.constants as hc
        hc.HF_HUB_OFFLINE = False
    except Exception:  # noqa: BLE001
        pass


# Модели уже на диске — в сеть не ходить. 03.12 (critics #1): на свежей установке модели нет, а офлайн-режим
# не давал её скачать — Альтрон не слышал имени и молчал об этом. Теперь офлайн только если small уже скачан.
if _cached("mlx-community/whisper-small-mlx"):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

FAST = "mlx-community/whisper-small-mlx"


def _mem_gb() -> float:
    try:
        import subprocess
        return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=2).stdout) / 1024 ** 3
    except Exception:  # noqa: BLE001
        return 16.0


MEM_GB = _mem_gb()
BIG = "mlx-community/whisper-large-v3-turbo"
# Словарь хозяина (магазины, бренды, соцсети) — подсказка Whisper, чтобы он писал эти слова правильно.
# Берётся из config.yaml: owner, owner_vocab.
import yaml  # noqa: E402
_CFG = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
OWNER = _CFG.get("owner") or "Хозяин"
OWNER = os.environ.get("ALTRON_ASR_OWNER", OWNER)        # стенд: проверить подсказку для другого хозяина
_PLACEHOLDER = OWNER.strip().lower() in ("имя хозяина", "хозяин", "")
# critics #19 (круг 2): у новичка имени нет — в подсказке не «Хозяин,» (Whisper писал его из шума),
# а нейтральное русское «Привет.» (стенд say: «Так.» 24/26, «Хозяин,» 25/26, «Привет.» 26/26): подсказка остаётся русской, turbo не уходит в английский.
# 03.12 (critics #19): имя в подсказке иногда рождает «хозяин, Альтрон,» из шума — это ловит prompt_echo.
# Без имени стенд хуже (22/26 против 26/26: turbo слышит «Hey, Aytron» — подсказка из одних брендов
# тянет в английский). Поэтому по умолчанию имя есть; asr_prompt_owner: false — убрать.
_OWN = os.environ.get("ALTRON_ASR_PREFIX", "Привет. ") if _PLACEHOLDER else f"{OWNER}, " if _CFG.get("asr_prompt_owner", True) else ""
VOCAB = _CFG.get("owner_vocab") or "iPhone, Galaxy, MacBook, YouTube, Telegram, Instagram."
PROMPT = {
    # Готовых команд в подсказке быть не должно: на шуме Whisper «слышит» саму подсказку
    # («Альтрон, открой чат» 42 раза за неделю — чат открывался сам).
    "ru": f"{_OWN}Альтрон, " + VOCAB,
    "uz": f"{_OWN}Altron, " + VOCAB,
    "en": "Hey Altron.",
    "stop": "Стоп. Хватит. Альтрон, стоп. Тихо.",   # пока Альтрон говорит — ждём именно это
    # большой модели слово «Альтрон» в подсказке не даём: на шуме она его «слышит»
    "big-ru": _OWN + VOCAB,
    "big-uz": ("Salom. " if _PLACEHOLDER else f"Salom, {OWNER}. ") + "Bugun qanday? Ob-havo. " + VOCAB,   # 04.12 night: «obhava/opxal» → «ob-havo»
}
def prompt_echo(text: str) -> bool:
    """Распознанное — просто кусок подсказки (2+ слова подряд из неё): это шум, а не речь."""
    norm = lambda s: " ".join(re.findall(r"\w+", s.lower()))  # noqa: E731
    t = norm(text)
    return len(t.split()) >= 2 and any(t in norm(PROMPT[k]) for k in ("ru", "uz"))


# Известные ошибки Whisper на словах хозяина → правильное написание
FIXES = [
    (r"\b(уо?ллакс\w*|олл?екс\w*|ол[эе]кс\w*|олих\w*|olx\w*|o\.?l\.?x\.?)", "OLX"),
    (r"\b(узум\w*|юзам\w*|юзум\w*)", "Uzum"), (r"\bv ?texnomart\b", "в Texnomart"), (r"\b(техномарт\w*)", "Texnomart"), (r"\b(медиапарк\w*)", "Mediapark"),
    (r"\b(асаксий\w*|асакси\w*)", "Asaxiy"),
    (r"\b(редми|рэдми)\b", "Redmi"), (r"\b(поко)\b", "POCO"), (r"\b(галакси)\b", "Galaxy"),
    (r"\b(макбук\w*)", "MacBook"), (r"\bм ?2 ?макс\w*", "M2 Max"), (r"\bchip ?m2 ?max\b", "M2 Max"),
    (r"\b(про макс)\b", "Pro Max"), (r"\b(шортс\w*)", "Shorts"), (r"\b(рилс\w*)", "Reels"),
]


def fix_words(text: str) -> str:
    for pat, rep in FIXES:
        text = re.sub(pat, rep, text, flags=re.I)
    return text


# Языки, в которые Whisper «прячет» узбекскую речь
TURKIC = {"uz", "kk", "az", "tr", "ky", "tk", "tt", "ba", "ug", "tg", "hy", "mn", "fa"}
UZ_LAT = re.compile(r"\b(men|sen|siz|salom|rahmat|nima|qanday|yaxshi|kerak|uchun|bilan|emas|bor|yo'q|"
                    r"bugun|menga|qil\w*|bo'l\w*|ko'r\w*|ber|aytib|gapir\w*)\b|[og][ʻ'`’]", re.I)
KZ_CYR = re.compile(r"[ұқғәүіөһң]", re.I)
# Типичные «галлюцинации» Whisper на шуме — это не речь
HALLU = re.compile(r"^\W*(продолжение следует|субтитры (сделал|создавал|подготовил)\w*.*|редактор субтитров.*|"
                   r"спасибо за просмотр\w*|подписывайтесь на канал\w*|благодарю за внимание|"
                   r"thank you\.?|thanks for watching.*|you|\.+|музыка|аплодисменты|смех)\W*$", re.I)

_models: dict = {}
_used: dict = {}                 # модель → когда последний раз распознавала речь
_lock = threading.Lock()


def _model(repo: str):
    if repo not in _models:
        import mlx.core as mx
        from mlx_whisper.load_models import load_model
        if not _models:
            # Закрепить веса в памяти (wired): при нехватке памяти macOS выгружал turbo в своп,
            # и фраза ждала 16–26 с. small + turbo ≈ 2,1 ГБ.
            try:
                # critics #8: 3 ГБ на Mac с 8 ГБ — слишком; не больше 20 % памяти
                gb = min(float(os.environ.get("ALTRON_ASR_WIRED_GB", "3")), 0.2 * MEM_GB)
                mx.set_wired_limit(int(gb * 1024 ** 3))
            except Exception:  # noqa: BLE001 — старая macOS/mlx: обойдёмся подогревом
                pass
        try:
            _models[repo] = load_model(repo, dtype=mx.float16)
        except Exception:  # noqa: BLE001 — офлайн, а модели нет/не докачана: один раз попробовать скачать (Н1)
            if os.environ.get("HF_HUB_OFFLINE") != "1":
                raise
            _online()
            _models[repo] = load_model(repo, dtype=mx.float16)
    return _models[repo]


WARM_ERR = ["", ""]  # 03.12: [0] слух не готов (быстрая модель), [1] не грузится точная (turbo); пусто — всё хорошо


def warm(cfg: dict | None = None, keep: bool = True) -> None:
    """Загрузить модели заранее (при старте слуха) и держать их «тёплыми»:
    при нехватке памяти macOS выгружает веса в своп, и первая фраза потом ждёт секунды."""
    cfg = cfg or {}
    repos = (cfg.get("asr_fast", FAST),)       # turbo (1,6 ГБ) грузится только когда нужен — память Mac занята
    for repo in repos:
        try:
            if repo not in _models and not _cached(repo):   # Р1: скачать без _lock, потом грузить
                _online()
                from huggingface_hub import snapshot_download
                snapshot_download(repo)
            decode(np.zeros(16000, np.float32), repo, "ru")
            WARM_ERR[0] = ""
        except Exception as e:  # noqa: BLE001 — нет модели и сети: сказать громко, а не молчать (critics #1)
            WARM_ERR[0] = f"{repo}: {str(e)[:160]}"
            print(f"СЛУХ НЕ ГОТОВ: модель распознавания {repo} не загрузилась ({str(e)[:120]}). "
                  f"Нужен интернет один раз или: venv/bin/python -c \"import mlx_whisper\" + install.sh", flush=True)
            try:
                __import__("altron").log("asr_missing", repo=repo, error=str(e)[:200])
            except Exception:  # noqa: BLE001
                pass
    if not keep:
        return

    def loop() -> None:
        n = 0
        while True:
            time.sleep(cfg.get("asr_keepwarm_s", 25 if MEM_GB >= 16 else 90))   # critics #8: на 8 ГБ реже
            n += 1
            for repo in list(_models):                       # всё загруженное — каждые 25 с, чтобы не ушло в своп
                if not _lock.locked():
                    try:
                        decode(np.zeros(8000, np.float32), repo, "ru")
                    except Exception:  # noqa: BLE001
                        pass
            big = cfg.get("asr_big", BIG)                    # turbo не нужен 5 минут — освободить 1,6 ГБ
            if big in _models and time.time() - _used.get(big, 0) > cfg.get("asr_big_keep", 300 if MEM_GB >= 16 else 60):
                with _lock:
                    _models.pop(big, None)
                    try:
                        import mlx.core as mx
                        mx.clear_cache()
                    except Exception:  # noqa: BLE001
                        pass

    threading.Thread(target=loop, daemon=True).start()


def decode(audio: np.ndarray, repo: str, lang: str | None = None, prompt: str | None = None) -> dict:
    """Один проход Whisper по фразе до 30 с. lang=None — язык определит модель."""
    import mlx.core as mx
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    from mlx_whisper.decoding import DecodingOptions
    from mlx_whisper.decoding import decode as wdecode
    t0 = time.time()
    if audio.any():
        _used[repo] = t0
    audio = audio.astype(np.float32)[: 30 * 16000]
    if _CFG.get("asr_agc", True) and len(audio):     # тихая речь издалека — подтянуть (АРУ), громкую не трогать
        import voice_extra
        audio = voice_extra.agc(audio, target=0.05)
    secs = len(audio) / 16000
    with _lock:
        m = _model(repo)
        mel = log_mel_spectrogram(audio, n_mels=m.dims.n_mels, padding=N_SAMPLES)
        seg = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        opts = dict(language=lang, prompt=prompt if prompt is not None else PROMPT.get(lang or "ru"),
                    without_timestamps=True, sample_len=int(12 * secs + 24), fp16=True)
        r = wdecode(m, seg, DecodingOptions(**opts))
        if r.compression_ratio > 2.4:          # зациклился («дандандан…») — ещё раз с температурой
            r2 = wdecode(m, seg, DecodingOptions(**opts, temperature=0.4))
            if r2.compression_ratio < r.compression_ratio:
                r = r2
    text = (r.text or "").strip()
    if r.compression_ratio > 2.4 or HALLU.match(text) or r.no_speech_prob > 0.6:
        text = ""
    text = fix_words(text)
    return {"text": text, "lang": r.language or lang, "lp": round(float(r.avg_logprob), 2),
            "nsp": round(float(r.no_speech_prob), 2), "secs": round(time.time() - t0, 2),
            "model": repo.rsplit("/", 1)[-1]}


def _precise(audio: np.ndarray, lang: str, cfg: dict, allow_big: bool = True) -> tuple[dict | None, str]:
    """Точное распознавание команды: Groq Whisper (облако, ≤2,5 с), не вышло — turbo на Mac."""
    mode = cfg.get("asr_cloud", "smart")
    if mode != "off" and cfg.get("asr_provider") == "gemini":    # «распознавание через Google»
        import voice_cloud
        r = voice_cloud.gemini_stt(audio, lang)
        if r and r["text"] and not HALLU.match(r["text"]):
            return {**r, "text": fix_words(r["text"])}, "cloud"
    if mode != "off":
        import voice_cloud
        r = voice_cloud.stt(audio, lang, PROMPT["big-" + lang] if lang in ("ru", "uz") else VOCAB,
                            timeout=cfg.get("asr_cloud_timeout", 2.5))
        if r and r["text"] and not HALLU.match(r["text"]) and r["nsp"] < 0.6:
            return {**r, "text": fix_words(r["text"])}, "cloud"
    big = cfg.get("asr_big", BIG)
    if not big or (not allow_big and big not in _models):   # грузить turbo с диска (~5 с) ради русского не стоит
        return None, ""
    if big not in _models and not _cached(big):
        # critics Р1: turbo нет на диске — раньше качался прямо в decode под _lock, и слух глох на минуты.
        # Теперь качаем в фоне (без замка), а эту фразу оставляем быстрой модели.
        fetch_bg(big)
        return None, ""
    return decode(audio, big, lang, PROMPT.get("big-" + lang)), "big"


_fetching: set[str] = set()


def fetch_bg(repo: str) -> None:
    """Скачать модель в фоне (только сеть и диск, без MLX и без _lock). Один поток на модель."""
    if repo in _fetching:
        return
    _fetching.add(repo)

    def run() -> None:
        try:
            _online()
            from huggingface_hub import snapshot_download
            snapshot_download(repo)
        except Exception as e:  # noqa: BLE001
            WARM_ERR[1] = f"{repo}: {str(e)[:120]}"
        finally:
            _fetching.discard(repo)
    threading.Thread(target=run, daemon=True).start()


def recognize(audio: np.ndarray, cfg: dict | None = None, hint: str | None = None,
              command: bool = False) -> dict:
    """Фраза → {"text", "lang" (ru/uz/en), "lp", "nsp", "secs", "steps", "fast_text", "need"}.
    Сначала small на Mac (0,2 с). command=False (ждём «Альтрон»): дальше не идём, а в "need" пишем,
    что фразе нужна точная модель (uz / unsure) — listen вызовет refine() только после «Альтрон».
    command=True (фраза в разговоре): сразу уточняем. hint — язык прошлой фразы."""
    cfg = cfg or {}
    fast = cfg.get("asr_fast", FAST)
    t0 = time.time()
    r = decode(audio, fast, None)
    lang, steps, first = r["lang"], "fast", r["text"]
    if not first:                               # тишина/шум (small честно ставит no_speech) — дальше не ищем
        return {**r, "fast_text": "", "need": "", "secs": round(time.time() - t0, 2), "steps": steps}
    dur = len(audio) / 16000
    unsure = cfg.get("asr_unsure_lp", -0.55)
    looks_uz = lang in TURKIC or KZ_CYR.search(r["text"]) or (lang != "ru" and UZ_LAT.search(r["text"])) \
        or (hint == "uz" and (lang != "ru" or r["lp"] < -0.45))   # в узбекском разговоре — узбекский, пока явно не русский
    need = ""
    if looks_uz and cfg.get("uzbek", True) and (dur >= 1.2 or hint == "uz"):
        lang, need = "uz", "uz"
    elif lang not in ("ru", "uz") and not (lang == "en" and hint == "en") and not (hint and lang == hint):
        # «Альтрон!», «Speak» и т.п.: язык у коротких фраз Whisper угадывает плохо — это русский (0,15 с)
        r = decode(audio, fast, "ru")
        lang, steps = "ru", "fast+ru"
        # язык неясен и по-русски не уверен — часто это узбекская речь (15:19 «Горяч парень калархарский…»)
        need = "mixed" if r["text"] and r["lp"] < unsure and dur >= 1.0 else ""
    elif r["lp"] < unsure and dur >= 1.5:     # не уверен (короткие фразы точной модели не отдаём)
        need = "unsure"
    if cfg.get("asr_cloud", "smart") == "always" and dur >= 1.0:
        need = need or "always"
    out = {**r, "lang": lang, "fast_text": first, "need": need, "steps": steps,
           "secs": round(time.time() - t0, 2)}
    return refine(audio, out, cfg) if command and need else out


def refine(audio: np.ndarray, r: dict, cfg: dict | None = None) -> dict:
    """Уточнить уже распознанную команду (облако → turbo). Возвращает лучший результат.
    Никогда не бросает (critics Р5): любая ошибка — остаётся быстрая модель."""
    try:
        return _refine(audio, r, cfg)
    except Exception as e:  # noqa: BLE001
        WARM_ERR[1] = f"refine: {str(e)[:140]}"
        out = {**r, "steps": f"{r.get('steps', '')}+err"}
        out["junk"] = is_junk(out, cfg)
        return out


def _refine(audio: np.ndarray, r: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or {}
    t0 = time.time() - r.get("secs", 0)
    # Язык неясен — облако спрашиваем «по-узбекски»: русскую речь оно и так пишет кириллицей верно,
    # а узбекскую — латиницей (в режиме «ru» узбекская речь выходит казахской кириллицей и бессмыслицей).
    probe = "uz" if r["need"] == "mixed" and cfg.get("uzbek", True) else r["lang"]
    try:
        p, how = _precise(audio, probe, cfg, allow_big=r["need"] == "uz")
    except Exception as e:  # noqa: BLE001 — turbo не скачан/не грузится: оставить быструю модель (Н1)
        p, how = None, "err"
        WARM_ERR[1] = f"{cfg.get('asr_big', BIG)}: {str(e)[:120]}"
    if p and probe == "ru" and KZ_CYR.search(p["text"]) and cfg.get("uzbek", True):
        p2, how2 = _precise(audio, "uz", cfg)
        if p2 and p2["text"]:
            p, how, probe = p2, how2 + "-uz", "uz"
    best, lang = r, r["lang"]
    if p and p["text"] and (r["need"] in ("uz", "always", "mixed") or p["lp"] >= r["lp"] or how.startswith("cloud")):
        best = p
        if probe == "uz":                      # по тексту: узбекские слова/буквы — узбекский, иначе русский
            lang = "uz" if uz_text(p["text"]) else "ru"
    out = {**best, "lang": lang, "fast_text": r.get("fast_text", ""), "need": r["need"],
           "steps": f"{r['steps']}+{how or 'none'}", "secs": round(time.time() - t0, 2)}
    out["junk"] = is_junk(out, cfg)
    return out


def uz_text(text: str) -> bool:
    """Текст узбекский? Узбекские слова латиницей или казахо-узбекские буквы в кириллице.
    Не по числу латинских букв: «поищи на OLX MacBook Pro M2 Max» — русский."""
    if KZ_CYR.search(text):
        return True
    words = re.findall(r"[\w'ʻ’]+", text)
    cyr = sum(bool(re.search(r"[а-яё]", w, re.I)) for w in words)
    uz = len(UZ_LAT.findall(text))
    return uz >= 1 and uz * 2 >= cyr


def is_junk(r: dict, cfg: dict | None = None) -> bool:
    """Распознанное похоже на бессмыслицу: на такое — короткое «Не расслышал», а не долгий ответ мозга."""
    cfg = cfg or {}
    text = r.get("text", "")
    if not text:
        return False
    if r.get("lang") == "ru" and KZ_CYR.search(text):        # узбекская речь, записанная казахской кириллицей
        return True
    return r.get("lp", 0) < cfg.get("asr_junk_lp", -0.9)


# ---------- слово-активация: перепроверка (стенд tools/wake_bench.py, 01.12) ----------
# Маленький Whisper на быстром «Альтрон» пишет «Атом», «Отам», «Awesome», «Altyazı». Такие начала —
# повод перепроверить фразу с подсказкой «Альтрон.» (0,2 с). Готовых команд в подсказке нет.
_TR = str.maketrans({"a": "а", "o": "о", "e": "э", "u": "у", "l": "л", "t": "т", "r": "р", "n": "н", "m": "м",
                     "y": "ы", "i": "и", "ı": "ы"})
_SKEL = re.compile(r"^[аоэуы][уl]?л?[ьъ]?т[ыиеэ]?р?[оаыэ]?[нмз]?")


def wake_like(text: str) -> bool:
    """Начало фразы звучит как «Альтрон» (атом, отам, альтерн, outron…) — стоит перепроверить."""
    w = re.findall(r"[^\W\d_]+", text.lower().translate(_TR))[:2]
    for x in (w[:1] and w[0], "".join(w)):
        m = x and _SKEL.match(x)
        if m and len(m.group()) >= 3:
            return True
    return False


def wake_recheck(audio: np.ndarray, biased: bool) -> dict:
    """Ещё раз по-русски: biased — с подсказкой «Альтрон.» (возврат пропущенного);
    иначе без подсказки — проверка, что «Альтрон» не выдуман из подсказки на шуме."""
    return decode(audio, cfg_fast(), "ru", "Альтрон." if biased else "")


def cfg_fast() -> str:
    return _CFG.get("asr_fast", FAST)
