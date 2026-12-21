"""Медиа: видео из документа (211), картинки/3D/стили (212), музыка и звуки (213). Контракт core2."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
MOVIES, PICS, MUSIC = HOME / "Movies/Altron", HOME / "Pictures/Altron", HOME / "Music/Altron"
BLENDER = HOME / ".local/bin/blender"
STYLES_F = ROOT / "config" / "image_styles.yaml"
DEFAULT_STYLES = {
    "неон": "neon glowing lights, cyberpunk night, vivid magenta and cyan, high contrast",
    "акварель": "soft watercolor painting, delicate washes, paper texture, pastel colors",
    "аниме": "anime style illustration, clean line art, vibrant colors, cinematic lighting",
    "реализм": "photorealistic, ultra detailed, natural lighting, sharp focus, 35mm photo",
}
_SELFTEST = lambda: bool(os.environ.get("ALTRON_SELFTEST"))  # noqa: E731


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _say(text: str) -> None:
    try:
        import altron as A
        A.progress(text)
    except Exception:  # noqa: BLE001
        pass


def _bg(fn, *a) -> None:
    def run():
        try:
            fn(*a)
        except Exception as e:  # noqa: BLE001
            _log("media_error", err=str(e)[:200])
            _say(f"Не получилось: {str(e)[:120]}")
    threading.Thread(target=run, daemon=True).start()


def _ff() -> str:
    return shutil.which("ffmpeg") or str(HOME / ".local/bin/ffmpeg")


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


# ---------- стили ----------
def styles() -> dict:
    import yaml
    if not STYLES_F.exists():
        try:
            STYLES_F.write_text(yaml.safe_dump(DEFAULT_STYLES, allow_unicode=True), encoding="utf-8")
        except Exception:  # noqa: BLE001
            return dict(DEFAULT_STYLES)
    try:
        d = yaml.safe_load(STYLES_F.read_text(encoding="utf-8")) or {}
        return {str(k).lower(): str(v) for k, v in d.items()} or dict(DEFAULT_STYLES)
    except Exception:  # noqa: BLE001
        return dict(DEFAULT_STYLES)


def parse_draw(rest: str) -> tuple[str, str]:
    """«в стиле неон кот на крыше» → (описание, стиль-текст)."""
    m = re.match(r"в стиле\s+(\S+)\s+(.+)", rest, re.I)
    if m:
        st = styles().get(m.group(1).lower())
        if st:
            return m.group(2).strip(), st
    return rest.strip(), ""


# ---------- 211: видео из документа ----------
def extract_text(src: str) -> tuple[str, str]:
    src = src.strip().strip("<>\"'«»")
    if re.match(r"https?://", src):
        import altron as A
        return A.read_source(src)
    p = Path(src).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"нет файла {p}")
    ext = p.suffix.lower()
    if ext in (".pptx", ".docx"):
        part = "ppt/slides/slide" if ext == ".pptx" else "word/document"
        out = []
        with zipfile.ZipFile(p) as z:
            names = [n for n in z.namelist() if n.startswith(part) and n.endswith(".xml")]
            names.sort(key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
            for n in names:
                x = z.read(n).decode("utf-8", "ignore")
                out.append(" ".join(re.findall(r"<a:t[^>]*>([^<]*)</a:t>" if ext == ".pptx" else r"<w:t[^>]*>([^<]*)</w:t>", x)))
        return p.stem, "\n".join(out)
    if ext == ".pdf":
        if shutil.which("pdftotext"):
            return p.stem, subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, timeout=120).stdout
        from pypdf import PdfReader
        return p.stem, "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    return p.stem, p.read_text(encoding="utf-8", errors="ignore")


def make_video(src: str) -> None:
    import history_channel as H
    import security as Sec
    title, text = extract_text(src)
    if len(text.strip()) < 40:
        raise RuntimeError("в файле почти нет текста")
    st = H.style()
    topic = title[:70]
    d = H.OUT / H.slug(topic)
    d.mkdir(parents=True, exist_ok=True)
    sf = d / "script.json"
    if not sf.exists():
        wrapped = Sec.wrap_external(text, "file")
        sc = H.script(topic, st, {"title": title, "text": wrapped, "url": src})
        sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    r = H.make(topic)
    out = r.get("video") or r.get("path") or str(d)
    MOVIES.mkdir(parents=True, exist_ok=True)
    try:
        vp = Path(str(out))
        if vp.is_file():
            link = MOVIES / vp.name
            if not link.exists():
                link.symlink_to(vp)
    except Exception:  # noqa: BLE001
        pass
    _log("media_video", out=str(out))
    _say(f"Видео из «{title[:40]}» готово: {out}")


# ---------- 212: картинки / 3D ----------
def draw_image(desc: str, style: str) -> None:
    import base64
    import httpx
    k = (ROOT / "config" / "openai.key").read_text().strip()
    prompt = f"{desc}. {style}".strip(". ")[:3000]
    r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {k}"}, timeout=180,
                   json={"model": "gpt-image-1-mini", "prompt": prompt, "n": 1, "quality": "low", "size": "1024x1024"})
    if r.status_code != 200:
        raise RuntimeError(f"OpenAI ответил {r.status_code}")
    PICS.mkdir(parents=True, exist_ok=True)
    out = PICS / f"art_{_stamp()}.png"
    out.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    _log("media_image", out=str(out))
    _say(f"Картинка готова: {out}")


def blender_script(text: str, png: Path, glb: Path) -> str:
    return f'''import bpy, os
TEXT = {json.dumps(text, ensure_ascii=False)}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.text_add(location=(0, 0, 0))
o = bpy.context.object
o.data.body = TEXT
o.data.extrude = 0.15
o.data.bevel_depth = 0.02
o.data.align_x = "CENTER"
o.data.align_y = "CENTER"
for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
    if os.path.exists(f):
        try:
            o.data.font = bpy.data.fonts.load(f)
            break
        except Exception:
            pass
mat = bpy.data.materials.new("gold")
mat.use_nodes = True
b = mat.node_tree.nodes.get("Principled BSDF")
b.inputs["Base Color"].default_value = (1.0, 0.65, 0.12, 1)
b.inputs["Metallic"].default_value = 0.9
b.inputs["Roughness"].default_value = 0.25
o.data.materials.append(mat)
n = max(len(TEXT), 4)
cam_d = 3.2 + n * 0.55
bpy.ops.object.camera_add(location=(0, -cam_d, cam_d * 0.35), rotation=(1.25, 0, 0))
bpy.context.scene.camera = bpy.context.object
bpy.ops.object.light_add(type="SUN", location=(3, -4, 6))
bpy.context.object.data.energy = 4
bpy.ops.object.light_add(type="AREA", location=(-3, -3, 3))
bpy.context.object.data.energy = 300
w = bpy.data.worlds.new("w")
bpy.context.scene.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.05, 0.08, 1)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 32
sc.render.resolution_x, sc.render.resolution_y = 1280, 720
sc.render.filepath = {json.dumps(str(png))}
bpy.ops.render.render(write_still=True)
bpy.ops.export_scene.gltf(filepath={json.dumps(str(glb))}, export_format="GLB")
'''


def make_3d(text: str) -> None:
    PICS.mkdir(parents=True, exist_ok=True)
    stem = PICS / f"3d_{_stamp()}"
    py = stem.with_suffix(".py")
    py.write_text(blender_script(text, stem.with_suffix(".png"), stem.with_suffix(".glb")), encoding="utf-8")
    p = subprocess.run([str(BLENDER), "-b", "--python", str(py)], capture_output=True, text=True, timeout=900)
    py.unlink(missing_ok=True)
    if not stem.with_suffix(".png").exists():
        raise RuntimeError("Blender не нарисовал: " + (p.stderr or p.stdout)[-150:])
    _log("media_3d", out=str(stem))
    _say(f"3D-надпись готова: {stem}.png и .glb")


# ---------- 773/910/840: Blender по описанию (круг 3) ----------
# Мозг отдаёт только JSON-описание сцены; скрипт bpy собирает наш шаблон: примитивы, положение, материал, камера, свет, рендер.
PRIMS = {"cube": "bpy.ops.mesh.primitive_cube_add(size=1, location=loc)", "sphere": "bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=loc)",
         "cylinder": "bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, location=loc)", "cone": "bpy.ops.mesh.primitive_cone_add(radius1=0.5, depth=1, location=loc)",
         "plane": "bpy.ops.mesh.primitive_plane_add(size=1, location=loc)", "torus": "bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.18, location=loc)",
         "monkey": "bpy.ops.mesh.primitive_monkey_add(size=1, location=loc)"}
RU_PRIM = [("куб", "cube"), ("шар", "sphere"), ("сфер", "sphere"), ("цилиндр", "cylinder"), ("конус", "cone"), ("пирамид", "cone"), ("плоскост", "plane"),
           ("пол", "plane"), ("стол", "plane"), ("тор", "torus"), ("бублик", "torus"), ("пончик", "torus"), ("обезьян", "monkey")]
RU_COLOR = [("красн", "#d62828"), ("син", "#1d4ed8"), ("голуб", "#38bdf8"), ("зел", "#16a34a"), ("жёлт", "#facc15"), ("желт", "#facc15"),
            ("оранж", "#f97316"), ("фиолет", "#7c3aed"), ("розов", "#ec4899"), ("бел", "#f5f5f5"), ("чёрн", "#111111"), ("черн", "#111111"),
            ("золот", "#ffb81f"), ("серебр", "#c0c0c0"), ("сер", "#808080")]
SCENE_SYS = ("Ты описываешь 3D-сцену для Blender. Ответь только JSON: {\"objects\":[{\"type\":\"cube|sphere|cylinder|cone|plane|torus|monkey\","
             "\"loc\":[x,y,z],\"scale\":[sx,sy,sz],\"rot\":[градусы x,y,z],\"color\":\"#rrggbb\",\"metal\":0..1,\"rough\":0..1}],"
             "\"background\":\"#rrggbb\"}. Не больше 12 объектов, размеры в метрах (объект 1x1x1 по умолчанию), z — вверх, пол на z=0. "
             "Собирай сложное из примитивов (стол = плоскость-столешница + 4 цилиндра-ножки).")
SCENE_LLM = None   # подмена мозга в тестах: (system, user) -> str


def _fl(v, lo, hi, d=0.0) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return d


def _vec(v, d, lo=-50, hi=50) -> list[float]:
    try:
        return [_fl(v[i], lo, hi, d[i]) for i in range(3)]
    except (TypeError, IndexError, KeyError):
        return list(d)


def clean_scene(spec: dict) -> dict:
    """Белый список: только известные примитивы, числа в границах, цвет #rrggbb."""
    objs = []
    for o in (spec.get("objects") or [])[:12]:
        if not isinstance(o, dict) or o.get("type") not in PRIMS:
            continue
        c = str(o.get("color", "#cccccc"))
        objs.append({"type": o["type"], "loc": _vec(o.get("loc"), (0, 0, 0)), "scale": _vec(o.get("scale"), (1, 1, 1), 0.01, 50),
                     "rot": _vec(o.get("rot"), (0, 0, 0), -360, 360), "color": c if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else "#cccccc",
                     "metal": _fl(o.get("metal"), 0, 1, 0.0), "rough": _fl(o.get("rough"), 0, 1, 0.5)})
    bg = str(spec.get("background", "#1a1a24"))
    return {"objects": objs, "background": bg if re.fullmatch(r"#[0-9a-fA-F]{6}", bg) else "#1a1a24"}


