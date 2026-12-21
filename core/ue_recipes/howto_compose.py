"""Сборка ролика «как работает»: кадры howto_bomb → 1080×1920 + подписи этапов + субтитры + голос/музыка → final_v2.mp4.
venv/bin/python core/ue_recipes/howto_compose.py <папка ролика>
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "core"))
import editor  # noqa: E402

d = Path(sys.argv[1]).resolve()
w = d / "tmp_v2"
plan = json.loads((d / "blender.json").read_text())
sc = json.loads((d / "script.json").read_text())
T = float(plan["T"])
C = [s["s"] for s in plan["scenes"]] + [T]
ev = next((json.loads(l[7:]) for l in (w / "render.log").read_text().splitlines() if l.startswith("EVENTS ")), {"cross": []})
cr = ev["cross"]
LAB = [  # (t0, t1, текст) — этапы: пуск → полёт → наведение → удар
    (C[0] + 2.0, C[1], "10-20 M OF EARTH"),
    (C[1], C[2], "GBU-57 · 13.6 T · 6.2 M"),
    (C[2], C[3], "GRAND SLAM · FASTER THAN SOUND"),
    (C[3], C[4], "MISS ON PURPOSE -> CAVERN"),
    (C[4], C[5], "1 · PENETRATION"),
] + [(a, b, f"2 · FUZE COUNTS FLOORS: {k + 1}") for k, (a, b) in enumerate(zip([C[5]] + cr[1:], cr[1:] + [C[6]]))] + [
    (C[6], C[7], "3 · DETONATION"),
    (C[7], T, "IS ANY BUNKER SAFE?"),
]
font = ROOT / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"
dt = ",".join(
    f"drawtext=fontfile='{font}':text='{t.replace(':', chr(92) + ':')}':enable='between(t,{a:.2f},{b:.2f})':"
    f"x=(w-text_w)/2:y=h*0.13:fontsize=58:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=22"
    for a, b, t in LAB)
wf = w / "words.json"
if wf.exists():
    words = json.loads(wf.read_text())
else:
    import mlx_whisper
    r = mlx_whisper.transcribe(str(d / "voice.wav"), path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                               language="en", word_timestamps=True, verbose=None)
    words = [{"w": x["word"].strip(), "s": x["start"], "e": x["end"]} for sg in r.get("segments", []) for x in sg.get("words", [])]
    wf.write_text(json.dumps(words))
vid = w / "video.mp4"
subprocess.run([editor.FF, "-v", "error", "-y", "-framerate", "30", "-pattern_type", "glob", "-i", str(w / "frames" / "f_*.png"),
                "-vf", "scale=1080:1920:flags=lanczos," + dt, "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(vid)], check=True)
aud = editor.mix_audio(d / "voice.wav", T, w / "audio.m4a", editor.pick_music(sc.get("mood", "epic"), T), sc.get("mood", "epic"))
ass = editor.make_ass(words, w / "subs.ass", (1080, 1920), per=2, look="motion")
out = d / "final_v2.mp4"
editor.run([editor.FF, "-v", "error", "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a",
            "-vf", f"ass={ass}:fontsdir={editor.SUB_FONTS}", *editor.enc(19), "-c:a", "copy", "-t", f"{T:.2f}",
            "-movflags", "+faststart", str(out)])
print("FINAL", out, flush=True)
