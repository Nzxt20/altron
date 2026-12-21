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


# 07.12: «как работает» оружие — свой рецепт Blender (ue_recipes/howto_weapon.py): пуск → полёт → наведение → удар
WEAPON = [("torpedo", re.compile(r"\b(torpedo|mark ?48|mk ?48|торпед\w*)", re.I)),
          ("aam", re.compile(r"\b(sidewinder|aim-?9|aim-?120|amraam|air-to-air|r-?73|meteor missile)", re.I)),
          ("atgm", re.compile(r"\b(javelin|atgm|anti-tank missile|kornet|nlaw|tow missile|stugna|spike missile)", re.I)),
          ("fpv", re.compile(r"\b(fpv|kamikaze drone|drone that hunts|lancet)", re.I)),
          ("cruise", re.compile(r"\b(tomahawk|cruise missile|kalibr|storm shadow|harpoon|exocet|kh-?101|scalp)", re.I)),
          ("bomb", re.compile(r"\b(bomb|gbu-?\d+|jdam|bunker buster|mk-?84|бомб\w*)", re.I))]
NOT_WEAPON = re.compile(r"\b(ejection seat|stealth shape|swarm|f-117)", re.I)
STAGE_KW = [("impact", re.compile(r"\b(hit|hits|strike|explod\w*|blast|warhead|destroy\w*|kill\w*|penetrat\w*|break\w*|sink\w*|"
                                   r"burn\w*|boom|impact|detonat\w*|pierc\w*|bubble)", re.I)),
            ("guide", re.compile(r"\b(seek\w*|sensor|infrared|heat|radar|gps|laser|camera|lock\w*|map\w*|terrain|guid\w*|sees?|"
                                  r"eyes?|track\w*|aim\w*|target\w*|sonar|homing|wake|reads|pilot)", re.I)),
            ("launch", re.compile(r"\b(launch\w*|fired?|drop\w*|tube|boost\w*|ignit\w*|takes? off|release\w*|leaves?)", re.I))]
WMODELS = {   # ключи models.json: носитель, цель
    "bomb": ("f-15 eagle", None), "cruise": ("iowa class battleship", None), "aam": ("f-15 eagle", "f-4 phantom ii"),
    "atgm": (None, "t-90a"), "fpv": (None, "t-90a"), "torpedo": ("uss permit", "iowa class battleship")}
WLABEL = {"launch": "1 · LAUNCH", "flight": "2 · FLIGHT", "impact": "4 · IMPACT", "hook": "", "after": "",
          "guide": {"aam": "3 · INFRARED SEEKER", "atgm": "3 · TOP ATTACK", "cruise": "3 · TERRAIN MATCHING", "bomb": "3 · GPS GUIDANCE",
                    "torpedo": "3 · SONAR HOMING", "fpv": "3 · PILOT CAMERA"}}


def weapon_type(text: str) -> str | None:
    if not text or NOT_WEAPON.search(text):
        return None
    return next((k for k, rx in WEAPON if rx.search(text)), None)


def weapon_stages(scenes: list[dict]) -> list[str]:
    """Этап каждой сцены по её тексту; первая — удар-хук, последняя — итог; удар хотя бы один, пуск — раньше удара."""
    n = len(scenes)
    st = []
    for i, s in enumerate(scenes):
        tx = " ".join(str(s.get(k) or "") for k in ("text", "title", "kicker", "label", "note"))
        st.append("hook" if i == 0 else "after" if i == n - 1 and n > 3 else next((k for k, rx in STAGE_KW if rx.search(tx)), "flight"))
    mid = list(range(1, n - 1)) or [0]
    if "impact" not in st[1:]:
        st[mid[-1]] = "impact"
    if "launch" not in st and len(mid) > 2:
        st[mid[0]] = "launch"
    if "guide" not in st and len(mid) > 3:
        st[mid[-2]] = "guide"
    last_imp = max(i for i, x in enumerate(st) if x == "impact")
    for i in range(last_imp + 1, n - 1):   # после удара — итог (дым, обломки)
        st[i] = "after"
    return st


def _model(key: str | None) -> tuple[str, str]:
    if not key:
        return "", ""
    try:
        mj = json.loads((ROOT / "memory" / "history" / "models" / "models.json").read_text(encoding="utf-8"))
        it = next(x for x in mj if key in x.get("keys", []))
        return str(ROOT / "memory" / "history" / "models" / it["file"]), it.get("credit", "")
    except (OSError, ValueError, StopIteration):
        return "", ""


