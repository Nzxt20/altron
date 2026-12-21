"""«Как работает» бетонобойная бомба (GBU-57 и т.п.), Blender EEVEE, 06.12.
Blender -b --factory-startup --python howto_bomb.py   env ALTRON_ARGS = {"out": папка кадров, "cuts": [начала 8 сцен + конец],
  "w": 540, "h": 960, "assets": .../assets/, "only": [f0, f1] (необяз.)}
Сюжет по сценам (как в VIDEO_GUIDE «Как работает»): удар-хук → падение в небе → сверхзвук сквозь облака → «промах нарочно»
(каверна под бункером) → разрез: пробитие грунта/скалы → взрывател считает перекрытия → взрыв в бункере → кратер и дым.
Пишет EVENTS {...} (времена пересечения перекрытий) для подписей.
"""
import json
import math
import os
import random

import bpy
from mathutils import Vector

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
OUT = A["out"]
C = A["cuts"]
FPS = 30
N = int(math.ceil(C[-1] * FPS))
AS = A.get("assets") or "<папка Альтрона>/assets/"
random.seed(7)
X0 = 400.0   # площадка B (глубокий бункер); площадка A — у нуля

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y = A.get("w", 540), A.get("h", 960)
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 0, N - 1
if A.get("only"):
    sc.frame_start, sc.frame_end = A["only"]
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = os.path.join(OUT, "f_")
try:
    sc.eevee.taa_render_samples = A.get("samples", 12)
    sc.eevee.use_shadows = True
    sc.eevee.volumetric_end = 600
except Exception:  # noqa: BLE001
    pass
try:
    sc.render.use_motion_blur = bool(A.get("mblur", False))
    sc.render.motion_blur_shutter = 0.5
except Exception:  # noqa: BLE001
    pass
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
except Exception:  # noqa: BLE001
    pass

# ---------- небо ----------
w = bpy.data.worlds.new("W")
sc.world = w
w.use_nodes = True
wn = w.node_tree.nodes
env = wn.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(AS + "hdri/kloofendal_48d_puresky_2k.hdr")
wn["Background"].inputs["Strength"].default_value = 0.9
w.node_tree.links.new(env.outputs["Color"], wn["Background"].inputs["Color"])
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 4.5
sun.data.angle = math.radians(1.5)
sun.rotation_euler = (math.radians(52), 0, math.radians(-28))   # свет спереди-слева на срез
sc.collection.objects.link(sun)


