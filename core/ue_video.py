"""Unreal-шаг Альтрона для роликов про технику (05.12, чат mcp-apps).

history_channel (style.json "engine": "unreal" или make(engine="unreal")) → ue_video.build — та же подпись, что motion.build /
blender_engine.build. План и сцены — от мозга (motion.normalize: модель-glb, сцены, ракурсы), рендер — Unreal 5.8:
  Blender (core/ue_recipes/vehicle_prep.py: модель, масштаб, нос вперёд, камера по сценам — без рендера)
  → Unreal-редактор (ue_recipes/ue_jet.py: небо+облака, море/земля, Sequencer, конфиг MRQ)
  → отдельный процесс -game Movie Render Queue (PNG) → самопроверка кадров → mp4.
Самопроверка: не чёрный, не пустой (техника в кадре — есть детали в центре), иначе — запасной Blender (blender_engine).
Танки: в Unreal только с движущимися гусеницами (core/ue_recipes/tank_prep.py, модель Firefly); прочие танки → Blender.
Голос/музыка/субтитры/обложка/QC — общий конвейер blender_engine.build (renderer=…), судья video_judge — в history_channel.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AIR = re.compile(r"\b(jet|plane|aircraft|fighter|bomber|f-?\d+|mig|su-?\d+|tu-?\d+|b-?\d+|sr-?71|concorde|airliner|boeing|"
                 r"airbus|helicopter|самол\w*|истребител\w*|бомбардир\w*|вертол\w*|лайнер\w*)", re.I)
SHIP = re.compile(r"\b(ship|submarine|carrier|battleship|destroyer|cruiser|uss|hms|yacht|boat|корабл\w*|подлод\w*|"
                  r"авианос\w*|линкор\w*|эсминец|крейсер\w*|лодк\w*|судн\w*)", re.I)
TANK = re.compile(r"\b(tank|panzer|tiger|sherman|panther|t-?34|t-?72|abrams|leopard|firefly|танк\w*)", re.I)


def log(m: str) -> None:
    try:
        import history_channel
        history_channel.log(m)
    except Exception:  # noqa: BLE001
        print(m, flush=True)


def kind(text: str) -> str | None:
    """air | ship | tank | None — по теме/названию модели."""
    t = text or ""
    if AIR.search(t):   # раньше танка: «F-11F Tiger» — самолёт
        return "air"
    if SHIP.search(t):
        return "ship"
    if TANK.search(t):
        return "tank"
    return None


def available() -> bool:
    import ue_engine
    return ue_engine.available()


def check_frames(frames: list[Path], n: int = 8) -> list[str]:
    """Самопроверка кадров: чёрные/пустые. Возвращает список проблем (пусто = ок)."""
    import numpy as np
    from PIL import Image
    if not frames:
        return ["нет кадров"]
    probs = []
    idx = sorted({int(i) for i in np.linspace(0, len(frames) - 1, min(n, len(frames)))})
    empty = 0
    for i in idx:
        a = np.asarray(Image.open(frames[i]).convert("L").resize((180, 320)), dtype=np.float32)
        if a.mean() < 12 or a.std() < 4:
            probs.append(f"кадр {frames[i].name}: чёрный/пустой (ср. {a.mean():.0f}, разброс {a.std():.0f})")
            continue
        c = a[60:260, 25:155]   # центр кадра: у техники резкие края, у неба/моря — нет
        g = np.abs(np.diff(c, axis=0)).mean() + np.abs(np.diff(c, axis=1)).mean()
        if g < 1.2:
            empty += 1
    if empty > len(idx) // 2:
        probs.append(f"техники не видно в {empty} из {len(idx)} проверочных кадров")
    return probs


def render_ue(data: dict, out: Path, k: str) -> Path:
    """План (motion.normalize) → mp4 без звука через Unreal; исключение — если не вышло или самопроверка провалена."""
    import ue_engine
    d = out.parent / "ue"
    d.mkdir(parents=True, exist_ok=True)
    base = d / "veh"
    (d / "plan.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    t0 = time.time()
    r = subprocess.run(["nice", "-n", "10", ue_engine.BLENDER, "-b", "--factory-startup", "--python",
                        str(ue_engine.REC / "vehicle_prep.py")],
                       env=dict(__import__("os").environ, ALTRON_ARGS=json.dumps({"data": str(d / "plan.json"), "out": str(base), "kind": k})),
                       capture_output=True, text=True, timeout=1800)
    info = next((json.loads(l[8:]) for l in r.stdout.splitlines() if l.startswith("VEHPREP ")), None)
    if not info:
        raise RuntimeError("vehicle_prep: " + (r.stdout + r.stderr)[-600:])
    log(f"  Unreal: сцена {k}, {info['frames']} кадров, нос {info['fwd']}")
    ue_engine.wait_free()
    fr = d / "frames"
    u = ue_engine.run_ue("ue_jet.py", {"glb": str(base) + ".glb", "anim": str(base) + "_anim.json", "out_dir": str(fr),
                                       "pkg": "V" + time.strftime("%m%d_%H%M%S"), "w": 720, "h": 1280,
                                       "env": "ground" if k == "tank" else "sea"}, d / "unreal.log")
    ra = next((m.split()[1:] for m in u["msgs"] if m.startswith("RENDERARGS")), None)
    if not ra:
        raise RuntimeError(f"Unreal не собрал сцену: {u['msgs'][-4:]}")
    rr = ue_engine.render_game(ra[0], ra[1], ra[2], d / "render.log")
    pngs = sorted(fr.glob("f_*.png"))
    probs = check_frames(pngs)
    log(f"  Unreal: {len(pngs)} кадров, рендер {rr['secs']} с, всего {(time.time() - t0) / 60:.1f} мин; проверка: {probs or 'ок'}")
    if probs:
        raise RuntimeError("самопроверка кадров: " + "; ".join(probs))
    subprocess.run([ue_engine.FF, "-v", "error", "-y", "-framerate", "30", "-pattern_type", "glob", "-i", str(fr / "f_*.png"),
                    "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(out)],
                   check=True)
    return out


def build(sc: dict, durs: list[float], voice: Path, words: list[dict], out_dir: Path, mood: str = "epic",
          subs: bool = True, title: str = "") -> dict:
    """Подпись как у motion.build. Техника в Unreal; не вышло — запасной Blender (cinematic)."""
    import blender_engine
    used = {"engine": "unreal"}

    def renderer(data: dict, out: Path, **kw) -> Path:
        subj = data.get("subject") or {}
        k = {"plane": "air", "ship": "ship", "submarine": "ship", "tank": "tank"}.get(str(subj.get("kind") or "")) \
            or kind(" ".join(str(x) for x in (subj.get("name"), subj.get("category"), title, sc.get("title"))))
        if k in ("air", "ship") and available() and (subj.get("glb") or "").strip():
            try:
                return render_ue(data, out, k)
            except Exception as e:  # noqa: BLE001
                log(f"  Unreal не вышел ({str(e)[:200]}) → запасной Blender")
        else:
            log(f"  Unreal пропущен (вид {k}, модель {'есть' if subj.get('glb') else 'нет'}) → Blender")
        used["engine"] = "blender"
        return blender_engine.render(data, out, **kw)

    r = blender_engine.build(sc, durs, voice, words, out_dir, mood, subs, title, renderer=renderer)
    r["engine"] = used["engine"]
    return r


def selftest() -> bool:
    """Без запуска программ: определение вида техники, проверка кадров на синтетике, файлы рецептов на месте."""
    import tempfile

    import numpy as np
    from PIL import Image
    ok = kind("F-11F Tiger jet shot itself down") == "air" and kind("USS Thresher submarine") == "ship" \
        and kind("Sherman Firefly") == "tank" and kind("Moon landing") is None
    with tempfile.TemporaryDirectory() as td:
        black = Path(td) / "f_0001.png"
        Image.fromarray(np.zeros((64, 36), np.uint8)).save(black)
        ok = ok and bool(check_frames([black]))
        img = np.full((320, 180), 150, np.uint8)
        img[140:180, 40:140] = 30
        img[150:170, 60:120] = 220
        good = Path(td) / "f_0002.png"
        Image.fromarray(img).save(good)
        ok = ok and not check_frames([good])
    rec = ROOT / "core" / "ue_recipes"
    return ok and all((rec / f).exists() for f in ("vehicle_prep.py", "ue_jet.py", "jet_record.py", "tank_prep.py"))
