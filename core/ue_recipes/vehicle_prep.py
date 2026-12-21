"""Сцена техники для Unreal из плана мозга (motion.normalize) — v2 06.12: настоящее движение, место события, эффекты.
Blender -b --factory-startup --python vehicle_prep.py   env ALTRON_ARGS = {"data": план, "out": база, "kind": air|ship|tank}
Выход (формат jet_record.py → ue_jet.py): <out>.glb (JET = техника, POOL_* образцы эффектов, TREE_* ёлки, terrain)
+ <out>_anim.json (покадрово, оси UE, см).
Движение: самолёт — полёт по кривой с виражами (крен по скорости поворота), шасси убраны; корабль — курс, качка,
кильватер и волна у носа, дым из труб; танк — едет по рельефу (тангаж/крен по склону), пыль из-под гусениц.
Камера: на каждый план (≤5 с) свой режим — за техникой, сбоку, пролёт мимо, облёт, спереди, сверху; техника крупно.
Сюжет: по словам озвучки в сцене — выстрелы (вспышка + дым из ствола/носа), взрыв/пожар (огонь + чёрный дым).
"""
import json
import math
import os
import random
import re

import bmesh
import bpy
from mathutils import Matrix, Vector, kdtree, noise

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
D = A["data"] if isinstance(A["data"], dict) else json.load(open(A["data"]))
OUT = A["out"]
KIND = A.get("kind", "air")
ASSETS = A.get("assets") or "<папка Альтрона>/assets/"
FPS = 30
T = float(D.get("T") or max(s["e"] for s in D["scenes"]))
NF = int(round(T * FPS))
SUBJ = D.get("subject") or {}
P = SUBJ.get("params") or {}
CAMFIX = Matrix(((0, -1, 0, 0), (0, 0, 1, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))
RND = random.Random(11)
SUN = Vector((0.42, -0.73, 0.0)).normalized()   # к солнцу по горизонтали (ue_jet: солнце pitch -32, yaw -120)


def num(v, d):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def clamp(v, a, b):
    return max(a, min(b, v))


if KIND == "air":
    LEN = clamp(num(P.get("length_m"), 14), 8, 50)
elif KIND in ("ship", "sub"):
    LEN = clamp(num(P.get("length_m"), 120 if KIND == "ship" else 67), 30, 300)
else:
    LEN = clamp(num(P.get("length_m"), 7) + 0.5 * num(P.get("gun_len"), 0), 5, 12)
ENGINE = str(P.get("engine_type") or "").lower()

# ---------- сюжет: слова озвучки по сценам ----------
FIRE = re.compile(r"\b(shot|shoot\w*|gun\w*|cannon\w*|shell\w*|salvo\w*|broadside|fired|firing|opened fire|attack\w*|"
                  r"battle|engag\w*|kill\w*|duel|ambush\w*|bombard\w*|strafe\w*|dogfight\w*|combat)\b", re.I)
BOOM = re.compile(r"\b(explo\w*|blew|blow\w* up|sank|sunk|sink\w*|crash\w*|burn\w*|flames?|ablaze|magazine|detonat\w*|"
                  r"shot down|destroy\w*|wreck\w*|on fire|caught fire|fires)\b", re.I)
WORDS = D.get("words") or []


def scene_text(s):
    w = " ".join(x.get("w", "") for x in WORDS if s["s"] - 0.05 <= x.get("s", -1) < s["e"])
    return " ".join(str(s.get(k) or "") for k in ("kicker", "title", "note", "tag")) + " " + w


# ---------- модель ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
glb = (SUBJ.get("glb") or "").replace("file://", "")
assert glb and os.path.exists(glb), "нет glb модели техники"
bpy.ops.import_scene.gltf(filepath=glb)
bpy.context.view_layer.update()
meshes = [o for o in sc.objects if o.type == "MESH"]
GEAR = re.compile(r"gear|wheel|landing|suspens|shock|damper|strut|tyre|tire|undercar|chassis|bogie|шасси", re.I)
removed = 0


def chain(o):
    n = []
    while o:
        n.append(o.name); n.append(o.data.name if o.type == "MESH" else ""); o = o.parent
    return [x for x in n if x]


if KIND == "air":   # шасси убраны: по именам узлов (свои и родителей); если это не больше 60 % вершин
    rm = [o for o in meshes if any(GEAR.search(x) for x in chain(o) if x)]
    tot = sum(len(o.data.vertices) for o in meshes) or 1
    if rm and sum(len(o.data.vertices) for o in rm) < 0.6 * tot:
        for o in rm:
            bpy.data.objects.remove(o, do_unlink=True)
        removed = len(rm)
        meshes = [o for o in sc.objects if o.type == "MESH"]
if KIND in ("air", "sub"):   # голая белая модель → дюраль (MiG-15) / тёмно-серая сталь (подлодка)
    for mt in {m_ for o in meshes for m_ in o.data.materials if m_ and m_.use_nodes}:
        pb = mt.node_tree.nodes.get("Principled BSDF")
        if pb and KIND == "sub":   # подлодка: всегда тёмная сталь (текстура модели белая)
            for lk in list(pb.inputs["Base Color"].links):
                mt.node_tree.links.remove(lk)
        if not pb or pb.inputs["Base Color"].is_linked:
            continue
        c_ = pb.inputs["Base Color"].default_value
        if KIND == "sub" or 0.2126 * c_[0] + 0.7152 * c_[1] + 0.0722 * c_[2] > 0.45:
            if KIND == "air":
                pb.inputs["Base Color"].default_value = (0.56, 0.57, 0.58, 1)
                pb.inputs["Metallic"].default_value = 0.85
                pb.inputs["Roughness"].default_value = 0.33
            else:
                pb.inputs["Base Color"].default_value = (0.085, 0.09, 0.095, 1)
                pb.inputs["Metallic"].default_value = 0.35
                pb.inputs["Roughness"].default_value = 0.6
if KIND == "sub":   # 07.12: в UE подлодка оставалась белой → один общий материал тёмной стали, без цветов вершин
    steel = bpy.data.materials.new("SubSteel"); steel.use_nodes = True
    pb_ = next(n for n in steel.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    pb_.inputs["Base Color"].default_value = (0.1, 0.105, 0.1, 1)
    pb_.inputs["Metallic"].default_value = 0.4; pb_.inputs["Roughness"].default_value = 0.55
    for o in meshes:
        o.data.materials.clear(); o.data.materials.append(steel)
        for ca in list(getattr(o.data, "color_attributes", [])):
            o.data.color_attributes.remove(ca)
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
ext = hi - lo
k = LEN / max(ext.x, ext.y, 1e-6)
ax = 0 if ext.x >= ext.y else 1
vs = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
L0, L1 = lo[ax], hi[ax]
band = 0.15 * (L1 - L0)
top_lo = max((v.z for v in vs if v[ax] < L0 + band), default=lo.z)
top_hi = max((v.z for v in vs if v[ax] > L1 - band), default=lo.z)
if KIND == "air":     # киль у хвоста → нос с другой стороны
    fwd = -1 if top_hi > top_lo else 1
else:                 # ствол/надстройка выше у переда
    fwd = 1 if top_hi > top_lo + 0.05 * ext.z else (-1 if top_lo > top_hi + 0.05 * ext.z else 1)
if SUBJ.get("fwd") in (1, -1):   # модель с известным носом (models.json / план)
    fwd = int(SUBJ["fwd"])
fdir = Vector((0, 0, 0)); fdir[ax] = fwd

jet = bpy.data.objects.new("JET", None); sc.collection.objects.link(jet)
ctr = (lo + hi) / 2
base_z = {"air": 0.0, "ship": -0.12 * ext.z * k, "tank": 0.0, "sub": 0.0}[KIND]
yaw0 = math.atan2(fdir.x, fdir.y)
R0 = Matrix.Rotation(yaw0, 4, "Z")
for o in [o for o in sc.objects if o.parent is None and o is not jet]:
    mw = o.matrix_world.copy()
    o.parent = jet
    o.matrix_world = R0 @ Matrix.Translation((0, 0, base_z + (0 if KIND == "air" else (ctr.z - lo.z) * k))) \
        @ Matrix.Scale(k, 4) @ Matrix.Translation(-ctr) @ mw
bpy.context.view_layer.update()
V = [o.matrix_world @ v.co for o in jet.children_recursive if o.type == "MESH" for v in o.data.vertices]
ymin = min(v.y for v in V); ymax = max(v.y for v in V); zmin = min(v.z for v in V); zmax = max(v.z for v in V)
xmax = max(abs(v.x) for v in V)
H = zmax - zmin


# ---------- 07.12: посадка по ватерлинии (корабль/подлодка) ----------
def _pctl(a, q):
    a = sorted(a)
    return a[int(min(max(q, 0), 1) * (len(a) - 1))] if a else None


def _is_red(m):
    try:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                bc = n.inputs["Base Color"]
                if bc.is_linked:
                    return False
                r, g, b = bc.default_value[:3]
                return r > 0.1 and r > 1.7 * g and r > 1.7 * b
    except Exception:
        pass
    return False


def deck_height():
    """Высота палубы над килем: верх корпуса в полосах без надстроек и мачт."""
    Ln = ymax - ymin
    if KIND == "sub":   # перед и за рубкой (15–35% от середины)
        ym = (ymin + ymax) / 2
        zs = [v.z for v in V if 0.15 * Ln < abs(v.y - ym) < 0.35 * Ln and abs(v.x) < 0.08 * Ln]
        return (_pctl(zs, 0.9) or zmin + 0.6 * H) - zmin
    zs = [v.z for v in V if (ymin + 0.05 * Ln < v.y < ymin + 0.12 * Ln) or (ymax - 0.12 * Ln < v.y < ymax - 0.05 * Ln)]
    return (_pctl(zs, 0.85) or zmin + 0.4 * H) - zmin


DECK_H = deck_height() if KIND in ("ship", "sub") else 0.0
WL_SRC = "draft"
if KIND == "ship":
    redz = []
    for o in jet.children_recursive:
        if o.type != "MESH":
            continue
        mats = o.data.materials; mw = o.matrix_world
        for pg in o.data.polygons:
            if pg.material_index < len(mats) and _is_red(mats[pg.material_index]):
                redz.extend((mw @ o.data.vertices[i].co).z for i in pg.vertices)
    wl = zmin + 0.33 * DECK_H
    if len(redz) > 30:
        rt = _pctl(redz, 0.97) - zmin
        if 0.12 * DECK_H < rt < 0.65 * DECK_H:
            wl = zmin + rt + 0.02 * DECK_H; WL_SRC = "red"
    for o in list(jet.children):
        o.matrix_world = Matrix.Translation((0, 0, -wl)) @ o.matrix_world
    bpy.context.view_layer.update()
    V = [o.matrix_world @ v.co for o in jet.children_recursive if o.type == "MESH" for v in o.data.vertices]
    zmin = min(v.z for v in V); zmax = max(v.z for v in V)
if KIND in ("ship", "sub"):
    print("VEHWL waterline", KIND, WL_SRC, "deck", round(DECK_H, 2), "H", round(H, 2), "zmin", round(zmin, 2))


def pct(a, q):
    a = sorted(a)
    return a[int(clamp(q, 0, 1) * (len(a) - 1))] if a else 0.0


# характерные точки (в осях техники: нос +Y)
tail = [v for v in V if v.y < ymin + 0.06 * LEN and abs(v.x) < 0.12 * LEN] or V
NOZZLE = Vector((0, ymin, pct([v.z for v in tail], 0.35)))
if KIND == "air":   # 06.12: у стреловидного киля самая задняя точка — верх киля; сопло — по оси фюзеляжа
    body = [v for v in V if abs(v.x) < 0.04 * LEN and -0.2 * LEN < v.y < 0.2 * LEN]
    if body:
        zc = pct([v.z for v in body], 0.5)
        pipe = [v for v in V if abs(v.x) < 0.06 * LEN and abs(v.z - zc) < 0.05 * LEN]
        if pipe:
            NOZZLE = Vector((0, min(v.y for v in pipe), zc))
NOSE = Vector((0, ymax, pct([v.z for v in V if v.y > ymax - 0.08 * LEN] or [0], 0.5)))
front = [v for v in V if v.y > ymax - 0.04 * LEN] or V
MUZZLE = Vector((sum(v.x for v in front) / len(front), ymax, sum(v.z for v in front) / len(front)))
DECK = Vector((0, -0.3 * LEN, pct([v.z for v in V if v.y < -0.15 * LEN] or [zmax], 0.85)))
FUNNELS = []
if KIND == "ship":   # трубы: высокий широкий выступ в средней части (мачта — тонкая, её пропускаем)
    mid = [v for v in V if abs(v.y) < 0.3 * LEN and v.z > zmin + 0.35 * H]
    bins = {}
    for v in mid:
        bins.setdefault(int((v.y + LEN) / (0.025 * LEN)), []).append(v)
    cand = []
    for b, lst in bins.items():
        lst.sort(key=lambda v: -v.z)
        zt = lst[0].z
        while zt > zmin + 0.4 * H:
            sl = [v.x for v in lst if zt - 0.012 * LEN <= v.z <= zt]
            if sl and max(sl) - min(sl) >= 0.022 * LEN:
                cand.append((zt, (b + 0.5) * 0.025 * LEN - LEN, sum(sl) / len(sl)))
                break
            zt -= 0.004 * LEN
    cand.sort(reverse=True)
    for zt, y, x in cand:
        if all(abs(y - f.y) > 0.06 * LEN for f in FUNNELS) and zt > cand[0][0] - 0.08 * H:
            FUNNELS.append(Vector((x, y, zt)))
        if len(FUNNELS) >= 3:
            break
TURRETS = [Vector((0, ymax - f * LEN, zmin + 0.62 * H if KIND == "ship" else 0)) for f in (0.22, 0.3)] if KIND == "ship" else []

# ---------- подвижные детали (06.12): винты → размытый диск, башня танка, ствол, гусеницы ----------
MOBJ = [o for o in jet.children_recursive if o.type == "MESH"]


def bbw(o):
    q = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return Vector([min(v[i] for v in q) for i in range(3)]), Vector([max(v[i] for v in q) for i in range(3)])


PARTS = {}        # имя объекта → функция t → матрица (оси техники)
HIDE = set()      # спрятать (масштаб 0)
TRACKS = []       # гусеницы: в UE текстура бежит
PROPDISCS = []
PROPRE = re.compile(r"prop|propel|blade|airscrew|rotor|винт", re.I)
if KIND == "air":
    props = [o for o in MOBJ if any(PROPRE.search(x) for x in chain(o)) and not re.search(r"spinner|hub|cone", o.name, re.I)]
    cl = []
    for o in props:
        a_, b_ = bbw(o); c_ = (a_ + b_) / 2
        for g in cl:
            if abs(g["c"].x - c_.x) < 0.06 * LEN and abs(g["c"].z - c_.z) < 0.06 * LEN:
                g["o"].append(o); g["lo"] = Vector(map(min, g["lo"], a_)); g["hi"] = Vector(map(max, g["hi"], b_)); break
        else:
            cl.append({"c": c_, "o": [o], "lo": a_, "hi": b_})
    for g in cl:
        r_ = max(g["hi"].x - g["lo"].x, g["hi"].z - g["lo"].z) / 2
        if r_ < 0.03 * LEN or r_ > 0.4 * LEN:
            continue
        c_ = (g["lo"] + g["hi"]) / 2
        HIDE.update(o.name for o in g["o"])
        cyl = bmesh.new(); bmesh.ops.create_cone(cyl, cap_ends=True, segments=32, radius1=r_, radius2=r_, depth=0.003 * LEN)
        me = bpy.data.meshes.new("propdisc"); cyl.to_mesh(me); cyl.free()
        me.materials.append(bpy.data.materials.get("propdisc") or bpy.data.materials.new("propdisc"))
        dk = bpy.data.objects.new(f"propdisc{len(PROPDISCS)}", me); sc.collection.objects.link(dk); dk.parent = jet
        dk.matrix_world = Matrix.Translation(c_) @ Matrix.Rotation(math.radians(90), 4, "X")
        PROPDISCS.append(c_)
TURRET, BARREL, TPIV = [], [], None
if KIND == "tank":
    TRACKS = [o.name for o in MOBJ if any(re.search(r"track|гусен|caterp|chain", x, re.I) for x in chain(o))]
    htop = zmin + 0.5 * H
    up = [o for o in MOBJ if bbw(o)[0].z >= htop]
    nv = sum(len(o.data.vertices) for o in up); tot = sum(len(o.data.vertices) for o in MOBJ) or 1
    if up and 0.04 * tot < nv < 0.65 * tot:
        TURRET = up
        BARREL = [o for o in up if bbw(o)[1].y > ymax - 0.06 * LEN]
        body = [o for o in up if o not in BARREL] or up
        w_ = sum(len(o.data.vertices) for o in body) or 1
        TPIV = sum(((bbw(o)[0] + bbw(o)[1]) / 2 * len(o.data.vertices) for o in body), Vector()) / w_
        TPIV.z = 0

        def join(objs, name):   # одна деталь вместо сотен (ключи и json меньше)
            if len(objs) < 2:
                if objs:
                    objs[0].name = name
                return objs
            bpy.ops.object.select_all(action="DESELECT")
            for o in objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = objs[0]
            bpy.ops.object.join()
            o = bpy.context.view_layer.objects.active
            o.name = name
            return [o]
        BARREL = join(BARREL, "tbarrel")
        TURRET = join([o for o in TURRET if o.name != "tbarrel" and o not in BARREL], "turret") + BARREL
        MOBJ = [o for o in jet.children_recursive if o.type == "MESH"]

# ---------- траектория ----------
G = 9.81
PRE = 12.0   # история до начала ролика (дым/кильватер уже тянутся)
if KIND == "air":
    VEL = 85.0 if "prop" in ENGINE or "piston" in ENGINE else 105.0
elif KIND == "ship":
    VEL = min(15.0, 6 + LEN / 30)
elif KIND == "sub":
    VEL = 4.5
else:
    VEL = 5.0
PSI0 = math.atan2(SUN.y, SUN.x) + math.radians(135)   # солнце справа-сзади: бок и корма освещены


def dpsi(t):
    if KIND == "air":
        return 0.03 * math.sin(2 * math.pi * t / 23 + 0.6) + 0.012 * math.sin(2 * math.pi * t / 9.5)
    if KIND == "ship":
        return 0.006 * math.sin(2 * math.pi * t / 41)
    if KIND == "sub":
        return 0.011 * math.sin(2 * math.pi * t / 37)
    return 0.05 * math.sin(2 * math.pi * t / 15) + 0.025 * math.sin(2 * math.pi * t / 33 + 1)


DT = 1.0 / FPS
NT = int((T + PRE + 2) * FPS) + 2
PATH = []   # (t, x, y, psi)
x = y = 0.0; psi = PSI0
for i in range(NT):
    t = -PRE + i * DT
    PATH.append((t, x, y, psi))
    psi += dpsi(t) * DT
    x += VEL * math.cos(psi) * DT; y += VEL * math.sin(psi) * DT
# центр ролика — в начало координат (меньше чисел в UE)
cx = sum(p[1] for p in PATH) / len(PATH); cy = sum(p[2] for p in PATH) / len(PATH)
PATH = [(t, x - cx, y - cy, s) for t, x, y, s in PATH]


def path(t):
    f = clamp((t + PRE) / DT, 0, NT - 1.001)
    i = int(f); u = f - i
    a, b = PATH[i], PATH[i + 1]
    return a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, a[3] + (b[3] - a[3]) * u


kd = kdtree.KDTree(len(PATH) // 6 + 1)
for i, p in enumerate(PATH[::6]):
    kd.insert((p[1], p[2], 0), i)
kd.balance()


def pdist(x, y):
    return kd.find((x, y, 0))[2]


# ---------- рельеф ----------
LAND = KIND == "tank" or (KIND == "air" and not re.search(r"\b(sea|ocean|carrier|navy|naval|pacific|atlantic|island|"
                                                          r"flying boat|seaplane|torpedo|ship)\b", " ".join(scene_text(s) for s in D["scenes"]) + " " + str(SUBJ.get("category") or ""), re.I))


# v3 (21.12): место события — судья браковал «общий зелёный луг» для Синая и зимы. Пустыня / снег / трава — по тексту ролика.
_ALLTXT = " ".join(scene_text(s) for s in D["scenes"]) + " " + " ".join(str(SUBJ.get(k_) or "") for k_ in ("category", "country", "camo", "name")) \
    + " " + str(D.get("header") or "")
BIOME = "grass"
if LAND:
    if re.search(r"\b(desert|sinai|sahara|north africa|iraq|kuwait|israel|egypt|libya|afghan\w*|sand|gulf war|el alamein|tunisia|"
                 r"syria|lebanon|yom kippur|six.day|iran|arab\w*|nevada|mojave|kandahar)\b", _ALLTXT, re.I):
        BIOME = "desert"
    elif re.search(r"\b(winter|snow\w*|arctic|finland|finnish|stalingrad|siberia\w*|frozen|blizzard|ardennes|bulge|moscow|"
                   r"leningrad|norway|alaska|antarctic\w*|frost)\b", _ALLTXT, re.I):
        BIOME = "snow"


def n2(x, y, s, o=0.0):
    return noise.noise(Vector((x / s + o, y / s - o, 0.37 + o)))


def hraw(x, y):
    if KIND == "tank":
        d = pdist(x, y)
        # 06.12: у дороги поле почти ровное (в UE рельеф может сдвинуться при импорте — танк не висит и не тонет), холмы дальше 120 м
        fl = clamp((d - 120) / 200, 0, 1)
        near = 0.15 * n2(x, y, 11, 3) + fl * (1.4 * n2(x, y, 45) + 4 * n2(x, y, 260, 7))
        far = 22 * max(0.0, n2(x, y, 520, 5) + 0.3) * clamp((d - 150) / 250, 0, 1)
        if BIOME != "grass":   # v3: пустыня/снег без ёлок выглядели пустым столом — барханы и гряды ближе и выше
            far = 38 * max(0.0, n2(x, y, 300, 5) + 0.35) * clamp((d - 70) / 160, 0, 1) + 3.0 * n2(x, y, 60, 2) * clamp((d - 25) / 60, 0, 1)
        return near + far
    rid = (1 - abs(n2(x, y, 2200, 5))) ** 2.2   # хребты (Корея: зелёные горы)
    return 40 * n2(x, y, 1400) + 14 * n2(x, y, 420, 2) + 3 * n2(x, y, 110, 4) + 90 * max(0.0, n2(x, y, 3000, 9)) ** 1.5 + 330 * rid


BX0 = min(p[1] for p in PATH); BX1 = max(p[1] for p in PATH); BY0 = min(p[2] for p in PATH); BY1 = max(p[2] for p in PATH)
MARG = 3500.0 if KIND == "air" else 450.0
TX0, TX1, TY0, TY1 = BX0 - MARG, BX1 + MARG, BY0 - MARG, BY1 + MARG
H0 = 1.0   # рельеф выше «земли-плоскости» UE (z=-0.6 м)
HUP = 60.0 if KIND == "air" else 7.0


def hter(x, y):
    e = min(x - TX0, TX1 - x, y - TY0, TY1 - y)
    fall = clamp(e / (0.2 * MARG), 0, 1)
    fall = fall * fall * (3 - 2 * fall)
    return H0 + (HUP + hraw(x, y)) * fall


def ground(x, y):
    return hter(x, y) if LAND else 0.0


terrain = None
if LAND:
    cell = 30.0 if KIND == "air" else 3.0
    nx = int((TX1 - TX0) / cell) + 1; ny = int((TY1 - TY0) / cell) + 1
    me = bpy.data.meshes.new("terrain")
    verts = [(TX0 + i * cell, TY0 + j * cell, hter(TX0 + i * cell, TY0 + j * cell)) for j in range(ny) for i in range(nx)]
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(ny - 1) for i in range(nx - 1)]
    me.from_pydata(verts, [], faces); me.update()
    for p_ in me.polygons:
        p_.use_smooth = True
    mt = bpy.data.materials.new("terrain"); me.materials.append(mt)
    terrain = bpy.data.objects.new("terrain", me); sc.collection.objects.link(terrain)

# ---------- ёлки (HISM в UE) ----------
TREES = {}
tree_me = []
cards = ASSETS + "polyhaven/fir_cards.json"
if LAND and BIOME != "desert" and os.path.exists(cards):
    for ci, c in enumerate(json.load(open(cards))):
        m = bpy.data.materials.new(f"fir{ci}"); m.use_nodes = True; nt = m.node_tree; pb = nt.nodes["Principled BSDF"]
        ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = bpy.data.images.load(ASSETS + "polyhaven/" + c["file"])
        nt.links.new(ti.outputs["Color"], pb.inputs["Base Color"]); nt.links.new(ti.outputs["Alpha"], pb.inputs["Alpha"])
        try:
            m.surface_render_method = "DITHERED"
        except Exception:  # noqa: BLE001
            m.blend_method = "CLIP"
        me = bpy.data.meshes.new(f"fircard{ci}"); bm = bmesh.new(); uv = bm.loops.layers.uv.new()
        w2, h = c["w"] / 2, c["h"]
        for ang in (0, math.pi / 2):
            ca, sa = math.cos(ang), math.sin(ang)
            q = [bm.verts.new((-w2 * ca, -w2 * sa, 0)), bm.verts.new((w2 * ca, w2 * sa, 0)),
                 bm.verts.new((w2 * ca, w2 * sa, h)), bm.verts.new((-w2 * ca, -w2 * sa, h))]
            f = bm.faces.new(q)
            for lp, (u_, v_) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                lp[uv].uv = (u_, v_)
        bm.to_mesh(me); bm.free(); me.materials.append(m); tree_me.append(me)
        smp = bpy.data.objects.new("TREE_" + me.name, me); sc.collection.objects.link(smp)
        smp.location = (0, 0, -60000 - 50 * ci)


def tree_pose(x, y, s, rz):
    return ue_pose(Matrix.Translation((x, y, ground(x, y) - 0.3)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Scale(s, 4))


def ue_pose(m):
    t = m.to_translation(); Rn = m.to_3x3().normalized(); s = m.to_3x3().to_scale()
    C = lambda v: Vector((v.x, -v.y, v.z))
    X = C(Rn.col[0]); Y = -C(Rn.col[1]); Z = C(Rn.col[2])
    pitch = math.degrees(math.atan2(X.z, math.hypot(X.x, X.y))); yw = math.degrees(math.atan2(X.y, X.x))
    sy, cy = math.sin(math.radians(yw)), math.cos(math.radians(yw)); SY = Vector((-sy, cy, 0))
    roll = math.degrees(math.atan2(Z.dot(SY), Y.dot(SY)))
    return [round(t.x * 100, 2), round(-t.y * 100, 2), round(t.z * 100, 2), round(roll, 3), round(pitch, 3), round(yw, 3),
            round(s.x, 4), round(s.y, 4), round(s.z, 4)]


if tree_me:
    budget = 32000 if KIND == "air" else 4000   # танк: степь/поля, лес — редкими островками
    rx0, rx1, ry0, ry1 = (TX0 + 0.1 * MARG, TX1 - 0.1 * MARG, TY0 + 0.1 * MARG, TY1 - 0.1 * MARG)
    if KIND == "air":   # лес там, где его видно: вдоль трассы ± 1.8 км
        rx0, rx1, ry0, ry1 = BX0 - 1800, BX1 + 1800, BY0 - 1800, BY1 + 1800
    tries = 0
    while sum(len(v) for v in TREES.values()) < budget and tries < budget * 12:
        tries += 1
        x = RND.uniform(rx0, rx1); y = RND.uniform(ry0, ry1)
        d = pdist(x, y)
        if KIND == "tank":
            if d < 16:
                continue
            dens = 0.8 if n2(x, y, 90, 1) > 0.3 else (0.02 if d < 60 else 0.0)
        else:
            dens = 0.9 if n2(x, y, 380, 1) > -0.05 else 0.04
        if RND.random() > dens:
            continue
        me = tree_me[RND.randrange(len(tree_me))]
        TREES.setdefault(me.name, []).append(tree_pose(x, y, RND.uniform(0.75, 1.25), RND.uniform(0, 6.28)))
    if KIND == "tank":   # кусты у дороги (маленькие ёлочки) — параллакс у камеры
        for _ in range(600):
            x = RND.uniform(BX0 - 120, BX1 + 120); y = RND.uniform(BY0 - 120, BY1 + 120)
            if pdist(x, y) < 9:
                continue
            me = tree_me[RND.randrange(len(tree_me))]
            TREES.setdefault(me.name, []).append(tree_pose(x, y, RND.uniform(0.1, 0.22), RND.uniform(0, 6.28)))

# ---------- подлодка: глубина по сюжету (06.12) ----------
T_UP = T_DN = T_BOMB = None
LEAK = None
ZS = -max(0.3 * H, DECK_H - 0.7)   # 07.12: над водой только рубка и верх корпуса (палуба ~0.7 м)
ZD = -(H + 9.0)           # киль на перископной/рабочей глубине


def smooth(u):
    u = clamp(u, 0, 1)
    return u * u * (3 - 2 * u)


if KIND == "sub":
    def _find(rx, after=-1.0):
        return next((s for s in D["scenes"] if s["s"] > after and re.search(rx, scene_text(s), re.I)), None)
    s_up = _find(r"\bsurfac\w*")
    if s_up:
        T_UP = s_up["s"] + 0.4
        s_dn = _find(r"\b(scuttl\w*|sank|sunk|sink\w*|wreck\w*|lies|went down)\b", after=s_up["s"])
        if s_dn:
            T_DN = max(s_dn["s"] + 2.5, T_UP + 7)
        s_b = _find(r"\bbomb\w*|\bdepth charge\w*|\battack\w*")
        if s_b:
            T_BOMB = max(s_b["s"] + 3.2, T_UP + 3.0)
    s_l = _find(r"\b(batter\w*|chlorine|flood\w*|leak\w*|water (?:reach|pour|rush)\w*)")
    if s_l:
        LEAK = (s_l["s"], s_l["e"])


def depth(t):
    zd = ZD - 4 * (0.5 - 0.5 * math.cos(2 * math.pi * t / 45))
    if T_UP is None or t < T_UP:
        return zd
    z = zd + (ZS - zd) * smooth((t - T_UP) / 3.0) + 0.14 * H * math.sin(math.pi * clamp((t - T_UP - 2.0) / 1.8, 0, 1))
    if T_DN is not None and t > T_DN:
        u = t - T_DN
        z = ZS - (1.6 * u * u if u < 2.5 else 10.0 + 2.0 * (u - 2.5))
    return z


def submerged(t):
    return depth(t) + H < -1.6


# ---------- поза техники ----------


_PC = {}
_AZ = {}
SINK_T = None


def air_g(kk):   # высший рельеф в окне ±4 с вокруг kk/10 с (с весом к краям)
    if kk not in _AZ:
        g = 0.0
        if LAND:
            for dt_ in range(-8, 9):
                x_, y_, _ = path(kk / 10 + dt_ * 0.5)
                g = max(g, ground(x_, y_) * (1 - abs(dt_) / 12))
        _AZ[kk] = g
    return _AZ[kk]


def air_z(t):   # 150 м над рельефом, лёгкая волна
    f_ = math.floor(t * 10); u = t * 10 - f_
    a_ = air_g(f_); b_ = air_g(f_ + 1)
    return 150 + 18 * math.sin(2 * math.pi * t / 17) + a_ + (b_ - a_) * u


def pose(t):
    kk = round(t, 5)
    if kk in _PC:
        return _PC[kk]
    r = _pose(t)
    if len(_PC) < 400000:
        _PC[kk] = r
    return r


def _pose(t):
    x, y, psi = path(t)
    F = Vector((math.cos(psi), math.sin(psi), 0)); Rt = Vector((math.sin(psi), -math.cos(psi), 0))
    pitch = roll = 0.0
    if KIND == "air":
        z = air_z(t)
        pitch = math.atan2(air_z(t + 0.1) - air_z(t - 0.1), 0.2 * VEL)
        roll = -math.atan(VEL * dpsi(t) / G)   # + крен вправо (правое крыло вниз) при повороте вправо
        roll = clamp(roll, -math.radians(28), math.radians(28))
    elif KIND == "ship":
        z = 0.25 * math.sin(2 * math.pi * t / 7.3)
        roll = math.radians(1.6 * math.sin(2 * math.pi * t / 8.7))
        pitch = math.radians(0.8 * math.sin(2 * math.pi * t / 6.1 + 1))
        if SINK_T is not None and t > SINK_T:   # после взрыва: корма уходит под воду, нос задирается
            u_ = t - SINK_T
            z -= 0.9 * u_ + 0.04 * u_ * u_
            pitch += math.radians(min(28.0, 0.12 * u_ * u_ + 0.6 * u_))
            roll += math.radians(min(12.0, 0.5 * u_))
    elif KIND == "sub":
        z = depth(t)
        dz = (depth(t + 0.05) - depth(t - 0.05)) / 0.1
        pitch = clamp(math.atan2(dz, VEL), -math.radians(22), math.radians(22))
        if T_DN is not None and t > T_DN:
            pitch -= math.radians(9) * smooth((t - T_DN) / 4)
        wb = clamp(1 - abs(z - ZS) / 2.0, 0, 1)   # у поверхности — качка
        z += wb * 0.3 * math.sin(2 * math.pi * t / 6.3)
        roll = math.radians(0.6 * math.sin(2 * math.pi * t / 11) + wb * 1.5 * math.sin(2 * math.pi * t / 7.9))
    else:
        hf = ground(x + F.x * 0.4 * LEN, y + F.y * 0.4 * LEN); hb = ground(x - F.x * 0.4 * LEN, y - F.y * 0.4 * LEN)
        hr = ground(x + Rt.x * 0.25 * LEN, y + Rt.y * 0.25 * LEN); hl = ground(x - Rt.x * 0.25 * LEN, y - Rt.y * 0.25 * LEN)
        z = min((hf + hb + hr + hl) / 4, ground(x, y) + 0.05) + 0.012 * math.sin(t * 13)   # в ложбине не висит
        pitch = math.atan2(hf - hb, 0.8 * LEN) + math.radians(0.25 * math.sin(t * 5.3))
        roll = math.atan2(hl - hr, 0.5 * LEN)
    M = Matrix.Translation((x, y, z)) @ Matrix.Rotation(psi - math.pi / 2, 4, "Z") @ Matrix.Rotation(pitch, 4, "X") \
        @ Matrix.Rotation(roll, 4, "Y")
    return M, Vector((x, y, z)), F, Rt, psi


# ---------- планы и камера ----------
CYCLE = {"air": ["chase", "pass", "orbit", "side", "front", "below"],
         "ship": ["aerial", "bowq", "stern", "orbit", "high", "low", "front"],
         "tank": ["follow", "front", "drone", "pass", "orbit", "side"],
         "sub": ["side", "aerial", "low", "stern", "orbit"]}[KIND]
UCYCLE = ["uside", "ufront", "ustern", "ubelow", "uorbit"]
VIEWMAP = {"air": {"hero": "chase", "quarter": "orbit", "side": "side", "stern": "chase", "rear": "chase", "low": "pass",
                   "front": "front", "top": "orbit"},
           "ship": {"hero": "aerial", "quarter": "orbit", "side": "side", "stern": "stern", "rear": "stern", "low": "low",
                    "front": "front", "top": "aerial"},
           "tank": {"hero": "follow", "quarter": "orbit", "side": "side", "stern": "follow", "rear": "follow", "low": "front",
                    "front": "front", "top": "drone"},
           "sub": {}}[KIND]
SHOTS = []   # (s, e, mode, side, events)
# события сюжета: взрыв/пожар — одна сцена (больше совпадений, при равенстве — позже), выстрелы — до 3 сцен
_fc = [len(FIRE.findall(scene_text(s))) for s in D["scenes"]]
_bc = [len(BOOM.findall(scene_text(s))) for s in D["scenes"]]
BOOM_SC = max(range(len(_bc)), key=lambda i: (_bc[i], i)) if any(_bc) else -1
FIRE_SC = set(sorted((i for i in range(len(_fc)) if _fc[i] and i != BOOM_SC), key=lambda i: (-_fc[i], i))[:3])
ci = 0
prev = None
recent = []   # v3: судья — «одни и те же два ракурса»; ракурс не повторяется, пока не прошли 3 других
for si, s in enumerate(D["scenes"]):
    txt = scene_text(s)
    ev = {"fire": si in FIRE_SC, "boom": si == BOOM_SC}
    dur = s["e"] - s["s"]
    n = max(1, int(math.ceil(dur / 4.0)))   # v3: план 2–4 с (было до 5)
    for j in range(n):
        a = s["s"] + dur * j / n; b = s["s"] + dur * (j + 1) / n
        under = KIND == "sub" and all(submerged(q) for q in (a, (a + b) / 2, b))
        cyc = UCYCLE if under else CYCLE
        mode = VIEWMAP.get(str(s.get("view") or ""), None) if j == 0 and not under else None
        if mode is None or mode in recent[-3:]:
            for _ in range(len(cyc)):
                mode = cyc[ci % len(cyc)]; ci += 1
                if mode not in recent[-min(3, len(cyc) - 1):]:
                    break
        recent.append(mode)
        _, _, _, Rt, _ = pose((a + b) / 2)
        side = 1 if Rt.dot(SUN) >= 0 else -1   # камера со стороны солнца
        SHOTS.append({"s": a, "e": b, "mode": mode, "side": side, "ev": ev, "scene": si, "j": j, "under": under,
                      "fill": 0.95 if len(SHOTS) % 4 == 2 else 0.84})   # v3: каждый 4-й план — крупно, до краёв кадра
        prev = mode
if SHOTS:
    SHOTS[-1]["e"] = max(SHOTS[-1]["e"], T + 1)
if KIND == "ship" and BOOM_SC >= 0:   # корабль тонет после взрыва (Худ, 1941)
    SINK_T = D["scenes"][BOOM_SC]["s"] + 3.0
    _PC.clear()
LENS = {"air": 32.0, "ship": 30.0, "tank": 26.0, "sub": 26.0}[KIND]


# v3 (21.12): [SIZE] — техника 60–80 % ширины кадра. Раньше расстояния камеры были «на глаз» в длинах корпуса: в вертикальном
# кадре общий план давал 35–40 % ширины, а боковой — обрезок борта с катками. Теперь камера сама подходит/отходит по линии взгляда,
# пока габариты техники не займут нужную долю кадра (плёнка 20.25×36 мм, как в ue_jet: sensor_h 36).
SW, SH = 20.25, 36.0
_JI = jet.matrix_world.inverted()
_zt = pct([v.z for v in V], 0.99); _xm = pct([abs(v.x) for v in V], 0.995)   # без антенн и мачт-иголок: они не «размер техники»
BOX = [_JI @ Vector((sx_ * _xm, y_, z_)) for sx_ in (-1, 1) for y_ in (ymin, ymax) for z_ in (zmin, _zt)]
NOFIT = {"tank": {"front"}, "ship": {"low"}, "sub": {"low"}, "air": {"pass"}}[KIND]   # камера стоит, техника проходит мимо


def frame_fill(c, tgt, M, lens):
    d = tgt - c
    if d.length < 1e-3:
        return None
    d.normalize()
    r = d.cross(Vector((0, 0, 1)))
    if r.length < 1e-4:
        return None
    r.normalize(); up = r.cross(d)
    xs, ys = [], []
    for q in BOX:
        v = (M @ q) - c; z = v.dot(d)
        if z < 0.05 * LEN:
            return None
        xs.append(v.dot(r) / z); ys.append(v.dot(up) / z)
    return (max(xs) - min(xs)) * lens / SW, (max(ys) - min(ys)) * lens / SH


def fit_cam(c, tgt, M, lens, want):
    for _ in range(5):
        ff = frame_fill(c, tgt, M, lens)
        if not ff:
            break
        cur = max(ff[0], ff[1] * 1.3)   # по высоте — не больше ~60 % кадра: сверху заголовок, снизу субтитры
        k_ = clamp(cur / want, 0.5, 2.0)
        if abs(k_ - 1) < 0.02:
            break
        c = tgt + (c - tgt) * k_
    return c


def cam_at(t, sh):
    L = LEN
    u = clamp((t - sh["s"]) / max(0.1, sh["e"] - sh["s"]), 0, 1)
    sd = sh["side"]; mode = sh["mode"]
    M, p, F, Rt, psi = pose(t)
    lens = LENS
    tgt = p.copy()

    def off(r, f, up, tt=None):
        if tt is None:
            return p + Rt * (r * sd) + F * f + Vector((0, 0, up))
        _, pp, FF, RR, _ = pose(tt)
        return pp + RR * (r * sd) + FF * f + Vector((0, 0, up))

    if KIND == "air":
        if mode == "chase":
            _, pl, Fl, Rl, _ = pose(t - 0.45)
            c = p + Rl * (sd * (0.6 - 0.3 * u) * L) - Fl * (1.45 + 0.2 * u) * L + Vector((0, 0, 0.3 * L))
            tgt = p + F * 0.35 * L
        elif mode == "pass":
            c = off(1.0 * L, (2.2 - 4.2 * u) * L, -0.18 * L)
        elif mode == "orbit":
            a = math.radians(-60 + 120 * u) * sd
            d = Vector((math.cos(psi - math.pi / 2 * sd + a), math.sin(psi - math.pi / 2 * sd + a), 0))
            c = p + d * 1.6 * L + Vector((0, 0, 0.22 * L))
        elif mode == "side":
            c = off(1.5 * L, (0.5 - 1.0 * u) * L, 0.12 * L)
        elif mode == "front":
            c = off(0.55 * L, (1.9 - 0.35 * u) * L, 0.1 * L)
        else:   # below: снизу-сбоку, самолёт на фоне неба и гор
            c = off(0.9 * L, (1.2 - 2.2 * u) * L, -0.75 * L); lens = 26.0
    elif KIND == "sub" and sh.get("under"):   # под водой: камера рядом, в мути
        lens = 22.0
        hc = p + Vector((0, 0, 0.35 * H))
        tgt = hc.copy()
        if mode == "uside":
            c = off(0.42 * L, (0.25 - 0.5 * u) * L, 0.3 * H)
        elif mode == "ufront":   # нос идёт на камеру
            c = off(0.3 * L, (0.85 - 0.22 * u) * L, 0.5 * H); tgt = hc + F * 0.2 * L
        elif mode == "ustern":   # винты и пузыри
            c = off(0.22 * L, -(0.68 - 0.08 * u) * L, 0.35 * H); tgt = hc - F * 0.12 * L
        elif mode == "ubelow":   # снизу: корпус на фоне светлой поверхности
            c = off(0.35 * L, (0.15 - 0.35 * u) * L, -0.42 * L); tgt = hc + Vector((0, 0, 0.08 * L))
        else:
            a = math.radians(-40 + 80 * u) * sd
            d = Vector((math.cos(psi - math.pi / 2 * sd + a), math.sin(psi - math.pi / 2 * sd + a), 0))
            c = p + d * 0.5 * L + Vector((0, 0, 0.3 * H))
        c.z = min(c.z, -3.0)
    elif KIND in ("ship", "sub"):
        if KIND == "sub":   # лодка короче корабля — надводные планы ближе
            L = 0.6 * LEN
        tgt = p + Vector((0, 0, 0.04 * L if KIND == "ship" else 0.5 * H))
        if mode == "aerial":
            c = off(0.7 * L, (0.4 - 0.5 * u) * L, 0.26 * L)
        elif mode == "side":
            c = off(0.85 * L, (0.3 - 0.45 * u) * L, 0.06 * L)
        elif mode == "bowq":   # нос крупно, 3/4 спереди, низко
            c = off(0.32 * L, (0.72 - 0.12 * u) * L, 0.05 * L); tgt = p + F * 0.18 * L + Vector((0, 0, 0.04 * L))
        elif mode == "high":   # высоко над кормой — палуба, трубы, кильватер
            c = off(0.42 * L, -(0.6 - 0.3 * u) * L, 0.42 * L); tgt = p + F * 0.08 * L
        elif mode == "low":   # камера неподвижна над водой — корабль проходит мимо
            tm = sh["s"] + 0.8 * (sh["e"] - sh["s"])
            _, pm, Fm, Rm, _ = pose(tm)
            c = pm + Rm * (sd * 0.62 * L) + Fm * 0.25 * L + Vector((0, 0, 4.0))
            tgt = p + F * 0.12 * L + Vector((0, 0, 0.05 * L))
        elif mode == "stern":   # корма и кильватер
            c = off(0.4 * L, -(1.05 - 0.15 * u) * L, 0.3 * L)
            tgt = p - F * 0.1 * L
        elif mode == "orbit":
            a = math.radians(-35 + 75 * u) * sd
            d = Vector((math.cos(psi - math.pi / 2 * sd + a), math.sin(psi - math.pi / 2 * sd + a), 0))
            c = p + d * 1.15 * L + Vector((0, 0, 0.2 * L))
        else:   # front: нос режет волну
            c = off(0.42 * L, (1.15 - 0.2 * u) * L, 0.06 * L)
            tgt = p + F * 0.25 * L
    else:
        tgt = p + Vector((0, 0, 0.18 * L))
        if mode == "follow":
            c = off(0.45 * L, -(0.85 + 0.35 * u) * L, 0.28 * L, t - 0.3)
        elif mode == "side":
            c = off(0.8 * L - 0.1 * L * u, (0.4 - 0.8 * u) * L, 0.15 * L)
        elif mode == "front":   # камера стоит у дороги — танк надвигается и проходит мимо
            tm = sh["s"] + 0.78 * (sh["e"] - sh["s"])
            _, pm, Fm, Rm, _ = pose(tm)
            c = pm + Rm * (sd * 0.6 * L) + Fm * 0.2 * L
            c.z = ground(c.x, c.y) + 0.12 * L
            tgt = p + Vector((0, 0, 0.15 * L))
        elif mode == "drone":
            a = math.radians(-25 + 50 * u) * sd
            d = Vector((math.cos(psi - math.pi / 2 * sd + a), math.sin(psi - math.pi / 2 * sd + a), 0))
            c = p + d * 1.1 * L + Vector((0, 0, 0.9 * L))
        elif mode == "orbit":
            a = math.radians(-50 + 80 * u) * sd
            d = Vector((math.cos(psi - math.pi / 2 * sd + a), math.sin(psi - math.pi / 2 * sd + a), 0))
            c = p + d * 0.95 * L + Vector((0, 0, 0.2 * L))
        else:   # pass: низкая камера едет медленнее танка — танк обгоняет
            c = off(0.75 * L, (0.9 - 1.9 * u) * L, 0.1 * L)
        c.z = max(c.z, ground(c.x, c.y) + 0.9)
    if mode not in NOFIT and not sh.get("under"):
        c = fit_cam(c, tgt, M, lens, sh.get("fill", 0.8) * (0.93 + 0.14 * u))   # и лёгкий наезд за план
    if KIND == "sub" and not sh.get("under"):
        c.z = max(c.z, 2.5)
    elif KIND not in ("air", "sub"):
        c.z = max(c.z, ground(c.x, c.y) + (2.0 if KIND == "ship" else 0.9))
    elif LAND:
        c.z = max(c.z, ground(c.x, c.y) + 8)
    d = (tgt - c).normalized()
    cm = d.to_track_quat("-Z", "Y").to_matrix().to_4x4(); cm.translation = c
    return cm, lens


# ---------- эффекты (пулы) ----------
POOLS = {}   # имя → [ [поза|None по слотам] на кадр ]


def emitter(name, src, t_on, t_off, interval, life, r0, r1, vel=(0, 0, 0), jit=0.0, flat=1.0, rise=0.0, seed=0):
    """частицы: слот j живёт life с, рождается в src(te) (мировая точка), летит vel+шум, растёт r0→r1, в конце гаснет."""
    K = min(int(math.ceil(life / interval)) + 1, int(math.ceil((t_off - t_on) / interval)) + 2)
    if K <= 0:
        return
    rr = random.Random(hash((name, seed)) & 0xFFFF)
    jits = [Vector((rr.uniform(-1, 1), rr.uniform(-1, 1), rr.uniform(-0.3, 1))) * jit for _ in range(K * 4)]
    lst = POOLS.setdefault(name, [[] for _ in range(NF)])
    for f in range(NF):
        t = f / FPS
        row = []
        mlast = int(math.floor((t - t_on) / interval))
        for j in range(K):
            m = mlast - ((mlast - j) % K)
            te = t_on + m * interval
            age = t - te
            if m < 0 or te > t_off or age < 0 or age >= life:
                row.append(None); continue
            p0 = src(te)
            if p0 is None:
                row.append(None); continue
            v = Vector(vel) + jits[m % len(jits)]
            pos = p0 + v * age + Vector((0, 0, rise * age))
            a = age / life
            r = r0 + (r1 - r0) * a
            if a > 0.75:
                r *= (1 - a) / 0.25
            row.append(ue_pose(Matrix.Translation(pos) @ Matrix.Diagonal((r, r, r * flat, 1))))
        lst[f].extend(row)


def wpt(local, te):
    """точка техники (в её осях) в мире в момент te"""
    M, *_ = pose(te)
    return M @ local


def flash_src(local, times, dur=0.1):
    def f(te):
        return wpt(local, te) if any(0 <= te - t0 < dur for t0 in times) else None
    return f


def sample_obj(name, rad=1.0):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad)
    me = bpy.data.meshes.new("POOL_" + name); bm.to_mesh(me); bm.free()
    for p_ in me.polygons:
        p_.use_smooth = True
    me.materials.append(bpy.data.materials.get(name) or bpy.data.materials.new(name))
    o = bpy.data.objects.new("POOL_" + name, me); sc.collection.objects.link(o)
    o.location = (0, 0, -50000 - 20 * len(POOLS))
    return o


L = LEN
EV = []
if KIND == "air":
    if "rocket" in ENGINE:   # 06.12: у реактивных диск сопла висел шариком у киля — только у ракетных
        cone = bmesh.new(); bmesh.ops.create_cone(cone, cap_ends=True, segments=16, radius1=0.026 * L, radius2=0.02 * L, depth=0.015 * L)
        me = bpy.data.meshes.new("nozzle"); cone.to_mesh(me); cone.free()
        me.materials.append(bpy.data.materials.new("rocketflame" if "rocket" in ENGINE else "nozzle"))
        nz = bpy.data.objects.new("nozzle", me); sc.collection.objects.link(nz); nz.parent = jet
        nz.matrix_world = Matrix.Translation(NOZZLE + Vector((0, -0.005 * L, 0))) @ Matrix.Rotation(math.radians(90), 4, "X")
    if "jet" in ENGINE or "rocket" in ENGINE or not ENGINE:
        emitter("exh", lambda te: wpt(NOZZLE + Vector((0, -0.08 * L, 0)), te), -PRE, T + 1, 1 / 30, 1.6, 0.03 * L, 0.22 * L, jit=1.0, seed=1)
    for sh in SHOTS:
        if sh["ev"]["fire"] and sh["j"] == 0:
            ts = [sh["s"] + 0.6 + 0.09 * i for i in range(int(min(2.5, sh["e"] - sh["s"] - 0.8) / 0.09))]
            for sx in (-0.05, 0.05):
                emitter("flash", flash_src(NOSE + Vector((sx * L, 0.02 * L, -0.05 * L)), ts, 0.05), ts[0] if ts else 0, ts[-1] if ts else -1,
                        1 / 30, 0.07, 0.05 * L, 0.03 * L, seed=int(sx * 100))
            EV.append(("fire", sh["s"]))
        if sh["ev"]["boom"] and sh["j"] == 0:
            emitter("fire", lambda te: wpt(Vector((0, -0.15 * L, 0)), te), sh["s"] + 0.4, sh["e"], 1 / 30, 0.5, 0.05 * L, 0.12 * L, jit=0.5, seed=7)
            emitter("bsmoke", lambda te: wpt(Vector((0, -0.25 * L, 0)), te), sh["s"] + 0.4, sh["e"], 1 / 20, 2.2, 0.08 * L, 0.5 * L, jit=1.5, seed=8)
            EV.append(("boom", sh["s"]))
elif KIND == "ship":
    stern = Vector((0, ymin + 0.02 * L, 0)); bow = Vector((0, ymax - 0.02 * L, 0))
    beam = max(xmax, 0.04 * L)

    def at_sea(local):
        def f(te):
            w = wpt(local, te); w.z = 0.25
            return w
        return f
    lat = VEL * 0.34
    emitter("foam", at_sea(stern), -PRE, T + 1, 0.15, 7.0, 0.045 * L, 0.11 * L, jit=1.2, flat=0.08, seed=13)
    # расходящиеся рукава: точки сносит в стороны от трассы — сдвиг задаём через src (позиция рождения смещается наружу со временем)

    def arm(sgn):
        def f(te):
            M, p, F, Rt, _ = pose(te)
            w = p + F * (ymin + 0.05 * L) + Rt * (sgn * beam)
            w.z = 0.25
            return w
        return f
    emitter("foam", at_sea(bow + Vector((0, 0.01 * L, 0))), -PRE, T + 1, 0.1, 1.2, 0.015 * L, 0.04 * L, vel=(0, 0, 0), jit=1.5, flat=0.25, seed=33)   # бурун у форштевня
    for sgn in (-1, 1):
        _, _, F0, R0_, _ = pose(0)
        emitter("foam", arm(sgn), -PRE, T + 1, 0.25, 10.0, 0.02 * L, 0.07 * L, vel=tuple(R0_ * sgn * lat), jit=0.4, flat=0.05, seed=20 + sgn)
        emitter("foam", at_sea(bow + Vector((sgn * beam * 0.6, -0.04 * L, 0))), -PRE, T + 1, 0.12, 1.4, 0.012 * L, 0.035 * L,
                vel=(0, 0, 0), jit=2.0, flat=0.25, seed=30 + sgn)
    for fi, fn in enumerate(FUNNELS):
        emitter("smoke2", lambda te, fn=fn: wpt(fn, te), -PRE, T + 1, 0.15, 6.0, 0.008 * L, 0.045 * L, vel=(1.5, -2.0, 0), rise=1.5, jit=0.8, seed=40 + fi)
    for sh in SHOTS:
        if sh["ev"]["fire"] and sh["j"] == 0:
            ts = [sh["s"] + 0.5 + 2.6 * i for i in range(int(max(1, (sh["e"] - sh["s"] - 0.5) / 2.6)))]
            for ti, tu in enumerate(TURRETS):
                for sgn in (sh["side"],):
                    mz = tu + Vector((sgn * (beam + 0.06 * L), 0, 0))
                    emitter("flash", flash_src(mz, ts, 0.12), ts[0], ts[-1] + 0.2, 1 / 30, 0.12, 0.03 * L, 0.012 * L, seed=50 + ti)
                    emitter("smoke", flash_src(mz, ts, 0.3), ts[0], ts[-1] + 0.4, 0.1, 4.0, 0.02 * L, 0.08 * L,
                            vel=(0, 0, 0), jit=6.0, rise=2.0, seed=60 + ti)
            # всплески от снарядов противника: столбы воды у борта держатся 3–4 с (видно на любом кадре плана)
            for k_ in range(3):
                tb = sh["s"] + 0.9 + 1.6 * k_
                if tb > sh["e"] - 0.3:
                    break
                sg = (-1) ** k_
                bp = Vector((sg * (beam + (0.08 + 0.1 * k_) * L), (0.25 - 0.2 * k_) * L, 0))

                def bsrc(te, bp=bp, tb=tb):
                    if not (0 <= te - tb < 0.45):
                        return None
                    w = wpt(bp, te); w.z = 0.5
                    return w
                emitter("foam", bsrc, tb, tb + 0.45, 1 / 30, 3.8, 0.012 * L, 0.04 * L, jit=0.025 * L, rise=0.12 * L, seed=300 + sh["scene"] * 5 + k_)
            EV.append(("fire", sh["s"]))
        if sh["ev"]["boom"] and sh["j"] == 0:
            pt = Vector((0, -0.22 * L, zmin + 0.55 * H))
            emitter("flash", lambda te: wpt(pt, te) if 0.5 <= te - sh["s"] < 1.1 else None, sh["s"] + 0.5, sh["s"] + 1.1, 1 / 30, 0.6,
                    0.05 * L, 0.16 * L, rise=40, seed=90 + sh["scene"])
            t0 = sh["s"] + 0.5
            emitter("fire", lambda te: wpt(pt, te), t0, sh["e"], 1 / 20, 0.9, 0.03 * L, 0.09 * L, rise=25, jit=8, seed=70 + sh["scene"])
            emitter("bsmoke", lambda te: wpt(pt + Vector((0, 0, 0.05 * L)), te), t0, sh["e"], 0.15, 5.0, 0.05 * L, 0.22 * L,
                    rise=22, jit=6, seed=80 + sh["scene"])
            EV.append(("boom", sh["s"]))
elif KIND == "sub":
    stern = Vector((0, ymin + 0.03 * L, 0.3 * H))
    HULL = [Vector((0, ymin + f * (ymax - ymin), 0.45 * H)) for f in (0.2, 0.4, 0.6, 0.8)]
    beam = max(xmax, 0.03 * L)

    def uw(local, zmax=-4.0, win=None):
        def f(te):
            if win and not (win[0] <= te <= win[1]):
                return None
            w = wpt(local, te)
            return w if w.z < zmax else None
        return f

    def at_surf(local, cond):
        def f(te):
            if not cond(te):
                return None
            w = wpt(local, te); w.z = 0.25
            return w
        return f
    surf = lambda te: abs(depth(te) - ZS) < 0.3 * H and (T_DN is None or te < T_DN)
    # пузыри от винта (остаются в воде — шлейф за лодкой)
    emitter("bubble", uw(stern + Vector((0, -0.03 * L, -0.1 * H))), -PRE, T + 1, 0.05, 3.0, 0.05, 0.2, jit=0.5, rise=1.3, seed=150)
    if LEAK:   # течь: пузыри из корпуса
        for hi_, hp in enumerate(HULL[1:3]):
            emitter("bubble", uw(hp, win=LEAK), LEAK[0], LEAK[1], 0.08, 3.5, 0.04, 0.16, jit=0.9, rise=2.0, seed=160 + hi_)
    if T_UP is not None:   # всплытие: пена вокруг корпуса и брызги у носа
        win = (T_UP + 1.3, T_UP + 5.5)
        for hi_, hp in enumerate(HULL[::2] + HULL[-1:]):
            for sg in (-1, 1):
                emitter("foam", at_surf(hp + Vector((sg * beam, 0, 0)), lambda te: win[0] <= te <= win[1]), win[0], win[1], 0.2, 4.0,
                        0.015 * L, 0.045 * L, jit=2.2, flat=0.12, seed=170 + hi_ * 2 + (sg > 0))
        emitter("foam", lambda te: wpt(HULL[-1] + Vector((0, 0.08 * L, 0)), te) if T_UP + 1.8 <= te <= T_UP + 3.4 else None,
                T_UP + 1.8, T_UP + 3.4, 0.05, 1.8, 0.4, 2.2, jit=3.5, rise=3.0, seed=180)
        # на поверхности — кильватер и бурун, как у корабля
        emitter("foam", at_surf(stern, surf), T_UP + 2.5, T + 1, 0.15, 6.0, 0.03 * L, 0.08 * L, jit=1.2, flat=0.08, seed=181)
        for sg in (-1, 1):
            emitter("foam", at_surf(HULL[-1] + Vector((sg * beam * 0.7, 0.1 * L, 0)), surf), T_UP + 2.5, T + 1, 0.12, 1.4,
                    0.012 * L, 0.035 * L, jit=2.0, flat=0.25, seed=182 + (sg > 0))
    if T_BOMB is not None:   # бомбы с самолёта: вспышка и столб воды у борта
        for bi, (tb, sg) in enumerate(((T_BOMB, 1), (T_BOMB + 1.7, -1))):
            bp = Vector((sg * (beam + 0.12 * L), 0.1 * L * (1 - 2 * bi), 0))

            def bsrc(te, bp=bp, tb=tb, d_=0.35):
                if not (0 <= te - tb < d_):
                    return None
                w = wpt(bp, te); w.z = 0.3
                return w
            emitter("flash", lambda te, f_=bsrc: f_(te, d_=0.12), tb, tb + 0.12, 1 / 30, 0.15, 2.0, 5.0, seed=190 + bi)
            emitter("foam", bsrc, tb, tb + 0.35, 1 / 30, 3.2, 1.5, 6.0, jit=5.0, rise=9.0, seed=192 + bi)
            emitter("smoke", bsrc, tb, tb + 0.35, 0.1, 4.0, 2.0, 7.0, jit=2.0, rise=3.0, seed=194 + bi)
            EV.append(("boom", tb))
    if T_DN is not None:   # затопление: пена на поверхности, потоки пузырей из корпуса
        for hi_, hp in enumerate(HULL[::2] + HULL[-1:]):
            emitter("foam", at_surf(hp, lambda te: T_DN <= te <= T_DN + 6), T_DN, T_DN + 6, 0.18, 3.5, 0.018 * L, 0.05 * L,
                    jit=3.0, flat=0.15, seed=200 + hi_)
        for hi_, hp in enumerate(HULL[1:3]):
            emitter("bubble", uw(hp + Vector((0, 0, 0.3 * H)), win=(T_DN, T + 1)), T_DN, T + 1, 0.1, 3.5, 0.08, 0.25, jit=1.2,
                    rise=2.2, seed=210 + hi_)
    POOLS["snow"] = [[] for _ in range(NF)]    # взвесь у камеры (заполняется по кадрам)
    POOLS["shaft"] = [[] for _ in range(NF)]   # лучи солнца сквозь воду
else:
    track = [Vector((sg * 0.42 * xmax * 2 / 2, ymin + 0.08 * L, 0.15)) for sg in (-1, 1)]
    for ti, tp in enumerate(track):
        emitter("dust", lambda te, tp=tp: wpt(tp, te), -PRE, T + 1, 0.12, 2.6, 0.35, 2.4, vel=(0, 0, 0), jit=0.7, rise=0.5, seed=90 + ti)
    for sh in SHOTS:
        if sh["ev"]["fire"] and sh["j"] == 0:
            t0 = sh["s"] + 0.35 * (sh["e"] - sh["s"])
            mz = MUZZLE + Vector((0, 0.15, 0))
            emitter("flash", flash_src(mz, [t0], 0.1), t0, t0 + 0.1, 1 / 30, 0.1, 0.7, 0.35, seed=100 + sh["scene"])
            emitter("smoke", flash_src(mz, [t0], 0.25), t0, t0 + 0.3, 1 / 30, 2.6, 0.4, 2.2, jit=2.2, rise=0.5, seed=110 + sh["scene"])
            emitter("dust", lambda te: wpt(Vector((0, ymax * 0.6, 0.1)), te) if 0 <= te - t0 < 0.25 else None, t0, t0 + 0.3, 1 / 30, 2.5,
                    0.6, 3.0, jit=3.0, seed=120 + sh["scene"])
            sh["shot_t"] = t0
            EV.append(("fire", t0))
        if sh["ev"]["boom"] and sh["j"] == 0:
            pt = Vector((0, -0.3 * L, zmax * 0.75))
            emitter("fire", lambda te: wpt(pt, te), sh["s"] + 0.3, sh["e"], 1 / 30, 0.7, 0.25, 0.8, rise=2.5, jit=0.5, seed=130 + sh["scene"])
            emitter("bsmoke", lambda te: wpt(pt + Vector((0, 0, 0.4)), te), sh["s"] + 0.3, sh["e"], 1 / 15, 4.0, 0.4, 3.0, rise=2.5, jit=0.8,
                    seed=140 + sh["scene"])
            EV.append(("boom", sh["s"]))
for nm in POOLS:
    sample_obj(nm)
if "shaft" in POOLS:   # луч — цилиндр от 0 до -1 по Z
    me = bpy.data.objects["POOL_shaft"].data
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=20, radius1=1, radius2=1, depth=1)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, -0.5)); bm.to_mesh(me); bm.free()
    for p_ in me.polygons:
        p_.use_smooth = True