# ---------- материалы ----------
def _bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def mat(name, col, rough=0.8, metal=0.0, noise=0.0, nscale=0.6, emit=None, es=0.0, bump=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, b = m.node_tree, _bsdf(m)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Base Color"].default_value = (*col, 1)
    if noise or bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = nscale
        nz.inputs["Detail"].default_value = 8
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        if noise:
            cr = nt.nodes.new("ShaderNodeValToRGB")
            cr.color_ramp.elements[0].color = (*[c * (1 - noise) for c in col], 1)
            cr.color_ramp.elements[1].color = (*[min(1, c * (1 + noise)) for c in col], 1)
            nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
            nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
        if bump:
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Strength"].default_value = bump
            nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = es
    return m


def img_mat(name, path, tile, tint, path2=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, b = m.node_tree, _bsdf(m)
    b.inputs["Roughness"].default_value = 0.95
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / tile, 1 / tile, 1 / tile)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    t1 = nt.nodes.new("ShaderNodeTexImage")
    t1.image = bpy.data.images.load(path)
    t1.projection = "BOX"
    nt.links.new(mp.outputs["Vector"], t1.inputs["Vector"])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1
    nt.links.new(t1.outputs["Color"], mul.inputs[6])
    mul.inputs[7].default_value = (*tint, 1)
    out = mul.outputs[2]
    if path2:   # крупные пятна земли/подстилки — не однотонный газон
        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.image = bpy.data.images.load(path2)
        t2.projection = "BOX"
        nt.links.new(mp.outputs["Vector"], t2.inputs["Vector"])
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.004
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.5, 0.62
        nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        nt.links.new(cr.outputs["Color"], mx.inputs["Factor"])
        nt.links.new(out, mx.inputs[6])
        nt.links.new(t2.outputs["Color"], mx.inputs[7])
        out = mx.outputs[2]
    nt.links.new(out, b.inputs["Base Color"])
    return m


def cloud_mat():
    m = bpy.data.materials.new("cloud")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.0016
    nz.inputs["Detail"].default_value = 10
    nz.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.52, 0.7
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    pb = nt.nodes.new("ShaderNodeBsdfPrincipled")
    pb.inputs["Base Color"].default_value = (0.95, 0.96, 1.0, 1)
    pb.inputs["Roughness"].default_value = 1
    pb.inputs["Emission Color"].default_value = (0.9, 0.92, 1.0, 1)
    pb.inputs["Emission Strength"].default_value = 0.35
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cr.outputs["Color"], mx.inputs["Fac"])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(pb.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    try:
        m.surface_render_method = "DITHERED"
    except Exception:  # noqa: BLE001
        pass
    return m


def vol_mat(name, col, dens, emit=None, es=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (*col, 1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.38, 0.62
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
    # шар: плотность падает к краю (сфера-градиент)
    gr = nt.nodes.new("ShaderNodeTexGradient")
    gr.gradient_type = "SPHERICAL"
    nt.links.new(tc.outputs["Object"], gr.inputs["Vector"])
    mu = nt.nodes.new("ShaderNodeMath")
    mu.operation = "MULTIPLY"
    nt.links.new(cr.outputs["Color"], mu.inputs[0])
    nt.links.new(gr.outputs["Fac"], mu.inputs[1])
    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    m2.inputs[1].default_value = dens
    nt.links.new(mu.outputs[0], m2.inputs[0])
    nt.links.new(m2.outputs[0], pv.inputs["Density"])
    if emit:
        pv.inputs["Emission Color"].default_value = (*emit, 1)
        pv.inputs["Emission Strength"].default_value = es
        nt.links.new(mu.outputs[0], pv.inputs["Temperature"])  # no-op для EEVEE, просто связь
    nt.links.new(pv.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m, pv, m2


M_SOIL = mat("soil", (0.13, 0.085, 0.05), 0.95, noise=0.35, nscale=1.4, bump=0.3)
M_ROCK = mat("rock", (0.11, 0.09, 0.075), 0.85, noise=0.55, nscale=0.35, bump=0.5)
M_DEEP = mat("deep", (0.09, 0.085, 0.085), 0.85, noise=0.55, nscale=0.25, bump=0.5)
M_CONC = mat("conc", (0.2, 0.19, 0.18), 0.9, noise=0.2, nscale=2.0, bump=0.2)
M_ROOM = mat("room", (0.12, 0.12, 0.13), 0.9, noise=0.2, nscale=1.0)
M_HOLE = mat("hole", (0.03, 0.025, 0.02), 1.0)
M_BOMB = mat("bomb", (0.2, 0.22, 0.2), 0.42, metal=0.75, noise=0.12, nscale=3.0, bump=0.05)
M_BAND = mat("band", (0.85, 0.65, 0.1), 0.5, metal=0.3)
M_FIN = mat("fin", (0.16, 0.17, 0.16), 0.5, metal=0.7)
M_TXT = mat("txt", (1, 1, 1), 1, emit=(1, 1, 1), es=2.5)
M_ARW = mat("arw", (1, 0.75, 0.1), 0.6, emit=(1, 0.7, 0.05), es=4.0)
M_LAMP = mat("lamp", (1, 0.9, 0.7), 0.6, emit=(1, 0.85, 0.6), es=6.0)
M_GRASS = img_mat("grass", AS + "polyhaven/leafy_grass.jpg", 5.0, (0.45, 0.7, 0.35), AS + "polyhaven/forest_ground_04.jpg")
M_FIRE, FIRE_PV, _ = vol_mat("fire", (1, 0.4, 0.1), 40.0, emit=(1, 0.32, 0.05), es=6.0)
M_DUST, _, DUST_D = vol_mat("dust", (0.42, 0.36, 0.28), 6.0)
M_SMOKE, _, _ = vol_mat("smoke", (0.12, 0.11, 0.1), 3.0)
M_VAPOR = cloud_mat()


def box(name, x0, x1, y0, y1, z0, z1, m):
    bpy.ops.mesh.primitive_cube_add(location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.object
    o.name = name
    o.scale = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(m)
    return o


def text(body, x, z, size, y=-0.35, align="LEFT"):
    cu = bpy.data.curves.new("t", "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = 0.02
    cu.align_x = align
    try:
        cu.font = bpy.data.fonts.load(AS + "fonts/Montserrat-Bold.ttf")
    except Exception:  # noqa: BLE001
        pass
    o = bpy.data.objects.new("t_" + body[:8], cu)
    o.location = (x, y, z)
    o.rotation_euler = (math.radians(90), 0, 0)
    o.data.materials.append(M_TXT)
    sc.collection.objects.link(o)
    return o


# ---------- земля: большая равнина (сзади всегда, спереди — только на «наземных» планах) ----------
box("ground_back", -20000, 20000, 0, 20000, -1.05, -0.05, M_GRASS)
GF = box("ground_front", -20000, 20000, -20000, 0, -1.05, -0.05, M_GRASS)


# ---------- разрез грунта (обе площадки) ----------
def site(x, layers, w=90, d=140):
    for nm, z0, z1, m in layers:
        box(nm, x - w, x + w, 0, d, z0, z1, m)
    box("top", x - w, x + w, 0, d, -0.05, 0.0, M_GRASS)


site(0, [("soilA", -6, -0.05, M_SOIL), ("rockA", -60, -6, M_ROCK)])
BUNK_A = box("pen", 8, 32, 0, 40, 0, 13, M_CONC)   # бункер-укрытие на поверхности (площадка A)
site(X0, [("soilB", -6, -0.05, M_SOIL), ("rockB", -30, -6, M_ROCK), ("deepB", -170, -30, M_DEEP)])
SLABS = (-34.0, -40.0, -46.0)
for i, zs in enumerate(SLABS):
    box(f"slab{i}", X0 - 18, X0 + 18, -0.06, 60, zs - 0.8, zs + 0.8, M_CONC)
box("room", X0 - 18, X0 + 18, -0.04, 60, -58, -48, M_ROOM)                     # зал бункера (тёмный)
box("roomfloor", X0 - 18, X0 + 18, -0.07, 60, -58.6, -58, M_CONC)
for i in range(5):
    box(f"lamp{i}", X0 - 14 + i * 7, X0 - 12 + i * 7, 2, 2.3, -49.0, -48.6, M_LAMP)
for i in range(4):   # ящики/стойки в зале — масштаб
    box(f"crate{i}", X0 - 15 + i * 8.5, X0 - 12.5 + i * 8.5, -0.06, 4, -58, -56 + (i % 2), M_CONC)
# подписи слоёв и линейка глубины (стрелки и подписи — VIDEO_GUIDE «Как работает»)
for body, z in (("SOIL", -3.2), ("ROCK", -18), ("CONCRETE x3", -40.4), ("BUNKER", -53.5)):
    text(body, X0 - 84, z - 1.2, 4.2)
box("ruler", X0 - 30.3, X0 - 29.7, -0.4, -0.3, -60, 0, M_TXT)
for zz in range(0, 61, 10):
    box(f"tick{zz}", X0 - 32, X0 - 29.7, -0.4, -0.3, -zz - 0.25, -zz + 0.25, M_TXT)
    if zz:
        text(f"-{zz} m", X0 - 33, -zz - 1.0, 2.6, align="RIGHT")
HOLES = [box(f"hole{i}", X0 - 0.9, X0 + 0.9, -0.12, 1, zs - 0.8, zs + 0.8, M_HOLE) for i, zs in enumerate(SLABS)]

# ---------- облака: два слоя-«палубы» ----------
for zc, sh in ((1500, 0), (1780, 3000)):
    bpy.ops.mesh.primitive_plane_add(size=40000, location=(X0 + sh, sh, zc))
    bpy.context.object.data.materials.append(M_VAPOR)


# ---------- бомба: корпус, оживальный нос, жёлтая полоса, хвост с решётчатыми рулями ----------
def bomb():
    L, R = 6.2, 0.4
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R, depth=L * 0.62, location=(0, 0, 0.2))
    parts.append(bpy.context.object)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=R, location=(0, 0, 0.2 - L * 0.31))
    o = bpy.context.object
    o.scale = (1, 1, 2.6)
    parts.append(o)
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=R, radius2=R * 0.55, depth=L * 0.18, location=(0, 0, 0.2 + L * 0.31 + L * 0.09))
    parts.append(bpy.context.object)
    for p in parts:
        p.data.materials.append(M_BOMB)
        bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R * 1.005, depth=0.18, location=(0, 0, -0.9))
    bd = bpy.context.object
    bd.data.materials.append(M_BAND)
    parts.append(bd)
    for k in range(4):   # 4 руля
        a = k * math.pi / 2 + math.pi / 4
        bpy.ops.mesh.primitive_cube_add(location=(math.cos(a) * 0.62, math.sin(a) * 0.62, 0.2 + L * 0.36))
        f = bpy.context.object
        f.scale = (0.34, 0.025, 0.42)
        f.rotation_euler = (0, 0, a)
        f.data.materials.append(M_FIN)
        parts.append(f)
    for k in range(4):   # стрингеры-швы корпуса
        a = k * math.pi / 2
        bpy.ops.mesh.primitive_cube_add(location=(math.cos(a) * R, math.sin(a) * R, 0.2))
        f = bpy.context.object
        f.scale = (0.03, 0.03, L * 0.3)
        f.rotation_euler = (0, 0, a)
        f.data.materials.append(M_FIN)
        parts.append(f)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = "bomb"
    bpy.ops.object.shade_smooth()
    return o


BOMB = bomb()
bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=3.0, radius2=0.5, depth=5.0, end_fill_type="NOTHING")
VAPOR = bpy.context.object   # конус пара на сверхзвуке (раскрывается назад/вверх)
VAPOR.data.materials.append(M_VAPOR)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.06, depth=1.0)
TRAIL = bpy.context.object   # канал за бомбой в разрезе
TRAIL.scale = (14, 1, 1)
bpy.ops.object.transform_apply(scale=True)
TRAIL.data.materials.append(M_HOLE)
# стрелка: древко + наконечник
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.35, depth=4, location=(0, 0, 2))
ar1 = bpy.context.object
bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=1.0, radius2=0, depth=1.8, location=(0, 0, -0.9), rotation=(math.pi, 0, 0))
ar2 = bpy.context.object
for o in (ar1, ar2):
    o.data.materials.append(M_ARW)
