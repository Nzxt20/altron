"""Монтажёр Альтрона: доводит ролик до готового mp4 сам, без помощи Claude.

Два входа:
1) render(scenes, ...) — собрать ролик из сцен (картинки/клипы + озвучка): Ken Burns (плавное приближение/проезд),
   переходы xfade, субтитры по словам (текущее слово подсвечено), музыка под голосом с приглушением,
   громкость -14 LUFS (норма YouTube), превью 1280x720, проверка готового файла (qc).
   Им пользуется history_channel.py (канал про историю).
2) auto_edit(src) — сырая запись (говорящая голова, обзор): вырезает паузы и «эээ»-тишину, чередует
   приближение на склейках (jump-cut zoom), субтитры, музыка, громкость, превью.
   Фраза: «смонтируй видео <путь> [вертикально]» → в фоне → уведомление.

Музыка: кладите свои треки без авторских прав (YouTube Audio Library и т.п.) в memory/music/
(имя файла со словом настроения: epic, calm, dark, sad… — выбирается по настроению). Нет треков — Альтрон
синтезирует тихий «кинематографичный» фон сам (ffmpeg), чтобы ролик не был пустым.
Запуск руками: venv/bin/python core/editor.py edit <видео> [--vertical]
"""
from __future__ import annotations

import json
import math
import random
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = Path.home() / ".local/bin"
FF = str(BIN / "ffmpeg") if (BIN / "ffmpeg").exists() else "ffmpeg"
FP = str(BIN / "ffprobe") if (BIN / "ffprobe").exists() else "ffprobe"
OUT = ROOT / "videos"
MUSIC = ROOT / "memory" / "music"
FONTS = "/System/Library/Fonts/Supplemental"
SUB_FONTS = ROOT / "assets" / "fonts"   # Montserrat (OFL) для субтитров; системные шрифты libass находит сам
FPS = 30
T_FADE = 0.35  # длительность перехода, с (короче — динамичнее)
SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
TRANSITIONS = ["fade", "fade", "smoothleft", "fade", "smoothright", "fadeblack", "circleopen", "fade", "slideleft"]


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name}: {r.stderr[-700:]}")
    return r


def duration(p: Path) -> float:
    r = run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
    return float(r.stdout.strip() or 0)


def enc(crf: int = 20) -> list[str]:
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(FPS)]


# ---------- кадры ----------
def prepare_image(src: Path, dst: Path, size: tuple[int, int]) -> Path:
    """Картинка любого формата → холст 2×size: размытый фон + картинка целиком (ничего не обрезаем у портретов)."""
    from PIL import Image, ImageFilter, ImageEnhance
    W, H = size[0] * 2, size[1] * 2
    im = Image.open(src).convert("RGB")
    r_img, r_can = im.width / im.height, W / H
    vertical_fill = r_can < 1 and r_img > 1   # Shorts + горизонтальное фото: заполнить кадр, без размытых полос
    if vertical_fill or abs(r_img - r_can) / r_can < 0.25:   # почти тот же формат — просто заполнить
        k = max(W / im.width, H / im.height)
        im = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
        x, y = (im.width - W) // 2, (im.height - H) // 2
        im.crop((x, y, x + W, y + H)).save(dst, quality=92)
        return dst
    k = max(W / im.width, H / im.height)
    bg = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
    x, y = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    k = min(W / im.width, H / im.height) * 0.94
    fg = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    bg.save(dst, quality=92)
    return dst


def image_clip(img: Path, d: float, out: Path, size: tuple[int, int], idx: int) -> Path:
    """Ken Burns: чередуем приближение, отдаление и проезды влево/вправо."""
    W, H = size
    n = max(2, int(round(d * FPS)))
    mode = idx % 4
    e = f"(0.5-0.5*cos(PI*on/{n}))"   # плавный разгон и торможение камеры
    z_in, z_out = f"1+0.15*{e}", f"1.15-0.15*{e}"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    zp = {0: (z_in, cx, cy), 1: (z_out, cx, cy),
          2: ("1.12", f"(iw-iw/zoom)*{e}", cy), 3: ("1.12", f"(iw-iw/zoom)*(1-{e})", cy)}[mode]
    vf = f"zoompan=z='{zp[0]}':x='{zp[1]}':y='{zp[2]}':d={n}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p"
    run([FF, "-v", "error", "-y", "-loop", "1", "-i", str(img), "-vf", vf, "-frames:v", str(n), *enc(), str(out)])
    return out


