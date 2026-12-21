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
    if repo.startswith("/") and Path(repo).is_dir():     # 21.12: дообученная локальная модель (tools/asr_train.py)
        return (Path(repo) / "config.json").exists()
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


def _adopt(repo: str) -> bool:
    """20.12: папку cache/hf стёрли → слух 7 минут качал whisper-small заново (startup_latency 420 с), команды висели
    в «Думаю». Если модель целиком лежит в домашнем кэше ~/.cache/huggingface — берём её ссылкой, без сети."""
    name = "models--" + repo.replace("/", "--")
    src = Path.home() / ".cache" / "huggingface" / "hub" / name
    dst = Path(os.environ["HF_HOME"]) / "hub" / name
    try:
        if dst.exists() or dst.is_symlink() or src.resolve() == dst.resolve():
            return False
        ok = any("config.json" in {p.name for p in snap.iterdir()}
                 and any(p.name.endswith((".safetensors", ".npz")) for p in snap.iterdir())
                 for snap in (src / "snapshots").iterdir()) and not any((src / "blobs").glob("*.incomplete"))
        if not ok:
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(src, dst, target_is_directory=True)
        return _cached(repo)
    except OSError:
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
    """Распознанное — начало подсказки (2+ слова подряд С НАЧАЛА: «хозяин, Альтрон», «хозяин, Альтрон, iPhone»): шум.
    audit2112 #15: раньше любой кусок по подстроке («YouTube Shorts», «Альтрон, OLX», «рон ol») — это ответы хозяина."""
    tw = re.findall(r"\w+", text.lower())
    return len(tw) >= 2 and any(re.findall(r"\w+", PROMPT[k].lower())[:len(tw)] == tw for k in ("ru", "uz"))


# Известные ошибки Whisper на словах хозяина → правильное написание
FIXES = [
    # 20.12 18:10, живой голос: «Альтрон от Кройсафари.» = «Альтрон, открой Сафари»
    (r"\bот\s*кро[йи]\s*(?=\w)(?!к[аиеуо]\b|кой\b|ками\b|кам\b)", "открой "), (r"\bаткрой\b", "открой"),   # audit2112 #39: не «от кройки»
    # 20.12, записи голоса хозяина (cache/owner_voice): «Катурый час», «Каташкинти», «на Усбедский/узбетский»
    (r"\b(катурый|каторый|котурый)\b", "который"), (r"\bкаташк[еи]нт\w*", "в Ташкенте"),
    (r"\b(усбедск|узбетск|усбекск|узбедск)(\w*)", r"узбекск\2"),
    (r"\b(уо?ллакс\w*|олл?екс(?:е|у|ом)?\b|ол[эе]кс(?:е|у|ом)?\b|олих\w*|olx\w*|o\.?l\.?x\.?)", "OLX"),   # #39: не «Олекса»
    (r"\b(узум|юзам|юзум)(?:е|а|у|ом)?\b", "Uzum"),   # audit2112 #39: не «узумаки», «юзами»
     (r"\bv ?texnomart\b", "в Texnomart"), (r"\b(техномарт\w*)", "Texnomart"), (r"\b(медиапарк\w*)", "Mediapark"),
    (r"\b(асаксий\w*|асакси\w*)", "Asaxiy"),
    (r"\b(редми|рэдми)\b", "Redmi"), (r"\b(поко)\b", "POCO"), (r"\b(галакси)\b", "Galaxy"),
    (r"\b(макбук\w*)", "MacBook"), (r"\bм ?2 ?макс\w*", "M2 Max"), (r"\bchip ?m2 ?max\b", "M2 Max"),
    # 21.12 судья r3: ослышки имени «Атрон» (только отдельным словом в начале фразы — не «патрон», «матрона») и «Альтр он»
    (r"^(\W*)атрон(?=[\s,.!?]|$)", r"\1Альтрон"), (r"\bальтр[\s-]+он\b", "Альтрон"),
    # 21.12, живой голос: «Расскажу о Мир Тимуре.» = «расскажи об Амире Тимуре», «Альтрон, расскажу о Линкоре»
    (r"(^|альтрон[,.!]?\s+)расскажу(?=\s+(?:о|об|обо|про)\b)", r"\1расскажи"),
    (r"\bо\s+мир\s+тимур(\w*)", r"об Амире Тимур\1"), (r"\b(про|об)\s+мир\s+тимур(\w*)", r"\1 Амир Тимур\2"),
    (r"\b(про макс)\b", "Pro Max"), (r"\b(шортс\w*)", "Shorts"), (r"\b(рилс\w*)", "Reels"),
]


