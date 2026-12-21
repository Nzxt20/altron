"""«Как работает» оружие — общий рецепт автопилота (07.12): Blender EEVEE, кадры PNG.
Blender -b --factory-startup --python howto_weapon.py   env ALTRON_ARGS = {
  "out": папка кадров, "type": bomb|cruise|aam|atgm|fpv|torpedo, "scenes": [{"s","e","stage"}...], "T": сек,
  "models": {"launcher": glb, "target": glb, ...}, "w": 540, "h": 960, "samples": 12, "stills": [кадры] (проверка)}
Этапы сцен (stage): hook (удар крупно) · launch · flight · guide · impact · after — VIDEO_GUIDE «Как работает»:
пуск → полёт → наведение → удар, замедление на ударе, стрелки и подписи (подписи этапов — ffmpeg в ue_video).
Миссия — одна непрерывная траектория τ∈[0,1] (пуск → цель); каждый этап показывает свой отрезок τ своим ракурсом.
"""
import json
import math
import os
import random

import bpy
from mathutils import Vector

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
OUT = A["out"]
TYPE = A.get("type", "atgm")
SC = A["scenes"]
T = float(A.get("T") or SC[-1]["e"])
FPS = 30
N = int(math.ceil(T * FPS))
AS = A.get("assets") or "<папка Альтрона>/assets/"
MOD = A.get("models") or {}
random.seed(11)
V = Vector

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
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = os.path.join(OUT, "f_")
try:
    sc.eevee.taa_render_samples = A.get("samples", 12)
    sc.eevee.volumetric_end = 400
except Exception:  # noqa: BLE001
    pass
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
except Exception:  # noqa: BLE001
    pass

w = bpy.data.worlds.new("W")
sc.world = w
w.use_nodes = True
env = w.node_tree.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(AS + "hdri/kloofendal_48d_puresky_2k.hdr")
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
w.node_tree.links.new(env.outputs["Color"], w.node_tree.nodes["Background"].inputs["Color"])
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 4.5
sun.data.angle = math.radians(1.5)
sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
sc.collection.objects.link(sun)


