"""Стенд слова-активации: слышит ли Альтрон «Альтрон» и не откликается ли на чужое.

Каждый wav идёт тем же путём, что живой микрофон: кадры 30 мс → listen.Ears.phrase() (порог/VAD)
→ voice_asr.recognize() → listen.wake_check(). Облако (Groq) не трогаем: вместо него turbo на Mac.

  venv/bin/python tools/wake_bench.py --gen      # собрать wav в cache/wake_bench/{pos,neg}
  venv/bin/python tools/wake_bench.py            # прогнать, таблица + cache/wake_bench/result-*.json
  venv/bin/python tools/wake_bench.py --quick    # 6 pos + 6 neg (ежедневная самопроверка)
  venv/bin/python tools/wake_bench.py --gen-say  # 03.12: другие голоса/микрофоны (say, офлайн) → pos/say_*, neg/say_*
  venv/bin/python tools/wake_bench.py --only=say_   # прогнать только файлы с этим началом имени
"""
from __future__ import annotations

import asyncio
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
DIR = ROOT / "cache" / "wake_bench"
SR = 16000
QUICK_POS = ["pos/dmitry_n_0", "pos/svetlana_f_0", "pos/milena_n_1", "pos/pdmitri_n_3_noise", "pos/svetlana_n_5_quiet",
             "pos/pirina_s_4_music", "pos/pdmitri_f_7_quiet", "pos/sardor_n_1"]
QUICK_NEG = ["neg/near_dmitry_0", "neg/near_svetlana_6", "neg/near2_dmitry_0", "neg/music_0", "neg/eng_0", "neg/own_0",
             "neg/uzvid_0", "neg/noise_0"]

POS_RU = ["Альтрон", "Альтрон!", "Альтрон, который час?", "Альтрон, открой YouTube", "Альтрон, какая погода завтра?",
          "Эй, Альтрон, ты тут?", "Альтрон, поставь таймер на пять минут", "Альтрон?"]
POS_UZ = ["Altron, bugun ob-havo qanday?", "Altron, salom", "Altron!"]
NEAR = ["Альберт, ты где?", "Возьми патрон и электрон", "Это ультра новый телефон", "Алтын сегодня дорожает",
        "Открой YouTube и включи музыку", "Антон, привет, как дела?", "Автор этого видео молодец",
        "Какая погода завтра в Ташкенте?", "Сколько стоит айфон на Узуме?", "Олег, позвони мне вечером"]
# похоже звучат на «Альтрон» (то, во что маленький Whisper превращает быстрое «Альтрон»)
NEAR2 = ["А там уже никого нет", "Это не то, что я хотел", "Атом очень маленький", "Отправь маме сообщение",
         "Альбом новый вышел", "Алло, ты меня слышишь?", "Ой, там дождь идёт", "Аттракцион сегодня закрыт",
         "Олтин сотиб олдим", "Эльдор, иди сюда"]


def load(path: str | Path) -> np.ndarray:
    """Любой звук → 16 кГц моно float32 (через ffmpeg)."""
    out = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(a ** 2)) + 1e-9)


def level(a: np.ndarray, target: float) -> np.ndarray:
    return a * (target / rms(a))


def cut(a: np.ndarray, i: int, n: int, secs: float) -> np.ndarray:
    """i-й из n кусков по secs секунд, равномерно по всей записи."""
    w = int(SR * secs)
    start = int((len(a) - w) * (i + 0.5) / n) if len(a) > w else 0
    return a[start:start + w]


def save(name: str, a: np.ndarray) -> None:
    p = DIR / f"{name}.wav"
    p.parent.mkdir(parents=True, exist_ok=True)
    sf.write(p, np.clip(a, -1, 1).astype(np.float32), SR)


async def edge(text: str, voice: str, rate: str, out: Path) -> None:
    import edge_tts
    for k in range(3):                     # сервис иногда молчит — повторить
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(out))
            return
        except Exception:  # noqa: BLE001
            await asyncio.sleep(2 + 3 * k)
    raise RuntimeError(f"edge-tts: {voice} {text}")


_piper: dict = {}