def fix_words(text: str) -> str:
    for pat, rep in FIXES:
        text = re.sub(pat, rep, text, flags=re.I)
    return text


# Языки, в которые Whisper «прячет» узбекскую речь
TURKIC = {"uz", "kk", "az", "tr", "ky", "tk", "tt", "ba", "ug", "tg", "hy", "mn", "fa"}
UZ_LAT = re.compile(r"\b(men|sen|siz|salom|rahmat|nima|qanday|yaxshi|kerak|uchun|bilan|emas|bor|yo'q|"
                    r"bugun|menga|qil\w*|bo'l\w*|ko'r\w*|ber|aytib|gapir\w*)\b|[og][ʻ'`’](?!s\b)(?=\w)", re.I)   # #42: не «dog's»
# audit2112 #42: слова, которых нет в английском, — одного хватает; «men», «bor», «ber» — только вместе с другими
UZ_STRONG = re.compile(r"\b(salom|rahmat|nima|qanday|yaxshi\w*|kerak|uchun|emas|yo'q|bugun|menga|aytib|gapir\w*|"
                       r"qil\w*|bo'l\w*|ko'r\w*)\b", re.I)
KZ_CYR = re.compile(r"[ұқғәүіөһң]", re.I)
# Типичные «галлюцинации» Whisper на шуме — это не речь
HALLU = re.compile(r"^\W*(продолжение следует|субтитры (сделал|создавал|подготовил)\w*.*|редактор субтитров.*|"
                   r"спасибо за просмотр\w*|подписывайтесь на канал\w*|"
                   # hunt-h HH1: 26.11 10:36 «Альтрон, Субтитры делал DimaTorzok» ушло в мозг — варианты подписей субтитров
                   r"субтитры (делал|добавил|подогнал)\w*.*|субтитры (от|by) amara.*|подписывайтесь на (наш )?канал.*|"
                   r"ставьте лайки.*|thank you for watching.*|"
                   r"thanks for watching.*|[.…]+)\W*$", re.I)
# audit2112 #40: эти слова бывают и настоящими («Музыка», «Thank you.») — выдумкой считаем только при неуверенности
HALLU_SOFT = re.compile(r"^\W*(благодарю за внимание|thank you\.?|you|музыка|аплодисменты|смех)\W*$", re.I)


def hallu(text: str, lp: float = -9.0, nsp: float = 1.0) -> bool:
    return bool(HALLU.match(text)) or (bool(HALLU_SOFT.match(text)) and (nsp > 0.3 or lp < -0.6))

_models: dict = {}
_used: dict = {}                 # модель → когда последний раз распознавала речь
_lock = threading.Lock()
_wlock, _waiting, _seq = threading.Lock(), [], __import__("itertools").count()   # очередь за замком (см. decode)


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
READY = threading.Event()   # audit2112 #9: быстрая модель загружена и прогрета (listen ждёт его перед «дзинь»)