def keyword_scene(desc: str) -> dict:
    low = desc.lower()
    found = []
    for rx, kind in RU_PRIM:
        i = low.find(rx)
        if i >= 0 and kind not in [k for _, k, _ in found]:
            found.append((i, kind, rx))
    found.sort()
    objs = []
    for n, (i, kind, _) in enumerate(found[:8]):
        prev = max([j for j, _, _ in found if j < i] or [-1]) + 1
        seg = low[prev:i + 6]
        hits = [(seg.rfind(k), c) for k, c in RU_COLOR if k in seg]
        col = max(hits)[1] if hits else "#cccccc"
        sc = (4, 4, 1) if kind == "plane" else (1, 1, 1)
        z = -0.5 if kind == "plane" else 0.5
        objs.append({"type": kind, "loc": [n * 1.6 - (len(found) - 1) * 0.8, 0, z], "scale": sc, "color": col,
                     "metal": 0.9 if col in ("#ffb81f", "#c0c0c0") else 0.0})
    return {"objects": objs, "background": "#1a1a24"}


def scene_from_text(desc: str) -> dict:
    try:
        import open_brain
        import llm_pool
        fn = SCENE_LLM or (lambda s, u: open_brain.chat("coder", [{"role": "system", "content": s}, {"role": "user", "content": u}], max_tokens=1500)[0])
        sc = clean_scene(llm_pool.parse_json(fn(SCENE_SYS, desc)) or {})
        if sc["objects"]:
            return sc
    except Exception:  # noqa: BLE001
        pass
    return clean_scene(keyword_scene(desc))


