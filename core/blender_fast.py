"""Быстрый рендер Firefly-рецепта (Blender) и ролик «под ключ» самим Альтроном (05.12.2026, чат mcp-apps).

Рецепт чата Firefly (core/blender_recipes/firefly/) не меняется: scene.py читается и в КОПИЮ (cache/blender_fast/)
вставляется блок настроек пресета перед строкой формата кадра. Кадры делятся на куски → параллельные Blender
(--from/--to), потом склейка + апскейл до 1080×1920.

Пресеты:  draft — 540×960, каждый 2-й кадр, 4 сэмпла, без motion blur  (пробник ~5 мин)
          fast  — 720×1280 → апскейл, 8 сэмплов, лёгкий объём/тени        (полный ролик)
          final — как у рецепта (1080×1920, 24 сэмпла)

CLI:  venv/bin/python core/blender_fast.py probe [draft|fast] [jobs]       — 10-с пробник Firefly + судья
      venv/bin/python core/blender_fast.py make "<тема>" [draft|fast|final] — сценарий→голос→раскадровка→рендер→судья
Голос: «сделай ролик про <танк> в блендере» (app_control) → make() в фоне, превью и путь — уведомлением.
Рецепт про Sherman Firefly и Tiger (модели зашиты в scene.py): для другой техники — движок cinematic (blender_engine).
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC = ROOT / "core" / "blender_recipes" / "firefly"
CACHE = ROOT / "cache" / "blender_fast"
BLENDER = os.environ.get("ALTRON_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
FF = str(Path.home() / ".local/bin/ffmpeg") if (Path.home() / ".local/bin/ffmpeg").exists() else "ffmpeg"
FPS = 30
MARK = "sc.render.image_settings.file_format = 'PNG'"
PRESETS = {
    "draft": dict(pct=50, taa=4, blur=False, vol=16, tile="16", shadow=0.25, step=2, grass=3.0, leaves=1.0),
    "fast": dict(pct=67, taa=8, blur=True, vol=32, tile="8", shadow=0.5, step=1, grass=10.0, leaves=1.8),
    "final": None,
}
TANK_RE = re.compile(r"firefly|sherman|tiger|файрфл|шерман|тигр|panther|пантер|17[- ]?pounder", re.I)


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def scene_copy(preset: str) -> Path:
    """Копия scene.py с настройками пресета (оригинал рецепта не трогаем, копия всегда свежая)."""
    src = (REC / "scene.py").read_text(encoding="utf-8")
    p = PRESETS.get(preset)
    if p:
        if MARK not in src:
            raise RuntimeError("в scene.py не найдена строка формата кадра — рецепт изменился, обнови blender_fast.MARK")
        block = (f"# --- blender_fast: пресет {preset} ---\n"
                 f"sc.render.resolution_percentage = {p['pct']}\n"
                 f"ee.taa_render_samples = {p['taa']}\n"
                 f"sc.render.use_motion_blur = {p['blur']}\n"
                 f"ee.volumetric_samples = {p['vol']}\n"
                 f"ee.volumetric_tile_size = '{p['tile']}'\n"
                 f"ee.shadow_resolution_scale = {p['shadow']}\n"
                 f"sc.frame_step = {p['step']}\n")
        src = src.replace(MARK, block + MARK, 1)
        # трава и листва (GN) — главное время сборки сцены и кадра: густота из пресета (если строка в рецепте та же)
        src = src.replace("3.0 if LOWQ else 20.0", str(p["grass"]), 1).replace("1.0 if LOWQ else 2.6", str(p["leaves"]), 1)
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"scene_{preset}.py"
    out.write_text(src, encoding="utf-8")
    return out


def frames_of(shots: Path) -> tuple[int, int]:
    s = json.loads(shots.read_text(encoding="utf-8"))
    return s[0]["f0"], max(x["f1"] for x in s)


def render(shots: Path, out: Path, preset: str = "fast", jobs: int = 2, frames: tuple[int, int] | None = None) -> dict:
    """Параллельный рендер кусками. Возвращает {frames_dir, secs, n}."""
    script = scene_copy(preset)
    f0, f1 = frames or frames_of(shots)
    out.mkdir(parents=True, exist_ok=True)
    for p in out.glob("f_*.png"):
        p.unlink()
    step = (PRESETS.get(preset) or {}).get("step", 1)
    jobs = max(1, min(jobs, (f1 - f0 + 1) // 20 or 1))
    size = -(-(f1 - f0 + 1) // jobs)
    size += (step - size % step) % step   # куски кратны шагу: кадры 1,3,5… не сбиваются
    parts = [(a, min(f1, a + size - 1)) for a in range(f0, f1 + 1, size)]
    t0 = time.time()
    # 05.12: сцена строится ОДИН раз (~4–5 мин: трава, изгороди, дым) и сохраняется в .blend; процессы рендерят из него
    blend = CACHE / f"{shots.parent.name}_{shots.stem}_{preset}.blend"
    if not blend.exists() or blend.stat().st_mtime < max(shots.stat().st_mtime, (REC / "scene.py").stat().st_mtime):
        with (out / "build.log").open("w") as fh:
            subprocess.run(["nice", "-n", "5", BLENDER, "-b", "-P", str(script), "--", str(shots), str(out), "--save", str(blend)],
                           cwd=str(REC), stdout=fh, stderr=subprocess.STDOUT)
        if not blend.exists():
            raise RuntimeError("Blender не собрал сцену: " + (out / "build.log").read_text()[-600:])
        log(f"Blender {preset}: сцена собрана за {(time.time() - t0) / 60:.1f} мин → {blend.name}")
    log(f"Blender {preset}: кадры {f0}–{f1}, {len(parts)} процесс(а)")

    def one(ab):
        a, b = ab
        lg = out / f"render_{a}.log"
        expr = (f"import bpy; sc=bpy.context.scene; sc.frame_start={a}; sc.frame_end={b}; "
                f"sc.render.filepath={str(out) + '/f_'!r}; bpy.ops.render.render(animation=True)")
        with lg.open("w") as fh:
            r = subprocess.run(["nice", "-n", "5", BLENDER, "-b", str(blend), "--python-expr", expr],
                               cwd=str(REC), stdout=fh, stderr=subprocess.STDOUT)
        return r.returncode
    with ThreadPoolExecutor(len(parts)) as ex:
        codes = list(ex.map(one, parts))
    n = len(list(out.glob("f_*.png")))
    secs = time.time() - t0
    log(f"Blender {preset}: {n} кадров за {secs / 60:.1f} мин (коды {codes})")
    if not n:
        raise RuntimeError("Blender не дал кадров: " + (out / f"render_{parts[0][0]}.log").read_text()[-600:])
    return {"frames_dir": str(out), "secs": round(secs, 1), "n": n, "preset": preset}


def finalize(frames: Path, d: Path, kw: str, preset: str) -> Path:
    """Кадры + audio.wav + субтитры → final.mp4 (1080×1920, 30 fps), thumb.jpg. Как finalize.sh рецепта, без путей чужого чата."""
    subprocess.run([sys.executable, str(REC / "subs.py"), str(d), kw], cwd=str(d), check=True)
    step = (PRESETS.get(preset) or {}).get("step", 1)
    fonts = ROOT / "assets" / "fonts"
    lst = sorted(frames.glob("f_*.png"))
    seq = d / "frames.txt"
    seq.write_text("".join(f"file '{p}'\nduration {step / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n", encoding="utf-8")
    final = d / "final.mp4"
    subprocess.run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(seq), "-i", str(d / "audio.wav"),
                    "-vf", f"fps={FPS},scale=1080:1920:flags=lanczos,ass={d / 'subs.ass'}:fontsdir={fonts},format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", str(final)], check=True)
    seq.unlink(missing_ok=True)
    shutil.copy2(final, d / "preview.mp4")
    subprocess.run([FF, "-v", "error", "-y", "-ss", "2", "-i", str(final), "-frames:v", "1", "-q:v", "2", str(d / "thumb.jpg")])
    return final


def judge(final: Path, d: Path, topic: str, voice: str = "") -> list[str]:
    sys.path.insert(0, str(ROOT / "core"))
    import video_judge
    try:
        return video_judge.check(final, d, topic, voice)
    except Exception as e:  # noqa: BLE001
        return [f"[JUDGE] ошибка судьи: {str(e)[:80]}"]


def probe(preset: str = "draft", jobs: int = 2) -> dict:
    """10-секундный пробник Firefly (videos/history/firefly_blender_test: голос/звук готовы) → видео + судья."""
    d = ROOT / "videos" / "history" / f"firefly_probe_{preset}"
    src = ROOT / "videos" / "history" / "firefly_blender_test"
    d.mkdir(parents=True, exist_ok=True)
    for f in ("audio.wav", "plan.json", "subs_words.json", "words.json"):
        if (src / f).exists():
            shutil.copy2(src / f, d / f)
    t0 = time.time()
    r = render(REC / "test_shots.json", CACHE / f"probe_{preset}", preset, jobs)
    final = finalize(Path(r["frames_dir"]), d, "sherman,tiger,british,could", preset)
    total = time.time() - t0
    probs = judge(final, d, "Sherman Firefly")
    rep = {"preset": preset, "jobs": jobs, "render_min": round(r["secs"] / 60, 1), "total_min": round(total / 60, 1),
           "frames": r["n"], "video": str(final), "judge": probs}
    (d / "speed.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    log(json.dumps(rep, ensure_ascii=False))
    return rep


# ---------------- ролик под ключ ----------------
def _templates():
    """Шаблоны планов T(...) берём из plan_full.py рецепта (без запуска его верхнего кода) — всегда как у автора."""
    tree = ast.parse((REC / "plan_full.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "T")
    ns: dict = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "plan_full_T", "exec"), ns)  # noqa: S102
    return ns["T"]


def auto_shots(text: str, k: int, D: float, x0: int = 40) -> list[tuple[float, dict]]:
    """Раскадровка фразы по смыслу: выстрел/попадание, пехота, колонна, пушка, башня, иначе — смена ракурсов."""
    T, low = _templates(), text.lower()
    if re.search(r"\b(fire[sd]?|shot|shoot|kill|destroy|knock|hit|penetrat)", low):
        return [(0, dict(T("front34", x0 + 40), stop=0.8, brake=0.6, fire=1.0)),
                (min(1.6, D * 0.45), dict(no_ff=True, x0=110, v=0, tiger=dict(x0=180, v=1.0), cam_on="tiger", fire=0.08,
                                          hit=0.21, cam=[-7, -4.4, 1.3], cam2=[-6.2, -4.0, 1.25], tgt=[-1, 0, 1.5], lens=24,
                                          fstop=3.5, hit_shake=0.12))]
    if re.search(r"infantry|soldier|troop|crew|men\b", low):
        return [(0, T("troops", 30)), (D / 2, T("side", 90))]
    if re.search(r"\d{3,}|built|produc|factor|thousand|hundred|column|convoy|army", low):
        return [(0, T("column_drone", 60)), (D / 2, T("column_side", 120))]
    if re.search(r"gun|barrel|pounder|cannon|calib|shell|round", low):
        return [(0, T("barrel", 30)), (D / 2, T("turret", 60))]
    if re.search(r"turret|armou?r|hull|engine", low):
        return [(0, T("turret", 40)), (D / 2, T("rear", 80))]
    seq = ["front34", "side", "rear", "flyby", "drone"]
    a, b = seq[k % len(seq)], seq[(k + 2) % len(seq)]
    return [(0, T(a, x0)), (D / 2, T(b, x0 + 60))] if D > 3 else [(0, T(a, x0))]


def storyboard(d: Path) -> Path:
    """voice_scenes.json → shots.json + plan.json + subs_words.json (тот же формат, что plan_full.py рецепта)."""
    V = json.loads((d / "voice_scenes.json").read_text(encoding="utf-8"))
    T0, GAP, TAIL = 0.3, 0.22, 1.3
    shots, words, segs, fires, eng, t = [], [], [], [], [], T0
    n = len(V["scenes"])
    for sc in V["scenes"]:
        k, D = sc["i"], sc["dur"]
        S, E = t, t + D + (GAP if k < n - 1 else TAIL)
        segs.append({"at": round(S, 3), "src": str(d / sc["file"])})
        words += [{"w": w["w"], "s": round(w["s"] + S, 3), "e": round(w["e"] + S, 3)} for w in sc["words"]]
        lst = auto_shots(sc["text"], k, D)
        for j, (st, sh) in enumerate(lst):
            a = 0.0 if (k == 0 and j == 0) else S + st
            b = (S + lst[j + 1][0]) if j + 1 < len(lst) else E
            sh = dict(sh, f0=int(round(a * FPS)) + 1, f1=int(round(b * FPS)), scene=k)
            if not sh.get("follow", True) and "anchor_t" not in sh:
                sh["anchor_t"] = (sh["f1"] - sh["f0"]) / FPS * sh.get("slow", 1.0) / 2
            shots.append(sh)
            for key in ("fire", "hit"):
                if sh.get(key) is not None and not (key == "fire" and sh.get("no_ff")):
                    fires.append({"t": round((sh["f0"] - 1) / FPS + sh[key] / sh.get("slow", 1.0), 3), "kind": key,
                                  "slow": sh.get("slow", 1.0)})
            lvl = 0.25 if sh.get("no_ff") else min(1.0, sh.get("v", 5) / 6)
            eng += [[round((sh["f0"] - 1) / FPS, 3), lvl], [round(sh["f1"] / FPS, 3), lvl]]
        t = E
    (d / "shots.json").write_text(json.dumps(shots, indent=0), encoding="utf-8")
    (d / "subs_words.json").write_text(json.dumps(words, indent=0), encoding="utf-8")
    (d / "plan.json").write_text(json.dumps({"dur": round(shots[-1]["f1"] / FPS, 3), "voice_segs": segs, "fires": fires,
                                             "engine": eng, "music": True, "mood": "epic"}, indent=1), encoding="utf-8")
    return d / "shots.json"


def voice(d: Path, sc: dict, vname: str = "en-US-EricNeural") -> None:
    import history_channel as hc
    out = []
    for i, s in enumerate(sc["scenes"]):
        p = d / f"v{i:02d}.mp3"
        w = hc._punct(hc.tts(s["text"], vname, f"+{hc.BOOST[vname]}%", p, only="edge"), s["text"])
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                   capture_output=True, text=True).stdout)
        out.append({"i": i, "text": s["text"], "file": p.name, "dur": dur, "words": w})
    (d / "voice_scenes.json").write_text(json.dumps({"voice": vname, "scenes": out}, indent=1), encoding="utf-8")


def make(topic: str, preset: str = "fast", jobs: int = 2) -> dict:
    sys.path.insert(0, str(ROOT / "core"))
    import history_channel as hc
    t0 = time.time()
    topic = hc.en_topic(topic)
    d = hc.OUT / (hc.slug(topic) + "_blender")
    d.mkdir(parents=True, exist_ok=True)
    log(f"ролик Blender: {topic} → {d.name}")
    st = hc.style()
    sc = hc.script(topic, st, hc.research(topic, tech=True), motion=True)
    (d / "script.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    vname = "en-US-EricNeural"
    voice(d, sc, vname)
    shots = storyboard(d)
    subprocess.run([sys.executable, str(REC / "audio.py"), str(d), str(d / "plan.json")], cwd=str(ROOT), check=True)
    r = render(shots, CACHE / ("frames_" + d.name), preset, jobs)
    final = finalize(Path(r["frames_dir"]), d, "sherman,tiger,panther,17-pounder,firefly,british", preset)
    probs = judge(final, d, sc.get("title", topic), vname)
    rep = {"topic": topic, "preset": preset, "render_min": round(r["secs"] / 60, 1),
           "total_min": round((time.time() - t0) / 60, 1), "video": str(final), "judge": probs, "ok": not probs}
    (d / "speed.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    log(json.dumps(rep, ensure_ascii=False))
    return rep


def is_firefly_topic(t: str) -> bool:
    return bool(TANK_RE.search(t or ""))


def selftest() -> bool:
    """Без Blender: пресет вставляется в копию, шаблоны читаются, раскадровка разбирает смысл."""
    s = scene_copy("draft").read_text(encoding="utf-8")
    T = _templates()
    sh = auto_shots("The Firefly fired and the Tiger exploded", 1, 4.0)
    return "sc.frame_step = 2" in s and s.index("blender_fast") < s.index(MARK) and T("side", 10)["x0"] == 10 \
        and any(x[1].get("hit") for x in sh) and is_firefly_topic("Sherman Firefly") and not is_firefly_topic("MiG-29")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "probe":
        probe(a[1] if len(a) > 1 else "draft", int(a[2]) if len(a) > 2 else 2)
    elif a and a[0] == "make" and len(a) > 1:
        rep = make(a[1], a[2] if len(a) > 2 else "fast")
        if "--notify" in a:
            import editor
            editor.notify((f"Ролик Blender готов: {Path(rep['video']).parent.name}, {rep['total_min']} мин"
                           + ("" if rep["ok"] else " — судья: есть замечания"))[:200])
    else:
        print(__doc__)