def warm(cfg: dict | None = None, keep: bool = True) -> None:
    """Загрузить модели заранее (при старте слуха) и держать их «тёплыми»:
    при нехватке памяти macOS выгружает веса в своп, и первая фраза потом ждёт секунды."""
    cfg = cfg or {}
    repos = (cfg.get("asr_fast", FAST),)       # turbo (1,6 ГБ) грузится только когда нужен — память Mac занята
    for repo in repos:
        try:
            if repo not in _models and not _cached(repo) and not _adopt(repo):   # Р1: скачать без _lock, потом грузить
                _online()
                from huggingface_hub import snapshot_download
                snapshot_download(repo)
            decode(np.zeros(16000, np.float32), repo, "ru")
            WARM_ERR[0] = ""
            READY.set()
        except Exception as e:  # noqa: BLE001 — нет модели и сети: сказать громко, а не молчать (critics #1)
            WARM_ERR[0] = f"{repo}: {str(e)[:160]}"
            print(f"СЛУХ НЕ ГОТОВ: модель распознавания {repo} не загрузилась ({str(e)[:120]}). "
                  f"Нужен интернет один раз или: venv/bin/python -c \"import mlx_whisper\" + install.sh", flush=True)
            try:
                __import__("altron").log("asr_missing", repo=repo, error=str(e)[:200])
            except Exception:  # noqa: BLE001
                pass
    big = cfg.get("asr_big", BIG)   # 21.12 audit #317: точной модели нет — сказать сразу и докачать в фоне, а не при первой фразе
    if big and os.environ.get("ALTRON_SELFTEST") != "1" and big not in _models and not _cached(big) and not _adopt(big):
        WARM_ERR[1] = f"{big}: нет на диске — скачаю в фоне при сети (пока слышу быстрой моделью)"
        print("СЛУХ: " + WARM_ERR[1], flush=True)
        try:
            __import__("altron").log("asr_missing", repo=big, error="нет на диске, фоновая докачка")
        except Exception:  # noqa: BLE001
            pass
        fetch_bg(big)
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
    audio = raw = audio.astype(np.float32)[: 30 * 16000]     # raw — до АРУ: по нему узнаём «ту же фразу, но длиннее»
    if _CFG.get("asr_agc", True) and len(audio):     # тихая речь издалека — подтянуть (АРУ), громкую не трогать
        import voice_extra
        audio = voice_extra.agc(audio, target=0.05)
    secs = len(audio) / 16000
    nm = float(_CFG.get("asr_prompt_name_max", 5.0) or 0)
    if prompt is None and nm > 0 and secs > nm and repo == cfg_fast() and (lang or "ru") in ("ru", "uz"):
        # audit2112 #6: в длинной речи (>5 с) имя в подсказке рождает «…Альтрон…» из чужих разговоров. Стенд r3
        # (27 голосов say/edge + 20 записей хозяина + 21 чужая + 15 живых ложных): ложных 4 → 2, пропусков 1 → 1
        # (порог 3 с: ложных 0, но пропуски 1 → 3; 2 с: пропуски 12). Записи хозяина с именем — 2,5–4,9 с.
        prompt = PROMPT["big-ru"] if (lang or "ru") == "ru" else _OWN + "Salom. " + VOCAB
    # 21.12 «задержки»: слух на каждой микропаузе запускает черновик; человек говорит дальше — черновик не нужен, но
    # стоял в очереди за замком, и настоящая фраза ждала их все (журнал 01:32: 3,8 → 6 → 9 → 14 → 15 с при нагрузке 64).
    # Дождался замка, а следом ждёт более длинная запись, начинающаяся с моей, — уйти без работы.
    me = (next(_seq), repo, raw)
    with _wlock:
        _waiting.append(me)
    with _lock:
        with _wlock:
            _waiting.remove(me)
            stale = any(o[0] > me[0] and o[1] == repo and len(o[2]) >= len(raw) and len(raw)
                        and np.array_equal(o[2][: len(raw)], raw) for o in _waiting)
        if stale:
            return {"text": "", "lang": lang or "ru", "lp": -9.0, "nsp": 1.0, "secs": round(time.time() - t0, 2),
                    "model": repo.rsplit("/", 1)[-1], "stale": True}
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
    if r.compression_ratio > 2.4 or hallu(text, float(r.avg_logprob), float(r.no_speech_prob)) or r.no_speech_prob > 0.6:
        text = ""
    text = fix_words(text)
    took = time.time() - t0
    if text and os.environ.get("ALTRON_SELFTEST") != "1":
        _live(took, repo, secs)
    return {"text": text, "lang": r.language or lang, "lp": round(float(r.avg_logprob), 2),
            "nsp": round(float(r.no_speech_prob), 2), "secs": round(took, 2),
            "model": repo.rsplit("/", 1)[-1]}


LIVE_FLAG = ROOT / "cache" / "live.flag"      # свежий (моложе ~2 мин) — рядом говорят: тяжёлым фоновым задачам уступить


def live_recent(secs: float = 120) -> bool:
    """Для стендов, загрузчиков и обучения: True — хозяин сейчас разговаривает с Альтроном, подождите."""
    try:
        return time.time() - LIVE_FLAG.stat().st_mtime < secs
    except OSError:
        return False