def scene_script(sc: dict, out_png: Path, glb: Path | None = None, drawing: bool = False) -> str:
    spec = json.dumps(sc, ensure_ascii=False)
    return f"""import bpy, math, mathutils, json
S = json.loads({json.dumps(spec)})
DRAW = {drawing!r}
bpy.ops.wm.read_factory_settings(use_empty=True)
def rgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4)) + (1,)
lo = [1e9] * 3; hi = [-1e9] * 3
for o in S['objects']:
    loc = tuple(o['loc'])
    {(chr(10) + '    ').join(f'if o["type"] == "{k}": {c}' for k, c in PRIMS.items())}
    ob = bpy.context.object
    ob.scale = tuple(o['scale']); ob.rotation_euler = tuple(math.radians(a) for a in o['rot'])
    m = bpy.data.materials.new('m'); m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (1, 1, 1, 1) if DRAW else rgb(o['color'])
    b.inputs['Metallic'].default_value = 0 if DRAW else o['metal']; b.inputs['Roughness'].default_value = o['rough']
    ob.data.materials.append(m)
    for i in range(3):
        r = max(o['scale']) * 0.9
        lo[i] = min(lo[i], o['loc'][i] - r); hi[i] = max(hi[i], o['loc'][i] + r)
c = [(lo[i] + hi[i]) / 2 for i in range(3)] if S['objects'] else [0, 0, 0]
size = max((hi[i] - lo[i]) for i in range(3)) if S['objects'] else 2
sc = bpy.context.scene
tgt = bpy.data.objects.new('t', None); sc.collection.objects.link(tgt); tgt.location = c
def cam(loc, ortho=False):
    d = bpy.data.cameras.new('c'); o = bpy.data.objects.new('c', d); sc.collection.objects.link(o)
    o.location = loc
    if ortho: d.type = 'ORTHO'; d.ortho_scale = size * 1.3
    t = o.constraints.new('TRACK_TO'); t.target = tgt; t.track_axis = 'TRACK_NEGATIVE_Z'; t.up_axis = 'UP_Y'
    return o
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1) if DRAW else rgb(S['background'])
sc.render.engine = 'CYCLES'; sc.cycles.samples = {4 if drawing else 32}
sc.render.resolution_x, sc.render.resolution_y = (900, 900) if DRAW else (1280, 720)
if DRAW:
    sc.cycles.use_denoising = False
    sc.render.use_freestyle = True; sc.render.line_thickness = 1.6
    vl = bpy.context.view_layer; vl.use_freestyle = True
    sc.view_settings.view_transform = 'Standard'
    if not vl.freestyle_settings.linesets: vl.freestyle_settings.linesets.new('L')
    ls = vl.freestyle_settings.linesets[0]
    ls.select_silhouette = True; ls.select_border = True; ls.select_crease = True; ls.select_by_visibility = True
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.new('ls')
    ls.linestyle.color = (0, 0, 0); ls.linestyle.thickness = 2.0
    try:
        bpy.ops.preferences.addon_enable(module='render_freestyle_svg'); sc.svg_export.use_svg_export = True
    except Exception: pass
    for name, off in (('front', (0, -size * 4, 0)), ('top', (0, 0.001, size * 4)), ('side', (size * 4, 0, 0))):
        sc.camera = cam((c[0] + off[0], c[1] + off[1], c[2] + off[2]), True)
        sc.render.filepath = {json.dumps(str(out_png.with_suffix('')))} + '_' + name
        bpy.ops.render.render(write_still=True)
else:
    sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 4; so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.location = (3, -4, 6)
    ar = bpy.data.lights.new('a', 'AREA'); ar.energy = 300; ao = bpy.data.objects.new('a', ar); sc.collection.objects.link(ao); ao.location = (-3, -3, 3)
    sc.camera = cam((c[0] + size * 1.6, c[1] - size * 2.2, c[2] + size * 1.1))
    sc.render.filepath = {json.dumps(str(out_png))}
    bpy.ops.render.render(write_still=True)
    {'bpy.ops.export_scene.gltf(filepath=' + json.dumps(str(glb)) + ', export_format="GLB")' if glb else 'pass'}
"""