def piper(text: str, name: str, rate: str) -> np.ndarray:
    if not (ROOT / "voice" / "piper" / f"ru_RU-{name}-medium.onnx").exists():   # 03.12: у новичка Piper нет — Milena
        return tts(text, "milena", rate if rate != "+60%" else "+30%")
    import wave
    from piper import PiperVoice, SynthesisConfig
    if name not in _piper:
        _piper[name] = PiperVoice.load(str(ROOT / "voice" / "piper" / f"ru_RU-{name}-medium.onnx"))
    tmp = DIR / "tmp.wav"
    ls = {"+0%": 1.0, "+30%": 0.75, "-15%": 1.18, "+60%": 0.6}[rate]
    with wave.open(str(tmp), "wb") as w:
        _piper[name].synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=ls))
    return load(tmp)


def tts(text: str, voice: str, rate: str = "+0%") -> np.ndarray:
    tmp = DIR / "tmp.mp3"
    if voice.startswith("piper-"):
        return piper(text, voice[6:], rate)
    if voice == "milena":
        tmp = DIR / "tmp.aiff"
        r = {"+0%": 180, "+30%": 240, "-15%": 150}[rate]
        subprocess.run(["say", "-v", "Milena", "-r", str(r), "-o", str(tmp), text], check=True)
    else:
        try:
            asyncio.run(edge(text, voice, rate, tmp))
        except RuntimeError:               # облачный голос не ответил — офлайн Piper того же пола
            return piper(text, "irina" if "Svetlana" in voice or "Madina" in voice else "dmitri", rate)
    return load(tmp)


def gen() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    # 03.12 (paths-audit): музыка/видео/озвучка — записи хозяина; у новичка их нет — эти пробы пропускаем
    mp = next((p for p in (ROOT / "music" / "x.mp3", Path.home() / "Downloads" / "Daft Punk - End of Line.mp3")
               if p.exists()), None)
    music = load(mp) if mp else None
    rng = np.random.default_rng(7)
    voices = {"dmitry": "ru-RU-DmitryNeural", "svetlana": "ru-RU-SvetlanaNeural", "milena": "milena",
              "pdmitri": "piper-dmitri", "pirina": "piper-irina"}
    rates = {"n": "+0%", "f": "+30%", "s": "-15%"}
    # ---- с «Альтрон»: 3 голоса × 8 фраз (темп по кругу) + шум/тихо/музыка + узбекские голоса
    for vi, (vn, v) in enumerate(voices.items()):
        for i, text in enumerate(POS_RU):
            rk = "nfs"[(i + vi) % 3]
            a = level(tts(text, v, rates[rk]), 0.06)
            tag = ""
            if i in (3, 6):                       # вентилятор/улица: белый шум ~10 дБ ниже речи
                a = a + rng.normal(0, 0.019, len(a)).astype(np.float32); tag = "_noise"
            elif i in (5, 7):                     # тихо, с другого конца комнаты
                a = level(a, 0.018); tag = "_quiet"
            elif i == 4 and music is not None:    # фоном играет музыка
                seg = music[SR * 30: SR * 30 + len(a)]
                a = a + level(seg, 0.025)[: len(a)]; tag = "_music"
            save(f"pos/{vn}_{rk}_{i}{tag}", a)
    for vn, v in {"sardor": "uz-UZ-SardorNeural", "madina": "uz-UZ-MadinaNeural"}.items():
        for i, text in enumerate(POS_UZ):
            save(f"pos/{vn}_n_{i}", level(tts(text, v), 0.06))
    for i, text in enumerate(["Альтрон", "Альтрон, привет"]):       # очень быстро
        save(f"pos/dmitry_vfast_{i}", level(tts(text, "ru-RU-DmitryNeural", "+60%"), 0.06))
    # ---- без «Альтрон»
    for i, text in enumerate(NEAR):
        vn, v = list(voices.items())[i % 5]
        save(f"neg/near_{vn}_{i}", level(tts(text, v, rates["nfs"[i % 3]]), 0.06))
    gen_near2(voices, rates)
    for i in range(6 if music is not None else 0):                        # музыка
        save(f"neg/music_{i}", level(cut(music, i, 6, 8), 0.05))
    eng = sorted(glob.glob(str(ROOT / "videos" / "history" / "*" / "voice.wav")))
    for i in range(5 if eng else 0):                                      # английская озвучка видео
        save(f"neg/eng_{i}", level(cut(load(eng[i % len(eng)]), i, 5, 8), 0.05))
    own = sorted(f for f in glob.glob(str(ROOT / "cache" / "audio" / "1*.wav")) if sf.info(f).duration > 2.5)
    for i, f in enumerate(own[:6]):                                       # голос самого Альтрона
        save(f"neg/own_{i}", level(load(f)[: SR * 10], 0.05))
    uzp = Path.home() / "Downloads" / "Uzbek Review Channel Invite.mp4"
    uz = load(uzp) if uzp.exists() else None
    for i in range(4 if uz is not None else 0):                                                    # узбекская речь из видео
        save(f"neg/uzvid_{i}", level(cut(uz, i, 4, 6), 0.05))
    gen_noise(rng)
    (DIR / "tmp.mp3").unlink(missing_ok=True)
    (DIR / "tmp.aiff").unlink(missing_ok=True)
    print(f"pos {len(glob.glob(str(DIR / 'pos/*.wav')))}, neg {len(glob.glob(str(DIR / 'neg/*.wav')))}")