def _live(took: float, repo: str, secs: float) -> None:
    """21.12: в 00:51 живая фраза распознавалась 6,55 с вместо 0,2 с (первый звук ответа — через 10,3 с): машину
    грузили стенды, обучение и загрузчики. Отмечаем живую речь файлом и пишем медленное распознавание в журнал."""
    try:
        LIVE_FLAG.touch()
        if took > 1.5 and repo == FAST:
            import altron as A
            A.log("asr_slow", secs=round(took, 2), audio=round(secs, 1), load=round(os.getloadavg()[0], 1))
    except Exception:  # noqa: BLE001
        pass


def _hedged(call, after: float = 1.6, limit: float = 5.0):
    """20.12 judge2: узбекская фраза 18 срывалась, когда Gemini не укладывался в 4 с (запасной Groq пишет мусор).
    Не ответил за after секунд — второй такой же запрос рядом; берём первый непустой ответ, ждём не дольше limit."""
    import queue
    import threading
    q: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            q.put(call())
        except Exception:  # noqa: BLE001
            q.put(None)
    t0, sent, got = time.time(), 1, 0
    threading.Thread(target=run, daemon=True).start()
    while time.time() - t0 < limit:
        try:
            r = q.get(timeout=max(0.05, (after if sent == 1 else limit) - (time.time() - t0)))
            got += 1
            if r and r.get("text"):
                return r
            if got >= sent and sent == 2:
                return None
        except queue.Empty:
            pass
        if sent == 1 and (got or time.time() - t0 >= after):
            sent = 2
            threading.Thread(target=run, daemon=True).start()
    return None


