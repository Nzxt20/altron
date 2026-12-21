"""Автомонтаж Shorts/Reels из обзоров (локально, бесплатно).

  venv/bin/python core/shorts.py <видео> [--n 4]
  → <папка Альтрона>/shorts/<имя>/short-1.mp4 … + превью .jpg + shorts.json

Шаги: 1) Whisper (mlx, large-v3, язык uz по умолчанию) — слова с таймкодами; 2) кандидаты 30–60 с по границам фраз;
3) оценка мозгом: Ollama qwen3:8b (запасной — Groq qwen3.8-27b, НЕ gpt-oss-120b голоса): хук, цифры,
сравнения, неожиданные тесты, эмоции + заголовок; 4) ffmpeg: кроп 9:16 1080×1920 по лицу (macOS Vision)
или по центру, крупные субтитры по словам (ASS), заголовок-хук первые 3 с, loudnorm, h264_videotoolbox.
Работает с nice 10; модели по одной (Whisper выгружается до оценки).
Из Альтрона: shorts.command("сделай шортсы из ~/Desktop/обзор.mov") → запускает в фоне.
"""
from __future__ import annotations

import datetime as dt
import gc
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "shorts"
TOOLS = Path(__file__).resolve().parent / "shorts_tools"
BIN = Path.home() / ".local/bin"
FF = str(BIN / "ffmpeg") if (BIN / "ffmpeg").exists() else "ffmpeg"
FP = str(BIN / "ffprobe") if (BIN / "ffprobe").exists() else "ffprobe"
WHISPER = "mlx-community/whisper-large-v3-mlx"  # для узбекского точнее turbo и без зацикливаний
LANG = "uz"  # язык канала; --lang ru|en|auto
OLLAMA = "http://127.0.0.1:11434"
FONT_DIR = "/System/Library/Fonts/Supplemental"
FONT = "Arial Black"
MIN_S, MAX_S = 30.0, 60.0


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%H:%M:%S} {msg}", flush=True)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name}: {r.stderr[-800:]}")
    return r


def probe(src: Path) -> dict:
    r = run([FP, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(src)])
    d = json.loads(r.stdout)
    st = d["streams"][0]
    w, h = st["width"], st["height"]
    rot = next((abs(int(s.get("rotation", 0))) for s in st.get("side_data_list", []) if "rotation" in s), 0)
    if rot in (90, 270):
        w, h = h, w
    return {"w": w, "h": h, "dur": float(d["format"]["duration"])}


# ---------- 1. речь ----------
GROQ_ASR_MAX = 3600  # с; у Groq whisper-large-v3 свой лимит (7200 с/час), голос сидит на turbo — не мешаем


def transcribe_groq(src: Path, tmp: Path, lang: str = LANG, dur: float = 0) -> dict:
    """Днём: Groq whisper-large-v3 (облако) — Mac не грузит 3–4 ГБ модели. Слова с таймкодами."""
    import httpx
    import yaml
    if dur > GROQ_ASR_MAX:
        raise RuntimeError(f"длинное видео ({dur:.0f} с)")
    mp3 = tmp / "audio.mp3"  # 32 кбит/с моно ≈ 4 КБ/с → лимит 25 МБ ≈ 100 мин
    run([FF, "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", str(mp3)])
    cfg = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")).get("groq") or {}
    key = (ROOT / cfg.get("key_file", "config/groq.key")).read_text().strip()
    data = {"model": "whisper-large-v3", "response_format": "verbose_json", "temperature": "0",
            "timestamp_granularities[]": ["word", "segment"]}
    if lang != "auto":
        data["language"] = lang
    with mp3.open("rb") as fh:
        r = httpx.post(f"{cfg.get('url', 'https://api.groq.com/openai/v1')}/audio/transcriptions", timeout=600,
                       headers={"Authorization": f"Bearer {key}"}, data=data, files={"file": ("audio.mp3", fh, "audio/mpeg")})
    mp3.unlink(missing_ok=True)
    if r.status_code != 200:
        raise RuntimeError(f"Groq {r.status_code}: {r.text[:200]}")
    res = r.json()
    words = [{"w": w["word"].strip(), "s": w["start"], "e": w["end"]} for w in res.get("words") or [] if w["word"].strip()]
    segs = []
    for s in res.get("segments") or []:
        if not s["text"].strip() or s.get("no_speech_prob", 0) > 0.8:
            continue
        ws = [w for w in words if s["start"] - 0.05 <= (w["s"] + w["e"]) / 2 < s["end"] + 0.05]
        segs.append({"start": s["start"], "end": s["end"], "text": s["text"].strip(), "words": ws})
    segs = [s for k, s in enumerate(segs) if not k or s["text"] != segs[k - 1]["text"]]
    return {"language": res.get("language", "?"), "segments": segs}