def video_clip(src: Path, start: float, d: float, out: Path, size: tuple[int, int]) -> Path:
    W, H = size
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p"
    run([FF, "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{d:.3f}", "-an", "-vf", vf, *enc(), str(out)])
    return out


def xfade_join(clips: list[Path], visible: list[float], out: Path, tmp: Path, style: str = "mixed") -> Path:
    """Склейка с переходами. Клип i (кроме последнего) длиннее видимой части на T_FADE — так звук не уезжает.
    Большие списки склеиваются пачками по 12 (меньше памяти), пачки — тоже через переход."""
    if len(clips) == 1:
        run([FF, "-v", "error", "-y", "-i", str(clips[0]), "-c", "copy", str(out)])
        return out
    if len(clips) > 12:
        parts, pvis = [], []
        for k in range(0, len(clips), 12):
            chunk, vis = clips[k:k + 12], visible[k:k + 12]
            p = tmp / f"batch_{k:03d}.mp4"
            xfade_join(chunk, vis, p, tmp, style)
            parts.append(p)
            pvis.append(sum(vis))
        return xfade_join(parts, pvis, out, tmp, style)
    inputs, fl, prev, off = [], [], "[0:v]", 0.0
    for c in clips:
        inputs += ["-i", str(c)]
    for i in range(1, len(clips)):
        off += visible[i - 1]
        tr = "fade" if style == "fade" else TRANSITIONS[i % len(TRANSITIONS)]
        lab = f"[x{i}]"
        fl.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={T_FADE}:offset={off:.3f}{lab}")
        prev = lab
    run([FF, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fl), "-map", prev, *enc(19), str(out)])
    return out