def _precise(audio: np.ndarray, lang: str, cfg: dict, allow_big: bool = True) -> tuple[dict | None, str]:
    """Точное распознавание команды: Groq Whisper (облако, ≤2,5 с), не вышло — turbo на Mac."""
    mode = cfg.get("asr_cloud", "smart")
    try:                                   # audit2112 #13: без сети / локальный режим — в облако не ходить (секунды впустую)
        import voice
        if voice.offline():
            mode = "off"
    except Exception:  # noqa: BLE001
        pass
    if mode != "off" and cfg.get("asr_provider") == "gemini":    # «распознавание через Google»
        import voice_cloud
        r = voice_cloud.gemini_stt(audio, lang)
        if r and r["text"] and not hallu(r["text"], r.get("lp", -9.0), r.get("nsp", 1.0)):
            return {**r, "text": fix_words(r["text"])}, "cloud"
    if mode != "off" and lang == "uz" and cfg.get("asr_uz_provider", "gemini") == "gemini":
        # 20.12, замер на голосе хозяина: узбекские фразы Groq Whisper пишет «Al-Trum. Salam, ya, Akshay, Musan.» /
        # «I don't, bugun obokha wakannay.», Gemini — верно («Altron bugun ob-havo qanday?»). Узбекский → Gemini (~2 с).
        import voice_cloud
        r = _hedged(lambda: voice_cloud.gemini_stt(audio, "uz", timeout=cfg.get("asr_uz_timeout", 4.0)),
                    after=cfg.get("asr_uz_hedge", 1.6), limit=cfg.get("asr_uz_timeout", 4.0) + 1.0)
        if r and r["text"] and not hallu(r["text"], r.get("lp", -9.0), r.get("nsp", 1.0)):
            return {**r, "text": fix_words(r["text"])}, "cloud"
    if mode != "off":
        import voice_cloud
        # audit2112 #13: русский у быстрой модели уже есть — облако только улучшает, ждать его не дольше 1,5 с
        tmo = cfg.get("asr_cloud_timeout", 2.5)
        if lang == "ru" and not allow_big:
            tmo = min(tmo, cfg.get("asr_cloud_timeout_ru", 1.5))
        r = voice_cloud.stt(audio, lang, PROMPT["big-" + lang] if lang in ("ru", "uz") else VOCAB, timeout=tmo)
        if r and r["text"] and not hallu(r["text"], r.get("lp", -9.0), r.get("nsp", 1.0)) and r["nsp"] < 0.6:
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
            if not _adopt(repo):
                _online()
                from huggingface_hub import snapshot_download
                snapshot_download(repo)
            if WARM_ERR[1].startswith(repo + ":"):   # audit #317: докачалась — снять «нет модели»
                WARM_ERR[1] = ""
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
    pre = _prefetch(audio, cfg) if command and (hint or "ru") == "ru" else None   # audit2112 #13: облако параллельно
    r = decode(audio, fast, None)
    lang, steps, first = r["lang"], "fast", r["text"]
    if not first:                               # тишина/шум (small честно ставит no_speech) — дальше не ищем
        return {**r, "fast_text": "", "need": "", "secs": round(time.time() - t0, 2), "steps": steps}
    dur = len(audio) / 16000
    unsure = cfg.get("asr_unsure_lp", -0.55)
    looks_uz = lang in TURKIC or KZ_CYR.search(r["text"]) or (lang != "ru" and uz_text(r["text"])) \
        or (hint == "uz" and (lang != "ru" or r["lp"] < -0.45))   # в узбекском разговоре — узбекский, пока явно не русский
    need = ""
    if looks_uz and cfg.get("uzbek", True) and (dur >= 1.2 or hint == "uz"):
        lang, need = "uz", "uz"
    elif lang not in ("ru", "uz") and not (lang == "en" and hint == "en") and not (hint and lang == hint) \
            and not (lang == "en" and r["lp"] >= cfg.get("asr_en_lp", -0.4) and len(r["text"].split()) >= 3):
        # audit2112 #14: уверенная английская фраза (3+ слова) остаётся английской — иначе язык «en» недостижим
        # «Альтрон!», «Speak» и т.п.: язык у коротких фраз Whisper угадывает плохо — это русский (0,15 с)
        r = decode(audio, fast, "ru")
        lang, steps = "ru", "fast+ru"
        # язык неясен и по-русски не уверен — часто это узбекская речь (15:19 «Горяч парень калархарский…»)
        need = "mixed" if r["text"] and r["lp"] < unsure and dur >= 1.0 else ""
    elif r["lp"] < unsure and dur >= 1.5:     # не уверен (короткие фразы точной модели не отдаём)
        need = "unsure"
    if cfg.get("asr_cloud", "smart") == "always" and dur >= 1.0:
        need = need or "always"
    if cfg.get("asr_unleak", True) and r["text"] and leaky(r["text"]):
        # 20.12: на шуме Whisper «слышит» начало своей подсказки — «хозяин, Альтрон,», «Альтрон, Альтрон,»
        # (20.12 16:47–16:57: 14 раз за 10 минут тишины). Голое имя проверяем без подсказки: слышно имя или похожее
        # («атом», «а там») — это зов; иначе берём честный результат без подсказки (шум → пусто).
        # Замер 20.12 (27 зовов стенда + 13 ложных записей): зов — с подсказкой lp ≥ −0,6 и nsp ≤ 0,28; выдумка —
        # lp ≤ −0,71 и nsp ≥ 0,35, а без подсказки пусто или lp ≤ −1,5. Уверенное имя не перепроверяем (0 с лишних).
        if not (r["lp"] >= cfg.get("asr_unleak_lp", -0.65) and r["nsp"] <= cfg.get("asr_unleak_nsp", 0.3)):
            r0 = decode(audio, fast, "ru", "")
            t0_ = r0["text"]
            said = t0_ and len(t0_.split()) <= 3 and (_NAME.search(t0_) or wake_like(t0_) or (r0["lp"] >= -1.4 and r0["nsp"] <= 0.55))
            if not said:
                r, first, need, steps = {**r, **r0}, t0_, "", steps + "+noprompt"
    out = {**r, "lang": lang, "fast_text": first, "need": need, "steps": steps,
           "secs": round(time.time() - t0, 2)}
    if command and need:
        return refine(audio, {**out, "_pre": pre} if pre else out, cfg)
    return out