def run_blender(script: str, expect: Path, timeout: int = 420) -> None:
    py = expect.with_suffix(".bpy.py")
    py.write_text(script, encoding="utf-8")
    try:
        p = subprocess.run([str(BLENDER), "-b", "--python", str(py)], capture_output=True, text=True, timeout=timeout)
    finally:
        py.unlink(missing_ok=True)
    if not expect.exists():
        raise RuntimeError("Blender не нарисовал: " + (p.stderr or p.stdout)[-200:])


def make_scene(desc: str) -> None:
    PICS.mkdir(parents=True, exist_ok=True)
    stem = PICS / f"scene_{_stamp()}"
    sc = scene_from_text(desc)
    if not sc["objects"]:
        _say("Не поняла, какие предметы нужны. Назовите, например: красный куб и золотой шар.")
        return
    run_blender(scene_script(sc, stem.with_suffix(".png"), stem.with_suffix(".glb")), stem.with_suffix(".png"))
    _log("media_scene", out=str(stem), n=len(sc["objects"]))
    _say(f"Сцена готова: {stem}.png и .glb, предметов {len(sc['objects'])}")


def make_drawing(desc: str) -> None:
    PICS.mkdir(parents=True, exist_ok=True)
    stem = PICS / f"drawing_{_stamp()}"
    sc = scene_from_text(desc)
    if not sc["objects"]:
        _say("Не поняла, что чертить. Назовите предметы, например: куб и цилиндр.")
        return
    views = [stem.parent / f"{stem.name}_{v}.png" for v in ("front", "top", "side")]
    run_blender(scene_script(sc, stem.with_suffix(".png"), None, True), views[0])
    from PIL import Image, ImageDraw
    ims = [Image.open(v).convert("RGB") for v in views if v.exists()]
    w = sum(i.width for i in ims)
    sheet = Image.new("RGB", (w, ims[0].height + 40), "white")
    d = ImageDraw.Draw(sheet)
    x = 0
    for i, name in zip(ims, ("спереди", "сверху", "сбоку")):
        sheet.paste(i, (x, 40))
        d.text((x + 12, 12), name, fill="black")
        x += i.width
    out = stem.with_suffix(".png")
    sheet.save(out)
    for v in views:
        v.unlink(missing_ok=True)
    svgs = list(PICS.glob(f"{stem.name}*.svg"))
    _log("media_drawing", out=str(out))
    _say(f"Чертёж в трёх видах готов: {out}" + (f", векторный: {svgs[0]}" if svgs else ""))


