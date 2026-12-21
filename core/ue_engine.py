"""Unreal Engine 5.8 для роликов про технику (05.12, чат mcp-apps).

Путь: Blender (core/ue_recipes/tank_prep.py) делает танк с НАСТОЯЩЕЙ движущейся гусеницей (свои траки по контуру,
катки крутятся, кроп-проверка 2 соседних кадров по VIDEO_GUIDE) → .glb с анимацией → Unreal (ue_recipes/ue_tank.py):
Interchange-импорт → Level Sequence + свет/небо → Movie Render Queue без участия человека → JPG-кадры → ffmpeg mp4.
Тяжёлый рендер — один за раз (M1 Pro 16 ГБ): перед запуском ждём, пока не идут другие рендеры Blender/Unreal.

CLI: venv/bin/python core/ue_engine.py clip [секунд] [fps]   → videos/unreal/tank_<время>/clip.mp4
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UE = Path("<внешний диск>/Apps/UnrealEngine/UE_5.8")
EDITOR = UE / "Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
PROJ = ROOT / "cache" / "ue" / "AltronUE" / "AltronUE.uproject"
REC = ROOT / "core" / "ue_recipes"
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
FF = str(Path.home() / ".local/bin/ffmpeg")
OUT = ROOT / "videos" / "unreal"
FIREFLY_GLB = ROOT / "memory/history/models/c903938af7f347dc9c64cda035e9f7ab/model.glb"


def log(m: str) -> None:
    print(time.strftime("%H:%M:%S"), m, flush=True)


UPROJECT = {"FileVersion": 3, "EngineAssociation": "", "Category": "",
            "Description": "Altron: headless vehicle videos (Movie Render Queue)",
            "Plugins": [{"Name": n, "Enabled": True} for n in (
                "PythonScriptPlugin", "EditorScriptingUtilities", "SequencerScripting", "MovieRenderPipeline",
                "Interchange", "InterchangeEditor", "InterchangeAssets")]}
ENGINE_INI = """[/Script/Engine.RendererSettings]
r.DynamicGlobalIlluminationMethod=1
r.ReflectionMethod=1
r.GenerateMeshDistanceFields=True
r.Shadow.Virtual.Enable=1
r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=True
r.AllowStaticLighting=False