def _prefetch(audio: np.ndarray, cfg: dict) -> dict | None:
    """audit2112 #13: фраза в разговоре (адресована Альтрону) — облако по-русски запускаем сразу, параллельно быстрой
    модели: понадобится уточнение — ответ уже в пути (экономия на время быстрой модели, под нагрузкой — секунды).
    Только облако (turbo не трогаем — он занял бы замок быстрой модели); короткие фразы (<1,5 с) уточнения не ждут.
    Не понадобилось — результат выбрасывается. Без сети / asr_cloud: off / asr_parallel: false — не запускаем."""
    if not cfg.get("asr_parallel", True) or cfg.get("asr_cloud", "smart") == "off" or len(audio) / 16000 < 1.5:
        return None
    try:
        import voice
        if voice.offline():
            return None
    except Exception:  # noqa: BLE001
        pass
    box: dict = {"ev": threading.Event(), "res": (None, "")}

    def run() -> None:
        try:
            box["res"] = _precise(audio, "ru", {**cfg, "asr_big": ""}, allow_big=False)
        except Exception:  # noqa: BLE001
            box["res"] = (None, "")
        finally:
            box["ev"].set()
    threading.Thread(target=run, daemon=True, name="asr-pre").start()
    return box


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
    pre = r.pop("_pre", None) if isinstance(r, dict) else None
    try:
        if pre is not None and probe == "ru" and r["need"] != "uz":   # audit2112 #13: облако уже запрошено параллельно
            pre["ev"].wait(cfg.get("asr_cloud_timeout", 2.5) + 0.5)
            p, how = pre["res"] if pre["ev"].is_set() else (None, "")
            if not p:                          # облако не дало — как раньше: turbo, если уже загружен (без облака)
                p, how = _precise(audio, probe, {**cfg, "asr_cloud": "off"}, allow_big=False)
        else:
            p, how = _precise(audio, probe, cfg, allow_big=r["need"] == "uz")
    except Exception as e:  # noqa: BLE001 — turbo не скачан/не грузится: оставить быструю модель (Н1)
        p, how = None, "err"
        WARM_ERR[1] = f"{cfg.get('asr_big', BIG)}: {str(e)[:120]}"
    if p and probe == "ru" and KZ_CYR.search(p["text"]) and cfg.get("uzbek", True):
        p2, how2 = _precise(audio, "uz", cfg)
        if p2 and p2["text"]:
            p, how, probe = p2, how2 + "-uz", "uz"
    best, lang = r, r["lang"]
    # 21.12 «ложные ответы»: облако побеждало всегда. Замер на записях хозяина: на русскую фразу Groq иногда отдаёт
    # латинскую кашу («Altron, skilku potpísikum nað maður kanali», «Altro, Altro, Altro.») или текст увереннее хуже
    # быстрого («Альтрон, Альтрон, Аткроя Хром, из-за идей.» lp −0,67 против −0,46). Такой ответ не берём.
    if p and p["text"] and how.startswith("cloud") and probe == "ru" and r["need"] in ("unsure", "always") and r["text"]:
        cyr = re.compile(r"[а-яё]", re.I)
        if (cyr.search(r["text"]) and not cyr.search(p["text"])) or (p["lp"] < -0.6 and p["lp"] < r["lp"]):
            p, how = None, "cloud-rej"
    if p and p["text"] and (r["need"] in ("uz", "always", "mixed") or p["lp"] >= r["lp"] or how.startswith("cloud")):
        best = p
        was_cyr = probe == "uz" and uz_cyr(p["text"])
        if was_cyr:                            # judge2: Gemini записал узбекскую речь русскими буквами
            best = p = {**p, "text": uz_latin(p["text"])}
        if probe == "uz":                      # по тексту: узбекские слова/буквы — узбекский, иначе русский
            lang = "uz" if was_cyr or uz_text(p["text"]) else "ru"
    out = {**best, "lang": lang, "fast_text": r.get("fast_text", ""), "need": r["need"],
           "steps": f"{r['steps']}+{how or 'none'}", "secs": round(time.time() - t0, 2)}
    out["junk"] = is_junk(out, cfg)
    return out


# 20.12 judge2: Gemini в 4 случаях из 5 писал «Altron, salom, yaxshimisan?» кириллицей («салом, яхшимисан») —
# uz_text() говорил «русский», и Альтрон отвечал по-русски. Узбекские слова, которых нет в русском:
UZ_CYR = re.compile(r"\b(салом|ассалому|алайкум|яхши\w*|рахмат|раҳмат|бугун\w*|эртага|кеча|нима\w*|кандай|қандай|канака|"
                    r"керак|йук|йўқ|майли|илтимос|соат|неча|нечта|каерда|қаерда|качон|қачон|нега|менга|сенга|сизга|хайр|"
                    r"хаво|ҳаво|айтиб|айт|гапир\w*|килинг|қилинг|килиб|беринг|бер|очинг|ёпинг|куй|қўй|узбекча|ўзбекча|тилида|"
                    r"хозир|ҳозир|катта|кичик|булади|бўлади|борми|йукми|ишла\w*|курсат\w*|кўрсат\w*)\b", re.I)