# ---------- субтитры ----------
def _ts(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _clean(s: str) -> str:
    return re.sub(r"[{}\\]", "", s).strip()


def make_ass(words: list[dict], path: Path, size: tuple[int, int], per: int | None = None,
             cards: list[dict] | None = None, look: str = "") -> Path:
    """words: [{w, s, e}] → .ass: строки по 2 (вертикально) или 6 слов, текущее слово жёлтое.
    cards: [{s, e, label, value}] — карточки фактов сверху (подпись + крупная жёлтая цифра), как в Shorts-примерах."""
    W, H = size
    vertical = H > W
    per = per or (2 if vertical else 6)
    fs, mv = (96, 470) if vertical else (64, 70)
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            # субтитры: Montserrat, без грубой обводки — мягкая размытая тень (обводка+тень полупрозрачные + \\blur)
            + (f"Style: S,Anton,118,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,1,0,1,7,3,2,60,60,560,1\n"
               if look == "story" else   # как в рисованных историях: одно слово, крупно, капсом, толстая обводка
               f"Style: S,Montserrat,74,&H00FFFFFF,&H00FFFFFF,&H70000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,2,60,60,{H - 1530},1\n"
               if look == "motion" else
               f"Style: S,Montserrat,50,&H00FFFFFF,&H00FFFFFF,&H90000000,&HA0000000,0,0,0,0,100,100,1,0,1,2,1,2,60,60,{H - 1560},1\n"
               if look == "studio" else   # студия (как Science4Lab): тонкие небольшие подписи, без жирного центра
               f"Style: S,Montserrat ExtraBold,{fs},&H00FFFFFF,&H00FFFFFF,&H50000000,&H60000000,0,0,0,0,100,100,0,0,1,5,4,2,60,60,{mv},1\n")
            + f"Style: L,Montserrat,{fs * 42 // 100},&H00FFFFFF,&H00FFFFFF,&H70101010,&H70101010,-1,0,0,0,100,100,3,0,3,14,0,8,60,60,0,1\n"
            f"Style: V,Montserrat ExtraBold,{fs * 125 // 100},&H0047B5FF,&H0047B5FF,&H70101010,&H70101010,0,0,0,0,100,100,0,0,3,16,0,8,60,60,0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = []
    words = [w for w in words if _clean(w.get("w", ""))]
    chunks, cur = [], []
    for w in words:   # новая строка: по числу слов, после точки или паузы > 0.5 с
        if cur and (len(cur) >= per or re.search(r"[.!?…]$", cur[-1]["w"]) or w["s"] - cur[-1]["e"] > 0.5):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    if look == "story":
        per = 1
        chunks = [[w] for w in words]
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else 1e9   # строка гаснет до начала следующей
        for j, w in enumerate(ch):
            end = ch[j + 1]["s"] if j + 1 < len(ch) else min(w["e"] + 0.15, nxt - 0.01)
            if look == "story":   # одно слово: числа и даты — золотом, остальное белым; мягкое появление без прыжков
                wd = _clean(w["w"]).upper().rstrip(".,;:")
                col = "{\\c&H00D7FF&}" if re.search(r"\d", wd) else ""
                ev.append(f"Dialogue: 0,{_ts(w['s'])},{_ts(max(min(w['e'] + 0.12, nxt - 0.01), w['s'] + 0.12))},S,,0,0,0,,"
                          f"{{\\fad(60,0)}}{col}{wd}")
                continue
            # текущее слово — оранжевым, цвет перетекает за 80 мс; никаких «прыжков» масштаба
            acc = "&H3AB5F2&" if look in ("motion", "studio") else "&H47B5FF&"
            pop = f"{{\\c&HFFFFFF&\\t(0,80,\\c{acc})}}" if j else f"{{\\c{acc}}}"
            cw = [_clean(x["w"]) for x in ch]
            txt = " ".join((pop + cw[k] + "{\\c&HFFFFFF&}") if k == j else cw[k] for k in range(len(ch)))
            txt = "{\\blur8}" + txt
            if j == 0:   # новая строка мягко проявляется и чуть всплывает
                x0, y0 = W // 2, H - (H - 1530 if look == "motion" else mv)
                txt = f"{{\\fad(120,0)\\move({x0},{y0 + 14},{x0},{y0},0,160)}}" + txt
            ev.append(f"Dialogue: 0,{_ts(w['s'])},{_ts(max(end, w['s'] + 0.05))},S,,0,0,0,,{txt}")
    top = int(H * (0.12 if vertical else 0.07))
    for c in cards or []:
        a, b = _ts(c["s"]), _ts(c["e"])
        if c.get("label"):
            ev.append(f"Dialogue: 1,{a},{b},L,,0,0,0,,{{\\move({W // 2},{top - 60},{W // 2},{top},0,220)\\fad(120,150)}}"
                      f"{_clean(c['label']).upper()}")
        ev.append(f"Dialogue: 1,{a},{b},V,,0,0,0,,{{\\move({W // 2},{top + fs * 65 // 100 - 60},{W // 2},{top + fs * 65 // 100},0,220)"
                  f"\\fad(120,150)\\fscx130\\fscy130\\t(0,220,\\fscx100\\fscy100)}}{_clean(c['value']).upper()}")
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return path


# ---------- звук ----------
def pick_music(mood: str = "", need: float = 0) -> Path | None:
    files = [p for p in MUSIC.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg", ".flac")] if MUSIC.exists() else []
    if not files:
        return None
    good = [p for p in files if mood and p.name.lower().startswith(mood.lower())]
    if need and good:   # 04.12 хозяин: «обрывы» — трек короче ролика зацикливался со швом; берём трек длиннее ролика
        long_ = [p for p in good if duration(p) >= need + 5]
        good = long_ or good
    global LAST_MUSIC
    LAST_MUSIC = None
    if mood and not good:   # нет трека под настроение — своя музыка (music_gen), а не случайный чужой
        return None
    LAST_MUSIC = random.choice(good or files)
    global MUSIC_CREDIT   # 21.12 аудит #373: CC BY требует название трека — подпись под выбранный файл
    MUSIC_CREDIT = music_credit(LAST_MUSIC)
    return LAST_MUSIC


LAST_MUSIC: Path | None = None
MUSIC_CREDIT = "Music: Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0"
_MOODS = ("calm", "dark", "epic", "funny", "mystery", "sad", "tense", "triumph")


def music_credit(path: Path | None) -> str:
    """«calm_earth_prelude.mp3» → Music: "Earth Prelude" by Kevin MacLeod (incompetech.com), CC BY 4.0."""
    if not path:
        return "Music: Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0"
    words = Path(path).stem.split("_")
    if len(words) > 1 and words[0].lower() in _MOODS:
        words = words[1:]
    small = {"of", "the", "in", "a", "an", "and", "on", "to"}
    title = " ".join(w if w.isupper() else (w.lower() if k and w.lower() in small else w.capitalize())
                     for k, w in enumerate(w for w in words if w))
    return (f'Music: "{title}" by Kevin MacLeod (incompetech.com), '
            "licensed under Creative Commons: By Attribution 4.0 (creativecommons.org/licenses/by/4.0/)")


def _music_start(path: Path) -> float:
    """С какой секунды трек уже «разогнался» (громкая часть), чтобы под крючок шла энергия, а не тихое вступление."""
    import numpy as np
    try:
        raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True, timeout=60).stdout
        x = np.frombuffer(raw, "<i2").astype(float)
        rms = np.sqrt(np.mean(x[: len(x) // 8000 * 8000].reshape(-1, 8000) ** 2, axis=1))
        hi = np.percentile(rms, 80)
        idx = np.where(rms >= 0.7 * hi)[0]
        return float(max(0, idx[0] - 1)) if len(idx) and idx[0] < len(rms) - 30 else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def synth_music(d: float, out: Path, mood: str = "calm") -> Path:
    """Свой фон без авторских прав. хозяин 02.12: дрон «унылый» → ритмичный кинематографичный пульс (music_gen)."""
    try:
        import music_gen
        return music_gen.make(d, out.with_suffix(".wav") if out.suffix != ".wav" else out, mood) if out.suffix == ".wav" \
            else _wav_to(music_gen.make(d, out.with_suffix(".gen.wav"), mood), out)
    except Exception as e:  # noqa: BLE001
        log(f"  своя музыка не вышла ({str(e)[:60]}) — простой фон")
    base = {"dark": 55.0, "epic": 65.4, "sad": 58.3}.get(mood, 61.7)
    notes = [base, base * 1.5, base * 2, base * 2.52, base * 3]
    expr = "+".join(f"{0.18 / (k + 1):.3f}*sin(2*PI*{f:.2f}*t)*(0.6+0.4*sin(2*PI*t/{7 + 3 * k}))"
                    for k, f in enumerate(notes))
    run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={d + 1:.1f}",
         "-f", "lavfi", "-i", f"anoisesrc=c=pink:a=0.015:d={d + 1:.1f}:r=44100",
         "-filter_complex", "[0][1]amix=inputs=2:normalize=0,lowpass=f=1800,aecho=0.8:0.7:120|240:0.3|0.2,"
         f"afade=t=in:d=3,afade=t=out:st={max(0.0, d - 4):.1f}:d=4,volume=0.9",
         "-ac", "2", "-t", f"{d:.2f}", str(out)])
    return out


def _wav_to(src: Path, out: Path) -> Path:
    run([FF, "-v", "error", "-y", "-i", str(src), str(out)])
    src.unlink(missing_ok=True)
    return out


def sfx_track(d: float, whoosh: list[float], hits: list[float], out: Path) -> Path | None:
    """Дорожка эффектов: короткий «вжух» (шум с фильтром) на переходах и низкий «бум» на карточках цифр."""
    w, h = out.with_name("whoosh.wav"), out.with_name("hit.wav")
    run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=c=pink:a=0.6:d=0.45:r=44100",
         "-af", "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.25:curve=qsin,afade=t=out:st=0.25:d=0.2,volume=0.5", str(w)])
    run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='0.9*sin(2*PI*(55-25*t)*t)*exp(-6*t)':s=44100:d=0.7",
         "-af", "lowpass=f=300,volume=1.2", str(h)])
    whoosh = []   # хозяин 01.12: «вшух» на переходах не нравится — убран
    hits = []     # хозяин 04.12: «всплески» на колонках — низкий «бум» на цифрах убран
    ev = [(t, w) for t in whoosh if 0.3 < t < d - 0.3][:120] + [(t, h) for t in hits if t < d - 0.5][:40]
    if not ev:
        return None
    ins, fl = [], []
    for k, (t, f) in enumerate(ev):
        ins += ["-i", str(f)]
        ms = int(max(0.0, t - (0.2 if f == w else 0.0)) * 1000)
        fl.append(f"[{k}:a]adelay={ms}|{ms}[e{k}]")
    fl.append("".join(f"[e{k}]" for k in range(len(ev))) + f"amix=inputs={len(ev)}:normalize=0,apad=whole_dur={d:.2f},atrim=0:{d:.2f}")
    run([FF, "-v", "error", "-y", *ins, "-filter_complex", ";".join(fl), "-ac", "2", str(out)])
    w.unlink(missing_ok=True)
    h.unlink(missing_ok=True)
    return out


