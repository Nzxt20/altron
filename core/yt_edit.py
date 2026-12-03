"""Монтаж и ассеты для YouTube (My Shop): звук, паузы, стабилизация, музыка, озвучка, b-roll, превью, аватар, раскадровка.

«почисти звук <путь>»  «вырежи паузы <путь>»  «стабилизируй <путь>»  «апскейл <путь>»  «наложи музыку на <путь>»
«озвучь: <текст>»  «найди b-roll <запрос>»  «сделай превью <путь> заголовок: <текст>»  «сгенерируй картинку: <промпт>»
«сделай аватар-видео: <текст>»  «раскадровка <тема>»
Долгие задачи идут в фоне, итог — в Telegram. Платное — только через security.limits. Ключи: keys/<Сервис>/api_key.txt.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
API = Path(str(OWN.api_dir()))
OPENAI_KEY = ROOT / "config" / "openai.key"
EDIT_DIR = ROOT / "videos" / "edit"
BIN = Path.home() / ".local/bin"
FFPROBE = next((str(p) for p in (BIN / "ffprobe", Path("/opt/homebrew/bin/ffprobe"), Path("/usr/local/bin/ffprobe"))
                if p.exists()), "ffprobe")
FILLERS = {"ээ", "э", "эээ", "эм", "эмм", "мм", "ммм", "хм", "ну", "ee", "eee", "hmm", "mm", "mmm", "anu", "ehm", "em"}
REPEAT_FILLERS = {"вот", "типа", "короче"}


def _ffmpeg() -> str:
    import voice_cloud
    return voice_cloud.FFMPEG


def _run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"ffmpeg: {(r.stderr or '')[-300:].strip()}")
    return r


def _key(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def need_key(what: str, path: Path) -> str:
    return f"Готово, нужен ключ: {what}. Положи его в файл {path}"


def probe(p: Path) -> dict:
    """{dur, video, audio, w, h}"""
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True, timeout=60)
    j = json.loads(r.stdout or "{}")
    st = j.get("streams", [])
    v = next((s for s in st if s.get("codec_type") == "video"), None)
    return {"dur": float(j.get("format", {}).get("duration") or 0), "video": bool(v),
            "audio": any(s.get("codec_type") == "audio" for s in st),
            "w": (v or {}).get("width", 0), "h": (v or {}).get("height", 0)}


def _out(src: Path, suffix: str, ext: str | None = None) -> Path:
    src = Path(src)
    name = f"{src.stem}{suffix}{ext or src.suffix}"
    try:
        probe_file = src.parent / f".w{time.time_ns()}"
        probe_file.touch()
        probe_file.unlink()
        return src.parent / name
    except OSError:
        EDIT_DIR.mkdir(parents=True, exist_ok=True)
        return EDIT_DIR / name


def _dst(src: Path, dst, suffix: str, ext: str | None = None) -> Path:
    p = Path(dst).expanduser() if dst else _out(Path(src), suffix, ext)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _acodec(info: dict, dst: Path) -> list[str]:
    if info["video"]:
        return ["-c:a", "aac", "-b:a", "192k"]
    return ["-b:a", "192k"] if dst.suffix.lower() in (".mp3", ".m4a", ".aac", ".ogg") else []


# ---------- 1. звук ----------
def clean_audio(src, dst=None) -> Path:
    """Убрать шум (highpass + afftdn) и выровнять громкость под YouTube (-14 LUFS)."""
    src = Path(src).expanduser()
    dst = _dst(src, dst, "_clean")
    info = probe(src)
    if not info["audio"]:
        raise RuntimeError("в файле нет звука")
    af = "highpass=f=80,afftdn=nf=-25,loudnorm=I=-14:TP=-1.5:LRA=11"
    cmd = [_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-af", af]
    cmd += ["-c:v", "copy"] if info["video"] else ["-vn"]
    _run(cmd + _acodec(info, dst) + [str(dst)])
    return dst


# ---------- 2. паузы и слова-паразиты ----------
def _silences(src: Path, min_pause: float, dur: float) -> list[tuple[float, float]]:
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(src), "-vn", "-af", f"silencedetect=noise=-35dB:d={min_pause}",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=1800)
    out, start = [], None
    for ln in r.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", ln)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", ln)
        if m and start is not None:
            out.append((start, float(m.group(1))))
            start = None
    if start is not None:
        out.append((start, dur))
    return out


def _filler_ranges(src: Path) -> list[tuple[float, float]]:
    import shorts
    with tempfile.TemporaryDirectory() as d:
        res = shorts.transcribe(src, Path(d))
    words = [w for s in res.get("segments", []) for w in s.get("words", [])]
    out, prev = [], ""
    for w in words:
        t = re.sub(r"[^\w]", "", str(w.get("w", "")).lower())
        if t in FILLERS or (t in REPEAT_FILLERS and t == prev):
            out.append((max(0.0, float(w["s"]) - 0.02), float(w["e"]) + 0.02))
        prev = t
    return out


def _merge(ranges: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 0.02:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _keep(remove: list[tuple[float, float]], dur: float) -> list[tuple[float, float]]:
    keep, pos = [], 0.0
    for a, b in _merge(remove):
        if a - pos >= 0.08:
            keep.append((pos, a))
        pos = max(pos, b)
    if dur - pos >= 0.08:
        keep.append((pos, dur))
    return keep


def cut_silence(src, dst=None, min_pause: float = 0.5, fillers: bool = True) -> Path:
    """Вырезать паузы ≥ min_pause (оставляя ~0.24 с дыхания) и слова-паразиты (ээ, эм, мм, ну, uz: ee, hmm, anu)."""
    src = Path(src).expanduser()
    dst = _dst(src, dst, "_cut")
    info = probe(src)
    dur = info["dur"]
    pad = 0.12
    remove = [(a + pad, b - pad) for a, b in _silences(src, min_pause, dur) if b - a - 2 * pad >= 0.1]
    if fillers:
        try:
            remove += _filler_ranges(src)
        except Exception:  # noqa: BLE001 — без расшифровки режем только паузы
            pass
    keep = _keep(remove, dur)
    if not keep:
        raise RuntimeError("после нарезки ничего не осталось")
    parts = []
    for i, (a, b) in enumerate(keep):
        if info["video"]:
            parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
    join = "".join(f"[v{i}][a{i}]" if info["video"] else f"[a{i}]" for i in range(len(keep)))
    parts.append(f"{join}concat=n={len(keep)}:v={1 if info['video'] else 0}:a=1" + ("[v][a]" if info["video"] else "[a]"))
    cmd = [_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-filter_complex", ";".join(parts)]
    cmd += ["-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p"] \
        if info["video"] else ["-map", "[a]"]
    _run(cmd + _acodec(info, dst) + [str(dst)])
    return dst


# ---------- 3. картинка ----------
def _has_filter(name: str) -> bool:
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30)
    return name in r.stdout


def stabilize(src, dst=None) -> Path:
    """Стабилизация: vidstab (два прохода), если есть в ffmpeg, иначе deshake."""
    src = Path(src).expanduser()
    dst = _dst(src, dst, "_stab")
    enc = ["-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy"]
    with tempfile.TemporaryDirectory() as d:
        if _has_filter("vidstabdetect"):
            trf = Path(d) / "t.trf"
            _run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf", f"vidstabdetect=shakiness=5:result={trf}",
                  "-f", "null", "-"])
            vf = f"vidstabtransform=input={trf}:smoothing=15:zoom=2,unsharp=5:5:0.5:3:3:0.3"
        else:
            vf = "deshake"
        _run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf", vf, *enc, str(dst)])
    return dst


def upscale(src, dst=None, height: int = 2160) -> Path:
    """Растянуть до height (lanczos) + лёгкая резкость."""
    src = Path(src).expanduser()
    dst = _dst(src, dst, "_4k" if height >= 2160 else f"_{height}p")
    _run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf",
          f"scale=-2:{height}:flags=lanczos,unsharp=5:5:0.8:3:3:0.4", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
          "-pix_fmt", "yuv420p", "-c:a", "copy", str(dst)])
    return dst


# ---------- 4. музыка ----------
def duck_music(voice_video, music=None, dst=None, mood: str = "") -> Path:
    """Фоновая музыка под голос; на речи музыка сама тише (sidechain). Нет трека — берём свою (synth_music)."""
    import editor
    src = Path(voice_video).expanduser()
    dst = _dst(src, dst, "_music")
    info = probe(src)
    if not info["audio"]:
        raise RuntimeError("в файле нет голоса")
    mus = Path(music).expanduser() if music else editor.pick_music(mood)
    with tempfile.TemporaryDirectory() as d:
        mixed = Path(d) / "mix.m4a"
        editor.mix_audio(src, info["dur"], mixed, mus if mus and Path(mus).exists() else None, mood or "calm", music_db=-18.0)
        if info["video"]:
            _run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-i", str(mixed), "-map", "0:v", "-map", "1:a",
                  "-c:v", "copy", "-c:a", "copy", "-shortest", str(dst)])
        else:
            _run([_ffmpeg(), "-v", "error", "-y", "-i", str(mixed), *(["-b:a", "192k"] if dst.suffix == ".mp3" else []), str(dst)])
    return dst


# ---------- 5. озвучка ----------
def voiceover(text: str, dst, lang: str = "ru", prefer: str = "edge"):
    """Озвучка текста: Edge TTS; prefer="eleven" и есть ключ — ElevenLabs (платно, через security.limits)."""
    import voice_cloud
    dst = Path(dst).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if prefer == "eleven":
        key = _key(API / "ElevenLabs" / "api_key.txt")
        if key:
            import httpx
            import security as S
            ok, why = S.limits.spend(round(len(text) * 0.0003, 4), "elevenlabs tts")
            if not ok:
                return why
            vid = _key(API / "ElevenLabs" / "voice_id.txt") or "pNInz6obpgDQGcFmaJgB"
            r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}", timeout=180,
                           headers={"xi-api-key": key, "accept": "audio/mpeg"},
                           json={"text": text, "model_id": "eleven_multilingual_v2"})
            if r.status_code == 200 and r.content:
                dst.write_bytes(r.content)
                return dst
            return f"ElevenLabs не ответил ({r.status_code}), попробуй обычную озвучку."
    voice = voice_cloud.EDGE_VOICE.get(lang, voice_cloud.EDGE_VOICE["ru"])
    data = voice_cloud._edge_mp3(text, voice, 120)
    if not data:
        raise RuntimeError("Edge TTS не вернул звук (нет сети?)")
    dst.write_bytes(data)
    return dst


# ---------- 6. b-roll ----------
def broll(query: str, n: int = 3, dst_dir=None, orient: str = "landscape"):
    """Скачать n коротких клипов (≤30 МБ) с Pexels. orient: landscape | portrait. Список путей или «нужен ключ»."""
    key = _key(API / "Pexels" / "api_key.txt")
    if not key:
        return need_key("Pexels (бесплатно на pexels.com/api)", API / "Pexels" / "api_key.txt")
    import httpx
    import security as S
    dst_dir = Path(dst_dir).expanduser() if dst_dir else EDIT_DIR / "broll"
    dst_dir.mkdir(parents=True, exist_ok=True)
    r = httpx.get("https://api.pexels.com/videos/search", headers={"Authorization": key}, timeout=30,
                  params={"query": query, "per_page": max(n * 3, 6), "orientation": orient})
    if r.status_code != 200:
        return f"Pexels не ответил ({r.status_code})."
    slug = re.sub(r"\W+", "_", query.lower())[:30].strip("_") or "clip"
    got: list[Path] = []
    for v in r.json().get("videos", []):
        if len(got) >= n:
            break
        files = sorted((f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("link")),
                       key=lambda f: -(f.get("height") or 0))
        for f in [f for f in files if (f.get("height") or 0) <= 1080] or files[-1:]:
            try:
                resp = S.safe_get(f["link"], timeout=120)
            except Exception:  # noqa: BLE001
                continue
            if resp.status_code == 200 and 0 < len(resp.content) <= 30 * 1024 * 1024:
                p = dst_dir / f"{slug}_{v['id']}.mp4"
                p.write_bytes(resp.content)
                got.append(p)
                break
    return got or "Клипов по запросу не нашёл."


# ---------- 7. превью ----------
def _sharpest_frame(src: Path, at: float | None, out: Path) -> Path:
    if at is not None:
        _run([_ffmpeg(), "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(src), "-frames:v", "1", str(out)])
    else:
        _run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf", "thumbnail=120", "-frames:v", "1", str(out)])
    return out


def thumbnail(video_or_image, title: str, dst=None, frame_at: float | None = None) -> Path:
    """Превью 1280x720 JPG <2 МБ: резкий кадр (или заданный), крупный заголовок до 2 строк, жёлтое последнее слово."""
    import editor
    from PIL import Image, ImageDraw, ImageEnhance
    src = Path(video_or_image).expanduser()
    dst = _dst(src, dst, "_thumb", ".jpg")
    W, H = 1280, 720
    with tempfile.TemporaryDirectory() as d:
        if src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".heic"):
            im = Image.open(src).convert("RGB")
        else:
            im = Image.open(_sharpest_frame(src, frame_at, Path(d) / "f.png")).convert("RGB")
        k = max(W / im.width, H / im.height)
        im = im.resize((max(W, round(im.width * k)), max(H, round(im.height * k))), Image.LANCZOS)
        x, y = (im.width - W) // 2, (im.height - H) // 2
        im = ImageEnhance.Contrast(im.crop((x, y, x + W, y + H))).enhance(1.15)
        im = ImageEnhance.Color(im).enhance(1.15)
    shade = Image.new("L", (W, H))
    sd = ImageDraw.Draw(shade)
    for i in range(H):
        sd.line([(0, i), (W, i)], fill=int(210 * max(0.0, (i - H * 0.35) / (H * 0.65))))
    im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade)
    dr = ImageDraw.Draw(im)
    words = (title or "").upper().split()[:8]
    fs, lines = int(H * 0.2), [words]
    while fs > 40:
        f = editor._font(fs)
        lines, cur = [], []
        for w in words:
            if cur and dr.textlength(" ".join(cur + [w]), font=f) > W * 0.9:
                lines.append(cur)
                cur = []
            cur.append(w)
        if cur:
            lines.append(cur)
        if len(lines) <= 2 and all(dr.textlength(" ".join(ln), font=f) <= W * 0.9 for ln in lines):
            break
        fs -= 6
    f = editor._font(fs)
    y = H - 45 - len(lines) * int(fs * 1.1)
    for li, ln in enumerate(lines):
        x = int(W * 0.05)
        for wi, w in enumerate(ln):
            last = li == len(lines) - 1 and wi == len(ln) - 1
            dr.text((x, y), w, font=f, fill=(255, 214, 0) if last else (255, 255, 255),
                    stroke_width=max(4, fs // 12), stroke_fill=(0, 0, 0))
            x += int(dr.textlength(w + " ", font=f))
        y += int(fs * 1.1)
    for q in (92, 85, 75, 60):
        im.save(dst, "JPEG", quality=q)
        if dst.stat().st_size < 2_000_000:
            break
    return dst


def ai_image(prompt: str, dst, size: str = "1536x1024"):
    """Картинка по описанию (OpenAI gpt-image-1, ≈$0.05). Путь или текст ошибки/«нужен ключ»."""
    key = _key(OPENAI_KEY)
    if not key:
        return need_key("OpenAI", OPENAI_KEY)
    import httpx
    import security as S
    ok, why = S.limits.allow("llm_paid")
    if not ok:
        return why
    ok, why = S.limits.spend(0.05, "gpt-image-1")
    if not ok:
        return why
    r = httpx.post("https://api.openai.com/v1/images/generations", timeout=240,
                   headers={"Authorization": f"Bearer {key}"}, json={"model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1})
    if r.status_code != 200:
        return f"OpenAI не сделал картинку ({r.status_code})."
    b64 = (r.json().get("data") or [{}])[0].get("b64_json")
    if not b64:
        return "OpenAI вернул пусто."
    dst = Path(dst).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(base64.b64decode(b64))
    return dst


# ---------- 8. аватар ----------
def avatar_video(script: str, dst, timeout: int = 900):
    """Видео с аватаром HeyGen: создать, ждать, скачать. Нужны api_key.txt и avatar_id.txt (+ по желанию voice_id.txt)."""
    d = API / "HeyGen"
    key, avatar = _key(d / "api_key.txt"), _key(d / "avatar_id.txt")
    if not key:
        return need_key("HeyGen", d / "api_key.txt")
    if not avatar:
        return need_key("HeyGen: id аватара", d / "avatar_id.txt")
    import httpx
    import security as S
    ok, why = S.limits.spend(1.0, "heygen video")
    if not ok:
        return why
    h = {"X-Api-Key": key, "Content-Type": "application/json"}
    voice = _key(d / "voice_id.txt")
    if not voice:
        vs = httpx.get("https://api.heygen.com/v2/voices", headers=h, timeout=30).json().get("data", {}).get("voices", [])
        voice = next((v["voice_id"] for v in vs if "russian" in str(v.get("language", "")).lower()), vs[0]["voice_id"] if vs else "")
    body = {"video_inputs": [{"character": {"type": "avatar", "avatar_id": avatar, "avatar_style": "normal"},
                              "voice": {"type": "text", "input_text": script, "voice_id": voice}}],
            "dimension": {"width": 1280, "height": 720}}
    r = httpx.post("https://api.heygen.com/v2/video/generate", headers=h, json=body, timeout=60)
    vid = (r.json().get("data") or {}).get("video_id") if r.status_code == 200 else None
    if not vid:
        return f"HeyGen не принял задачу ({r.status_code})."
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(10)
        st = httpx.get("https://api.heygen.com/v1/video_status.get", params={"video_id": vid}, headers=h, timeout=30).json().get("data", {})
        if st.get("status") == "completed" and st.get("video_url"):
            resp = S.safe_get(st["video_url"], timeout=300)
            dst = Path(dst).expanduser()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(resp.content)
            return dst
        if st.get("status") == "failed":
            return f"HeyGen не справился: {str(st.get('error'))[:100]}"
    return "HeyGen не успел за отведённое время."


def _brain(prompt: str, max_tokens: int = 2500) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.7)[0]


def ugc_ad(product: str, dst):
    """Рекламный UGC-ролик 20–30 с: сценарий от мозга + аватар."""
    d = API / "HeyGen"
    if not _key(d / "api_key.txt"):
        return need_key("HeyGen", d / "api_key.txt")
    script = _brain(f"Напиши живой UGC-сценарий рекламного ролика на 20-30 секунд (60-80 слов) для магазина {OWN.shop('name', 'мой магазин')} "
                    f"{('(' + OWN.city() + ') ') if OWN.city() else ''}на языке: {OWN.audience_langs()}. Товар: {product}. Крючок в первой фразе, польза, призыв написать в Telegram. "
                    "Только текст диктора, без ремарок и эмодзи.", 600).strip()
    return avatar_video(script, dst)


# ---------- 9. раскадровка ----------
def storyboard(topic_or_script: str) -> list[dict]:
    """Список кадров [{t, duration, voice, visual_prompt, broll_query}], один и тот же персонаж в каждом visual_prompt."""
    import llm_pool
    txt = _brain("Сделай раскадровку YouTube-видео (6-12 кадров) по теме/сценарию ниже. Придумай ОДНОГО персонажа с точным "
                 "описанием внешности и вставляй это описание дословно в каждый visual_prompt (для согласованности). "
                 "Верни ТОЛЬКО JSON-список объектов: {\"t\": секунда начала, \"duration\": секунды, \"voice\": текст диктора, "
                 "\"visual_prompt\": описание кадра по-английски, \"broll_query\": 2-3 слова по-английски для поиска стока}.\n\n"
                 + topic_or_script[:6000], 3500)
    shots = llm_pool.parse_json(txt, list)
    if not isinstance(shots, list):
        raise RuntimeError("мозг вернул не список кадров")
    shots = [s for s in shots if isinstance(s, dict)]
    try:                                   # версии и замки сцен: studio.py
        import studio
        studio.create_board(topic_or_script, studio._enforce(shots, ""), "9:16" if re.search(r"шорт|short|рилс|reels", topic_or_script, re.I) else "16:9")
    except Exception:  # noqa: BLE001
        pass
    return shots


# ---------- 9b. бренд-ролик: интро, аутро, водяной знак ----------
BRAND_YAML = ROOT / "config" / "brand_templates.yaml"
_BRAND_DEFAULT = {"intro_sec": 3, "outro_sec": 4, "bg": "#0b1220", "fg": "#ffffff", "accent": "#ff6a00", "title": OWN.shop("name"),
                  "subtitle": OWN.shop("city"), "outro_title": "Спасибо за просмотр!",
                  "outro_lines": [x for x in (OWN.shop("address"), OWN.shop("phone"), OWN.shop("telegram") and "Telegram: " + OWN.shop("telegram")) if x], "logo": "",
                  "watermark": {"text": OWN.shop("name"), "pos": "br", "opacity": 0.7, "scale": 0.14}}


def brand_template(name: str = "default") -> dict:
    d = dict(_BRAND_DEFAULT)
    try:
        import yaml
        t = (yaml.safe_load(BRAND_YAML.read_text(encoding="utf-8")) or {}).get(name)
        if isinstance(t, dict):
            d.update(t)
    except Exception:  # noqa: BLE001
        pass
    return d


def _logo(t: dict) -> Path | None:
    for c in (t.get("logo"), ROOT / "config" / "brand" / "logo.png", ROOT / "memory" / "history" / "brand" / "logo.png"):
        if c and Path(str(c)).expanduser().exists():
            return Path(str(c)).expanduser()
    return None


def _card(path: Path, size: tuple[int, int], t: dict, title: str, lines: list[str], logo: Path | None) -> None:
    import editor
    from PIL import Image, ImageDraw
    W, H = size
    im = Image.new("RGB", (W, H), t["bg"])
    dr = ImageDraw.Draw(im)
    y = int(H * 0.30)
    if logo:
        lg = Image.open(logo).convert("RGBA")
        k = min(W * 0.25 / lg.width, H * 0.3 / lg.height)
        lg = lg.resize((max(1, int(lg.width * k)), max(1, int(lg.height * k))))
        im.paste(lg, ((W - lg.width) // 2, int(H * 0.12)), lg)
        y = int(H * 0.12) + lg.height + int(H * 0.05)
    fs = max(24, int(H * 0.10))
    f = editor._font(fs)
    while dr.textlength(title, font=f) > W * 0.9 and fs > 20:
        fs -= 4
        f = editor._font(fs)
    dr.text(((W - dr.textlength(title, font=f)) / 2, y), title, font=f, fill=t["fg"])
    y += int(fs * 1.25)
    dr.rectangle([W * 0.4, y, W * 0.6, y + max(3, H // 150)], fill=t["accent"])
    y += int(H * 0.04)
    f2 = editor._font(max(18, int(H * 0.045)))
    for ln in lines:
        dr.text(((W - dr.textlength(ln, font=f2)) / 2, y), ln, font=f2, fill=t["fg"])
        y += int(H * 0.065)
    im.save(path)


def _watermark(path: Path, size: tuple[int, int], t: dict, logo: Path | None) -> Path:
    import editor
    from PIL import Image, ImageDraw
    w = t.get("watermark") or {}
    W = max(40, int(size[0] * float(w.get("scale", 0.14))))
    if logo:
        lg = Image.open(logo).convert("RGBA")
        im = lg.resize((W, max(1, int(lg.height * W / lg.width))))
    else:
        f = editor._font(max(14, W // 8))
        txt = str(w.get("text") or t["title"])
        tmp = Image.new("RGBA", (10, 10))
        tw = int(ImageDraw.Draw(tmp).textlength(txt, font=f))
        im = Image.new("RGBA", (tw + 16, int(f.size * 1.4) + 8), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((8, 4), txt, font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
    a = im.getchannel("A").point(lambda v: int(v * float(w.get("opacity", 0.7))))
    im.putalpha(a)
    im.save(path)
    return path


def brand(video, template: str = "default", dst=None) -> Path:
    """Интро (лого или текстовая карточка «My Shop»), аутро с контактами и водяной знак в углу. Шаблоны: config/brand_templates.yaml."""
    src = Path(video).expanduser()
    info = probe(src)
    if not info["video"]:
        raise RuntimeError("в файле нет видео")
    t = brand_template(template)
    dst = _dst(src, dst, "_brand", ".mp4")
    W, H = info["w"] - info["w"] % 2, info["h"] - info["h"] % 2
    fps = 30
    di, do = float(t["intro_sec"]), float(t["outro_sec"])
    logo = _logo(t)
    wm = (t.get("watermark") or {})
    pos = {"tl": "20:20", "tr": "W-w-20:20", "bl": "20:H-h-20", "br": "W-w-20:H-h-20"}.get(str(wm.get("pos", "br")), "W-w-20:H-h-20")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _card(d / "intro.png", (W, H), t, str(t["title"]), [str(t.get("subtitle", ""))], logo)
        _card(d / "outro.png", (W, H), t, str(t.get("outro_title", t["title"])), [str(x) for x in t.get("outro_lines") or []], logo)
        _watermark(d / "wm.png", (W, H), t, logo)
        norm = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
        main_a = "[1:a]aresample=44100,aformat=channel_layouts=stereo[ma]" if info["audio"] else \
            f"anullsrc=r=44100:cl=stereo,atrim=0:{info['dur']:.3f}[ma]"
        fc = (f"[0:v]{norm}[iv];[1:v]{norm}[mv0];[mv0][3:v]overlay={pos}[mv];[2:v]{norm}[ov];"
              f"[4:a]aformat=channel_layouts=stereo[ia];[5:a]aformat=channel_layouts=stereo[oa];{main_a};"
              "[iv][ia][mv][ma][ov][oa]concat=n=3:v=1:a=1[v][a]")
        cmd = [_ffmpeg(), "-v", "error", "-y", "-loop", "1", "-t", f"{di}", "-i", str(d / "intro.png"), "-i", str(src),
               "-loop", "1", "-t", f"{do}", "-i", str(d / "outro.png"), "-i", str(d / "wm.png"),
               "-f", "lavfi", "-t", f"{di}", "-i", "anullsrc=r=44100:cl=stereo", "-f", "lavfi", "-t", f"{do}", "-i", "anullsrc=r=44100:cl=stereo",
               "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)]
        _run(cmd)
    return dst


# ---------- 10. голосовые команды ----------
HINT = re.compile(r"(почист\w*\s+звук|вырежи\s+пауз|стабилизир|апскейл|upscale|налож\w*\s+музык|озвуч[ьи]|"
                  r"найд\w*\s+b-?roll|найд\w*\s+бр[оа]лл|сделай\s+превью|сгенерируй\s+картинк|сделай\s+аватар|раскадровк|брендир|добавь\s+(?:интро|лого|водян))", re.I)
_PATH = r"[\"«]?(?P<p>[~/][^\"»]*?)[\"»]?"


def _bg(title: str, fn, *a, **k) -> None:
    """Запуск в фоне; итог — в Telegram."""
    def work():
        try:
            res = fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            res = f"{title}: не вышло ({str(e)[:150]})"
        files: list[str] = []
        if isinstance(res, Path):
            files = [str(res)] if res.exists() and res.stat().st_size < 45e6 else []
            msg = f"{title}: готово — {res}"
        elif isinstance(res, list) and res and isinstance(res[0], Path):
            msg = f"{title}: готово — " + ", ".join(str(p) for p in res)
        elif isinstance(res, list):
            msg = f"{title}:\n" + "\n".join(f"{s.get('t', '')}с · {s.get('voice', '')} [{s.get('broll_query', '')}]" for s in res)
        else:
            msg = f"{title}: {res}"
        try:
            import tg_bot
            tg_bot.push(msg, files)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=work, daemon=True).start()


def _path(s: str) -> Path | None:
    s = s.strip().strip("\"'«»").strip()
    p = Path(s).expanduser()
    return p if s and p.exists() else None


def handle(text: str, low: str, state) -> str | None:
    """Голосовые команды монтажа. None — не моё."""
    try:
        import studio
        r = studio.route(text, low or (text or "").lower(), state)
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    if not HINT.search(text or ""):
        return None
    t = text.strip()
    stamp = time.strftime("%H%M%S")
    rules = [
        (r"почист\w*\s+звук\s+(.+)", "Чищу звук", clean_audio),
        (r"вырежи\s+пауз\w*\s+(.+)", "Режу паузы", cut_silence),
        (r"стабилизир\w*\s+(.+)", "Стабилизирую", stabilize),
        (r"(?:апскейл|upscale)\s+(.+)", "Апскейлю", upscale),
        (r"налож\w*\s+музык\w*\s+на\s+(.+)", "Накладываю музыку", duck_music),
    ]
    rules.append((r"(?:брендир\w*|добавь\s+(?:интро|лого\w*|водян\w*\s+знак\w*)(?:\s+на)?)\s+(.+)", "Бренд-оформление", brand))
    for rx, title, fn in rules:
        m = re.search(rx, t, re.I)
        if m:
            p = _path(m.group(1))
            if not p:
                return f"Не нашёл файл: {m.group(1).strip()[:80]}. Скажи полный путь."
            _bg(title, fn, p)
            return f"Начал: {title.lower()} — {p.name}. Пришлю в Telegram, когда будет готово."
    m = re.search(r"озвуч[ьи]\s*:?\s*(.+)", t, re.I | re.S)
    if m:
        txt = m.group(1).strip()
        lang = "uz" if re.search(r"[oO]['‘’ʻ`]|g['‘’ʻ`]|\b(salom|va|bu|uchun)\b", txt) else "ru"
        EDIT_DIR.mkdir(parents=True, exist_ok=True)
        _bg("Озвучка", voiceover, txt, EDIT_DIR / f"voice_{stamp}.mp3", lang)
        return "Начал озвучку, пришлю mp3."
    m = re.search(r"найд\w*\s+(?:b-?roll|бр[оа]лл)\w*\s*:?\s*(.+)", t, re.I)
    if m:
        _bg("B-roll", broll, m.group(1).strip())
        return f"Начал искать b-roll: {m.group(1).strip()[:60]}."
    m = re.search(r"сделай\s+превью\s+(.+?)\s+заголовок\s*:?\s*(.+)", t, re.I | re.S)
    if m:
        p = _path(m.group(1))
        if not p:
            return f"Не нашёл файл: {m.group(1).strip()[:80]}."
        _bg("Превью", thumbnail, p, m.group(2).strip())
        return "Начал делать превью."
    m = re.search(r"сгенерируй\s+картинк\w*\s*:?\s*(.+)", t, re.I | re.S)
    if m:
        EDIT_DIR.mkdir(parents=True, exist_ok=True)
        _bg("Картинка", ai_image, m.group(1).strip(), EDIT_DIR / f"img_{stamp}.png")
        return "Начал генерацию картинки (около 5 центов)."
    m = re.search(r"сделай\s+аватар[- ]?видео\s*:?\s*(.+)", t, re.I | re.S)
    if m:
        EDIT_DIR.mkdir(parents=True, exist_ok=True)
        _bg("Аватар-видео", avatar_video, m.group(1).strip(), EDIT_DIR / f"avatar_{stamp}.mp4")
        return "Начал аватар-видео, это займёт несколько минут."
    m = re.search(r"раскадровк\w*\s*:?\s*(.+)", t, re.I | re.S)
    if m:
        _bg("Раскадровка", storyboard, m.group(1).strip())
        return "Начал раскадровку, пришлю в Telegram."
    return None


# ---------- 11. самопроверка ----------
def selftest() -> bool:
    g = globals()
    saved = {k: g[k] for k in ("API", "OPENAI_KEY", "EDIT_DIR", "_bg", "BRAND_YAML")}
    import tg_bot
    saved_push = tg_bot.push
    tg_bot.push = lambda *a, **k: True
    tmp = Path(tempfile.mkdtemp())
    calls: list[str] = []
    try:
        g.update(API=tmp / "api", OPENAI_KEY=tmp / "none.key", EDIT_DIR=tmp / "edit",
                 _bg=lambda title, fn, *a, **k: calls.append(fn.__name__))
        src = tmp / "t.mp4"
        _run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=4",
              "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-af", "volume=enable='between(t,1.25,2.75)':volume=0",
              "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)])
        ok = []
        c = clean_audio(src)
        pc = probe(c)
        ok.append(c.exists() and pc["video"] and pc["audio"] and abs(pc["dur"] - 4) < 0.3)
        k = cut_silence(src, fillers=False)
        pk = probe(k)
        ok.append(k.exists() and pk["video"] and pk["audio"] and 1.5 < pk["dur"] < 3.5)
        th = thumbnail(src, "Обзор iPhone 17 Pro Max дешевле чем думал")
        from PIL import Image
        with Image.open(th) as im:
            ok.append(im.size == (1280, 720) and th.suffix == ".jpg" and th.stat().st_size < 2_000_000)
        ok.append(str(broll("iphone", 1, tmp / "b")).startswith("Готово, нужен ключ"))
        ok.append(str(avatar_video("привет", tmp / "a.mp4")).startswith("Готово, нужен ключ"))
        ok.append(str(ai_image("cat", tmp / "i.png")).startswith("Готово, нужен ключ"))
        r1 = handle(f"почисти звук {src}", f"почисти звук {src}".lower(), {})
        r2 = handle(f"вырежи паузы {src}", "", {})
        r3 = handle("раскадровка обзор iphone", "", {})
        ok.append(all(r and r.startswith("Начал") for r in (r1, r2, r3)) and calls == ["clean_audio", "cut_silence", "storyboard"])
        ok.append(handle("привет", "привет", {}) is None)
        tpl = tmp / "tpl.yaml"
        tpl.write_text("default:\n  intro_sec: 1\n  outro_sec: 1\n  title: Тест\n", encoding="utf-8")
        g["BRAND_YAML"] = tpl
        b = brand(src, dst=tmp / "br.mp4")
        pb = probe(b)
        ok.append(b.exists() and pb["video"] and pb["audio"] and abs(pb["dur"] - 6) < 0.6 and (pb["w"], pb["h"]) == (640, 360))
        r4 = handle(f"брендируй {src}", f"брендируй {src}".lower(), {})
        ok.append(bool(r4) and r4.startswith("Начал") and calls[-1] == "brand")
        return all(ok)
    finally:
        g.update(saved)
        tg_bot.push = saved_push


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")