UZ_CYR_STRONG = re.compile(r"\b(салом|ассалому|алайкум|яхши\w*|рахмат|раҳмат|кандай|қандай|канака|майли|илтимос|хайр|"
                           r"йўқ|қаерда|қачон|узбекча|ўзбекча|ҳозир|бўлади|кўрсат\w*|қилинг)\b", re.I)   # audit2112 #42
_UZ_MAP = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
           "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
           "х": "x", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ь": "", "ы": "i", "э": "e", "ю": "yu", "я": "ya",
           "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h"}


def uz_cyr(text: str) -> bool:
    """Узбекская речь, записанная кириллицей: два узбекских слова и больше (или вся фраза), не меньше трети слов."""
    words = [w for w in re.findall(r"[а-яёўқғҳ'-]+", text.lower()) if not w.startswith(("альтрон", "алтрон"))]
    hits = len(UZ_CYR.findall(text))
    # audit2112 #42: одно слово («Бер», «Катта») — узбекское, только если его нет в русской речи как обрывка
    return bool(words) and (hits >= 2 or (hits == len(words) and bool(UZ_CYR_STRONG.search(text)))) and hits * 3 >= len(words)


def uz_latin(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        low = ch.lower()
        t = _UZ_MAP.get(low)
        if t is None:
            out.append(ch)
            continue
        if low == "е" and (i == 0 or not text[i - 1].isalpha()):
            t = "ye"
        out.append(t.capitalize() if ch.isupper() else t)
    return "".join(out)


def uz_text(text: str) -> bool:
    """Текст узбекский? Узбекские слова латиницей или казахо-узбекские буквы в кириллице.
    Не по числу латинских букв: «поищи на OLX MacBook Pro M2 Max» — русский."""
    if KZ_CYR.search(text):
        return True
    words = re.findall(r"[\w'ʻ’]+", text)
    cyr = sum(bool(re.search(r"[а-яё]", w, re.I)) for w in words)
    uz = len(UZ_LAT.findall(text))
    return (uz >= 2 or (uz == 1 and bool(UZ_STRONG.search(text)))) and uz * 2 >= cyr   # audit2112 #42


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
_SKEL = re.compile(r"^[аоэуы]у?л?[ьъ]?т[ыиеэ]?р?[оаыэ]?[нмз]?")   # audit2112 #37: латинская l уже стала «л» (_TR)


def wake_like(text: str) -> bool:
    """Начало фразы звучит как «Альтрон» (атом, отам, альтерн, outron…) — стоит перепроверить."""
    w = re.findall(r"[^\W\d_]+", text.lower().translate(_TR))[:2]
    for x in (w[:1] and w[0], "".join(w)):
        m = x and _SKEL.match(x)
        # audit2112 #7: «Это», «Отец», «Утро», «Отель» — не имя: скелет ≥4 букв и с «л» или концом на н/м/з («атом», «отам»)
        if m and len(m.group()) >= 4 and ("л" in m.group() or m.group()[-1] in "нмз"):
            return True
    return False


_NAME = re.compile(r"(альтрон|алтрон|ультрон|альтран|олтрон|altron|altran|ultron|oltron)\w*", re.I)


def leaky(text: str) -> bool:
    """Во фразе только то, что есть в начале подсказки: имя хозяина и «Альтрон» (сколько угодно раз)."""
    t = _NAME.sub(" ", text)
    if OWNER:
        t = re.sub(re.escape(OWNER), " ", t, flags=re.I)
    return bool(_NAME.search(text)) and not re.search(r"[^\W\d_]", t)


def wake_recheck(audio: np.ndarray, biased: bool) -> dict:
    """Ещё раз по-русски: biased — с подсказкой «Альтрон.» (возврат пропущенного);
    иначе без подсказки — проверка, что «Альтрон» не выдуман из подсказки на шуме."""
    return decode(audio, cfg_fast(), "ru", "Альтрон." if biased else "")


def cfg_fast() -> str:
    return _CFG.get("asr_fast", FAST)