def mix_audio(voice: Path, d: float, out: Path, music: Path | None = None, mood: str = "calm",
              music_db: float = -17.0, sfx: Path | None = None) -> Path:
    """Голос + музыка (+ эффекты); музыка автоматически тише, когда говорят (sidechain), всё → -14 LUFS."""
    tmp_m = out.with_name("music_bed.wav")
    if music and music.exists():
        music_db = max(music_db, -16.0)   # хозяин 02.12: как в референсе Су-57 — музыка фоном, голос главный
        # 04.12 хозяин: «обрывы» на колонках — был -stream_loop (резкий шов, когда трек кончался посреди ролика).
        # Теперь: старт сдвигаем так, чтобы трека хватило; если трек короче ролика — склейка двух копий с плавным переходом 4 с.
        md = duration(music)
        st0 = _music_start(music)
        if md - st0 < d + 1:
            st0 = max(0.0, md - d - 1.5)
        fade = f"afade=t=in:d=2,afade=t=out:st={max(0.0, d - 4):.1f}:d=4"
        if md - st0 >= d + 0.5:
            run([FF, "-v", "error", "-y", "-ss", f"{st0:.1f}", "-i", str(music), "-t", f"{d:.2f}",
                 "-af", fade, "-ac", "2", "-ar", "44100", str(tmp_m)])
        else:
            run([FF, "-v", "error", "-y", "-i", str(music), "-i", str(music), "-i", str(music), "-filter_complex",
                 f"[0:a][1:a]acrossfade=d=4:c1=tri:c2=tri[a];[a][2:a]acrossfade=d=4:c1=tri:c2=tri,atrim=0:{d:.2f},{fade}",
                 "-ac", "2", "-ar", "44100", str(tmp_m)])
    else:
        synth_music(d, tmp_m, mood)
    fc = (f"[0:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[v][sc];"
          f"[1:a]volume={music_db}dB[m];[m][sc]sidechaincompress=threshold=0.05:ratio=2.5:attack=80:release=900[md];"
          + ("[2:a]volume=-9dB[fx];[v][md][fx]amix=inputs=3:normalize=0:duration=first," if sfx else
             "[v][md]amix=inputs=2:normalize=0:duration=first,") + "loudnorm=I=-14:TP=-1.5:LRA=11")
    run([FF, "-v", "error", "-y", "-i", str(voice), "-i", str(tmp_m), *(["-i", str(sfx)] if sfx else []), "-filter_complex", fc,
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)])
    tmp_m.unlink(missing_ok=True)
    return out


