"""Фильтры слуха: что считать командой, а что — эхом, шумом, галлюцинацией Whisper или чужим голосом.
Вынесено из listen.py."""
from __future__ import annotations

import re
import time

import numpy as np

import altron as A
import voice_out as VO

CFG = A.CFG
SR = 16000
STOP_WORDS = re.compile(r"\b(стоп\w*|stop|хватит|замолчи\w*|тихо|довольно|отмена|отмени\w*|cancel|to'xta\w*|toxta\w*|тўхта\w*|bas)\b", re.I)
log = print
speak = None   # listen.py подставит свои log/speak


def stranger(audio: np.ndarray, barge: bool = False) -> bool:
    """True — голос не хозяина (если включено в config: voice_id.enabled).
    barge=True — проверка «стоп/тихо» поверх ответа: работает и без enabled, если образец записан
    и voice_id.barge_only (02.12: чужие голоса рядом не обрывают Альтрона)."""
    vid = dict(CFG.get("voice_id") or {})
    if vid.get("enabled") == "auto":   # 03.12 (critics #20): auto — включается сам, как только записан образец голоса
        try:
            import voice_id
            vid["enabled"] = voice_id.enrolled()
        except Exception:  # noqa: BLE001
            vid["enabled"] = False
    if not vid.get("enabled"):
        if not (barge and vid.get("barge_only", True)):
            return False
        try:
            import voice_id
            if not voice_id.enrolled():
                return False
        except Exception:  # noqa: BLE001
            return False
    try:
        import voice_id
        ok, score = voice_id.check(audio, vid.get("threshold", 0.72))
    except Exception as e:  # noqa: BLE001 — нет модели/образца: не мешаем
        A.log("voice_id_error", error=str(e)[:200])
        return False
    A.log("voice_id", score=score, ok=ok)
    A.STATE["voice_score"] = (time.time(), score, vid.get("threshold", 0.72))
    if ok:
        return False
    log(f"чужой голос (сходство {score})")
    if vid.get("stranger", "ignore") == "reply" and not barge:
        speak("Я вас не знаю.")
    return True


OK_SHORT = re.compile(r"^(да|нет|ага|угу|давай|ещё|еще|подробнее|дальше|продолжай|понятно|спасибо|ладно|спи|spi|uxla|"
                      r"ha|xa|ха|ҳа|ok|ок|yo'q|xo'p|rahmat|davom et)\W*$", re.I)


def plausible(r: dict, ears, lang: str | None) -> str:
    """Почему фразу без слова «Альтрон» не надо считать командой ('' — можно).
    Отсекает галлюцинации Whisper («Speak», «Продолжение следует») и подхват своего голоса."""
    heard = r["text"]
    words = re.findall(r"\w+", heard.lower())
    if not words:
        return "пусто"
    # хвост эха сразу после своей речи — только без эхоподавления (с ним эха нет, а защита съедала
    # быстрые ответы хозяина: «Слушаешь меня?» сразу после «дзинь»)
    if not VO.AEC.alive and VO.ECHO.played_until() and \
            ears.t_start < VO.ECHO.played_until() + CFG.get("echo_guard", 0.8):
        return "сразу после своей речи"
    try:   # 21.12: «Да, выполняй.» на вопрос «Выполнить? да / нет» — ответ хозяина, а не эхо вопроса;
        import shell_agent as _SA   # hub: и короткое «да»/«ҳа» с низкой уверенностью Whisper (не тишина: nsp ≤ 0.5)
        if (_SA.STATE.get("pending") or A.STATE.get("pending")) and _SA.answer(heard) and r.get("nsp", 0) <= 0.5:
            return ""
    except Exception:  # noqa: BLE001
        pass
    if r.get("nsp", 0) > 0.5 or r.get("lp", 0) < CFG.get("follow_min_lp", -0.85):
        return f"неуверенно lp={r.get('lp')} nsp={r.get('nsp')}"
    if not re.search(r"[а-яё]", heard, re.I) and lang != "uz" and r["lang"] != "uz" and len(words) <= 2:
        return "одиночное слово не по-русски"
    import voice_asr
    head = set(re.findall(r"\w+", (voice_asr._OWN + "Альтрон").lower()))   # audit2112 #15: только начало подсказки,
    if all(w in head for w in words) or voice_asr.prompt_echo(heard):      # не бренды из словаря («YouTube Shorts»)
        return "эхо подсказки Whisper"
    echo = VO.ECHO.recent_words()
    if len(words) > 4 and sum(w in echo for w in words) / len(words) >= 0.6:
        return "похоже на своё эхо"
    if 2 <= len(words) <= 4 and exact_echo(heard, VO.ECHO.recent_text()):   # короткое — только дословное эхо
        return "похоже на своё эхо"
    if len(words) == 1 and len(words[0]) <= 3 and not OK_SHORT.match(heard.strip()) and not STOP_WORDS.search(heard):
        return "слишком коротко"
    return ""


def owner_ok(strict: float = 0.05, max_age: float = 60) -> bool:
    """Второй этап (verifier): для опасных действий голос последней команды должен быть похож на хозяина
    с запасом strict над обычным порогом. Нет образца / проверка выключена / фраза короткая — True."""
    t, score, thr = A.STATE.get("voice_score") or (0, None, 0.72)
    if score is None or time.time() - t > max_age:
        return True
    return score >= thr + strict


STOP_BASE = ["стоп", "хватит", "замолчи", "тихо", "довольно", "отмена", "stop"]


def fuzzy_stop(heard: str) -> bool:
    """Короткая фраза (≤2 слов), похожая на стоп-слово: «стоб», «хвати», «отмена!» (SequenceMatcher ≥ 0.75)."""
    from difflib import SequenceMatcher
    words = re.findall(r"\w+", heard.lower())
    if not words or len(words) > 2:
        return False
    return any(SequenceMatcher(None, w, s).ratio() >= 0.75 for w in words for s in STOP_BASE)


def is_stop(heard: str, echo_words: set[str]) -> bool:
    """Стоп-слово, которого Альтрон сам сейчас не произносил (иначе это эхо). Свой «стоп» = эхо."""
    if not VO.ECHO.active(tail=3.0):   # audit #185: свой голос молчит >3 с — эха нет, «стоп» хозяина работает
        echo_words = set()
    if any(w.lower() not in echo_words for w in STOP_WORDS.findall(heard)):
        return True
    return fuzzy_stop(heard) and not any(w in echo_words for w in re.findall(r"\w+", heard.lower()))


def exact_echo(heard: str, recent: str) -> bool:
    """Короткая фраза (≤4 слов) — эхо, только если она дословно идёт подряд в недавно сказанном."""
    hw = re.findall(r"\w+", heard.lower())
    rw = re.findall(r"\w+", (recent or "").lower())
    if not hw or len(hw) > 4:
        return False
    return any(rw[i:i + len(hw)] == hw for i in range(len(rw) - len(hw) + 1))
