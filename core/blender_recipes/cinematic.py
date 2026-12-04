"""Кино-3D для истории: 3D-модель героя (glb) + свет + камера по сценам + крупные цифры/заголовки → mp4 без звука."""
import json, math, os, shutil, subprocess, tempfile
import bpy
from mathutils import Vector

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
D = A.get("data") or {}
OUT = A["out"]
FPS = int(A.get("fps", D.get("fps", 30)))
W, H = int(A.get("width", 1080)), int(A.get("height", 1920))
PCT = int(A.get("percent", 100))
T = float(D.get("T") or 10)
N = max(1, int(round(T * FPS)))
SCENES = D.get("scenes") or [{"s": 0, "e": T, "type": "title", "title": D.get("header", "")}]
SUBJ = D.get("subject") or {}
FONT = "/System/Library/Fonts/Supplemental/Impact.ttf"
FONT2 = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
FF = next((p for p in [os.path.expanduser("~/.local/bin/ffmpeg"), shutil.which("ffmpeg") or ""] if p and os.path.exists(p)), "ffmpeg")
LOOK = {"deep": ((0.004, 0.02, 0.04), (0.3, 0.6, 1.0)), "desert": ((0.05, 0.03, 0.015), (1.0, 0.7, 0.4))}.get(
    D.get("look", ""), ((0.012, 0.013, 0.016), (1.0, 0.85, 0.7)))
ACCENT = (1.0, 0.62, 0.12, 1)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, PCT
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, N
try:
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Punchy"
except Exception:
    pass
try:
    sc.eevee.use_bloom = True
except Exception:
    pass
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = LOOK[0] + (1,)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0


def mat(name, col, metal=0.0, rough=0.5, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = col
    b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = col; b.inputs["Emission Strength"].default_value = emit
    return m


# ── герой: glb-модель или запасная форма ──
hero = []
glb = (SUBJ.get("glb") or "").replace("file://", "")
if glb and os.path.exists(glb):
    try:
        bpy.ops.import_scene.gltf(filepath=glb)
        hero = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    except Exception as e:
        print("glb import failed", e)
if not hero:
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.6, depth=8, rotation=(0, math.radians(90), 0))
    o = bpy.context.object; o.data.materials.append(mat("hull", (0.18, 0.19, 0.2, 1), 0.7, 0.35))
    bpy.ops.object.shade_smooth(); hero = [o]
root = bpy.data.objects.new("hero", None); sc.collection.objects.link(root)
lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
for o in hero:
    for c in o.bound_box:
        v = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, v)); hi = Vector(map(max, hi, v))
size = max((hi - lo).length, 1e-3)
k = 8.0 / size
for o in [x for x in bpy.context.scene.objects if x.parent is None and x is not root and x.type in ("MESH", "EMPTY")]:
    o.parent = root
root.scale = (k, k, k)
root.location = -((lo + hi) / 2) * k + Vector((0, 0, 1.5))
rot0 = math.radians(float(SUBJ.get("glb_rot") or 0))
root.rotation_euler = (0, 0, rot0)

bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 1.5 + (lo.z - (lo + hi).z / 2) * k - 0.02))
bpy.context.object.data.materials.append(mat("floor", LOOK[0] + (1,), 0.0, 0.5))

for loc, en, col in [((7, -6, 12), 3000, LOOK[1]), ((-8, 3, 9), 1000, (0.55, 0.7, 1.0)), ((0, 9, 8), 2200, (1, 1, 1))]:
    L = bpy.data.lights.new("l", "AREA"); L.energy = en; L.color = col; L.size = 6
    o = bpy.data.objects.new("l", L); o.location = loc; sc.collection.objects.link(o)
    o.constraints.new("TRACK_TO").target = root

# ── камера: на каждую сцену свой ракурс и медленный проезд ──
VIEWS = {"hero": (-35, 8.5, 0.8), "side": (-90, 7.5, 0.4), "stern": (150, 8, 0.6), "low": (-25, 7.5, -0.4),
         "front": (-5, 8, 0.4), "top": (-60, 7, 3.0)}
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 30
cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = 2.8
tgt = bpy.data.objects.new("tgt", None); tgt.location = (0, 0, 1.5); sc.collection.objects.link(tgt)
cam.constraints.new("TRACK_TO").target = tgt
cam.data.dof.focus_object = tgt
for i, s in enumerate(SCENES):
    f0, f1 = 1 + int(s["s"] * FPS), max(2 + int(s["s"] * FPS), int(s["e"] * FPS))
    a, r, hz = VIEWS.get(s.get("view", ""), VIEWS["hero"] if i % 2 == 0 else VIEWS["side"])
    for fr, da, dr in [(f0, -8, 1.12), (f1, 8, 0.92)]:
        ang = math.radians(a + da)
        cam.location = (r * dr * math.sin(ang), -r * dr * math.cos(ang), 1.5 + hz + 1.2)
        cam.keyframe_insert("location", frame=fr)


# ── надписи (в кадре камеры, верхняя треть) ──
def text(body, y, size, col, emit, f0, f1, font=FONT):
    bpy.ops.object.text_add()
    t = bpy.context.object; t.data.body = str(body)[:48]
    t.data.align_x = "CENTER"; t.data.align_y = "CENTER"; t.data.size = size; t.data.extrude = 0.005
    if os.path.exists(font):
        t.data.font = bpy.data.fonts.load(font, check_existing=True)
    t.data.materials.append(mat("tx", col, 0, 0.4, emit))
    t.parent = cam; t.location = (0, y, -3.0)
    for fr, s in [(f0 - 1, 0.0), (f0, 0.0), (f0 + 5, 1.08), (f0 + 8, 1.0), (f1 - 4, 1.0), (f1, 0.0)]:
        t.scale = (s, s, s); t.keyframe_insert("scale", frame=max(1, fr))
    return t


for s in SCENES:
    f0, f1 = 1 + int(s["s"] * FPS), int(s["e"] * FPS)
    top = s.get("tag") or s.get("kicker") or ""
    if s.get("type") == "number" and s.get("value"):
        text(str(s["value"]).upper(), 0.95, 0.55, ACCENT, 1.2, f0, f1)
        text((s.get("label") or "").upper(), 0.62, 0.13, (1, 1, 1, 1), 1.5, f0 + 3, f1, FONT2)
    elif s.get("title"):
        text(str(s["title"]).replace("*", "").upper(), 0.9, 0.24, (1, 1, 1, 1), 1.6, f0, f1)
    if top:
        text(top.upper(), 1.25, 0.09, ACCENT, 1.2, f0 + 2, f1, FONT2)
if D.get("header"):
    hd = text(D["header"].upper(), -1.55, 0.055, (0.85, 0.85, 0.85, 1), 0.8, 1, N, FONT2)

tmp = tempfile.mkdtemp(prefix="altron_cine_")
sc.render.filepath = os.path.join(tmp, "f_")
sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 92
if A.get("frames"):
    sc.frame_end = min(N, int(A["frames"]))
bpy.ops.render.render(animation=True)
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
subprocess.run([FF, "-v", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f_%04d.jpg"),
                "-vf", f"scale={W}:{H}:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", OUT], check=True)
shutil.rmtree(tmp, ignore_errors=True)
print("ALTRON_OUT", OUT)