SNOW = [Vector((RND.uniform(0, 16), RND.uniform(0, 16), RND.uniform(0, 16))) for _ in range(70)]
SHAFT = []   # 07.12: лучи-цилиндры выглядели бетонными столбами
_e = math.radians(58)
SDIR = Vector((-SUN.x * math.cos(_e), -SUN.y * math.cos(_e), -math.sin(_e))).normalized()
SROT = (-SDIR).to_track_quat("Z", "Y").to_matrix().to_4x4()


def wrap(b, c, box):
    return c + Vector([((b[i] - c[i] + box / 2) % box) - box / 2 for i in range(3)])


def uw_pools(f, cpos):
    if "snow" not in POOLS:
        return
    if cpos.z > -0.6:
        POOLS["snow"][f] = [None] * len(SNOW); POOLS["shaft"][f] = [None] * len(SHAFT); return
    row = []
    for i_, b in enumerate(SNOW):
        w = wrap(b, cpos, 16.0)
        r_ = 0.008 + 0.004 * (i_ % 3)
        row.append(ue_pose(Matrix.Translation(w) @ Matrix.Diagonal((r_, r_, r_, 1))) if w.z < -0.8 else None)
    POOLS["snow"][f] = row
    row = []
    for b, r_ in SHAFT:
        w = wrap(Vector((b.x, b.y, 0)), Vector((cpos.x, cpos.y, 0)), 80.0); w.z = -0.7
        row.append(ue_pose(Matrix.Translation(w) @ SROT @ Matrix.Diagonal((r_, r_, 55.0, 1))))
    POOLS["shaft"][f] = row