# ---------- материалы ----------
def mat(name, col, rough=0.8, metal=0.0, noise=0.0, nscale=0.6, emit=None, es=0.0, bump=0.0, alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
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
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "DITHERED"
        except Exception:  # noqa: BLE001
            pass
    return m


def img_mat(name, path, tile, tint, path2=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.95
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / tile,) * 3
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
    if path2:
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
    nt.links.new(pv.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m


M_BODY = mat("body", (0.62, 0.63, 0.6), 0.4, metal=0.6, noise=0.08, nscale=4, bump=0.04)
M_OLIVE = mat("olive", (0.17, 0.19, 0.12), 0.55, metal=0.4, noise=0.15, nscale=3)
M_DARK = mat("dark", (0.05, 0.05, 0.055), 0.5, metal=0.5)
M_BAND = mat("band", (0.85, 0.65, 0.1), 0.5, metal=0.3)
M_GLASS = mat("glass", (0.08, 0.1, 0.12), 0.08, metal=0.2)
M_FLAME = mat("flame", (1, 0.6, 0.2), 0.5, emit=(1, 0.55, 0.15), es=40.0)
M_TRAIL = mat("trail", (0.85, 0.85, 0.85), 1.0, alpha=0.55)
M_SEEK = mat("seek", (1, 0.3, 0.1), 1.0, emit=(1, 0.25, 0.05), es=3.0, alpha=0.18)
M_TXT = mat("txt", (1, 1, 1), 1, emit=(1, 1, 1), es=2.5)
M_LOCK = mat("lock", (1, 0.15, 0.1), 1, emit=(1, 0.12, 0.08), es=6.0)
M_ARW = mat("arw", (1, 0.75, 0.1), 0.6, emit=(1, 0.7, 0.05), es=4.0)
M_HOT = mat("hot", (1, 0.5, 0.15), 0.6, emit=(1, 0.4, 0.08), es=25.0)
M_PROP = mat("prop", (0.1, 0.1, 0.1), 0.5, alpha=0.35)
M_CONC = mat("conc", (0.42, 0.4, 0.37), 0.9, noise=0.25, nscale=1.5, bump=0.3)
M_CRATER = mat("crater", (0.04, 0.035, 0.03), 1.0)
M_GRASS = img_mat("grass", AS + "polyhaven/leafy_grass.jpg", 5.0, (0.45, 0.7, 0.35), AS + "polyhaven/forest_ground_04.jpg")
M_SEA = mat("sea", (0.02, 0.07, 0.09), 0.18, noise=0.25, nscale=0.05, bump=0.6)
M_FIRE = vol_mat("fire", (1, 0.4, 0.1), 40.0, emit=(1, 0.32, 0.05), es=6.0)
M_SMOKE = vol_mat("smoke", (0.1, 0.095, 0.09), 3.0)
M_SPRAY = vol_mat("spray", (0.9, 0.93, 0.95), 5.0)
M_BUB = mat("bub", (0.8, 0.9, 1.0), 0.05, alpha=0.35)
M_DEB = mat("deb", (0.3, 0.28, 0.25), 0.9)


def obj_of(name, mesh_op, m, **kw):
    mesh_op(**kw)
    o = bpy.context.object
    o.name = name
    if m:
        o.data.materials.append(m)
    return o


def join(parts, name):
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


def text(body, size, m=M_TXT):
    cu = bpy.data.curves.new("t", "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = 0.02
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    try:
        cu.font = bpy.data.fonts.load(AS + "fonts/Montserrat-Bold.ttf")
    except Exception:  # noqa: BLE001
        pass
    o = bpy.data.objects.new("t_" + body[:8], cu)
    o.data.materials.append(m)
    sc.collection.objects.link(o)
    return o


# ---------- боеприпас: модель вдоль +X (нос +X), точка — центр ----------
def body_of_revolution(L, R, nose, tail, mbody, fins=4, fin_c=0.25, fin_h=1.4, fin_m=None, canard=False, wings=0.0):
    """Корпус: цилиндр + оживальный нос + сужение хвоста + рули; ось вдоль +X."""
    P = []
    P.append(obj_of("c", bpy.ops.mesh.primitive_cylinder_add, mbody, vertices=40, radius=R, depth=L * (1 - nose - tail),
                    location=(L * (tail - nose) / 2, 0, 0), rotation=(0, math.pi / 2, 0)))
    o = obj_of("n", bpy.ops.mesh.primitive_uv_sphere_add, mbody, segments=40, ring_count=20, radius=R,
               location=(L * (0.5 - nose), 0, 0))
    o.scale = (L * nose / R, 1, 1)
    P.append(o)
    P.append(obj_of("t", bpy.ops.mesh.primitive_cone_add, mbody, vertices=40, radius1=R, radius2=R * 0.6, depth=L * tail,
                    location=(-L * (0.5 - tail / 2), 0, 0), rotation=(0, -math.pi / 2, 0)))
    for k in range(fins):   # хвостовые рули
        a = k * math.tau / fins + math.pi / 4
        f = obj_of("f", bpy.ops.mesh.primitive_cube_add, fin_m or M_DARK, location=(-L * 0.42, math.cos(a) * R * (1 + fin_h / 2), math.sin(a) * R * (1 + fin_h / 2)))
        f.scale = (L * fin_c / 2, 0.012 * L / 3 + 0.004, R * fin_h / 2)
        f.rotation_euler = (a - math.pi / 2, 0, 0)
        P.append(f)
    if canard:
        for k in range(4):
            a = k * math.tau / 4 + math.pi / 4
            f = obj_of("g", bpy.ops.mesh.primitive_cube_add, M_DARK, location=(L * 0.28, math.cos(a) * R * 1.5, math.sin(a) * R * 1.5))
            f.scale = (L * 0.04, 0.004 + 0.002 * L, R * 0.5)
            f.rotation_euler = (a - math.pi / 2, 0, 0)
            P.append(f)
    if wings:   # раскладные крылья (Tomahawk)
        f = obj_of("w", bpy.ops.mesh.primitive_cube_add, mbody, location=(0.02 * L, 0, R * 0.6))
        f.scale = (L * 0.06, wings / 2, 0.02)
        P.append(f)
    bd = obj_of("b", bpy.ops.mesh.primitive_cylinder_add, M_BAND, vertices=40, radius=R * 1.01, depth=L * 0.03,
                location=(L * 0.22, 0, 0), rotation=(0, math.pi / 2, 0))
    P.append(bd)
    return P


def munition():
    if TYPE == "bomb":
        P = body_of_revolution(4.0, 0.23, 0.2, 0.2, M_OLIVE, fin_c=0.18, fin_h=1.6, canard=True)
        L = 4.0
    elif TYPE == "cruise":
        P = body_of_revolution(5.6, 0.26, 0.08, 0.06, M_BODY, fin_c=0.07, fin_h=1.2, wings=2.6)
        L = 5.6
    elif TYPE == "aam":
        P = body_of_revolution(2.9, 0.064, 0.06, 0.04, M_BODY, fin_c=0.1, fin_h=3.0, canard=True)
        L = 2.9
    elif TYPE == "atgm":
        P = body_of_revolution(1.1, 0.064, 0.12, 0.06, M_OLIVE, fin_c=0.1, fin_h=2.2, canard=True)
        L = 1.1
    elif TYPE == "torpedo":
        P = body_of_revolution(5.8, 0.27, 0.1, 0.18, M_DARK, fin_c=0.06, fin_h=0.9, fin_m=M_DARK)
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.24, depth=0.06, location=(-2.95, 0, 0), rotation=(0, math.pi / 2, 0))
        p = bpy.context.object
        p.data.materials.append(M_PROP)
        P.append(p)
        L = 5.8
    else:   # fpv: квадрокоптер 25 см + заряд (выстрел РПГ) под днищем
        P = []
        P.append(obj_of("hub", bpy.ops.mesh.primitive_cube_add, M_DARK, size=1, scale=(0.12, 0.06, 0.03)))
        for k in range(4):
            a = k * math.tau / 4 + math.pi / 4
            arm = obj_of("arm", bpy.ops.mesh.primitive_cube_add, M_DARK, location=(math.cos(a) * 0.09, math.sin(a) * 0.09, 0))
            arm.scale = (0.1, 0.012, 0.008)
            arm.rotation_euler = (0, 0, a)
            P.append(arm)
            disc = obj_of("disc", bpy.ops.mesh.primitive_cylinder_add, M_PROP, vertices=32, radius=0.065, depth=0.004,
                          location=(math.cos(a) * 0.17, math.sin(a) * 0.17, 0.03))
            P.append(disc)
            mot = obj_of("mot", bpy.ops.mesh.primitive_cylinder_add, M_DARK, vertices=16, radius=0.016, depth=0.03,
                         location=(math.cos(a) * 0.17, math.sin(a) * 0.17, 0.012))
            P.append(mot)
        war = obj_of("war", bpy.ops.mesh.primitive_cylinder_add, M_OLIVE, vertices=24, radius=0.04, depth=0.3,
                     location=(0.05, 0, -0.06), rotation=(0, math.pi / 2, 0))
        P.append(war)
        cam_ = obj_of("cm", bpy.ops.mesh.primitive_cube_add, M_GLASS, location=(0.13, 0, 0.0), scale=(0.015, 0.02, 0.02))
        P.append(cam_)
        L = 0.4
    o = join(P, "mun")
    bpy.ops.object.shade_smooth()
    return o, L


MUN, MLEN = munition()
# пламя двигателя и шлейф (ракеты), пузыри (торпеда)
FLAME = obj_of("flame", bpy.ops.mesh.primitive_cone_add, M_FLAME, vertices=24, radius1=MLEN * 0.05, radius2=0.0, depth=MLEN * 0.6)
FLAME.rotation_euler = (0, math.pi / 2, 0)   # остриё назад (−X)
bpy.ops.object.transform_apply(rotation=True)
TRAIL = obj_of("trail", bpy.ops.mesh.primitive_cylinder_add, M_BUB if TYPE == "torpedo" else M_TRAIL, vertices=16, radius=1.0, depth=1.0)
SEEK = obj_of("seek", bpy.ops.mesh.primitive_cone_add, M_SEEK, vertices=32, radius1=1.0, radius2=0.0, depth=1.0, end_fill_type="NOTHING")
ARROW = join([obj_of("a1", bpy.ops.mesh.primitive_cylinder_add, M_ARW, vertices=12, radius=0.08, depth=1.0, location=(0, 0, 0.5)),
              obj_of("a2", bpy.ops.mesh.primitive_cone_add, M_ARW, vertices=12, radius1=0.22, radius2=0, depth=0.4,
                     location=(0, 0, -0.2), rotation=(math.pi, 0, 0))], "arrow")
LOCK = join([obj_of("l", bpy.ops.mesh.primitive_cube_add, M_LOCK, location=lc, scale=sc_) for lc, sc_ in (
    ((0, 0, 1), (1, 0.02, 0.04)), ((0, 0, -1), (1, 0.02, 0.04)), ((1, 0, 0), (0.04, 0.02, 1)), ((-1, 0, 0), (0.04, 0.02, 1)))], "lock")
LOCKT = text({"aam": "IR LOCK", "atgm": "TARGET LOCK", "cruise": "MAP MATCH", "bomb": "GPS TARGET", "torpedo": "SONAR LOCK",
              "fpv": "PILOT VIEW"}.get(TYPE, "LOCK"), 1.0, M_LOCK)


# ---------- мир ----------
def gen_ground(water):
    if water:
        g = obj_of("sea", bpy.ops.mesh.primitive_plane_add, M_SEA, size=60000)
    else:
        g = obj_of("ground", bpy.ops.mesh.primitive_plane_add, M_GRASS, size=60000)
    return g


WATER = TYPE in ("torpedo",)
GROUND = gen_ground(WATER)
for zc, sh in ((1500, 0), (1780, 3000)):
    _cl = obj_of("cl", bpy.ops.mesh.primitive_plane_add, cloud_mat(), size=40000, location=(sh, sh, zc))
    if _cl is not None:   # 13.12: тени от 40-км облаков давали 15 с на кадр (с ними 0.4 с), на картинке разницы почти нет
        _cl.visible_shadow = False
if WATER:   # подводная муть: объём под водой
    uw = obj_of("uw", bpy.ops.mesh.primitive_cube_add, None, location=(0, 0, -60), scale=(3000, 3000, 59.9))
    m = bpy.data.materials.new("uw")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (0.1, 0.45, 0.5, 1)
    pv.inputs["Density"].default_value = 0.035
    pv.inputs["Anisotropy"].default_value = 0.6
    nt.links.new(pv.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    uw.data.materials.append(m)
    obj_of("seabed", bpy.ops.mesh.primitive_plane_add, mat("bed", (0.25, 0.22, 0.16), 1, noise=0.4, nscale=0.05), size=8000, location=(0, 0, -110))


def load_glb(path, length, yaw=0.0, name="m"):
    """glb → один объект (родитель-пустышка), длина по самой длинной горизонтальной оси, низ на z=0."""
    path = (path or "").replace("file://", "")
    if not path or not os.path.exists(path):
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if not meshes:
        return None
    if len(new) > 300:   # 13.12: модель из тысяч деталей (Iowa — 19 тыс. объектов) давала 17 с на кадр → склеиваем в один меш
        try:
            bpy.context.view_layer.update()
            mats = {o.name: o.matrix_world.copy() for o in meshes}
            for o in meshes:
                o.parent = None
                o.matrix_world = mats[o.name]
            bpy.ops.object.select_all(action="DESELECT")
            for o in meshes:
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.join()
            keep = bpy.context.view_layer.objects.active
            for o in [x for x in bpy.data.objects if x not in before and x != keep]:
                bpy.data.objects.remove(o)
            new = meshes = [keep]
        except Exception as e:  # noqa: BLE001
            print("JOIN_FAIL", e, flush=True)
            new = [o for o in bpy.data.objects if o not in before]
            meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts =[o.matrix_world @ V(c) for o in meshes for c in o.bound_box]
    mn = V((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = V((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ext = mx - mn
    k = length / max(ext.x, ext.y)
    root = bpy.data.objects.new(name, None)
    sc.collection.objects.link(root)
    piv = bpy.data.objects.new(name + "_piv", None)
    sc.collection.objects.link(piv)
    piv.parent = root
    cen = (mn + mx) / 2
    for o in new:
        if o.parent is None:
            o.parent = piv
            o.matrix_parent_inverse.identity()
    piv.scale = (k, k, k)
    rot = (0 if ext.x >= ext.y else math.pi / 2) + yaw
    piv.rotation_euler = (0, 0, rot)
    c = V((cen.x, cen.y, mn.z)) * k
    c.rotate(piv.rotation_euler)
    piv.location = -c
    return root


CFG = {   # пусковая/носитель и цель (модели из кэша Sketchfab, длины — реальные)
    "bomb": ("plane", 19.4, "building", 30),
    "cruise": ("ship", 270, "building", 30),
    "aam": ("plane", 19.4, "plane2", 10.1),
    "atgm": ("tube", 1.2, "tank", 9.6),
    "fpv": ("none", 0, "tank", 9.6),
    "torpedo": ("sub", 85, "ship", 270),
}[TYPE]
LAUNCH = load_glb(MOD.get("launcher"), CFG[1], MOD.get("launcher_yaw", 0.0), "launcher") if CFG[0] in ("plane", "ship", "sub") else None
TARGET = load_glb(MOD.get("target"), CFG[3], MOD.get("target_yaw", 0.0), "target")
if TARGET is None:   # здание-цель из примитивов: бетонный корпус с окнами
    parts = [obj_of("bld", bpy.ops.mesh.primitive_cube_add, M_CONC, location=(0, 0, 9), scale=(15, 10, 9))]
    for i in range(5):
        for j in range(3):
            parts.append(obj_of("win", bpy.ops.mesh.primitive_cube_add, M_GLASS, location=(-10 + i * 5, -10.05, 3.5 + j * 5.5), scale=(1.2, 0.1, 1.3)))
    TARGET = join(parts, "target")
if CFG[0] == "tube":   # ПТРК на треноге
    LAUNCH = join([obj_of("tb", bpy.ops.mesh.primitive_cylinder_add, M_OLIVE, vertices=24, radius=0.07, depth=1.2, rotation=(0, math.pi / 2, 0)),
                   obj_of("clu", bpy.ops.mesh.primitive_cube_add, M_DARK, location=(0.1, 0, 0.12), scale=(0.15, 0.1, 0.08))]
                  + [obj_of("leg", bpy.ops.mesh.primitive_cylinder_add, M_DARK, vertices=8, radius=0.015, depth=0.9,
                            location=(math.cos(a) * 0.2, math.sin(a) * 0.2, -0.4), rotation=(math.cos(a) * 0.3, -math.sin(a) * 0.3, 0)) for a in (0.5, 2.6, 4.4)],
                  "launcher")


def sphere(name, m, sub=3):
    o = obj_of(name, bpy.ops.mesh.primitive_ico_sphere_add, m, subdivisions=sub, radius=1)
    o.scale = (0, 0, 0)
    return o


FIRE = sphere("fire", M_FIRE, 4)
SMOKE = sphere("smoke", M_SMOKE)
SPRAY = sphere("spray", M_SPRAY)
CRATER = sphere("crater", M_CRATER)
FLARES = [sphere(f"flare{i}", M_HOT, 2) for i in range(6)]
FL = bpy.data.objects.new("flash", bpy.data.lights.new("flash", "POINT"))
FL.data.color = (1, 0.6, 0.25)
FL.data.shadow_soft_size = 4
sc.collection.objects.link(FL)
DEB = []
for i in range(30):
    o = obj_of("d", bpy.ops.mesh.primitive_cube_add, M_DEB, size=1)
    o.scale = (0, 0, 0)
    DEB.append((o, V((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.4, 1.4))), random.uniform(0.2, 0.8),
                V((random.uniform(0, 6), random.uniform(0, 6), random.uniform(0, 6)))))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_start, cam.data.clip_end = 0.05, 60000
sc.collection.objects.link(cam)
sc.camera = cam
for o in (LOCK, LOCKT):
    c = o.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = cam, "TRACK_Y", "UP_Z"
    o.rotation_euler = (0, 0, 0)


# ---------- миссия: путь пуск → цель (сплайн Катмулла-Рома), τ∈[0,1] ----------
def cr(pts, u):
    n = len(pts) - 1
    x = max(0.0, min(0.999999, u)) * n
    i = int(x)
    t = x - i
    p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)


TGT_Z = {"tank": 2.4, "building": 14, "ship": 0, "plane2": 0}[CFG[2]]


def tgt_pos(tau):   # цель стоит; самолёт-цель летит
    if TYPE == "aam":
        return V((-400 + 900 * tau, 120 * math.sin(tau * 2.4), 1550 + 40 * tau))
    if TYPE in ("atgm", "fpv"):
        return V((15 * tau, 0, 0))   # танк едет
    if TYPE == "torpedo":
        return V((8 * tau, 0, 0))
    return V((0, 0, 0))


PATHS = {
    "bomb": [V((-2600, 0, 3000)), V((-1700, 0, 2600)), V((-850, 0, 1700)), V((-250, 0, 700)), V((0, 0, 14))],
    "cruise": [V((-5000, 0, 12)), V((-4990, 0, 260)), V((-4600, 0, 120)), V((-2500, 40, 50)), V((-900, -40, 45)), V((-260, 0, 160)), V((0, 0, 14))],
    "atgm": [V((-1400, 0, 1.6)), V((-1360, 0, 4)), V((-900, 0, 150)), V((-300, 0, 160)), V((-40, 0, 60)), V((15, 0, 2.6))],
    "fpv": [V((-1500, -200, 1.0)), V((-1450, -190, 30)), V((-800, -60, 35)), V((-200, -10, 25)), V((-40, 0, 9)), V((15, 0, 2.6))],
    "torpedo": [V((-1500, 0, -45)), V((-1100, 0, -40)), V((-600, 20, -30)), V((-200, 0, -24)), V((8, 0, -18))],
}


def mpos(tau):
    if TYPE == "aam":
        a, b = V((-2500, 0, 1500)), tgt_pos(1.0)
        mid = (a + b) / 2 + V((0, -150, 80))
        return cr([a, a + V((60, 0, -8)), mid, b], tau)
    return cr(PATHS[TYPE], tau)


def launcher_pos(tau):
    if TYPE == "aam":
        return V((-2500 + 240 * tau * 8, 0, 1500))
    if TYPE == "bomb":
        return V((-2600 + 220 * tau * 8, 0, 3000))
    if TYPE == "cruise":
        return V((-5000, 0, 0))
    if TYPE == "torpedo":
        return V((-1500 + 8 * tau * 5, 0, -45))
    return PATHS[TYPE][0] if TYPE == "atgm" else V((-1500, -200, 0))


def mdir(tau):
    d = mpos(min(1, tau + 0.002)) - mpos(max(0, tau - 0.002))
    return d.normalized() if d.length > 1e-6 else V((1, 0, 0))


# этапы → отрезки τ и время удара
STG = [s.get("stage", "flight") for s in SC]
SEG = {"launch": (0.0, 0.16), "flight": (0.16, 0.62), "guide": (0.62, 0.9), "impact": (0.9, 1.0), "hook": (0.93, 1.0)}
cnt = {k: STG.count(k) for k in SEG}
seen = {}
PLAN = []   # (s, e, stage, tau0, tau1, k-й раз)
for s, st in zip(SC, STG):
    k = seen.get(st, 0)
    seen[st] = k + 1
    if st in SEG:
        a, b = SEG[st]
        n = max(1, cnt[st]) if st not in ("impact", "hook") else 1
        t0, t1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
        PLAN.append((s["s"], s["e"], st, t0, t1, k))
    else:
        PLAN.append((s["s"], s["e"], st, 1.0, 1.0, k))
HIT_T = {}   # для сцен с ударом: локальное время удара (сек от начала сцены)


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def eout(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 2.2


def side_of(d):   # горизонтальная нормаль к направлению
    s = V((-d.y, d.x, 0))
    return s.normalized() if s.length > 1e-4 else V((0, 1, 0))


def state(t):
    i = next((k for k, p in enumerate(PLAN) if p[0] <= t < p[1]), len(PLAN) - 1)
    s0, s1, st, a, b, k = PLAN[i]
    d = s1 - s0
    lt = t - s0
    u = lt / d
    S = {"tau": None, "boom": None, "cam": None, "seek": 0.0, "lock": False, "arrow": False, "flame": 0.0, "shake": 0.0,
         "after": 0.0, "flares": 0.0, "stage": st, "lens": 30}
    hitu = 0.55 if st in ("hook", "impact") else 2.0
    if st in ("hook", "impact"):   # замедление: τ доходит до 1 к 55 % сцены, дальше — взрыв
        tau = a + (b - a) * eout(u / hitu) if u < hitu else None
        if u >= hitu:
            S["boom"] = (u - hitu) * d
        S["tau"] = tau
    elif st == "after":
        S["after"] = 1.0 + lt
    else:
        S["tau"] = a + (b - a) * u
    tau = S["tau"] if S["tau"] is not None else 1.0
    M = mpos(tau)
    D = mdir(tau)
    side = side_of(D)
    TG = tgt_pos(min(tau, 1.0)) + V((0, 0, TGT_Z * 0.5))
    S["flame"] = 0.0 if TYPE in ("bomb", "torpedo", "fpv") or (TYPE == "atgm" and tau < 0.03) else 1.0
    big = max(MLEN * 4, 3.0)
    if st == "launch":
        L0 = launcher_pos(tau)
        if TYPE == "cruise":
            S["cam"] = (L0 + V((-120, -260, 40)), M * 0.6 + L0 * 0.4 + V((0, 0, 20)), 35)
        elif TYPE in ("atgm", "fpv"):
            S["cam"] = (L0 + V((-6, -9, 2.5)) + D * (6 * u), M + D * 3, 28)
        elif TYPE == "torpedo":
            S["cam"] = (L0 + V((30, -70, 6)), M * 0.5 + L0 * 0.5, 30)
        else:   # бомба/ракета с самолёта — рядом с носителем
            S["cam"] = (L0 + V((-14, -26, 4)), (L0 + M) / 2, 32)
    elif st == "flight":
        mode = k % 3
        if mode == 0:   # за ним сбоку
            S["cam"] = (M - D * big * 2.2 + side * big * 1.2 + V((0, 0, big * 0.5)), M + D * big * 1.5, 30)
        elif mode == 1:   # пролёт мимо камеры
            p0 = mpos(min(1, a + (b - a) * 0.55))
            S["cam"] = (p0 + side_of(mdir(a + (b - a) * 0.55)) * big * 2.5 + V((0, 0, big * 0.3)), M, 28)
        else:   # облёт
            ang = math.radians(-60 + 120 * u)
            off = (-D * math.cos(ang) + side * math.sin(ang)) * big * 2.6 + V((0, 0, big * 0.6))
            S["cam"] = (M + off, M, 32)
        if TYPE == "aam":
            S["flares"] = u
    elif st == "guide":
        S["seek"], S["lock"], S["arrow"] = 1.0, True, True
        if TYPE == "fpv":   # вид пилота из камеры дрона
            S["cam"] = (M + D * 0.2, TG, 18)
            S["seek"] = 0.0
        else:
            S["cam"] = (M - D * big * 3 + side * big * 1.4 + V((0, 0, big * 1.2)), M + (TG - M) * 0.35, 26)
        if TYPE == "aam":
            S["flares"] = 1.0
    elif st in ("hook", "impact"):
        tgo = tgt_pos(1.0) + V((0, 0, TGT_Z * 0.5))
        if TYPE == "torpedo":
            S["cam"] = (tgo + V((-60, -130, -12)), tgo + V((0, 0, -6)), 26) if st == "impact" else (tgo + V((-30, -70, 25)), tgo, 26)
        elif TYPE == "aam":
            S["cam"] = (tgo + V((-50, -60, 12)), tgo, 30)
        else:
            dist = {"tank": 28, "building": 90}.get(CFG[2], 60)
            S["cam"] = (tgo + V((-dist * 0.6, -dist, dist * 0.25 + 3)), tgo, 28 if st == "impact" else 32)
        if S["boom"] is not None:
            S["shake"] = max(0.0, 1 - S["boom"] / 1.6)
    else:   # after: облёт поражённой цели с дымом
        tgo = tgt_pos(1.0)
        ang = math.radians(200 + 40 * u)
        R = {"tank": 40, "building": 140, "ship": 450, "plane2": 120}[CFG[2]]
        S["cam"] = (tgo + V((math.cos(ang) * R, math.sin(ang) * R, R * 0.35 + (2 if TYPE != "torpedo" else 40))), tgo + V((0, 0, TGT_Z)), 28)
    return S


def look(o, p, tgt):
    o.location = p
    o.rotation_euler = (tgt - p).to_track_quat("-Z", "Y").to_euler()


def key(o, *paths, f):
    for p in paths:
        o.keyframe_insert(p, frame=f)


GONE = {"tank": None}
for f in range(N):
    t = f / FPS
    S = state(t)
    p, tg, lens = S["cam"]
    sh = S["shake"]
    jit = V((math.sin(t * 6.3) * 0.03 + math.sin(t * 31) * sh * 0.4, 0, math.sin(t * 4.9) * 0.03 + math.cos(t * 27) * sh * 0.4))
    jit *= max(1.0, (p - tg).length / 40)
    look(cam, p + jit, tg + jit * 0.5)
    cam.data.lens = lens
    key(cam, "location", "rotation_euler", f=f)
    cam.data.keyframe_insert("lens", frame=f)
    tau = S["tau"]
    vis = tau is not None and S["boom"] is None and S["after"] == 0.0
    tt = tau if tau is not None else 1.0
    M, D = mpos(tt), mdir(tt)
    MUN.location = M
    MUN.rotation_euler = D.to_track_quat("X", "Z").to_euler()
    if TYPE == "fpv":
        MUN.rotation_euler = (V((D.x, D.y, 0)).normalized() if V((D.x, D.y, 0)).length > 1e-3 else V((1, 0, 0))).to_track_quat("X", "Z").to_euler()
        MUN.rotation_euler.y += max(-0.6, min(0.6, -D.z * 0.8)) + 0.25
    MUN.scale = (1, 1, 1) if vis else (0, 0, 0)
    key(MUN, "location", "rotation_euler", "scale", f=f)
    FLAME.location = M - D * MLEN * 0.78
    FLAME.rotation_euler = MUN.rotation_euler
    fl = S["flame"] * (0.85 + 0.15 * math.sin(t * 50)) if vis else 0.0
    FLAME.scale = (fl, fl, fl)
    key(FLAME, "location", "rotation_euler", "scale", f=f)
    # шлейф: от точки за ~1.5 с назад до хвоста (торпеда — пузырьковый след)
    if vis and TYPE != "fpv" and not (TYPE == "bomb"):
        back = max(0.0, tt - 0.12)
        a0, a1 = mpos(back), M - D * MLEN * 0.5
        ln = (a1 - a0).length
        TRAIL.location = (a0 + a1) / 2
        TRAIL.rotation_euler = (a1 - a0).to_track_quat("Z", "Y").to_euler() if ln > 0.01 else (0, 0, 0)
        r = MLEN * (0.05 if TYPE != "torpedo" else 0.06)
        TRAIL.scale = (r * 2.2, r * 2.2, max(0.001, ln))
    else:
        TRAIL.scale = (0, 0, 0)
    key(TRAIL, "location", "rotation_euler", "scale", f=f)
    # головка самонаведения: конус к цели, рамка захвата, стрелка
    TG = tgt_pos(min(tt, 1.0)) + V((0, 0, TGT_Z * 0.5))
    if S["seek"] and vis:
        v = TG - M
        L = min(v.length, 400)
        SEEK.location = M + v.normalized() * (L / 2)
        SEEK.rotation_euler = (-v).to_track_quat("Z", "Y").to_euler()
        SEEK.scale = (L * 0.12, L * 0.12, L)
    else:
        SEEK.scale = (0, 0, 0)
    key(SEEK, "location", "rotation_euler", "scale", f=f)
    big = {"tank": 7, "building": 22, "ship": 140, "plane2": 9}[CFG[2]]
    LOCK.location = TG
    LOCK.scale = (big, big, big) if S["lock"] and vis else (0, 0, 0)
    LOCKT.location = TG + V((0, 0, big * 1.35))
    LOCKT.scale = (big * 0.35,) * 3 if S["lock"] and vis else (0, 0, 0)
    key(LOCK, "location", "scale", f=f)
    key(LOCKT, "location", "scale", f=f)
    ARROW.location = M + V((0, 0, MLEN * 1.6 + 0.6))
    ARROW.scale = (MLEN * 0.9 + 0.3,) * 3 if S["arrow"] and vis else (0, 0, 0)
    key(ARROW, "location", "scale", f=f)
    # носитель
    if LAUNCH is not None:
        LAUNCH.location = launcher_pos(tt) + (V((0, 0, -0.4)) if TYPE == "atgm" else V((0, 0, 0)))
        if TYPE == "atgm":
            LAUNCH.rotation_euler = (0, -0.35, 0)
        key(LAUNCH, "location", "rotation_euler", f=f)
    # цель
    hit = S["boom"] is not None or S["after"] > 0
    TP = tgt_pos(min(tt, 1.0))
    TARGET.location = TP
    if TYPE == "aam":
        TARGET.rotation_euler = (0.35 * math.sin(tt * 4) if not hit else 0.9, 0, math.atan2(120 * 2.4 * math.cos(tt * 2.4) / 900, 1))
        if hit:
            bt = S["boom"] if S["boom"] is not None else 1.6 + S["after"]
            TARGET.location = TP + V((50 * bt, 0, -6 * bt * bt))
            TARGET.rotation_euler = (0.9 + bt * 0.8, -0.3 * bt, 0)
    elif TYPE == "torpedo" and hit:   # «ломает хребет»: корабль подбрасывает и он оседает с креном
        bt = S["boom"] if S["boom"] is not None else 1.6 + S["after"]
        TARGET.location = TP + V((0, 0, 7 * math.sin(min(bt, 1.2) / 1.2 * math.pi) - 1.5 * min(bt, 6)))
        TARGET.rotation_euler = (0.05 * min(bt, 4), -0.035 * min(bt, 5), 0)
    elif TYPE in ("atgm", "fpv") and hit:
        TARGET.rotation_euler = (0, 0, 0)
    key(TARGET, "location", "rotation_euler", f=f)
    # взрыв
    tgo = tgt_pos(1.0) + V((0, 0, TGT_Z * (0.9 if TYPE in ("atgm", "fpv") else 0.5)))
    if TYPE == "torpedo":
        tgo = tgt_pos(1.0) + V((0, 0, -16))
    if S["boom"] is not None:
        bt = S["boom"]
        R0 = {"tank": 6, "building": 22, "ship": 30, "plane2": 12}[CFG[2]] * (1.6 if TYPE == "bomb" else 1)
        fr = R0 * eout(bt / 0.6) * max(0.0, 1 - max(0, bt - 1.0) / 1.5)
        FIRE.location = tgo
        FIRE.scale = (fr, fr, fr * 0.8)
        FL.location, FL.data.energy = tgo + V((0, -R0, R0 * 0.5)), 2e5 * (R0 / 10) ** 2 * max(0.0, 1 - bt / 1.2)
        sm = R0 * (0.6 + 1.2 * eout(bt / 3))
        SMOKE.location = tgo + V((0, 0, sm * 0.8))
        SMOKE.scale = (sm, sm, sm * 1.2)
        if TYPE == "torpedo":
            sp = 30 * eout(bt / 1.2)
            SPRAY.location = tgt_pos(1.0) + V((0, 0, sp * 1.5))
            SPRAY.scale = (sp * 0.6, sp * 0.6, sp * 2.2)
            FIRE.scale = (fr * 0.6,) * 3
        else:
            SPRAY.scale = (0, 0, 0)
    else:
        FIRE.scale = (0, 0, 0)
        FL.data.energy = 0
        SPRAY.scale = (0, 0, 0)
        if S["after"]:
            R0 = {"tank": 6, "building": 22, "ship": 30, "plane2": 12}[CFG[2]]
            sm = R0 * (1.6 + 0.25 * S["after"])
            SMOKE.location = tgt_pos(1.0) + V((0, 0, TGT_Z + sm * 1.4)) if TYPE != "aam" else TARGET.location + V((0, 0, 8))
            SMOKE.scale = (sm * 0.7, sm * 0.7, sm * 2.0)
        else:
            SMOKE.scale = (0, 0, 0)
    key(FIRE, "location", "scale", f=f)
    key(SMOKE, "location", "scale", f=f)
    key(SPRAY, "location", "scale", f=f)
    FL.keyframe_insert("location", frame=f)
    FL.data.keyframe_insert("energy", frame=f)
    cr_ = {"building": 14, "tank": 0, "ship": 0, "plane2": 0}[CFG[2]] if hit else 0
    CRATER.location = tgt_pos(1.0) + V((0, -22, 0))
    CRATER.scale = (cr_, cr_, cr_ * 0.2)
    key(CRATER, "location", "scale", f=f)
    # ловушки (самолёт-цель отстреливает)
    for j, o in enumerate(FLARES):
        if S["flares"] and TYPE == "aam":
            ph = (t * 0.9 + j / len(FLARES)) % 1.0
            o.location = TP + V((-30 * ph - 6, (j % 2 - 0.5) * 10 * ph, -14 * ph * ph))
            o.scale = (1.2 * (1 - ph) + 0.2,) * 3
        else:
            o.scale = (0, 0, 0)
        key(o, "location", "scale", f=f)
    # обломки
    for j, (o, vel, sz, spin) in enumerate(DEB):
        if S["boom"] is not None and S["boom"] < 2.2:
            bt = S["boom"]
            sp = {"tank": 9, "building": 25, "ship": 22, "plane2": 30}[CFG[2]]
            o.location = tgo + vel * sp * bt + V((0, 0, -4.9 * bt * bt))
            o.rotation_euler = spin * bt
            o.scale = (sz * sp / 10,) * 3
        else:
            o.scale = (0, 0, 0)
        key(o, "location", "rotation_euler", "scale", f=f)

print("WEAPON " + json.dumps({"frames": N, "type": TYPE, "plan": [(round(p[0], 2), p[2]) for p in PLAN]}), flush=True)
if A.get("blend"):
    bpy.ops.wm.save_as_mainfile(filepath=A["blend"])
os.makedirs(OUT, exist_ok=True)
if A.get("stills"):
    for fr in A["stills"]:
        sc.frame_set(fr)
        sc.render.filepath = os.path.join(OUT, f"s_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
elif not A.get("norender"):
    if A.get("only"):
        sc.frame_start, sc.frame_end = A["only"]
    bpy.ops.render.render(animation=True)
print("WEAPON_DONE", flush=True)