def render_weapon(data: dict, out: Path, wt: str) -> Path:
    """Ролик «как работает» оружия: кадры Blender (EEVEE) + подписи этапов → mp4 без звука длиной T."""
    import ue_engine
    d = out.parent / "weapon"
    d.mkdir(parents=True, exist_ok=True)
    fr = d / "frames"
    T = float(data.get("T") or data["scenes"][-1]["e"])
    st = weapon_stages(data["scenes"])
    (lp, lc), (tp, tc) = (_model(x) for x in WMODELS[wt])
    cred = "; ".join(c for c in (lc, tc) if c)
    if cred:
        data.setdefault("subject", {})["credit"] = cred
    args = {"out": str(fr), "type": wt, "T": T, "w": 540, "h": 960, "samples": 12,
            "scenes": [{"s": s["s"], "e": s["e"], "stage": x} for s, x in zip(data["scenes"], st)],
            "models": {"launcher": lp, "target": tp}}
    log(f"  оружие «{wt}»: этапы {st}")
    ue_engine.wait_free()
    t0 = time.time()
    try:
        r = __import__('quiet_run').run(["nice", "-n", "10", ue_engine.BLENDER, "-b", "--factory-startup", "--python", str(ue_engine.REC / "howto_weapon.py")],
                           env=dict(__import__("os").environ, ALTRON_ARGS=json.dumps(args)), capture_output=True, text=True, timeout=45 * 60)   # 13.12: было 5 ч; норма теперь ~10 мин
    finally:
        ue_engine.release()   # 07.12: общий замок рендера
    (d / "render.log").write_text(r.stdout[-20000:] + r.stderr[-5000:])
    pngs = sorted(fr.glob("f_*.png"))
    need = int(T * 30) - 2
    if "WEAPON_DONE" not in r.stdout or len(pngs) < need:
        raise RuntimeError(f"howto_weapon: кадров {len(pngs)}/{need}: " + (r.stdout + r.stderr)[-400:])
    probs = check_frames(pngs)
    log(f"  оружие: {len(pngs)} кадров за {(time.time() - t0) / 60:.1f} мин; проверка: {probs or 'ок'}")
    if probs:
        raise RuntimeError("самопроверка кадров: " + "; ".join(probs))
    font = ROOT / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"
    labs = []
    for s, x in zip(data["scenes"], st):
        lb = WLABEL[x] if not isinstance(WLABEL[x], dict) else WLABEL[x][wt]
        if lb:
            labs.append(f"drawtext=fontfile='{font}':text='{lb}':enable='between(t,{s['s']:.2f},{s['e']:.2f})':x=(w-text_w)/2:y=h*0.13:"
                        "fontsize=58:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=22")
    vf = "scale=1080:1920:flags=lanczos" + ("," + ",".join(labs) if labs else "")
    subprocess.run([ue_engine.FF, "-v", "error", "-y", "-framerate", "30", "-pattern_type", "glob", "-i", str(fr / "f_*.png"),
                    "-vf", vf, "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def render_ue(data: dict, out: Path, k: str) -> Path:
    """План (motion.normalize) → mp4 без звука через Unreal; исключение — если не вышло или самопроверка провалена."""
    import ue_engine
    d = out.parent / "ue"
    d.mkdir(parents=True, exist_ok=True)
    base = d / "veh"
    (d / "plan.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    ue_engine.wait_free()   # 07.12: замок рендера берём до Blender-подготовки (Blender и Unreal вместе роняют Metal)
    t0 = time.time()
    r = __import__('quiet_run').run(["nice", "-n", "10", ue_engine.BLENDER, "-b", "--factory-startup", "--python",
                        str(ue_engine.REC / "vehicle_prep.py")],   # v2: траектория, местность, эффекты (≈5–10 с)
                       env=dict(__import__("os").environ, ALTRON_ARGS=json.dumps({"data": str(d / "plan.json"), "out": str(base), "kind": k})),
                       capture_output=True, text=True, timeout=1800)
    info = next((json.loads(l[8:]) for l in r.stdout.splitlines() if l.startswith("VEHPREP ")), None)
    if not info:
        ue_engine.release()
        raise RuntimeError("vehicle_prep: " + (r.stdout + r.stderr)[-600:])
    log(f"  Unreal: сцена {k}, {info['frames']} кадров, нос {info['fwd']}")
    ue_engine.wait_free()
    fr = d / "frames"
    ph = ROOT / "assets" / "polyhaven"   # 06.12 v2: местность (трава/подстилка), волны моря; env — из сцены (земля/море)
    # v3 (21.12): место события по тексту (vehicle_prep → biome): пустыня — песок без ёлок, зима — снег, иначе летняя трава
    bio = {"desert": ("aerial_asphalt_01.jpg", "aerial_asphalt_01.jpg", (2.3, 1.75, 1.05)),
           "snow": ("aerial_asphalt_01.jpg", "aerial_asphalt_01.jpg", (2.6, 2.7, 2.9))}.get(info.get("biome"),
                                                                                         ("leafy_grass.jpg", "forest_ground_04.jpg", (0.45, 0.7, 0.35)))
    log(f"  Unreal: место — {info.get('biome', 'grass')}, планы {info.get('modes')}")
    try:   # v3: измеренные факты сцены — судье (video_judge читает <ролик>/ue/facts.json)
        (d / "facts.json").write_text(json.dumps({k_: info.get(k_) for k_ in ("travel_m", "kmh", "fill", "modes", "biome", "kind", "events")},
                                                 ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    u = ue_engine.run_ue("ue_jet.py", {"glb": str(base) + ".glb", "anim": str(base) + "_anim.json", "out_dir": str(fr),
                                       "pkg": "V" + time.strftime("%m%d_%H%M%S"), "w": 720, "h": 1280, "warmup": 16,
                                       "env": "ground" if k == "tank" else "sea",   # сцена v2 сама скажет env (самолёт над сушей)
                                       "waves": str(ue_engine.REC / "assets" / "T_SeaWaves_N.png"),
                                       "grass": str(ph / bio[0]), "dirt": str(ph / bio[1]),
                                       "tile_cm": 600.0 if k == "tank" else 900.0, "patch": 0.0003 if k == "tank" else 0.00008,
                                       "tint": bio[2]},   # трава полихейвен сухая → летняя зелень
                         d / "unreal.log")
    ra = next((m.split()[1:] for m in u["msgs"] if m.startswith("RENDERARGS")), None)
    if not ra:
        ue_engine.release()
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
        data = dict(data, words=words)   # 06.12: слова озвучки → события сюжета (выстрел, взрыв) в vehicle_prep
        subj = data.get("subject") or {}
        k = {"plane": "air", "ship": "ship", "submarine": "sub", "tank": "tank"}.get(str(subj.get("kind") or "")) \
            or kind(" ".join(str(x) for x in (subj.get("name"), subj.get("category"), title, sc.get("title"))))
        wt = weapon_type(" ".join(str(x) for x in (title, sc.get("title"), subj.get("name"), subj.get("category"))))
        if wt and available():   # 07.12: «как работает» оружие — свой рецепт, модель самого оружия не нужна
            tx = [str(x.get("text", "")) for x in sc.get("scenes", [])]
            return render_weapon(dict(data, scenes=[dict(x, text=tx[i] if i < len(tx) else "") for i, x in enumerate(data["scenes"])]), out, wt)
        if k in ("air", "ship", "sub", "tank") and not (subj.get("glb") or "").strip():   # 06.12: модели нет — ищем на Sketchfab
            try:
                import motion
                nm = str(subj.get("name") or title or sc.get("title") or "").split(":")[0].strip()
                kk = {"air": "plane", "ship": "ship", "sub": "submarine", "tank": "tank"}[k]
                for q in (nm, f"{nm} {kk}"):
                    got = motion.sketchfab_model({"name": q, "category": "", "kind": kk, "model_search": [q, f"{q} low poly"]})
                    if got.get("glb"):
                        subj.update(got)
                        data["subject"] = subj
                        log(f"  модель с Sketchfab: {q}")
                        break
            except Exception as e:  # noqa: BLE001
                log(f"  поиск модели: {str(e)[:120]}")
        if not (subj.get("glb") or "").strip():
            # 06.12: без модели Blender рисует «тёмный цилиндр» и судья всё равно бракует — сразу на фото-ролик
            raise RuntimeError("нет 3D-модели техники — делаю фото-роликом")
        if k in ("air", "ship", "sub", "tank") and available() and (subj.get("glb") or "").strip():   # 06.12: танки тоже в Unreal
            try:
                return render_ue(data, out, k)
            except Exception as e:  # noqa: BLE001
                # 21.12: запасной Blender для техники = тёмная студия с поворотным столом, 2–3 ч рендера и 0–2/10 у судьи
                # (так сгорели все ролики 19–20.12, когда у Unreal пропал Metal Toolchain). Быстрая понятная ошибка лучше.
                raise RuntimeError(f"Unreal не вышел: {str(e)[:160]}") from e
        elif k in ("air", "ship", "sub", "tank"):
            raise RuntimeError("Unreal недоступен (нет редактора или проекта cache/ue/AltronUE) — технику в студии Blender не делаю")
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