SHOT_TS = [ev_[1] for ev_ in EV if ev_[0] == "fire"]
REST = {o.name: o.matrix_world.copy() for o in MOBJ}


def turret_ang(t):
    w_ = min([clamp((abs(t - ts) - 0.5) / 1.0, 0, 1) for ts in SHOT_TS] or [1])
    return math.radians(16) * math.sin(2 * math.pi * t / 12.5) * w_


def recoil(t):
    r_ = 0.0
    for ts in SHOT_TS:
        if 0 <= t - ts < 0.9:
            r_ = max(r_, 0.45 * math.exp(-(t - ts) * 5))
    return r_


def parts_at(t):
    out = {}
    for nm in HIDE:
        q = ue_pose(REST[nm]); q[6:9] = [0, 0, 0]; out[nm] = q
    if TURRET and TPIV is not None:
        a_ = turret_ang(t)
        Rt_ = Matrix.Translation(TPIV) @ Matrix.Rotation(a_, 4, "Z") @ Matrix.Translation(-TPIV)
        rc = recoil(t)
        for o in TURRET:
            m_ = Rt_ @ REST[o.name]
            if o in BARREL and rc:
                m_ = Rt_ @ Matrix.Translation((0, -rc, 0)) @ REST[o.name]
            out[o.name] = ue_pose(m_)
    return out