# ---------- 213: музыка и звук ----------
REMIX = {
    "быстрее": "atempo=1.25",
    "медленнее": "atempo=0.8",
    "с басом": "bass=g=10:f=110:w=0.6",
    "с эхом": "aecho=0.8:0.88:60:0.4",
}


def remix_cmd(src: Path, how: str, out: Path) -> list[str]:
    af = REMIX[how]
    return [_ff(), "-v", "error", "-y", "-i", str(src), "-af", af, "-c:a", "libmp3lame", "-q:a", "2", str(out)]


SFX = {
    "вжух": "anoisesrc=c=pink:a=0.6:d=0.5:r=44100",
    "бум": "aevalsrc='0.9*sin(2*PI*(55-25*t)*t)*exp(-6*t)':s=44100:d=0.7",
    "сирена": "aevalsrc='0.5*sin(2*PI*(600+400*sin(2*PI*1.5*t))*t)':s=44100:d=2",
    "свип": "aevalsrc='0.5*sin(2*PI*(200+1200*t)*t)':s=44100:d=1",
    "пик": "sine=f=1000:d=0.25",
    "шум": "anoisesrc=c=white:a=0.4:d=1",
}


def sfx_cmd(name: str, out: Path) -> list[str]:
    af = {"вжух": "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.25,afade=t=out:st=0.3:d=0.2", "бум": "lowpass=f=300,volume=1.2"}.get(name, "volume=0.8")
    return [_ff(), "-v", "error", "-y", "-f", "lavfi", "-i", SFX[name], "-af", af, "-ar", "44100", str(out)]