bpy.ops.object.select_all(action="DESELECT")
ar1.select_set(True)
ar2.select_set(True)
bpy.context.view_layer.objects.active = ar1
bpy.ops.object.join()
ARROW = bpy.context.object


def sphere(name, m, sub=4):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=1)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(m)
    o.scale = (0, 0, 0)
    return o


FIRE_A = sphere("fireA", M_FIRE)
CAV_A = sphere("cavA", M_HOLE)
FIRE_B = sphere("fireB", M_FIRE)
DUST = [sphere(f"dust{i}", M_DUST, 3) for i in range(6)]
SMOKE = sphere("smoke", M_SMOKE, 3)
CRATER = sphere("crater", M_HOLE, 3)
FL = bpy.data.objects.new("flash", bpy.data.lights.new("flash", "POINT"))
FL.data.color = (1, 0.6, 0.25)
FL.data.shadow_soft_size = 3
sc.collection.objects.link(FL)
DEB = []
mdeb = mat("deb", (0.35, 0.33, 0.3), 0.9)
for i in range(36):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.data.materials.append(mdeb)
    o.scale = (0, 0, 0)
    DEB.append((o, Vector((random.uniform(-1, 1), random.uniform(-1.2, -0.2), random.uniform(0.3, 1.4))), random.uniform(0.25, 0.7),
                Vector((random.uniform(0, 6), random.uniform(0, 6), random.uniform(0, 6)))))

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_start, cam.data.clip_end = 0.2, 60000
sc.collection.objects.link(cam)
sc.camera = cam