if os.environ.get("VEHDBG"):
    for t_ in (500 / 30, 1500 / 30):
        M_, p_, *_ = pose(t_)
        vz = min((M_ @ (jet.matrix_world.inverted() @ (o.matrix_world @ v.co))).z for o in MOBJ for v in list(o.data.vertices)[::50])
        if terrain:
            tz = [v.co.z for v in terrain.data.vertices]
            print("VEHDBG terrain z", round(min(tz), 2), round(max(tz), 2), "x", TX0, TX1, "y", TY0, TY1)
        print("VEHDBG", round(t_, 2), "z", round(p_.z, 3), "ground", round(ground(p_.x, p_.y), 3), "lowest", round(vz, 3), "jet", tuple(round(c, 3) for c in jet.matrix_world.translation))
# ---------- кадры ----------
frames = {}
FILLS = []
pj = pc = None
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    si, sh = next(((i, s) for i, s in enumerate(SHOTS) if s["s"] <= t < s["e"]), (len(SHOTS) - 1, SHOTS[-1]))
    M, *_ = pose(t)
    if KIND == "tank":   # откат после выстрела
        st = sh.get("shot_t")
        if st is not None and 0 <= t - st < 0.7:
            M = M @ Matrix.Rotation(-math.radians(1.6) * math.exp(-(t - st) * 6), 4, "X")
    cm, lens = cam_at(t, sh)
    jp = ue_pose(M); cp = ue_pose(cm @ CAMFIX)
    for cur, prv in ((jp, pj), (cp, pc)):   # без скачков угла через ±180 (линейные ключи крутили бы технику)
        if prv:
            for i in (3, 4, 5):
                while cur[i] - prv[i] > 180:
                    cur[i] -= 360
                while cur[i] - prv[i] < -180:
                    cur[i] += 360
    pj, pc = jp, cp
    if f % 6 == 0:   # v3: измеренная доля кадра — для судьи (по мелкой раскадровке он её не видит)
        ff_ = frame_fill(cm.translation.copy(), cm.translation + cm.to_3x3() @ Vector((0, 0, -1)), M, lens)
        if ff_:
            FILLS.append(min(1.5, ff_[0]))
    uw_pools(f - 1, cm.translation)
    frames[str(f)] = {"shot": str(si), "cam": cp, "lens": lens, "jet": jp, "parts": parts_at(t),
                      "pools": {nm: POOLS[nm][f - 1] for nm in POOLS}, "ocean": not LAND,
                      "under": bool(KIND == "sub" and cm.translation.z < -0.6)}

