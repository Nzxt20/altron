"""Перерендер готового ролика про технику новым движением Unreal (06.12): final_v2.mp4 рядом с final.mp4 (не трогаем).
venv/bin/python core/ue_recipes/rerender_v2.py <папка ролика> [prep|ue|all] [--dev]
Звук: tmp/audio.m4a + tmp/subs.ass прежние, если есть; иначе — голос + музыка + субтитры по меткам whisper.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "core"))
import ue_engine  # noqa: E402
import ue_video  # noqa: E402


def _busy() -> bool:   # Unreal или Blender-рендер, который реально считает (>30 % CPU); зависший Blender автопилота не ждём
    r = subprocess.run(["ps", "-ax", "-o", "%cpu=,command="], capture_output=True, text=True).stdout.splitlines()
    for ln in r:
        cpu, _, cmd = ln.strip().partition(" ")
        if "UnrealEditor " in cmd and "Services" not in cmd:
            return True
        if "Blender -b" in cmd and "tank_prep" not in cmd and "vehicle_prep" not in cmd and float(cpu or 0) > 30:
            return True
    return False


def _wait_free(max_wait: float = 6 * 3600) -> None:   # опрос раз в 2 с: автопилот videomap рендерит подряд, 30 с не хватает
    t0 = time.time()
    while _busy() and time.time() - t0 < max_wait:
        time.sleep(2)
    time.sleep(3)
    while _busy() and time.time() - t0 < max_wait:
        time.sleep(2)


# 07.12: очередь — общий замок ue_engine.acquire (cache/ue/render.lock); свой _wait_free больше не подменяет

d = Path(sys.argv[1]).resolve()
stage = sys.argv[2] if len(sys.argv) > 2 else "all"
DEV = "--dev" in sys.argv
PREP = "vehicle_prep_dev.py" if DEV else "vehicle_prep.py"
UEJ = "ue_jet_dev.py" if DEV else "ue_jet.py"
w = d / "tmp_v2"
w.mkdir(exist_ok=True)
plan = json.loads(((d / "blender.json") if (d / "blender.json").exists() else (d / "motion.json")).read_text())
sc = json.loads((d / "script.json").read_text())
wf = w / "words.json"
if wf.exists():
    words = json.loads(wf.read_text())
else:
    import mlx_whisper   # метки слов — локальный whisper (как history_channel._local_words)
    r = mlx_whisper.transcribe(str(d / "voice.wav"), path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                               language="en", word_timestamps=True, verbose=None)
    words = [{"w": x["word"].strip(), "s": x["start"], "e": x["end"]} for sg in r.get("segments", []) for x in sg.get("words", [])]
    wf.write_text(json.dumps(words))
plan["words"] = words
subj = plan.get("subject") or {}
k = {"plane": "air", "ship": "ship", "submarine": "sub", "tank": "tank"}.get(str(subj.get("kind") or "")) or ue_video.kind(sc.get("title", ""))
ue = w / "ue"
ue.mkdir(exist_ok=True)
base = ue / "veh"
(ue / "plan.json").write_text(json.dumps(plan, ensure_ascii=False))
t0 = time.time()
if stage in ("prep", "all", "ue", "check"):
    ue_engine.wait_free()   # замок до Blender-подготовки
if stage in ("prep", "all"):
    r = subprocess.run(["nice", "-n", "10", ue_engine.BLENDER, "-b", "--factory-startup", "--python", str(ue_engine.REC / PREP)],
                       env=dict(os.environ, ALTRON_ARGS=json.dumps({"data": str(ue / "plan.json"), "out": str(base), "kind": k})),
                       capture_output=True, text=True, timeout=3600)
    (ue / "prep.log").write_text(r.stdout + r.stderr)
    info = next((json.loads(l[8:]) for l in r.stdout.splitlines() if l.startswith("VEHPREP ")), None)
    print("PREP", round(time.time() - t0), info or (r.stdout + r.stderr)[-1500:], flush=True)
    if not info:
        sys.exit(1)
if stage in ("ue", "all", "check"):
    ue_engine.wait_free()
    fr = ue / "frames"
    shutil.rmtree(fr, ignore_errors=True)
    A = ROOT / "assets" / "polyhaven"
    args = {"glb": str(base) + ".glb", "anim": str(base) + "_anim.json", "out_dir": str(fr), "pkg": "W" + time.strftime("%m%d_%H%M%S"),
            "w": 720, "h": 1280, "warmup": 16, "waves": str(ue_engine.REC / "assets" / "T_SeaWaves_N.png"),
            "grass": str(A / "leafy_grass.jpg"), "dirt": str(A / "forest_ground_04.jpg"),
            "tile_cm": 600.0 if k == "tank" else 900.0, "patch": 0.0003 if k == "tank" else 0.00008,
            "tint": (0.45, 0.7, 0.35)}   # трава полихейвен сухая/жёлтая → летняя зелень темнее
    u = ue_engine.run_ue(UEJ, args, ue / "unreal.log")
    print("UE", u["secs"], u["msgs"][-6:], flush=True)
    if stage == "check":   # только сборка и кадр-проверка frames_check.png (без рендера)
        sys.exit(0)
    ra = next((m.split()[1:] for m in u["msgs"] if m.startswith("RENDERARGS")), None)
    if not ra:
        sys.exit(2)
    rr = ue_engine.render_game(ra[0], ra[1], ra[2], ue / "render.log")
    pngs = sorted(fr.glob("f_*.png"))
    print("RENDER", rr.get("secs"), len(pngs), ue_video.check_frames(pngs), flush=True)
    try:   # 07.12: оборванный рендер (Metal timeout) не склеиваем
        need = len(json.loads(Path(str(base) + "_anim.json").read_text()).get("frames", []))
    except Exception:
        need = 0
    if need and len(pngs) < 0.95 * need:
        print("RENDER_SHORT", len(pngs), "из", need, flush=True)
        sys.exit(2)
    vid = w / "video.mp4"
    subprocess.run([ue_engine.FF, "-v", "error", "-y", "-framerate", "30", "-pattern_type", "glob", "-i", str(fr / "f_*.png"),
                    "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(vid)], check=True)
    # звук и субтитры
    import editor
    total = float(plan.get("T") or 0)
    aud, ass = d / "tmp" / "audio.m4a", d / "tmp" / "subs.ass"
    if not aud.exists():
        aud = editor.mix_audio(d / "voice.wav", total, w / "audio.m4a", editor.pick_music(sc.get("mood", "epic"), total), sc.get("mood", "epic"))
    if not ass.exists():
        ass = editor.make_ass(words, w / "subs.ass", (1080, 1920), per=2, look="motion")
    out = d / "final_v2.mp4"
    editor.run([editor.FF, "-v", "error", "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a",
                "-vf", f"ass={ass}:fontsdir={editor.SUB_FONTS}", *editor.enc(19), "-c:a", "copy", "-t", f"{total:.2f}",
                "-movflags", "+faststart", str(out)])
    print("FINAL", out, round((time.time() - t0) / 60, 1), "мин", flush=True)