# ---------- сюжет ----------
def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def eout(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 2.2


def lerp(a, b, u):
    return a + (b - a) * u


def V(*a):
    return Vector(a)


CROSS = []   # времена пробития перекрытий (для подписи «счёт этажей»)
S5_0, S5_1 = C[5], C[6]
Z5_0, Z5_1 = -28.0, -53.0


def z5(lt):   # сцена 5: рывками — у каждой плиты бомба «тормозит» (взрыватель слышит удар)
    d = S5_1 - S5_0
    u = lt / d
    base = lerp(Z5_0, Z5_1, u)
    return base + 0.9 * math.sin(u * math.pi * 6) * (1 - u)


for i, zs in enumerate(SLABS):   # найдём моменты, когда нос проходит плиту
    for f in range(int(S5_0 * FPS), int(S5_1 * FPS)):
        if z5(f / FPS - S5_0) - 3.1 < zs:
            CROSS.append(round(f / FPS, 2))
            break

BURSTS = []   # (время, точка, масштаб) — обломки


def state(t):
    """→ dict: bomb (pos, rot, scale), cam (pos, target, lens), прочее."""
    i = max(k for k in range(len(C) - 1) if C[k] <= t) if t < C[-1] else len(C) - 2
    lt, d = t - C[i], C[i + 1] - C[i]
    s = {"i": i, "bpos": V(0, 0, -500), "brot": (0, 0, 0), "bs": 1.0, "front": False, "trail": None, "arrow": None,
         "vapor": 0.0, "fireA": 0.0, "cavA": 0.0, "fireB": 0.0, "fireBcol": 1.0, "dust": None, "smoke": 0.0, "crater": 0.0,
         "flash": (V(0, 0, -500), 0.0), "bunk": (0.0, 0.0), "shake": 0.0, "holes": 0}
    if i == 0:   # хук: удар у земли, затем — разрез, бомба уходит вглубь
        ti = 1.25
        if lt < 2.0:
            s["front"] = True
            z = 140 - 112 * lt if lt < ti else -10
            s["bpos"] = V(-45, 6, z)
            s["cam"] = (V(-58 + 1.5 * lt, -18 + 2 * lt, 1.4), V(-45, 6, max(4.0, min(z, 40)) if lt < ti else 4), 45)
            if lt >= ti:
                s["dust"] = (V(-45, 6, 0.5), (lt - ti) / 0.75, 1.0)
                s["shake"] = max(0, 1 - (lt - ti) / 0.6) * 0.5
                s["bs"] = 0.0
        else:
            u = (lt - 2.0) / (d - 2.0)
            zb = lerp(-3.5, -19.0, eout(u))
            s["bpos"] = V(-45, 0, zb)
            s["trail"] = (V(-45, 0, 0), zb + 3.1)
            s["arrow"] = V(-41.8, -0.6, zb + 1.5)
            s["cam"] = (V(-49, -40 + 6 * u, -6), V(-45, 0, -9), 32)
    elif i in (1, 2):   # в небе: i=1 спокойно, облёт; i=2 сверхзвук сквозь облака
        s["front"] = True
        if i == 1:
            zb = 3200 - 70 * lt
            p = V(X0, 0, zb)
            a = math.radians(lerp(-70, 35, lt / d))
            s["bpos"], s["brot"] = p, (0, 0, lt * 0.35)
            s["cam"] = (p + V(math.sin(a) * 13, -math.cos(a) * 13, 4.5), p + V(0, 0, -0.5), 35)
        else:
            zb = 2250 - 290 * lt
            p = V(X0, 0, zb)
            s["bpos"], s["brot"] = p, (0, 0, lt * 0.9)
            s["vapor"] = min(1, lt / 0.6) * (0.85 + 0.15 * math.sin(lt * 23))
            s["cam"] = (p + V(5.5, -9, 12), p + V(0, 0, -26), 24)
            s["shake"] = 0.12
    elif i == 3:   # «промах нарочно»: рядом с бункером, вглубь под него, каверна, бункер проседает
        ti, tb = 0.75, 3.0
        if lt < ti:
            u = lt / ti
            p = V(lerp(-6, 0, u), 0, lerp(34, 0, u))
        else:
            u = eout((lt - ti) / (tb - ti))
            p = V(lerp(0, 15, u), 0, lerp(0, -16, u))
        ang = math.atan2(6, 34) if lt < ti else math.atan2(15, 16)
        s["bpos"], s["brot"] = p, (0, -ang, 0)
        if lt >= ti:
            s["trail"] = (V(0, 0, 0), p.z + 2.6)
            s["trail_dir"] = (V(0, 0, 0), p)
        if lt > tb + 0.2:
            s["bs"] = 0.0
            u = (lt - tb - 0.2) / 0.7
            s["fireA"] = 7.5 * eout(u) * (1 if u < 1.3 else max(0, 1 - (u - 1.3) / 1.2))
            s["cavA"] = 7.0 * eout(u)
            s["flash"] = (V(15, -6, -14), 1.5e5 * max(0, 1 - u / 2))
            s["shake"] = max(0, 1 - (lt - tb) / 1.8) * 0.7
            v = ease((lt - tb - 0.8) / 1.8)
            s["bunk"] = (-5.5 * v, math.radians(9) * v)
            if lt > tb + 0.8:
                s["dust"] = (V(20, -2, 1), (lt - tb - 0.8) / 1.6, 1.2)
        else:
            s["arrow"] = p + V(3.0, -0.6, 2.0) if lt >= ti else None
        s["cam"] = (V(8 - 2 * lt / d, -58 + 8 * lt / d, 1.0), V(9, 0, -4), 30)
    elif i == 4:   # разрез площадки B: пробитие грунта и скалы
        ti = 0.6
        if lt < ti:
            zb = lerp(60, 0, lt / ti)
        else:
            zb = lerp(0, Z5_0, eout((lt - ti) / (d - ti)))
        s["bpos"] = V(X0, 0, zb)
        if zb < 0:
            s["trail"] = (V(X0, 0, 0), zb + 3.1)
        s["arrow"] = V(X0 + 3.2, -0.6, zb + 1.5)
        u = lt / d
        s["cam"] = (V(X0 - 14 + 6 * u, -128 + 26 * u, -20 - 4 * u), V(X0 - 8, 0, -26 - 2 * u), 28)
        if 0 <= lt - ti < 0.9:
            s["dust"] = (V(X0, -1, 0.5), (lt - ti) / 0.9, 1.0)
    elif i == 5:   # взрыватель считает перекрытия
        zb = z5(lt)
        s["bpos"] = V(X0, 0, zb)
        s["trail"] = (V(X0, 0, 0), zb + 3.1)
        s["arrow"] = V(X0 + 3.0, -0.6, zb + 1.5)
        s["holes"] = sum(1 for c in CROSS if t >= c)
        for c in CROSS:
            if 0 <= t - c < 0.35:
                s["shake"] = 0.25 * (1 - (t - c) / 0.35)
        s["cam"] = (V(X0 + 9, -24, zb + 4), V(X0, 0, zb - 1.5), 30)
    elif i == 6:   # взрыв в зале бункера, замедленно
        s["holes"] = 3
        zb = lerp(-50.5, -53, eout(lt / 0.4))
        s["bpos"] = V(X0, 0, zb)
        s["trail"] = (V(X0, 0, 0), zb + 3.1)
        td = 0.7
        if lt > td:
            s["bs"] = 0.0
            u = (lt - td) / 1.6
            s["fireB"] = 13 * eout(u)
            s["fireBcol"] = max(0.0, 1 - max(0, lt - td - 1.6) / 2.0)   # огонь → дым
            s["flash"] = (V(X0, -8, -52), 2.5e5 * max(0.05, 1 - u / 1.5))
            s["shake"] = max(0, 1 - (lt - td) / 2.5) * 0.9
        u = lt / d
        s["cam"] = (V(X0 - 10 + 8 * u, -62 + 10 * u, -46), V(X0, 0, -51), 26)
    else:   # итог: кратер и дым на поверхности, облёт
        s["front"] = True
        s["holes"] = 3
        s["crater"] = 7.0
        s["smoke"] = 1.0 + lt * 0.45
        u = lt / d
        a = math.radians(lerp(200, 245, u))
        s["cam"] = (V(X0 + math.cos(a) * 85, math.sin(a) * 85 + 20, 34 - 6 * u), V(X0, 10, 9), 26)
    return s


def look(o, p, tgt):
    o.location = p
    o.rotation_euler = (tgt - p).to_track_quat("-Z", "Y").to_euler()


def key(o, *paths, f):
    for p in paths:
        o.keyframe_insert(p, frame=f)


# обломки: при ударе в хуке, при пробитии плит, при взрывах
BURSTS = [(C[0] + 1.25, V(-45, 6, 0.5), 9.0), (C[3] + 3.2, V(20, -1, 2), 7.0)] + \
         [(c, V(X0, -0.6, zs), 6.0) for c, zs in zip(CROSS, SLABS)] + [(C[6] + 0.7, V(X0, -0.6, -52), 9.0)]

for f in range(N):
    t = f / FPS
    s = state(t)
    # камера (+ «ручная» тряска)
    p, tgt, lens = s["cam"]
    sh = s["shake"]
    jit = V(math.sin(t * 7.1) * 0.06 + math.sin(t * 31) * sh * 0.6, 0, math.sin(t * 5.3) * 0.05 + math.cos(t * 27) * sh * 0.6)
    look(cam, p + jit, tgt + jit * 0.5)
    cam.data.lens = lens
    key(cam, "location", "rotation_euler", f=f)
    cam.data.keyframe_insert("lens", frame=f)
    # бомба
    BOMB.location = s["bpos"]
    BOMB.rotation_euler = s["brot"]
    BOMB.scale = (s["bs"],) * 3
    key(BOMB, "location", "rotation_euler", "scale", f=f)
    VAPOR.location = s["bpos"] + V(0, 0, 0.6)
    VAPOR.scale = (s["vapor"],) * 3
    key(VAPOR, "location", "scale", f=f)
    # канал за бомбой (от поверхности до хвоста)
    if s["trail"]:
        a, zt = s["trail"]
        if s.get("trail_dir"):
            a, b = s["trail_dir"]
            mid, ln = (a + b) / 2, (b - a).length
            TRAIL.location = mid
            TRAIL.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
            TRAIL.scale = (1, 1, max(0.001, ln))
        else:
            ln = max(0.001, a.z - zt)
            TRAIL.location = V(a.x, -0.05, a.z - ln / 2)
            TRAIL.rotation_euler = (0, 0, 0)
            TRAIL.scale = (1, 1, ln)
    else:
        TRAIL.scale = (0, 0, 0)
    key(TRAIL, "location", "rotation_euler", "scale", f=f)
    if s["arrow"] is not None:
        ARROW.location = s["arrow"]
        ARROW.scale = (1, 1, 1)
    else:
        ARROW.scale = (0, 0, 0)
    key(ARROW, "location", "scale", f=f)
    # каверна/огонь/бункер (площадка A)
    FIRE_A.location = V(15, 0, -16)
    FIRE_A.scale = (s["fireA"],) * 3
    CAV_A.location = V(15, 0.3, -16)
    CAV_A.scale = (s["cavA"], 0.2, s["cavA"] * 0.75)
    key(FIRE_A, "location", "scale", f=f)
    key(CAV_A, "location", "scale", f=f)
    dz, rot = s["bunk"]
    BUNK_A.location = V(0, 0, dz)
    BUNK_A.rotation_euler = (0, rot, 0)
    key(BUNK_A, "location", "rotation_euler", f=f)
    # огонь в бункере (площадка B)
    FIRE_B.location = V(X0, 0, -52)
    FIRE_B.scale = (s["fireB"], s["fireB"] * 0.5, s["fireB"] * 0.55)
    key(FIRE_B, "location", "scale", f=f)
    FIRE_PV.inputs["Emission Strength"].default_value = 6 * s["fireBcol"] if s["i"] == 6 else 6
    FIRE_PV.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)
    FL.location, FL.data.energy = s["flash"]
    FL.keyframe_insert("location", frame=f)
    FL.data.keyframe_insert("energy", frame=f)
    # пыль
    for k, o in enumerate(DUST):
        if s["dust"]:
            c0, u, big = s["dust"]
            u = max(0.0, u)
            a = k / len(DUST) * math.tau
            o.location = c0 + V(math.cos(a) * 4 * big * eout(u), -abs(math.sin(a)) * 3 * big * eout(u), (2 + k % 3 * 2.5) * big * eout(u))
            r = big * (1.5 + 5 * eout(u)) * (1 if u < 1.5 else max(0.0, 1 - (u - 1.5) / 2))
            o.scale = (r, r, r * 0.8)
        else:
            o.scale = (0, 0, 0)
        key(o, "location", "scale", f=f)
    # плиты: пробитые
    for k, h in enumerate(HOLES):
        h.scale = (1, 1, 1) if s["holes"] > k else (0, 0, 0)
        key(h, "scale", f=f)
    # дым и кратер на поверхности
    SMOKE.location = V(X0, 4, 7 * s["smoke"])
    SMOKE.scale = (5 + 3 * s["smoke"], 5 + 3 * s["smoke"], 9 * s["smoke"]) if s["smoke"] else (0, 0, 0)
    CRATER.location = V(X0, 4, 0)
    CRATER.scale = (s["crater"], s["crater"], 0.25 * s["crater"]) if s["crater"] else (0, 0, 0)
    key(SMOKE, "location", "scale", f=f)
    key(CRATER, "location", "scale", f=f)
    # обломки
    for j, (o, vel, sz, spin) in enumerate(DEB):
        b = next(((t0, c0, sp) for t0, c0, sp in BURSTS if 0 <= t - t0 < 1.6), None)
        if b:
            t0, c0, sp = b
            dt = t - t0
            o.location = c0 + vel * sp * dt + V(0, 0, -4.9 * dt * dt)
            o.rotation_euler = spin * dt
            o.scale = (sz,) * 3
        else:
            o.scale = (0, 0, 0)
        key(o, "location", "rotation_euler", "scale", f=f)
    GF.hide_render = not s["front"]
    GF.keyframe_insert("hide_render", frame=f)

for o in bpy.data.objects:
    ad = o.animation_data
    if ad and ad.action and o.name.startswith("ground"):
        for fc in getattr(ad.action, "fcurves", []):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"

print("EVENTS " + json.dumps({"cross": CROSS, "frames": N}), flush=True)
if A.get("blend"):
    bpy.ops.wm.save_as_mainfile(filepath=A["blend"])
if A.get("stills"):   # проверка: отдельные кадры
    os.makedirs(OUT, exist_ok=True)
    for fr in A["stills"]:
        sc.frame_set(fr)
        sc.render.filepath = os.path.join(OUT, f"s_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
elif not A.get("norender"):
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.render.render(animation=True)
print("HOWTO_DONE", flush=True)