# ---------- превью ----------
def _font(size: int, name: str = "Impact.ttf"):
    from PIL import ImageFont
    for f in (name, "Arial Black.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(f"{FONTS}/{f}", size)
        except OSError:
            continue
    return ImageFont.load_default()


def thumbnail(img: Path | None, text: str, out: Path, size: tuple[int, int] = (1280, 720)) -> Path:
    """Превью: картинка, затемнение снизу/слева, крупный текст с обводкой, последнее слово — жёлтое."""
    from PIL import Image, ImageDraw, ImageEnhance
    W, H = size
    if img and Path(img).exists():
        im = Image.open(img).convert("RGB")
        k = max(W / im.width, H / im.height)
        im = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
        x, y = (im.width - W) // 2, (im.height - H) // 2
        im = ImageEnhance.Contrast(im.crop((x, y, x + W, y + H))).enhance(1.15)
    else:
        im = Image.new("RGB", (W, H), (25, 20, 15))
    shade = Image.new("L", (W, H))
    sd = ImageDraw.Draw(shade)
    for i in range(H):
        sd.line([(0, i), (W, i)], fill=int(200 * max(0.0, (i - H * 0.35) / (H * 0.65))))
    im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade)
    d = ImageDraw.Draw(im)
    words = (text or "").upper().split()[:7]
    fs = int(H * 0.16)
    lines: list[list[str]] = []
    while fs > 30:
        f = _font(fs)
        lines, cur = [], []
        for w in words:
            if cur and d.textlength(" ".join(cur + [w]), font=f) > W * 0.9:
                lines.append(cur)
                cur = []
            cur.append(w)
        if cur:
            lines.append(cur)
        if len(lines) <= 3:
            break
        fs -= 8
    f = _font(fs)
    y = H - 40 - len(lines) * int(fs * 1.08)
    for li, ln in enumerate(lines):
        x = int(W * 0.05)
        for wi, w in enumerate(ln):
            last = li == len(lines) - 1 and wi == len(ln) - 1
            d.text((x, y), w, font=f, fill=(255, 214, 0) if last else (255, 255, 255),
                   stroke_width=max(4, fs // 14), stroke_fill=(0, 0, 0))
            x += int(d.textlength(w + " ", font=f))
        y += int(fs * 1.08)
    im.save(out, quality=92)
    return out


# ---------- проверка готового файла ----------
def qc(path: Path, expect: float | None = None) -> dict:
    """Проверка: длительность, есть звук, разрешение, громкость, доля чёрных кадров."""
    r = run([FP, "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", str(path)])
    j = json.loads(r.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    rep = {"file": str(path), "dur": round(float(j["format"]["duration"]), 1), "w": v.get("width"), "h": v.get("height"),
           "audio": any(s["codec_type"] == "audio" for s in j["streams"]), "problems": []}
    e = subprocess.run([FF, "-v", "info", "-i", str(path), "-vf", "blackdetect=d=1.0:pix_th=0.08", "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=1800).stderr
    black = sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", e))
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", e)
    rep["lufs"] = float(m[-1]) if m else None
    rep["black_s"] = round(black, 1)
    if not rep["audio"]:
        rep["problems"].append("нет звука")
    if rep["lufs"] is not None and not -17 <= rep["lufs"] <= -11:
        rep["problems"].append(f"громкость {rep['lufs']} LUFS")
    if black > max(2.0, rep["dur"] * 0.05):
        rep["problems"].append(f"чёрные кадры {black:.0f} с")
    if expect and abs(rep["dur"] - expect) > 2:
        rep["problems"].append(f"длина {rep['dur']} вместо {expect:.0f} с")
    rep["ok"] = not rep["problems"]
    return rep


# ---------- 1) сборка из сцен ----------
def render(shots: list[dict], voice: Path, words: list[dict], out_dir: Path, fmt: str = "16:9",
           music: Path | None = None, mood: str = "calm", subs: bool = True, title: str = "",
           transition: str = "mixed", cards: list[dict] | None = None, sub_look: str = "") -> dict:
    """shots: [{"img": путь} или {"video": путь, "start": с}, "d": видимая длительность]. Сумма d = длина озвучки.
    → out_dir/final.mp4, thumb.jpg, qc."""
    size = SIZES.get(fmt, SIZES["16:9"])
    tmp = out_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    clips, vis = [], []
    for i, s in enumerate(shots):
        d = s["d"] + (T_FADE if i < len(shots) - 1 else 0)
        c = tmp / f"shot_{i:03d}.mp4"
        if not c.exists():
            if s.get("video"):
                video_clip(Path(s["video"]), float(s.get("start", 0)), d, c, size)
            else:
                prep = prepare_image(Path(s["img"]), tmp / f"prep_{i:03d}.jpg", size)
                image_clip(prep, d, c, size, i)
        clips.append(c)
        vis.append(s["d"])
        if i % 10 == 0:
            log(f"  кадры {i + 1}/{len(shots)}")
    total = duration(voice)
    log("  склейка с переходами…")
    vid = xfade_join(clips, vis, tmp / "video.mp4", tmp, transition)
    log("  звук: голос + музыка, -14 LUFS…")
    bounds, acc = [], 0.0
    for v in vis[:-1]:
        acc += v
        bounds.append(acc)
    sfx = sfx_track(total, bounds, [c["s"] for c in cards or []], tmp / "sfx.wav")
    aud = mix_audio(voice, total, tmp / "audio.m4a", music or pick_music(mood, total), mood, sfx=sfx)
    final = out_dir / "final.mp4"
    vf = [f"scale={size[0]}:{size[1]}", "eq=contrast=1.07:saturation=1.12:gamma=0.98", "vignette=angle=PI/5",
          "noise=alls=4:allf=t"]
    if subs and words:
        ass = make_ass(words, tmp / "subs.ass", size, cards=cards, look=sub_look)
        vf.append(f"ass={ass}:fontsdir={SUB_FONTS}")
    log("  финальный рендер…")
    run([FF, "-v", "error", "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-vf", ",".join(vf),
         *enc(20), "-c:a", "copy", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final)])
    first_img = next((s["img"] for s in shots if s.get("img")), None)
    thumb = thumbnail(Path(first_img) if first_img else None, title, out_dir / "thumb.jpg",
                      (1080, 1920) if size[1] > size[0] else (1280, 720))
    rep = qc(final, total)
    if rep["ok"]:
        for p in tmp.glob("*"):
            p.unlink(missing_ok=True)
        tmp.rmdir()
    return {"video": str(final), "thumb": str(thumb), "qc": rep}


# ---------- 2) автомонтаж сырой записи ----------
def speech_parts(src: Path, min_sil: float = 0.45, pad: float = 0.12) -> list[tuple[float, float]]:
    e = subprocess.run([FF, "-v", "info", "-i", str(src), "-vn", "-af", f"silencedetect=noise=-35dB:d={min_sil}",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=1800).stderr
    dur = duration(src)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", e)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", e)]
    parts, cur = [], 0.0
    for s, en in zip(starts, ends + [dur] * (len(starts) - len(ends))):
        if s - cur > 0.25:
            parts.append((max(0.0, cur - pad), min(dur, s + pad)))
        cur = en
    if dur - cur > 0.25:
        parts.append((max(0.0, cur - pad), dur))
    merged: list[tuple[float, float]] = []
    for a, b in parts:   # слить почти соседние куски
        if merged and a - merged[-1][1] < 0.1:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return merged


def auto_edit(src: Path, fmt: str = "", title: str = "", lang: str = "auto") -> dict:
    sys.path.insert(0, str(Path(__file__).parent))
    import shorts
    info = shorts.probe(src)
    fmt = fmt or ("9:16" if info["h"] > info["w"] else "16:9")
    W, H = SIZES[fmt]
    # 04.12 night: не раздувать 720p до 1080p (качество не растёт, файл и время — да): берём размер исходника
    k = min(1.0, max(info["w"], info["h"]) / max(W, H))
    W, H = int(W * k) // 2 * 2, int(H * k) // 2 * 2
    name = re.sub(r"[^\w\-]+", "_", src.stem)[:50]
    out_dir = OUT / "edits" / name
    tmp = out_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    parts = speech_parts(src)
    log(f"монтаж {src.name}: {info['dur']:.0f} с → {len(parts)} кусков речи, {sum(b - a for a, b in parts):.0f} с")
    fl, cat = [], ""
    for k, (a, b) in enumerate(parts):
        z = 1.0 if k % 2 == 0 else 1.08   # смена крупности на каждой склейке — склейка не режет глаз
        sw, sh = int(W * z) // 2 * 2, int(H * z) // 2 * 2
        fl.append(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS,scale={sw}:{sh}:force_original_aspect_ratio=increase,"
                  f"crop={W}:{H},setsar=1,fps={FPS}[v{k}];[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,"
                  f"afade=t=in:d=0.02,afade=t=out:st={max(0.0, b - a - 0.02):.3f}:d=0.02[a{k}]")
        cat += f"[v{k}][a{k}]"
    script = tmp / "cut.txt"
    script.write_text(";".join(fl) + f";{cat}concat=n={len(parts)}:v=1:a=1[v][a]", encoding="utf-8")
    cut = tmp / "cut.mp4"
    run([FF, "-v", "error", "-y", "-i", str(src), "-/filter_complex", str(script), "-map", "[v]", "-map", "[a]",
         *enc(19), "-c:a", "aac", "-b:a", "192k", str(cut)])
    voice = tmp / "voice.wav"
    run([FF, "-v", "error", "-y", "-i", str(cut), "-vn", "-ac", "1", "-ar", "44100", str(voice)])
    log("  субтитры (Whisper)…")
    tr = shorts.transcribe(cut, tmp, lang)
    words = [{"w": w["w"], "s": w["s"], "e": w["e"]} for s in tr["segments"] for w in s["words"]]
    titled: dict = {}
    if not title:   # 04.12 night: заголовок (LLM, ~2–3 с) думается параллельно с микшем и финальным ffmpeg
        import threading
        text = " ".join(s["text"] for s in tr["segments"])[:1500]
        th = threading.Thread(target=lambda: titled.update(t=_title(text, tr.get("language", ""))), daemon=True)
        th.start()
    total = duration(cut)
    aud = mix_audio(voice, total, tmp / "audio.m4a", pick_music("calm"), "calm", music_db=-24)
    ass = make_ass(words, tmp / "subs.ass", (W, H))
    final = out_dir / "final.mp4"
    run([FF, "-v", "error", "-y", "-i", str(cut), "-i", str(aud), "-map", "0:v", "-map", "1:a",
         "-vf", f"ass={ass}:fontsdir={SUB_FONTS}", *enc(20), "-c:a", "copy", "-movflags", "+faststart", str(final)])
    frame = tmp / "frame.jpg"
    run([FF, "-v", "error", "-y", "-ss", f"{min(5.0, total / 3):.1f}", "-i", str(cut), "-frames:v", "1", str(frame)])
    if not title:
        th.join(30)
        title = titled.get("t") or src.stem
    thumb = thumbnail(frame, title, out_dir / "thumb.jpg")
    rep = qc(final, total)
    (out_dir / "edit.json").write_text(json.dumps({"src": str(src), "title": title, "parts": len(parts), "size": f"{W}x{H}",
                                                   "cut_s": round(info["dur"] - total, 1), "qc": rep},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    if rep["ok"]:
        for p in tmp.glob("*"):
            p.unlink(missing_ok=True)
    log(f"готово: {final} · вырезано {info['dur'] - total:.0f} с · {'OK' if rep['ok'] else rep['problems']}")
    return {"video": str(final), "thumb": str(thumb), "qc": rep, "title": title}


def _title(text: str, lang: str = "") -> str:
    lang_name = {"ru": "русском", "uz": "узбекском (латиница)", "en": "английском"}.get(lang, "русском")
    ask = [{"role": "user", "content": "Придумай короткий цепляющий текст для превью "
            f"YouTube (3–5 слов, на {lang_name} языке, без кавычек и эмодзи). Только текст.\n\n" + text}]
    try:   # 04.12 night: Haiku первым (~1 с); цепочка «notes» под нагрузкой висела до 60 с
        import claude_fast
        out = "".join(claude_fast.stream(ask, model="claude-haiku-5-5", max_tokens=40, timeout=10))
        if out.strip():
            return out.strip().strip('"«»').splitlines()[0][:60]
    except Exception:  # noqa: BLE001
        pass
    try:
        import open_brain
        out, _ = open_brain.chat("notes", ask, max_tokens=40, timeout=20)
        return out.strip().strip('"«»').splitlines()[0][:60]
    except Exception:  # noqa: BLE001
        return ""


# ---------- вход из чата ----------
EDIT = re.compile(r"(?:смонтируй|отмонтируй|сделай\s+монтаж|монтаж|обрежь\s+паузы|вырежи\s+паузы|убери\s+паузы|склей)"
                  r"\s+(?:мне\s+)?(?:это\s+)?(?:в\s+|из\s+|у\s+)?(?:видео|ролик\w*|запис\w*|файл\w*)?\s*"
                  r"(?:из\s+)?(?:файла\s+|файл\s+)?(.+)", re.I)
VID_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")


def find_video(arg: str) -> Path | None:
    """04.12 night: путь, «~/…», или просто имя — ищем в ~/Altron-code, Загрузках, Фильмах, на Рабочем столе."""
    arg = arg.strip().strip("«»\"'").rstrip(".,!")
    p = Path(arg).expanduser()
    if p.is_absolute():
        return p if p.is_file() else None
    home = Path.home()
    names = [arg] if Path(arg).suffix else [arg + e for e in VID_EXT]
    for d in (home / "Altron-code", home / "Downloads", home / "Movies", home / "Desktop", home):
        for n in names:
            if (d / n).is_file():
                return d / n
    for d in (home / "Altron-code", home / "Downloads", home / "Movies"):   # на уровень глубже
        for n in names:
            hit = next(iter(d.glob(f"*/{n}")), None) if d.is_dir() else None
            if hit:
                return hit
    return None


def command(text: str) -> str | None:
    m = EDIT.search(text)
    if not m or re.search(r"шортс|рилс|shorts|reels|геймпле|истори", text, re.I):
        return None
    arg = m.group(1).strip()
    vertical = bool(re.search(r"\s+(вертикальн\w*|для\s+шортс\w*|9:16)\s*$", arg, re.I))
    arg = re.sub(r"\s+(вертикальн\w*|для\s+шортс\w*|9:16)\s*$", "", arg, flags=re.I)
    if not re.search(r"[/~.]|\w{2,}", arg):
        return None
    path = find_video(arg)
    if not path:
        return f"Не нашёл видео «{arg}» (искал в Altron-code, Загрузках, Фильмах, на Рабочем столе). Пришлите полный путь."
    try:
        dur = float(run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], 20).stdout or 0)
    except Exception:  # noqa: BLE001
        dur = 0.0
    lg = ROOT / "logs" / "editor.log"
    with lg.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), "edit", str(path), "--notify"]
                         + (["--vertical"] if vertical else []),
                         stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    eta = "меньше минуты" if 0 < dur <= 60 else "минуты две–три" if 0 < dur <= 300 else "несколько минут"
    return (f"Начал монтаж «{path.name}»: вырежу паузы, сделаю субтитры, музыку и превью. Займёт {eta}, "
            f"пришлю уведомление. Готовое — videos/edits/{re.sub(r'[^\w\-]+', '_', path.stem)[:50]}/final.mp4.")


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", text], check=False, timeout=10)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "edit":
        sys.exit(__doc__)
    try:
        r = auto_edit(Path(sys.argv[2]), "9:16" if "--vertical" in sys.argv else "")
        if "--notify" in sys.argv:
            notify(("Видео смонтировано: " if r["qc"]["ok"] else "Видео смонтировано с замечаниями: ")
                   + Path(r["video"]).parent.name)
    except Exception as e:  # noqa: BLE001
        log(f"ошибка: {e}")
        if "--notify" in sys.argv:
            notify(f"Монтаж не получился: {e}"[:200])
        sys.exit(1)