def transcribe(src: Path, tmp: Path, lang: str = LANG) -> dict:
    if not 1 <= time.localtime().tm_hour < 7 and os.environ.get("ALTRON_LOCAL_ASR") != "1":
        try:
            return transcribe_groq(src, tmp, lang, probe(src)["dur"])
        except Exception as e:  # noqa: BLE001
            out(f"  речь через Groq не вышла ({e}); беру Whisper на Mac")
    wav = tmp / "audio.wav"
    run([FF, "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
    import mlx.core as mx
    import mlx_whisper
    res = mlx_whisper.transcribe(str(wav), path_or_hf_repo=WHISPER, word_timestamps=True,
                                 language=None if lang == "auto" else lang,
                                 condition_on_previous_text=False, hallucination_silence_threshold=2.0)
    segs = [{"start": s["start"], "end": s["end"], "text": s["text"].strip(),
             "words": [{"w": w["word"].strip(), "s": w["start"], "e": w["end"]} for w in s.get("words", [])]}
            for s in res["segments"] if s["text"].strip()]
    segs = [s for k, s in enumerate(segs) if not k or s["text"] != segs[k - 1]["text"]]  # повторы-галлюцинации
    out_ = {"language": res.get("language", "?"), "segments": segs}
    del res
    from mlx_whisper.transcribe import ModelHolder  # выгрузить Whisper до мозга — память
    ModelHolder.model = None
    gc.collect()
    mx.clear_cache()
    wav.unlink(missing_ok=True)
    return out_


# ---------- 2. кандидаты ----------
def candidates(segs: list[dict], dur: float) -> list[dict]:
    """Окна 30–60 с, начинаются с начала фразы, кончаются на конце предложения (если можно)."""
    if dur < MIN_S + 5:
        return [{"id": 1, "start": 0.0, "end": dur, "text": " ".join(s["text"] for s in segs)}] if segs else []
    res = []
    for i, s in enumerate(segs):
        if i and not re.search(r"[.!?…]$", segs[i - 1]["text"]) and segs[i]["start"] - segs[i - 1]["end"] < 0.6:
            continue  # начинать с новой фразы
        best = None
        for j in range(i, len(segs)):
            length = segs[j]["end"] - s["start"]
            if length > MAX_S:
                break
            if length >= MIN_S:
                end_ok = bool(re.search(r"[.!?…]$", segs[j]["text"]))
                if best is None or end_ok:
                    best = j
                if end_ok and length >= 40:
                    break
        if best is not None:
            res.append({"start": max(0.0, s["start"] - 0.15), "end": min(dur, segs[best]["end"] + 0.35),
                        "text": " ".join(x["text"] for x in segs[i:best + 1])})
    spaced: list[dict] = []
    for c in res:  # кандидаты не чаще, чем раз в 8 с — меньше почти одинаковых
        if not spaced or c["start"] - spaced[-1]["start"] >= 8:
            spaced.append(c)
    for k, c in enumerate(spaced, 1):
        c["id"] = k
    return spaced


# ---------- 3. оценка ----------
PROMPT = """Ты продюсер коротких вертикальных видео (YouTube Shorts / Instagram Reels) канала обзоров телефонов.
Ниже фрагменты обзора (речь автора). Оцени каждый от 0 до 10 по критериям:
hook — сильное начало, цепляет в первые 3 секунды; facts — цифры, характеристики, цены;
compare — сравнения с другими моделями; surprise — неожиданные результаты тестов, факты; emotion — эмоции, юмор;
complete — фрагмент понятен без остального видео.
Фрагменты разные — оценки ОБЯЗАНЫ различаться: лучшему ставь заметно выше, слабому ниже.
Придумай короткий цепляющий заголовок (до 40 символов) на языке фрагмента, свой для каждого.
Верни ТОЛЬКО JSON-массив, по объекту на каждый номер: [{"id": 1, "why": "почему (5–10 слов)", "hook": 0,
"facts": 0, "compare": 0, "surprise": 0, "emotion": 0, "complete": 0, "title": "..."}, ...]

"""


def ask_brain(prompt: str) -> str:
    import httpx
    if not 1 <= time.localtime().tm_hour < 7:  # днём Mac занят (16 ГБ): облако, Ollama не грузим
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import llm_pool as P
            chain = [("free", "qwen3.6-27b"), ("free", "mistral-small-3.2-24b"), ("free", "nemotron-3-ultra-550b")]
            ans, _ = P.ask_any(chain + P.tail(), [{"role": "user", "content": prompt}], max_tokens=2000, temperature=0.2)
            if ans and ans.strip():
                return ans
        except Exception as e:  # noqa: BLE001
            out(f"  облако: {e}; беру Ollama qwen3:8b")
    try:
        import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
        r = httpx.post(f"{OLLAMA}/api/chat", timeout=600, json={
            "model": "qwen3:8b", "stream": False, "think": False, "keep_alive": "10m" if 1 <= time.localtime().tm_hour < 7 else "1m",
            "options": {"temperature": 0.2, "num_ctx": 8192, "num_predict": 2000},
            "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return r.json()["message"]["content"]
    except Exception as e:  # noqa: BLE001 — Ollama нет: облачная модель школы (не голос хозяина)
        out(f"  Ollama: {e}; беру Groq qwen3.8-27b")
        import youtube_school as Y
        return Y._groq("qwen/qwen3.8-27b", [{"role": "user", "content": prompt}], 2000, 0.2)


def score(cands: list[dict]) -> list[dict]:
    keys = ("hook", "facts", "compare", "surprise", "emotion", "complete")
    weights = {"hook": 2.0, "facts": 1.2, "compare": 1.0, "surprise": 1.2, "emotion": 1.0, "complete": 1.5}
    size = 6
    for b in range(0, len(cands), size):
        part = cands[b:b + size]  # внутри пачки номера 1..6 — модель путается в сквозных
        text = "\n\n".join(f"[{k}] ({c['end'] - c['start']:.0f} с) {c['text'][:700]}" for k, c in enumerate(part, 1))
        raw = ask_brain(PROMPT + text)
        for one in re.findall(r"\{[^{}]*\}", raw):
            try:
                it = json.loads(one)
                c = part[int(it["id"]) - 1]
            except (json.JSONDecodeError, IndexError, KeyError, ValueError, TypeError):
                continue
            c["scores"] = {k: float(it.get(k, 0) or 0) for k in keys}
            c["title"] = str(it.get("title", "")).strip()[:60]
            c["why"] = str(it.get("why", "")).strip()[:120]
        out(f"  оценено {min(b + size, len(cands))}/{len(cands)}")
    for c in cands:
        s = c.get("scores") or {}
        c["total"] = round(sum(s.get(k, 0) * w for k, w in weights.items()) / sum(weights.values()), 2)
        if c["total"] <= 0 or BAD_TITLE.search(c.get("title") or ""):   # nb102: отказ модели — не заголовок
            c["title"] = ""
    return cands


# nb102 21.12: куски ниже порога в шортс не идут; «Это не обзор…» и подобные отказы модели титром не вжигаются
MIN_SCORE = 1.5
BAD_TITLE = re.compile(r"^\W*(это\s+(?:не\b|текст|просто|песня|музыка)|не\s+обзор|не\s+подходит|нет\s+(?:обзора|смысла|заголовка|данных)|не\s+могу|"
                       r"текст\s+песни|n/?a\b|none\b|not\s+a\b|no\s+title|i\s+can'?t)", re.I)


def pick(cands: list[dict], n: int) -> list[dict]:
    chosen: list[dict] = []
    for c in sorted(cands, key=lambda c: -c["total"]):
        if c["total"] < MIN_SCORE:
            break
        if all(min(c["end"], d["end"]) - max(c["start"], d["start"]) < 0.25 * (c["end"] - c["start"]) for d in chosen):
            chosen.append(c)
        if len(chosen) == n:
            break
    return sorted(chosen, key=lambda c: c["start"])


# ---------- 4. монтаж ----------
def face_x(src: Path, c: dict, tmp: Path) -> float | None:
    """Середина лица (0..1) по 5 кадрам — macOS Vision; нет лица — None."""
    tool = TOOLS / "facecenter"
    if not tool.exists():
        try:
            run(["swiftc", "-O", str(TOOLS / "facecenter.swift"), "-o", str(tool)])
        except Exception:  # noqa: BLE001
            return None
    shots = []
    for k in range(5):
        t = c["start"] + (c["end"] - c["start"]) * (k + 0.5) / 5
        img = tmp / f"f{k}.jpg"
        subprocess.run([FF, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=640:-2", str(img)], check=False)
        if img.exists():
            shots.append(str(img))
    if not shots:
        return None
    xs = []
    for line in run([str(tool), *shots]).stdout.splitlines():
        parts = line.rsplit(" ", 2)
        if len(parts) == 3 and parts[1] != "-":
            xs.append(float(parts[1]))
    for s in shots:
        Path(s).unlink(missing_ok=True)
    return sorted(xs)[len(xs) // 2] if len(xs) >= 2 else None


def ass_time(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_clean(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("ʻ", "'").replace("‘", "'").replace("’", "'")


def make_ass(c: dict, segs: list[dict], path: Path) -> None:
    words = [w for s in segs for w in s["words"] if w["e"] > c["start"] and w["s"] < c["end"] and w["w"]]
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Sub,{FONT},86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,2,70,70,560,1\n"
            f"Style: Title,{FONT},74,&H00FFFFFF,&H00FFFFFF,&H00000000,&HC0000000,-1,0,0,0,100,100,0,0,3,18,0,8,60,60,220,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = []
    if c.get("title") and not BAD_TITLE.search(c["title"]):
        ev.append(f"Dialogue: 1,{ass_time(0)},{ass_time(3.0)},Title,,0,0,0,,{{\\fad(150,250)}}{ass_clean(c['title'])}")
    groups, cur = [], []
    for w in words:  # по 3 слова, новая группа после паузы или конца предложения
        if cur and (len(cur) == 3 or w["s"] - cur[-1]["e"] > 0.7 or re.search(r"[.!?]$", cur[-1]["w"])):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else None  # 03.12: группы не накладываются друг на друга
        for k, w in enumerate(g):
            s = w["s"] - c["start"]
            tail = w["e"] + 0.25 if nxt is None else min(w["e"] + 0.25, nxt)
            e = (g[k + 1]["s"] if k + 1 < len(g) else tail) - c["start"]
            text = " ".join(("{\\c&H00E5FF&}" + ass_clean(x["w"]).upper() + "{\\c&HFFFFFF&}") if x is w
                            else ass_clean(x["w"]).upper() for x in g)
            ev.append(f"Dialogue: 0,{ass_time(s)},{ass_time(max(e, s + 0.05))},Sub,,0,0,0,,{text}")
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def black_bars(src: Path, info: dict) -> tuple[int, int, int, int] | None:
    """Чёрные полосы (кино-формат) — убрать до кропа 9:16."""
    r = subprocess.run([FF, "-hide_banner", "-ss", f"{info['dur'] * 0.4:.1f}", "-i", str(src), "-t", "8",
                        "-vf", "cropdetect=24:2:0", "-f", "null", "-"], capture_output=True, text=True)
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
    if not found:
        return None
    cw, ch, cx, cy = map(int, found[-1])
    if ch < info["h"] * 0.96 or cw < info["w"] * 0.96:
        return cw, ch, cx, cy
    return None


def render(src: Path, info: dict, c: dict, segs: list[dict], dst: Path, tmp: Path) -> None:
    w, h = info["w"], info["h"]
    pre = ""
    bars = info.get("bars")
    if bars:  # сначала срезать чёрные полосы
        w, h = bars[0], bars[1]
        pre = f"crop={bars[0]}:{bars[1]}:{bars[2]}:{bars[3]},"
    if not c.get("fit") and w / h > 9 / 16 + 0.01:  # шире вертикали — вырезать 9:16
        fx = face_x(src, c, tmp)
        if fx is not None and bars:  # координата лица — в кадре без полос
            fx = min(max((fx * info["w"] - bars[2]) / w, 0.0), 1.0)
        c["crop"] = "лицо" if fx is not None else "центр"
        cw = int(h * 9 / 16) // 2 * 2
        x = int(min(max((fx if fx is not None else 0.5) * w - cw / 2, 0), w - cw))
        vf = pre + f"crop={cw}:{h}:{x}:0,scale=1080:1920:flags=lanczos"
    else:  # уже вертикальное/квадратное — вписать, поля размытым фоном
        c["crop"] = "вписано"
        vf = (pre + "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30[bg];"
              "[b]scale=1080:1920:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    ass = dst.with_suffix(".ass")
    make_ass(c, segs, ass)
    vf += f",ass={ass.name}:fontsdir={FONT_DIR},format=yuv420p"
    dur = c["end"] - c["start"]
    run([FF, "-v", "error", "-y", "-ss", f"{c['start']:.2f}", "-i", str(src), "-t", f"{dur:.2f}",
         "-vf", vf, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000",
         "-c:v", "h264_videotoolbox", "-b:v", "8M", "-maxrate", "12M", "-profile:v", "high", "-r", "30",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dst.name], cwd=dst.parent)
    run([FF, "-v", "error", "-y", "-ss", "1.2", "-i", dst.name, "-frames:v", "1", "-q:v", "3",
         dst.with_suffix(".jpg").name], cwd=dst.parent)
    ass.unlink(missing_ok=True)



# ---------- режим «геймплей»: моменты по громкости и движению (без речи) ----------
GAME_PROMPT = """Ты монтажёр коротких вертикальных роликов по играм. Ниже моменты из записи геймплея:
время, оценка экшена (громкость+движение) и речь/звук, если есть. Для КАЖДОГО придумай цепляющий
заголовок до 6 слов на русском, без вранья. Верни ТОЛЬКО JSON-массив: [{"id": 1, "title": "..."}, ...]

"""


def activity(src: Path, dur: float) -> list[float]:
    """Оценка экшена по секундам: громкость звука + изменение картинки (кадр 64×36 раз в секунду)."""
    import numpy as np
    n = int(dur)
    a = subprocess.run([FF, "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True).stdout
    au = np.frombuffer(a, dtype=np.int16).astype(np.float32)
    au = au[: len(au) // 8000 * 8000].reshape(-1, 8000)
    loud = np.sqrt((au ** 2).mean(axis=1)) if len(au) else np.zeros(1)
    v = subprocess.run([FF, "-v", "error", "-i", str(src), "-an", "-vf", "fps=1,scale=64:36,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True).stdout
    fr = np.frombuffer(v, dtype=np.uint8)[: len(v) // 2304 * 2304].reshape(-1, 2304).astype(np.float32)
    mot = np.r_[0, np.abs(np.diff(fr, axis=0)).mean(axis=1)] if len(fr) > 1 else np.zeros(1)
    still = np.r_[1, (np.abs(np.diff(fr, axis=0)).mean(axis=1) < 0.5)] if len(fr) > 1 else np.ones(1)

    def norm(x):
        x = np.resize(x, n) if len(x) else np.zeros(n)
        hi = np.percentile(x, 95) or 1.0
        return np.clip(x / hi, 0, 1.5)
    sc = norm(loud) + norm(mot)
    sc[np.resize(still, n).astype(bool)] *= 0.3   # меню, пауза, стоп-кадр
    return sc.tolist()


def game_candidates(sc: list[float], segs: list[dict], n: int, length: float = 32.0) -> list[dict]:
    dur = len(sc)
    if dur < length + 5:
        return [{"id": 1, "start": 0.0, "end": float(dur), "total": 1.0, "text": "", "fit": True}]
    wins = []
    for s in range(0, int(dur - length), 3):
        wins.append((sum(sc[s:s + int(length)]) / length, s))
    wins.sort(reverse=True)
    chosen: list[dict] = []
    for val, s in wins:
        if all(abs(s - c["start"]) >= 60 for c in chosen):
            # начать на самом действии: сдвиг к первой «громкой» секунде в первых 6 с
            head = sc[s:s + 6]
            s2 = s + next((k for k, x in enumerate(head) if x >= max(head) * 0.7), 0)
            text = " ".join(x["text"] for x in segs if x["end"] > s2 and x["start"] < s2 + length)
            chosen.append({"id": len(chosen) + 1, "start": float(max(0, s2 - 0.5)), "end": float(min(dur, s2 + length)),
                           "total": round(val, 2), "text": text, "fit": True})
        if len(chosen) == n:
            break
    return sorted(chosen, key=lambda c: c["start"])


def game_titles(cands: list[dict]) -> None:
    text = "\n".join(f"[{c['id']}] {c['start']:.0f}–{c['end']:.0f} с, экшен {c['total']}: {c['text'][:300] or '(без речи)'}"
                     for c in cands)
    raw = ask_brain(GAME_PROMPT + text)
    for one in re.findall(r"\{[^{}]*\}", raw):
        try:
            it = json.loads(one)
            c = next(c for c in cands if c["id"] == int(it["id"]))
            c["title"] = str(it.get("title", "")).strip()[:60]
        except (json.JSONDecodeError, StopIteration, KeyError, ValueError, TypeError):
            continue


# ---------- всё вместе ----------
def make(src: Path, n: int = 4, lang: str = LANG, mode: str = "talk") -> dict:
    try:   # nice уже выставлен сторожем / песочница не даёт — не падаем
        os.nice(10)
    except OSError:
        pass
    lock = ROOT / "cache" / "training.lock"
    while lock.exists():  # ночью дообучается модель — две большие модели в памяти не держим
        out("идёт дообучение модели — жду")
        time.sleep(120)
    t0 = time.time()
    src = src.expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(src)
    name = re.sub(r"[^\w\-]+", "_", src.stem)[:60]
    dst = OUT / name
    dst.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "cache" / "shorts" / name
    tmp.mkdir(parents=True, exist_ok=True)
    info = probe(src)
    info["bars"] = black_bars(src, info)
    if info["bars"]:
        out(f"чёрные полосы: оставляю {info['bars'][0]}×{info['bars'][1]}")
    out(f"{src.name}: {info['dur'] / 60:.1f} мин, {info['w']}×{info['h']}")
    times = {}
    tr_f = dst / "transcript.json"
    if tr_f.exists():
        tr = json.loads(tr_f.read_text(encoding="utf-8"))
    else:
        tr = transcribe(src, tmp, lang)
        tr_f.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
    times["whisper"] = round(time.time() - t0)
    out(f"речь: {len(tr['segments'])} фраз, язык {tr['language']} ({times['whisper']} с)")
    t1 = time.time()
    if mode == "game":   # геймплей: по экшену, заголовок над игрой, игра по центру, фон размыт
        cands = game_candidates(activity(src, info["dur"]), tr["segments"], max(1, min(n, 30)))
        game_titles(cands)
        best = cands
    else:
        cands = candidates(tr["segments"], info["dur"])
        if not cands:
            raise RuntimeError("в видео не нашлось речи — резать не по чему")
        score(cands)
        best = pick(cands, max(1, min(n, 5)))
        if not best:   # nb102: лучше честно «не получилось», чем ролики с баллом 0
            raise RuntimeError(f"ни один кусок не набрал проходного балла {MIN_SCORE} — шортсы не делаю")
    times["score"] = round(time.time() - t1)
    out(f"кандидатов {len(cands)}, выбрано {len(best)} ({times['score']} с)")
    t2 = time.time()
    for k, c in enumerate(best, 1):
        f = dst / f"short-{k}.mp4"
        render(src, info, c, tr["segments"], f, tmp)
        c["file"] = f.name
        c["preview"] = f.with_suffix(".jpg").name
        out(f"  {f.name}: {c['start']:.0f}–{c['end']:.0f} с, балл {c['total']}, «{c.get('title', '')}», {c['crop']}")
    times["render"] = round(time.time() - t2)
    times["total"] = round(time.time() - t0)
    res = {"source": str(src), "made": dt.datetime.now().isoformat(timespec="seconds"), "language": tr["language"],
           "duration": info["dur"], "times_sec": times, "shorts": best,
           "all_candidates": [{k: c.get(k) for k in ("id", "start", "end", "total", "title", "why", "scores")} for c in cands]}
    (dst / "shorts.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    out(f"готово за {times['total'] // 60} мин {times['total'] % 60} с → {dst}")
    return res


# ---------- команда для Альтрона ----------
def command(text: str) -> str | None:
    """«сделай шортсы из <путь>» → запуск в фоне; иначе None."""
    game = re.search(r"(?:нарежь|сделай|смонтируй)\s+(?:\w+\s+)?(?:геймпле\w*|игр\w*|gta|гта)\s+(?:из|с)\s+(.+)", text, re.I)
    m = game or re.search(r"(?:сделай|нарежь|смонтируй)\s+(?:шортс\w*|шорт\w*|рилс\w*|reels|shorts)\s+(?:из|с)\s+(.+)", text, re.I)
    if not m:
        return None
    path = Path(m.group(1).strip().strip("«»\"'").rstrip(".")).expanduser()
    if not path.is_absolute():
        path = Path.home() / path
    if not path.exists():
        return f"Не нашёл файл «{path}». Пришлите полный путь к видео."
    log = ROOT / "logs" / "shorts.log"
    with log.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), str(path), "--notify"]
                         + (["--mode", "game", "--n", "12", "--lang", "auto"] if game else []),
                         stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    return (f"Начал монтаж шортсов из «{path.name}». Это займёт несколько минут; "
            f"готовые ролики будут в папке shorts/{re.sub(r'[^\w\-]+', '_', path.stem)[:60]}.")


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", text], check=False, timeout=10)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 4
    try:
        lang = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else LANG
        mode = sys.argv[sys.argv.index("--mode") + 1] if "--mode" in sys.argv else "talk"
        r = make(Path(sys.argv[1]), n, lang, mode)
        if "--notify" in sys.argv:
            notify(f"Шортсы готовы: {__import__('ru_plural').pl(len(r['shorts']), 'ролик', 'ролика', 'роликов')} за {__import__('ru_plural').pl(r['times_sec']['total'] // 60, 'минуту', 'минуты', 'минут')}")
    except Exception as e:  # noqa: BLE001
        out(f"ошибка: {e}")
        if "--notify" in sys.argv:
            notify(f"Шортсы не получились: {e}"[:200])
        sys.exit(1)