[/Script/MacTargetPlatform.MacTargetSettings]
MaxShaderLanguageVersion=8
"""
INIT_PY = """# Альтрон: при старте редактора с env ALTRON_UE_SCRIPT выполняем этот скрипт (редактор не закрывается сам, как с -ExecutePythonScript).
# В дочернем процессе рендера (-game, -MoviePipeline...) не запускаем.
import os
import unreal
cl = unreal.SystemLibrary.get_command_line().lower()
p = os.environ.get("ALTRON_UE_SCRIPT")
if p and os.path.exists(p) and "-game" not in cl and "moviepipeline" not in cl:
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__altron__"})
"""


def ensure_project() -> bool:
    """21.12: папку cache/ue кто-то вычистил 18–20.12 → Unreal «недоступен» → вся техника молча шла в запасной Blender
    (студия, 2–3 ч рендера, брак). Проект — это 4 маленьких файла; если их нет — создаём заново."""
    d = PROJ.parent
    try:
        files = {PROJ: json.dumps(UPROJECT, indent=1), d / "Config" / "DefaultEngine.ini": ENGINE_INI,
                 d / "Config" / "DefaultEditor.ini": "[/Script/UnrealEd.EditorLoadingSavingSettings]\nbRestoreOpenAssetTabsOnRestart=False\n",
                 d / "Content" / "Python" / "init_unreal.py": INIT_PY}
        for f, txt in files.items():
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(txt, encoding="utf-8")
                log(f"Unreal: восстановлен файл проекта {f.name}")
    except OSError as e:
        log(f"Unreal: проект не создать ({e})")
    return PROJ.exists()


def available() -> bool:
    return EDITOR.exists() and ensure_project()


def busy() -> list[str]:
    """Чужие тяжёлые рендеры (Blender -b с рендером, UnrealEditor) — не запускаемся параллельно."""
    r = subprocess.run(["ps", "-ax", "-o", "command"], capture_output=True, text=True).stdout.splitlines()
    return [c[:120] for c in r if ("Blender -b" in c and "tank_prep" not in c) or ("UnrealEditor " in c and "Services" not in c)]


LOCK = ROOT / "cache" / "ue" / "render.lock"
_LK: dict = {"fh": None}


def ue_running() -> list[str]:
    r = subprocess.run(["ps", "-ax", "-o", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
    return [c.strip()[:120] for c in r if "UnrealEditor " in c and "Services" not in c]


def acquire(max_wait: float = 6 * 3600, who: str = "") -> bool:
    """07.12: общий замок тяжёлого рендера (Blender/Unreal) для всех процессов — flock на cache/ue/render.lock.
    Держится до release() или выхода процесса. Чужие процессы не трогаем — ждём. Повторный вызов в том же процессе — без ожидания."""
    import fcntl
    if _LK["fh"] is not None:
        return True
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK, "a+")
    t0 = time.time(); said = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if not said:
                fh.seek(0); log(f"рендер занят ({fh.read().strip()[:80]}) — жду"); said = True
            if time.time() - t0 > max_wait:
                fh.close()
                return False
            time.sleep(2)
    fh.seek(0); fh.truncate(); fh.write(f"{os.getpid()} {who or ' '.join(sys.argv[:3])[-80:]} {time.strftime('%d.%m %H:%M:%S')}\n"); fh.flush()
    _LK["fh"] = fh
    while ue_running() and time.time() - t0 < max_wait:   # редактор, запущенный в обход замка (старый код), — ждём
        time.sleep(2)
    return True


def release() -> None:
    import fcntl
    fh = _LK["fh"]
    if fh is not None:
        try:
            fcntl.flock(fh, fcntl.LOCK_UN); fh.close()
        finally:
            _LK["fh"] = None


def wait_free(max_wait: float = 6 * 3600) -> None:
    """Ждать очереди на тяжёлый рендер и занять её (замок до release()/render_game()/выхода процесса)."""
    acquire(max_wait)


def prep(out_glb: Path, seconds: float = 8, fps: int = 24, speed: float = 1.3, glb: Path = FIREFLY_GLB) -> dict:
    a = {"glb": str(glb), "out": str(out_glb), "seconds": seconds, "fps": fps, "speed": speed, "check": 1, "jetfmt": 1}
    r = __import__('quiet_run').run(["nice", "-n", "10", BLENDER, "-b", "--factory-startup", "--python", str(REC / "tank_prep.py")],
                       env=dict(os.environ, ALTRON_ARGS=json.dumps(a)), capture_output=True, text=True, timeout=1800)
    info, chk, tj = {}, {}, None
    for ln in r.stdout.splitlines():
        if ln.startswith("TANKPREP "):
            info = json.loads(ln[9:])
        elif ln.startswith("TRACKCHECK "):
            chk = json.loads(ln[11:])
        elif ln.startswith("TANKJET "):
            tj = json.loads(ln[8:])
    if info:
        info["jet"] = tj
    if not info:
        raise RuntimeError("tank_prep не сработал: " + (r.stdout + r.stderr)[-800:])
    info["check"] = chk
    return info


def unreal(glb: Path, frames_dir: Path, frames: int, fps: int = 24, w: int = 720, h: int = 1280, mode: str = "all",
           timeout: int = 4 * 3600) -> dict:
    frames_dir.mkdir(parents=True, exist_ok=True)
    a = {"glb": str(glb), "out_dir": str(frames_dir), "mode": mode, "debug": int(os.environ.get("UE_DEBUG", "0")), "png": int(os.environ.get("UE_DEBUG", "0")), "pkg": "T" + time.strftime("%m%d_%H%M%S"), "fps": fps, "frames": frames, "w": w, "h": h,
         "anim": str(glb.with_name(glb.stem + "_anim.json")) if glb.with_name(glb.stem + "_anim.json").exists() else ""}
    lg = frames_dir.parent / "unreal.log"
    t0 = time.time()
    with lg.open("w") as fh:
        # не -ExecutePythonScript: он закрывает редактор сразу после скрипта; скрипт запускает Content/Python/init_unreal.py
        p = subprocess.run([str(EDITOR), str(PROJ), "-unattended", "-nosplash",
                            "-NoSound", "-stdout", "-FullStdOutLogOutput", "-NOPAUSE", "-nop4"],
                           env=dict(os.environ, ALTRON_ARGS=json.dumps(a), ALTRON_UE_SCRIPT=str(REC / "ue_tank.py")), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout)
    txt = lg.read_text(errors="replace")
    msgs = re.findall(r"UETANK (.*)", txt)
    ok = any(m.startswith("OK") for m in msgs)
    return {"ok": ok, "code": p.returncode, "secs": round(time.time() - t0), "msgs": msgs[-8:], "log": str(lg),
            "frames": len(list(frames_dir.glob("*.jp*g")))}


def run_ue(script: str, args: dict, log: Path, timeout: int = 4 * 3600) -> dict:
    """Редактор UE с нашим скриптом (через Content/Python/init_unreal.py), ждём выхода, строки «UETANK …» из лога."""
    acquire()
    t0 = time.time()
    with log.open("w") as fh:
        p = subprocess.run([str(EDITOR), str(PROJ), "-unattended", "-nosplash", "-NoSound", "-stdout", "-FullStdOutLogOutput",
                            "-NOPAUSE", "-nop4"], env=dict(os.environ, ALTRON_ARGS=json.dumps(args), ALTRON_UE_SCRIPT=str(REC / script)),
                           stdout=fh, stderr=subprocess.STDOUT, timeout=timeout)
    msgs = re.findall(r"UETANK (.*)", log.read_text(errors="replace"))
    return {"ok": any(m.startswith("OK") for m in msgs), "code": p.returncode, "secs": round(time.time() - t0), "msgs": msgs[-10:]}


def render_game(map_: str, seq: str, cfg: str, log: Path, w: int = 720, h: int = 1280, timeout: int = 4 * 3600) -> dict:
    """Рендер Movie Render Queue отдельным процессом -game (в редакторе через PIE на Mac кадры чёрные)."""
    acquire()
    t0 = time.time()
    try:
        with log.open("w") as fh:
            p = subprocess.run([str(EDITOR), str(PROJ), map_, "-game", f"-LevelSequence={seq}", f"-MoviePipelineConfig={cfg}",
                            "-windowed", f"-ResX={w // 2}", f"-ResY={h // 2}", "-unattended", "-nosplash", "-NoSound",
                            "-NoTextureStreaming", "-stdout", "-FullStdOutLogOutput", "-log"],
                               stdout=fh, stderr=subprocess.STDOUT, timeout=timeout)
    finally:
        release()   # рендер — последний шаг Unreal: очередь свободна
    return {"code": p.returncode, "secs": round(time.time() - t0)}


JET_DIR = ROOT / "videos/history/f11f_tiger_shot_itself_down"


def jet(only: str = "B1,B2,B3,B4", w: int = 720, h: int = 1280, vdir: Path = JET_DIR) -> dict:
    """Планы ролика F-11F в Unreal: запись сцены Blender (без рендера) → UE → кадры PNG b_<кадр Blender>.png.
    only="ALL" — все планы из shots.json, кроме DIAG (2D-схема берётся из кадров Blender)."""
    d = OUT / ("jet_" + only.replace(",", "-")[:40] + "_" + time.strftime("%H%M"))
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    base = d / "jet"
    sel = [] if only.upper() == "ALL" else [f"--only={only}"]
    reuse = os.environ.get("UE_JET_REC")   # папка прошлого прогона: взять готовую запись Blender (jet.glb + anim), без 7 мин записи
    if reuse:
        import shutil
        for sfx in (".glb", "_anim.json"):
            shutil.copy2(Path(reuse) / ("jet" + sfx), str(base) + sfx)
    r = subprocess.CompletedProcess([], 0, stdout="JETREC " + json.dumps({"reused": reuse}), stderr="") if reuse else __import__('quiet_run').run(["nice", "-n", "10", BLENDER, "-b", "--factory-startup", "--python", str(REC / "jet_record.py"), "--",
                        str(vdir), str(base)] + sel, capture_output=True, text=True, timeout=3 * 3600)
    rec = next((json.loads(l[7:]) for l in r.stdout.splitlines() if l.startswith("JETREC ")), None)
    if not rec:
        raise RuntimeError("jet_record: " + (r.stdout + r.stderr)[-800:])
    t_rec = time.time() - t0
    log(f"запись Blender: {rec}, {t_rec / 60:.1f} мин")
    wait_free()
    fr = d / "frames"
    u = run_ue("ue_jet.py", {"glb": str(base) + ".glb", "anim": str(base) + "_anim.json", "out_dir": str(fr),
                             "pkg": "J" + time.strftime("%m%d_%H%M%S"), "w": w, "h": h, "warmup": 16, "sensor_h": 24,
                             "waves": str(REC / "assets" / "T_SeaWaves_N.png")}, d / "unreal.log")
    log(f"сборка UE: {u['secs']} с, {u['msgs'][-3:]}")
    ra = next((m.split()[1:] for m in u["msgs"] if m.startswith("RENDERARGS")), None)
    rr = render_game(ra[0], ra[1], ra[2], d / "render.log", w, h) if ra else {"ok": False}
    u["render"] = rr
    # имена кадров MRQ f_<кадр секвенции> → номера кадров Blender
    keys = sorted(json.loads((Path(str(base) + "_anim.json")).read_text())["frames"], key=int)
    pngs = sorted(fr.glob("f_*.png"))
    for pth in pngs:
        i = int(re.sub(r"\D", "", pth.stem) or -1)
        if 0 <= i < len(keys):
            pth.rename(fr / f"b_{int(keys[i]):04d}.png")
    rep = {"dir": str(d), "record": rec, "record_min": round(t_rec / 60, 1), "unreal": u, "frames": len(pngs),
           "sec_per_frame": round(rr.get("secs", 0) / max(1, len(pngs)), 2), "total_min": round((time.time() - t0) / 60, 1)}
    if pngs:
        subprocess.run([FF, "-v", "error", "-y", "-framerate", "30", "-pattern_type", "glob", "-i", str(fr / "b_*.png"),
                        "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        str(d / "shot.mp4")], check=False)
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


def jet_assemble(ue_frames: Path, vdir: Path = JET_DIR, out_name: str = "final_unreal") -> dict:
    """Кадры UE (b_NNNN) + DIAG/недостающие из кадров Blender → <vdir>/frames_ue/f_NNNN.png → голос, субтитры, музыка
    (finalize_unreal.sh — копия finalize_jet.sh под кадры UE) → final_unreal.mp4 + preview_unreal.mp4 ≤30 МБ."""
    import shutil
    sh = json.loads((vdir / "shots.json").read_text())
    total = int(round(sh.get("dur", sh["shots"][-1]["b"]) * 30))
    dst = vdir / "frames_ue"
    dst.mkdir(exist_ok=True)
    src_ue = src_bl = miss = 0
    for f in range(1, total + 1):
        t = (f - 1) / 30
        sid = next((s["id"] for s in sh["shots"] if s["a"] <= t < s["b"]), sh["shots"][-1]["id"])
        u_ = ue_frames / f"b_{f:04d}.png"
        b_ = vdir / "frames" / f"f_{f:04d}.png"
        o = dst / f"f_{f:04d}.png"
        if sid != "DIAG" and u_.exists():
            shutil.copy2(u_, o); src_ue += 1
        elif b_.exists():
            shutil.copy2(b_, o); src_bl += 1
        elif f > 1 and (dst / f"f_{f - 1:04d}.png").exists():
            shutil.copy2(dst / f"f_{f - 1:04d}.png", o); miss += 1
    # первый кадр секвенции MRQ иногда «пустой» (камера ещё не на ключе): резкий скачок к соседнему → копия соседнего
    import numpy as np
    from PIL import Image

    def _l(p):
        return np.asarray(Image.open(p).convert("L").resize((90, 160)), float)
    fixed = 0
    for f in range(1, total - 1):
        a, b, c = (dst / f"f_{f + i:04d}.png" for i in range(3))
        if f > 1 and f not in (1,) and (ue_frames / f"b_{f - 1:04d}.png").exists():
            continue   # проверяем только начало каждого плана UE (у предыдущего кадра нет кадра UE) и самый первый
        if a.exists() and b.exists() and c.exists() and (ue_frames / f"b_{f:04d}.png").exists():
            d1, d2 = abs(_l(a) - _l(b)).mean(), abs(_l(b) - _l(c)).mean()
            if d1 > 20 and d1 > 4 * max(d2, 1):
                shutil.copy2(b, a); fixed += 1
    r = subprocess.run(["zsh", str(ROOT / "core/ue_recipes/finalize_unreal.sh"), str(vdir), out_name],
                       capture_output=True, text=True, timeout=3600)
    return {"frames_ue": src_ue, "frames_blender": src_bl, "filled": miss, "first_fixed": fixed, "code": r.returncode,
            "out": (r.stdout + r.stderr)[-600:], "final": str(vdir / f"{out_name}.mp4")}


def to_mp4(frames_dir: Path, out: Path, fps: int = 24) -> Path:
    subprocess.run([FF, "-v", "error", "-y", "-framerate", str(fps), "-pattern_type", "glob", "-i", str(frames_dir / "*.jp*g"),
                    "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(out)], check=True)
    return out


def clip(seconds: float = 8, fps: int = 24, speed: float = 1.3) -> dict:
    d = OUT / ("tank_" + time.strftime("%m%d_%H%M"))
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    info = prep(d / "tank.glb", seconds, fps, speed)
    log(f"Blender: танк готов, гусеницы {info['links']}, кроп-проверка {info['check']}")
    if not info["check"].get("ok"):
        raise RuntimeError("кроп-проверка: гусеница не движется — в Unreal не отправляю")
    wait_free()
    # тот же путь, что у самолёта (05.12): ue_jet.py строит свой уровень с Movable-копиями → рендер отдельным процессом -game
    jb = d / "tank_jet"
    fr = d / "frames"
    u = run_ue("ue_jet.py", {"glb": str(jb) + ".glb", "anim": str(jb) + "_anim.json", "out_dir": str(fr), "env": "ground",
                             "pkg": "T" + time.strftime("%m%d_%H%M%S"), "w": 720, "h": 1280, "warmup": 24}, d / "unreal.log")
    ra = next((m.split()[1:] for m in u["msgs"] if m.startswith("RENDERARGS")), None)
    u["render"] = render_game(ra[0], ra[1], ra[2], d / "render.log") if ra else {"ok": False}
    r = dict(u, frames=len(list(fr.glob("f_*.png"))))
    log(f"Unreal: {r}")
    rep = {"dir": str(d), "prep": info, "unreal": r, "total_min": round((time.time() - t0) / 60, 1)}
    if r["frames"]:
        subprocess.run([FF, "-v", "error", "-y", "-framerate", str(fps), "-pattern_type", "glob", "-i", str(fr / "f_*.png"),
                        "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(d / "clip.mp4")], check=True)
        rep["video"] = str(d / "clip.mp4")
        sys.path.insert(0, str(ROOT / "core"))
        try:
            import ue_video
            rep["check"] = ue_video.check_frames(sorted(fr.glob("f_*.png")))
        except Exception as e:  # noqa: BLE001
            rep["check"] = [f"check: {e}"]
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


def selftest() -> bool:
    """Без запуска программ: рецепты на месте, проект валиден, проверка «занятости» работает."""
    ok = (REC / "tank_prep.py").exists() and (REC / "ue_tank.py").exists()
    if PROJ.exists():
        ok = ok and "MovieRenderPipeline" in PROJ.read_text()
    src = (REC / "tank_prep.py").read_text()
    jet_ok = "jetfmt" in src and "key_channels" in (REC / "ue_jet.py").read_text() and (REC / "finalize_unreal.sh").exists() \
        and (REC / "assets" / "T_SeaWaves_N.png").exists()
    return ok and jet_ok and "TRACKCHECK" in src and isinstance(busy(), list)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "clip":
        try:
            rep = clip(float(a[1]) if len(a) > 1 else 8, int(a[2]) if len(a) > 2 else 24)
            msg = f"Клип Unreal готов: {rep.get('video') or 'кадров нет'}, {rep['total_min']} мин"
        except Exception as e:  # noqa: BLE001
            rep, msg = {"error": str(e)}, f"Клип Unreal не получился: {e}"[:300]
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        if "--notify" in a:
            sys.path.insert(0, str(ROOT / "core"))
            try:
                import editor
                editor.notify(msg)
            except Exception:  # noqa: BLE001
                pass
    elif a and a[0] == "jet":   # jet [B1,B2,B3,B4|ALL] [w h]
        print(json.dumps(jet(a[1] if len(a) > 1 else "B1,B2,B3,B4", *(int(x) for x in a[2:4])), ensure_ascii=False, indent=1))
    elif a and a[0] == "jet_final":   # jet_final <папка кадров UE>
        print(json.dumps(jet_assemble(Path(a[1])), ensure_ascii=False, indent=1))
    elif a and a[0] == "unreal":   # unreal <glb> <frames_dir> <frames> [mode]
        print(unreal(Path(a[1]), Path(a[2]), int(a[3]), mode=a[4] if len(a) > 4 else "all"))
    else:
        print(__doc__)