def has_demucs() -> list[str] | None:
    if shutil.which("demucs"):
        return ["demucs"]
    v = ROOT / "venv/bin/demucs"
    if v.exists():
        return [str(v)]
    import importlib.util
    if importlib.util.find_spec("demucs"):
        return [sys.executable, "-m", "demucs"]
    sep = HOME / "Altron-code" / "uz-dub" / "sepvenv"   # 21.12 hunt-a HA15: demucs уже стоит в venv узбекского дубляжа (uz_dub)
    if (sep / "bin" / "python").exists() and list((sep / "lib").glob("python*/site-packages/demucs")):
        return [str(sep / "bin" / "python"), "-m", "demucs"]
    return None


def split_song(f: Path, cmd: list[str]) -> None:
    out = MUSIC / "stems"
    out.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(cmd + ["-o", str(out), str(f)], capture_output=True, text=True, timeout=3600)
    if p.returncode:
        raise RuntimeError(p.stderr[-150:])
    _say(f"Дорожки готовы: {out}")


def remix(f: Path, how: str) -> None:
    MUSIC.mkdir(parents=True, exist_ok=True)
    out = MUSIC / f"{f.stem}_{how.replace(' ', '_')}.mp3"
    p = subprocess.run(remix_cmd(f, how, out), capture_output=True, text=True, timeout=900)
    if p.returncode:
        raise RuntimeError(p.stderr[-150:])
    _say(f"Ремикс готов: {out}")


def sfx(name: str) -> None:
    MUSIC.mkdir(parents=True, exist_ok=True)
    out = MUSIC / f"sfx_{name}.wav"
    subprocess.run(sfx_cmd(name, out), capture_output=True, timeout=60)
    if out.exists():
        subprocess.Popen(["afplay", str(out)])


# ---------- команды ----------
def _file(s: str) -> Path:
    return Path(s.strip().strip("<>\"'«»")).expanduser()


# 21.12 hunt-a HA16: «смоделируй ситуацию/разговор/прогноз» — это «просимулируй», не 3D (раньше уходило в Blender)
NOT3D = re.compile(r"^смоделируй\s+(?:мне\s+|пожалуйста\s+)?(?:\w+\s+)?(?:ситуац|сценари|разговор|диалог|переговор|собеседован|рын[оке]|продаж|"
                   r"прогноз|эконом|бизнес|процесс|поведени|реакци|спор|встреч|звон|интервью|клиент|ответ|стратеги|"
                   r"конфликт|судебн|экзамен|риск|бюджет|финанс|доход|расход|рост|спрос|цен)", re.I)