for o in sc.objects:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=OUT + ".glb", export_format="GLB", use_selection=True, export_animations=False,
                          export_cameras=False, export_lights=False, export_apply=True, export_yup=True)
json.dump({"fps": FPS, "frames": frames, "pool_names": {nm: nm for nm in POOLS}, "jet_children": [o.name for o in jet.children],
           "kind": KIND, "moving": True, "fwd": fwd, "trees": TREES, "tracks": TRACKS, "track_speed": VEL, "env": "ground" if LAND else "sea", "biome": BIOME,
           "shots": [{k_: v for k_, v in s.items() if k_ != "ev"} | {"ev": s["ev"]} for s in SHOTS]}, open(OUT + "_anim.json", "w"))
_tr = sum(math.hypot(path((i + 1) * 0.5)[0] - path(i * 0.5)[0], path((i + 1) * 0.5)[1] - path(i * 0.5)[1]) for i in range(int(T * 2)))
_fs = sorted(FILLS) or [0.0]
print("VEHPREP " + json.dumps({"travel_m": round(_tr), "kmh": round(_tr / max(T, 1) * 3.6),
                               "fill": [round(_fs[len(_fs) // 10], 2), round(_fs[len(_fs) // 2], 2), round(_fs[-1 - len(_fs) // 10], 2)],
                               "frames": NF, "kind": KIND, "fwd": fwd, "moving": True, "scale": round(k, 4), "len": LEN,
                               "gear_removed": removed, "land": LAND, "biome": BIOME, "trees": sum(len(v) for v in TREES.values()),
                               "pools": {nm: len(POOLS[nm][0]) for nm in POOLS}, "funnels": len(FUNNELS), "events": EV,
                               "modes": [s["mode"] for s in SHOTS], "props": len(PROPDISCS), "turret": len(TURRET), "barrel": len(BARREL),
                               "tracks": len(TRACKS), "nozzle": [round(c / LEN, 3) for c in NOZZLE], "sub": [T_UP, T_BOMB, T_DN, LEAK, round(ZS, 2), round(ZD, 2), round(H, 2)],
                               "under_frames": sum(1 for v in frames.values() if v["under"])}))