def gen_near2(voices: dict, rates: dict) -> None:
    for i, text in enumerate(NEAR2):
        vn, v = list(voices.items())[i % 5]
        if i == 8:
            vn, v = "sardor", "uz-UZ-SardorNeural"
        save(f"neg/near2_{vn}_{i}", level(tts(text, v, rates["fns"[i % 3]]), 0.06))


def gen_noise(rng) -> None:
    """Шумы комнаты: на них Whisper «слышит» свою подсказку."""
    n = SR * 6
    t = np.arange(n) / SR
    white = rng.normal(0, 1, n)
    brown = np.cumsum(white); brown -= np.convolve(brown, np.ones(800) / 800, "same")
    hum = sum(np.sin(2 * np.pi * f * t) / k for k, f in enumerate((50, 100, 150, 200), 1))
    clicks = np.zeros(n); clicks[rng.integers(0, n, 40)] = 1; clicks = np.convolve(clicks, rng.normal(0, 1, 200), "same")
    band = np.convolve(white, np.hanning(40), "same")            # «дыхание»/шорох
    for i, (a, lv) in enumerate([(white, 0.01), (white, 0.02), (brown, 0.02), (hum, 0.015), (clicks, 0.03),
                                 (band, 0.02), (band, 0.006)]):
        save(f"neg/noise_{i}", level(a.astype(np.float32), lv))


# ---------- 03.12: «любой человек, любой микрофон» — системные голоса macOS (офлайн, без облака) ----------
SAY_POS = ["Альтрон, который час?", "Альтрон, открой YouTube.", "Альтрон!", "Эй, Альтрон, ты тут?",
           "Альтрон. [[slnc 900]] Включи музыку.", "Альтрон, поставь таймер на пять минут.", "Альтрон?",
           "Альтрон, какая погода завтра?"]
SAY_NEG = NEAR[:6] + NEAR2[:6] + ["Слушай, а где мой телефон?", "Ну давай уже, включай."]
# голос, слов/мин, высота (1 — как есть, <1 ниже — «мужской», >1 выше — «детский»), микрофон
SAY_VOICES = [("Milena", 175, 1.0), ("Milena", 240, 0.8), ("Milena", 150, 1.18), ("Lesya", 180, 1.0),
              ("Aru", 170, 1.0), ("Milena", 210, 0.88), ("Lesya", 160, 0.85), ("Milena", 190, 1.08)]
SAY_MICS = ["clean", "noise", "tiny", "phone", "room", "muffled", "loud"]
MIC_AF = {"phone": "highpass=f=300,lowpass=f=3400", "muffled": "lowpass=f=2000",
          "room": "aecho=0.8:0.6:45|80:0.35|0.25"}


