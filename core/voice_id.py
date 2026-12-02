"""Узнавание хозяина по голосу (Resemblyzer, лицензия Apache 2.0, работает на CPU, офлайн).

Образец: хозяин сам говорит «Альтрон, запомни мой голос» и повторяет 12 фраз
(или вручную: venv/bin/python core/voice_id.py enroll). Записи — voice/owner/*.wav,
отпечаток — voice/owner/owner.npy, порог — voice/owner/owner.json.
Включение — config.yaml:  voice_id: {enabled: true, stranger: ignore|reply}
"""
from __future__ import annotations

import json
import sys
import threading
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "voice" / "owner"
EMB, META = DIR / "owner.npy", DIR / "owner.json"
SR = 16000
PHRASES = [
    "Альтрон, как там мой MacBook?",
    "Привет, Альтрон, что нового на канале?",
    "Открой YouTube и найди обзор нового айфона.",
    "Напомни через десять минут позвонить маме.",
    "Сколько свободного места на диске?",
    "Включи музыку погромче.",
    "Расскажи коротко новости про смартфоны.",
    "Альтрон, стоп, хватит.",
    "Какая завтра погода в Ташкенте?",
    "Запиши в заметки: снять обзор в пятницу.",
    "Salom, Altron, bugun ishlar qanday?",
    "Сделай мне план видео про бюджетные телефоны.",
]
_enc = {"e": None}
_lock = threading.Lock()


def encoder():
    with _lock:
        if _enc["e"] is None:
            from resemblyzer import VoiceEncoder
            _enc["e"] = VoiceEncoder("cpu", verbose=False)
    return _enc["e"]


def embed(audio: np.ndarray) -> np.ndarray | None:
    from resemblyzer import preprocess_wav
    wav = preprocess_wav(audio.astype(np.float32), source_sr=SR)
    if len(wav) < SR * 0.6:              # после вырезания тишины слишком мало речи
        return None
    return encoder().embed_utterance(wav)


def enrolled() -> bool:
    return EMB.exists()


def check(audio: np.ndarray, threshold: float | None = None) -> tuple[bool, float | None]:
    """(хозяин ли, сходство 0..1). Короткая фраза (<1 с) или нет образца — считаем хозяином."""
    if not enrolled() or len(audio) < SR * 1.0:
        return True, None
    e = embed(audio)
    if e is None:
        return True, None
    owner = np.load(EMB)
    score = float(np.dot(e, owner) / (np.linalg.norm(e) * np.linalg.norm(owner)))
    if threshold is None or threshold <= 0:
        threshold = json.loads(META.read_text()).get("threshold", 0.72) if META.exists() else 0.72
    return score >= threshold, round(score, 3)


def save_wav(path: Path, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def build() -> dict:
    """Отпечаток из всех записей + порог (самое низкое сходство своих фраз минус запас)."""
    files = sorted(DIR.glob("*.wav"))
    embs = [e for e in (embed(load_wav(f)) for f in files) if e is not None]
    if len(embs) < 5:
        return {"ok": False, "n": len(embs)}
    E = np.stack(embs)
    owner = E.mean(axis=0)
    owner /= np.linalg.norm(owner)
    np.save(EMB, owner)
    own = []                                  # «оставь одну»: насколько каждая фраза похожа на остальные
    for i in range(len(E)):
        rest = np.delete(E, i, axis=0).mean(axis=0)
        own.append(float(np.dot(E[i], rest) / (np.linalg.norm(E[i]) * np.linalg.norm(rest))))
    thr = round(max(0.6, min(0.8, min(own) - 0.06)), 3)
    meta = {"ok": True, "n": len(E), "own_min": round(min(own), 3), "own_mean": round(float(np.mean(own)), 3),
            "threshold": thr}
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


def enroll_voice(speak, listen_phrase, log=print) -> str:
    """Запись образца голосом: Альтрон просит повторить фразы. listen_phrase(timeout) → audio|None."""
    DIR.mkdir(parents=True, exist_ok=True)
    for f in DIR.glob("*.wav"):
        f.unlink()
    speak("Хорошо. Повторяй за мной фразы, обычным голосом. Начнём.")
    got = 0
    for i, ph in enumerate(PHRASES, 1):
        speak(ph)
        audio = listen_phrase(10)
        if audio is None or len(audio) < SR * 0.8:
            speak("Не расслышал, дальше.")
            continue
        save_wav(DIR / f"{i:02d}.wav", audio)
        got += 1
        log(f"образец голоса {i}/{len(PHRASES)}")
    meta = build()
    if not meta.get("ok"):
        return "Мало записей получилось, давай попробуем ещё раз позже."
    return f"Готово, запомнил твой голос по {meta['n']} фразам. Теперь «стоп» и «тихо» чужим голосом меня не остановят."


def _cli() -> None:
    """venv/bin/python core/voice_id.py enroll | build | test <file.wav>"""
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        print(build())
    elif cmd == "test":
        print(check(load_wav(Path(sys.argv[2]))))
    elif cmd == "enroll":
        import sounddevice as sd
        DIR.mkdir(parents=True, exist_ok=True)
        for i, ph in enumerate(PHRASES, 1):
            input(f"\n[{i}/{len(PHRASES)}] Нажмите Enter и скажите: «{ph}» (4 секунды)")
            a = sd.rec(int(SR * 4), samplerate=SR, channels=1, dtype="float32")
            sd.wait()
            save_wav(DIR / f"{i:02d}.wav", a[:, 0])
        print(build())


if __name__ == "__main__":
    _cli()
