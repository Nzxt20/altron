"""Сцена техники для Unreal из плана мозга (motion.normalize) — 05.12, чат mcp-apps.
Blender -b --factory-startup --python vehicle_prep.py   env ALTRON_ARGS = {"data": план, "out": база файлов, "kind": air|ship|tank}
Выход (тот же формат, что jet_record.py → ue_jet.py): <out>.glb (узел JET = техника) + <out>_anim.json
(покадрово: камера по сценам плана — свой ракурс на сцену и медленный проезд; техника едет вперёд; оси UE, см).
Нос/перед: у самолёта — противоположно килю (самая высокая точка у хвоста); у танка/корабля — сторона с более высокой
точкой у края (ствол/бак) — при сомнении стоим на месте.
"""
import json
import math
import os

import bpy
from mathutils import Matrix, Vector

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
D = A["data"] if isinstance(A["data"], dict) else json.load(open(A["data"]))
OUT = A["out"]
KIND = A.get("kind", "air")
FPS = 30
T = float(D.get("T") or max(s["e"] for s in D["scenes"]))
NF = int(round(T * FPS))
SUBJ = D.get("subject") or {}
LEN = {"air": 16.0, "ship": 120.0, "tank": 7.0}[KIND]           # длина, м
SPEED = {"air": 120.0, "ship": 8.0, "tank": 3.0}[KIND]          # м/с
ALT = {"air": 260.0, "ship": 0.0, "tank": 0.0}[KIND]
CAMFIX = Matrix(((0, -1, 0, 0), (0, 0, 1, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
glb = (SUBJ.get("glb") or "").replace("file://", "")
assert glb and os.path.exists(glb), "нет glb модели техники"
bpy.ops.import_scene.gltf(filepath=glb)
bpy.context.view_layer.update()
meshes = [o for o in sc.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
ext = hi - lo
k = LEN / max(ext.x, ext.y, 1e-6)
ax = 0 if ext.x >= ext.y else 1      # длинная ось
# перед: по вершинам — где выше точки у края длинной оси
vs = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
L0, L1 = lo[ax], hi[ax]
band = 0.15 * (L1 - L0)
top_lo = max((v.z for v in vs if v[ax] < L0 + band), default=lo.z)
top_hi = max((v.z for v in vs if v[ax] > L1 - band), default=lo.z)
if KIND == "air":     # киль у хвоста → нос с другой стороны
    fwd = -1 if top_hi > top_lo else 1
else:                 # ствол/надстройка выше у переда
    fwd = 1 if top_hi > top_lo + 0.05 * ext.z else (-1 if top_lo > top_hi + 0.05 * ext.z else 0)
fdir = Vector((0, 0, 0)); fdir[ax] = fwd if fwd else 1

jet = bpy.data.objects.new("JET", None); sc.collection.objects.link(jet)
ctr = (lo + hi) / 2
base_z = {"air": 0.0, "ship": -0.12 * ext.z * k, "tank": 0.0}[KIND]
for o in [o for o in sc.objects if o.parent is None and o is not jet]:
    mw = o.matrix_world.copy()
    o.parent = jet
    o.matrix_world = Matrix.Translation((0, 0, base_z + (0 if KIND == "air" else (ctr.z - lo.z) * k))) @ Matrix.Scale(k, 4) @ Matrix.Translation(-ctr) @ mw
# разворот: перед → +Y Blender
yaw = math.atan2(fdir.x, fdir.y)   # угол от +Y к fdir
R = Matrix.Rotation(yaw, 4, "Z")
for o in jet.children:
    o.matrix_world = R @ o.matrix_world
bpy.context.view_layer.update()
moving = KIND == "air" or fwd != 0
size = LEN

VIEWS = {"hero": (-35, 1.7, 0.15), "side": (-90, 1.5, 0.06), "stern": (150, 1.6, 0.12), "low": (-25, 1.5, -0.1),
         "front": (-5, 1.6, 0.08), "top": (-60, 1.4, 0.6)}   # расстояние в длинах техники: целиком в кадре 9:16


def ue_pose(m):
    t = m.to_translation(); Rn = m.to_3x3().normalized(); s = m.to_3x3().to_scale()
    C = lambda v: Vector((v.x, -v.y, v.z))
    X = C(Rn.col[0]); Y = -C(Rn.col[1]); Z = C(Rn.col[2])
    pitch = math.degrees(math.atan2(X.z, math.hypot(X.x, X.y))); yw = math.degrees(math.atan2(X.y, X.x))
    sy, cy = math.sin(math.radians(yw)), math.cos(math.radians(yw)); SY = Vector((-sy, cy, 0))
    roll = math.degrees(math.atan2(Z.dot(SY), Y.dot(SY)))
    return [round(t.x * 100, 2), round(-t.y * 100, 2), round(t.z * 100, 2), round(roll, 3), round(pitch, 3), round(yw, 3),
            round(s.x, 4), round(s.y, 4), round(s.z, 4)]


frames = {}
scenes = D["scenes"]
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    pos = Vector((0, SPEED * t if moving else 0, ALT))
    bank = math.radians(4 * math.sin(t * 0.7)) if KIND == "air" else 0
    J = Matrix.Translation(pos) @ Matrix.Rotation(bank, 4, "Y")
    i, s = next(((i, s) for i, s in enumerate(scenes) if s["s"] <= t < s["e"]), (len(scenes) - 1, scenes[-1]))
    a, r, hz = VIEWS.get(s.get("view", ""), VIEWS["hero"] if i % 2 == 0 else VIEWS["side"])
    u = (t - s["s"]) / max(0.1, s["e"] - s["s"])
    ang = math.radians(a - 8 + 16 * u)
    dist = size * r * (1.12 - 0.2 * u) * (1.1 if KIND == "ship" else 1.0)
    tgt = pos + Vector((0, 0, (0.15 * size if KIND != "air" else 0)))
    cpos = tgt + Vector((dist * math.sin(ang), -dist * math.cos(ang), hz * size + (1.2 if KIND == "tank" else 0)))
    if KIND != "air":
        cpos.z = max(cpos.z, 1.0)
    d = (tgt - cpos).normalized()
    cm = d.to_track_quat("-Z", "Y").to_matrix().to_4x4(); cm.translation = cpos
    frames[str(f)] = {"shot": str(i), "cam": ue_pose(cm @ CAMFIX), "lens": 32.0, "jet": ue_pose(J), "pools": {},
                      "ocean": KIND != "tank"}

for o in sc.objects:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=OUT + ".glb", export_format="GLB", use_selection=True, export_animations=False,
                          export_cameras=False, export_lights=False, export_apply=True, export_yup=True)
json.dump({"fps": FPS, "frames": frames, "pool_names": {}, "jet_children": [o.name for o in jet.children],
           "kind": KIND, "moving": moving, "fwd": fwd}, open(OUT + "_anim.json", "w"))
print("VEHPREP " + json.dumps({"frames": NF, "kind": KIND, "fwd": fwd, "moving": moving, "scale": round(k, 4)}))