def say_tts(text: str, voice: str, rate: int, pitch: float, mic: str) -> np.ndarray:
    tmp = DIR / "tmp.aiff"
    subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", str(tmp), text], check=True)
    af = []
    if pitch != 1.0:                       # другой тембр: сдвиг высоты с сохранением темпа
        af += [f"asetrate=22050*{pitch}", "aresample=22050", f"atempo={1 / pitch:.4f}"]
    if mic in MIC_AF:
        af.append(MIC_AF[mic])
    out = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(tmp)] + (["-af", ",".join(af)] if af else []) +
                         ["-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def mic_level(a: np.ndarray, mic: str, rng) -> np.ndarray:
    if mic == "tiny":                       # тихий встроенный микрофон / говорят издалека: речь ≈ −43 дБ
        return level(a, 0.007)
    if mic == "loud":                       # горячий микрофон/гарнитура у рта
        return level(a, 0.25)
    a = level(a, 0.05)
    if mic == "noise":                      # вентилятор/улица ~12 дБ ниже речи
        a = a + rng.normal(0, 0.013, len(a)).astype(np.float32)
    return a


def gen_say() -> None:
    rng = np.random.default_rng(12)
    for f in list(DIR.glob("pos/say_*.wav")) + list(DIR.glob("neg/say_*.wav")):
        f.unlink()
    k = 0
    for vi, (v, rate, pitch) in enumerate(SAY_VOICES):
        for j in range(3):                                     # 8 голосов × 3 фразы = 24
            text = SAY_POS[(vi * 3 + j) % len(SAY_POS)]
            mic = SAY_MICS[k % len(SAY_MICS)]
            k += 1
            save(f"pos/say_{v.lower()}{int(pitch * 100)}_{j}_{mic}", mic_level(say_tts(text, v, rate, pitch, mic), mic, rng))
    for v in ("Daniel", "Samantha"):                            # английский акцент: одно имя
        save(f"pos/say_{v.lower()}100_0_clean", mic_level(say_tts("Altron!", v, 170, 1.0, "clean"), "clean", rng))
    for i, text in enumerate(SAY_NEG):                          # те же голоса и микрофоны, но без имени
        v, rate, pitch = SAY_VOICES[i % len(SAY_VOICES)]
        mic = SAY_MICS[(i + 2) % len(SAY_MICS)]
        save(f"neg/say_{v.lower()}{int(pitch * 100)}_{i}_{mic}", mic_level(say_tts(text, v, rate, pitch, mic), mic, rng))
    (DIR / "tmp.aiff").unlink(missing_ok=True)
    print(f"say: pos {len(list(DIR.glob('pos/say_*.wav')))}, neg {len(list(DIR.glob('neg/say_*.wav')))}")


def run_one(L, ASR, path: Path) -> dict:
    """Один wav как живой микрофон: тихая комната 1 с → звук → 1,5 с тишины."""
    a = sf.read(path, dtype="float32")[0]
    rng = np.random.default_rng(1)
    lvl = 0.0005 if path.stem.endswith("_tiny") else 0.002       # тихий микрофон — и фон тише
    floor = lambda n: rng.normal(0, lvl, n).astype(np.float32)  # noqa: E731
    stream = np.concatenate([floor(SR), a, floor(int(SR * 1.5))])
    ears = L.Ears()
    ears.last = float("inf")                                       # не открывать настоящий микрофон
    t0 = 1_000.0
    for k in range(0, len(stream) - L.FRAME + 1, L.FRAME):
        ears.q.put((t0 + k / SR, stream[k:k + L.FRAME]))
    hits = []
    while not ears.q.empty():
        seg = ears.phrase(timeout=0.3)
        if seg is None:
            break
        r = ASR.recognize(seg, L.CFG)
        verdict, text, *_ = L.wake_check(seg, r)
        hits.append({"v": verdict, "text": (text or r.get("text", ""))[:90], "lp": r.get("lp"),
                     "fast": r.get("fast_text", "")[:60], "secs": round(len(seg) / SR, 2)})
    woke = any(h["v"] in ("wake", "junk") for h in hits)
    return {"file": path.stem, "woke": woke, "hits": hits}


def bench(names: list[str] | None = None, verbose: bool = True) -> dict:
    import os
    os.environ.setdefault("ALTRON_SELFTEST", "1")   # 03.12: стенд не трогает Мак (камера, корпус ложных, отладка)
    import altron as A
    A.log = lambda *a, **k: None                  # не засорять живой журнал
    import listen as L
    import voice_asr as ASR
    L.log = lambda *a, **k: None
    L.CFG = dict(L.CFG, asr_cloud="off")          # Groq — только для живых запросов
    for a in sys.argv:                            # --set=speech_floor=0.012 — сравнить с другой настройкой
        if a.startswith("--set="):
            k, v = a[6:].split("=", 1)
            L.CFG[k] = __import__("yaml").safe_load(v)
    ASR.warm(L.CFG)
    if L.CFG.get("asr_big") and names is None:    # в быстрой проверке turbo не грузим (1,6 ГБ)
        ASR._model(L.CFG["asr_big"])              # turbo вместо облака
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "")
    files = [DIR / f"{n}.wav" for n in names] if names else \
        sorted(DIR.glob(f"pos/{only}*.wav")) + sorted(DIR.glob(f"neg/{only}*.wav"))
    t0 = time.time()
    rows = [dict(run_one(L, ASR, f), kind=f.parent.name) for f in files if f.exists()]
    pos = [r for r in rows if r["kind"] == "pos"]
    neg = [r for r in rows if r["kind"] == "neg"]
    miss = [r for r in pos if not r["woke"]]
    fa = [r for r in neg if r["woke"]]
    res = {"t": time.strftime("%Y-%m-%d %H:%M"), "pos": len(pos), "miss": len(miss), "neg": len(neg),
           "false": len(fa), "secs": round(time.time() - t0, 1), "rows": rows}
    if verbose:
        for r in miss + fa:
            print(("ПРОПУСК " if r["kind"] == "pos" else "ЛОЖНО   ") + r["file"], "→",
                  "; ".join(f"{h['v'] or '-'}: «{h['text']}» lp={h['lp']} {h['secs']}с" for h in r["hits"]) or "фраза не выделена")
        for tag, sel in (("старый набор", lambda r: not r["file"].startswith("say_")),
                         ("голоса say", lambda r: r["file"].startswith("say_"))):
            p, n = [r for r in pos if sel(r)], [r for r in neg if sel(r)]
            if p and len(p) < len(pos):
                print(f"  {tag}: услышал {sum(r['woke'] for r in p)}/{len(p)}, ложных {sum(r['woke'] for r in n)}/{len(n)}")
        print(f"С «Альтрон»: {len(pos) - len(miss)}/{len(pos)} услышал, пропусков {len(miss)}. "
              f"Без него: ложных {len(fa)}/{len(neg)}. {res['secs']} с")
    return res


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv):
        print(__doc__)
        sys.exit()
    if "--gen-say" in sys.argv:
        gen_say()
        sys.exit()
    if "--gen" in sys.argv:
        gen()
        sys.exit()
    quick = "--quick" in sys.argv
    names = QUICK_POS + QUICK_NEG
    if quick and not all((DIR / f"{n}.wav").exists() for n in names):
        # 03.12 (paths-audit): у новичка нет записей хозяина — быстрая проверка на голосах macOS (офлайн)
        if not list(DIR.glob("pos/say_*.wav")):
            gen_say()
        names = [f"pos/{p.stem}" for p in sorted(DIR.glob("pos/say_*.wav"))[::3]] + \
                [f"neg/{p.stem}" for p in sorted(DIR.glob("neg/say_*.wav"))[::2]]
    res = bench(names if quick else None)
    if quick:                  # ежедневная самопроверка слуха: supervisor (раз в сутки) и selftest читают файл
        res["ok"] = res["miss"] <= 1 and res["false"] == 0
        res["bad"] = [r["file"] for r in res.pop("rows") if r["woke"] != (r["kind"] == "pos")]
        (ROOT / "cache" / "wake_health.json").write_text(json.dumps(res, ensure_ascii=False))
        sys.exit(0 if res["ok"] else 1)
    if not quick:
        tag = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--tag=")), "run")
        (DIR / f"result-{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