def command(text: str, state: dict) -> str | None:
    t = re.sub(r"^(альтрон|altron)[,.\s]+", "", (text or "").strip(), flags=re.I).strip()
    low = t.lower()
    test = _SELFTEST()
    if m := re.match(r"^сделай видео из (?:файла |ссылки |документа )?(.+)$", t, re.I):
        src = m.group(1).strip()
        if not re.match(r"https?://", src) and not _file(src).exists():
            return f"Не нашёл файл {src}. Назови полный путь."
        if not test:
            _bg(make_video, src)
        return "Берусь за видео. Это долго, скажу, когда будет готово."
    if re.match(r"^стили картинок", low):
        return "Стили: " + ", ".join(styles()) + ". Скажи: нарисуй в стиле неон кота."
    if m := re.match(r"^сделай 3d[- ]надпись\s+(.+)$", t, re.I):
        if not BLENDER.exists():
            return "Blender не найден в ~/.local/bin/blender."
        if not test:
            _bg(make_3d, m.group(1).strip().strip("«»\""))
        return "Рисую 3D-надпись, минуту."
    if m := re.match(r"^(?:сделай|построй|смоделируй|создай)\s+(?:в блендере|3d[- ]?модель|3д[- ]?модель|3d сцену|сцену в блендере)\s*[:\-—]?\s*(.+)$", t, re.I) or \
            (re.match(r"^(?:смоделируй|собери в блендере)\s+(.+)$", t, re.I) if not NOT3D.match(t) else None):
        if not BLENDER.exists():
            return "Blender не найден в ~/.local/bin/blender."
        if not test:
            _bg(make_scene, m.group(1).strip())
        return "Собираю сцену в Blender, пара минут."
    if m := re.match(r"^(?:сделай|построй|начерти)\s+(?:2d[- ]?|2д[- ]?)?черт[её]ж\w*\s+(?:из 3d\s+|из модели\s+)?(?:для\s+)?(.+)$", t, re.I):
        if not BLENDER.exists():
            return "Blender не найден в ~/.local/bin/blender."
        if not test:
            _bg(make_drawing, m.group(1).strip())
        return "Строю чертёж: три вида линиями, минуту-две."
    if m := re.match(r"^нарисуй(?:те)?\s+(.+)$", t, re.I):
        desc, st = parse_draw(m.group(1))
        if not (ROOT / "config/openai.key").exists():
            return "Нужен ключ OpenAI: положи его в config/openai.key (одной строкой)."
        if not test:
            _bg(draw_image, desc, st)
        return "Рисую, это платно, около цента."
    if m := re.match(r"^разложи (?:песню )?на дорожки\s+(.+)$", t, re.I):
        f = _file(m.group(1))
        cmd = has_demucs()
        if not cmd:
            # 21.12 hunt-a HA15: раньше «скажите «да, ставь» — поставлю», но такой команды нет — обещание было ложным
            return "нужна установка: venv/bin/pip install demucs (около 1 ГБ с моделью). Сама пока не ставлю — после установки повторите фразу."
        if not f.exists():
            return f"Не нашёл файл {f}."
        if not test:
            _bg(split_song, f, cmd)
        return "Раскладываю на дорожки, это несколько минут."
    if m := re.match(r"^сделай ремикс\s+(.+?)\s+(быстрее|медленнее|с басом|с эхом)$", t, re.I):
        f = _file(m.group(1))
        if not f.exists():
            return f"Не нашёл файл {f}."
        if not test:
            _bg(remix, f, m.group(2).lower())
        return "Делаю ремикс."
    if m := re.match(r"^звук\s+(\S+)$", low):
        name = m.group(1)
        if name not in SFX:
            return "Звуки: " + ", ".join(SFX) + "."
        if not test:
            _bg(sfx, name)
        return "Звук."
    return None


def selftest() -> bool:
    os.environ["ALTRON_SELFTEST"] = "1"
    ok = True
    ok &= {"неон", "акварель", "аниме", "реализм"} <= set(styles())
    ok &= parse_draw("в стиле неон кот")[1] != ""
    bs = blender_script("Привет", Path("/tmp/a.png"), Path("/tmp/a.glb"))
    ok &= "extrude" in bs and "Привет" in bs
    compile(bs, "b", "exec")
    ok &= "atempo=1.25" in " ".join(remix_cmd(Path("a.mp3"), "быстрее", Path("b.mp3")))
    ok &= "lavfi" in sfx_cmd("бум", Path("x.wav"))
    ok &= command("привет как дела", {}) is None
    ok &= command("стили картинок", {}).startswith("Стили")
    ok &= command("звук бум", {}) == "Звук."
    ok &= (command("сделай видео из /нет/такого.pdf", {}) or "").startswith("Не нашёл")
    ok &= (command("нарисуй в стиле неон кота", {}) or "") != ""
    ok &= command("сделай ремикс /нет.mp3 быстрее", {}).startswith("Не нашёл")
    # круг 3: сцена Blender
    sc = clean_scene({"objects": [{"type": "cube", "loc": [1, 2, 3], "color": "#ff0000"}, {"type": "evil", "loc": [0, 0, 0]}, {"type": "sphere", "scale": [999, 1, 1]}]})
    ok &= len(sc["objects"]) == 2 and sc["objects"][1]["scale"][0] == 50
    ks = keyword_scene("красный куб и золотой шар на столе")
    ok &= {o["type"] for o in ks["objects"]} >= {"cube", "sphere"} and ks["objects"][0]["color"] == "#d62828" and ks["objects"][1]["color"] == "#ffb81f"
    for dr in (False, True):
        compile(scene_script(sc, Path("/tmp/s.png"), Path("/tmp/s.glb") if not dr else None, dr), "s", "exec")
    ok &= (command("сделай в блендере красный куб", {}) or "").startswith(("Собираю", "Blender не найден"))
    ok &= (command("сделай чертёж куба", {}) or "").startswith(("Строю", "Blender не найден"))
    ok &= "нужна установка" in (command("разложи на дорожки /x.mp3", {}) or "нужна установка") or has_demucs() is not None
    return bool(ok)
