"""F-11F «This Jet Shot Itself Down» → Unreal (05.12, чат mcp-apps).
Запускает сцену Blender core/blender_recipes/mystery_jet/scene_real.py БЕЗ рендера: вместо render() записывает покадрово
камеру (матрица + фокус), самолёт, все объекты пулов (снаряды, искры, обломки, дым, огонь) — только видимые.
Выход: <out>.glb (самолёт, по одному мешу каждого пула, земля/полоса/ангары/деревья) + <out>_anim.json (позы в осях UE).
Blender -b --factory-startup --python jet_record.py -- <video_dir> <out_base> [--only=B1,B2] [--frames=..]
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

CAMFIX = Matrix(((0, -1, 0, 0), (0, 0, 1, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))   # камера Blender (−Z вперёд, +Y вверх) → оси UE (X вперёд, Z вверх)

REC_DIR = "<папка Альтрона>/core/blender_recipes/mystery_jet/"
argv = sys.argv[sys.argv.index("--") + 1:]
VDIR, OUTB = argv[0], argv[1]
extra = [a for a in argv[2:]]
SRC = open(REC_DIR + "scene_real.py", encoding="utf-8").read()
assert "bpy.ops.render.render(write_still=True)" in SRC and "\nmain()" in SRC
SRC = SRC.replace("bpy.ops.render.render(write_still=True)", "_REC(f, sh['id'], cam_d.lens)")
SRC = SRC.replace("\nmain()", "\n# main() вызывается из jet_record")

DATA = {"fps": 30, "frames": {}, "objects": {}}


def ue_pose(m):
    t = m.to_translation(); R = m.to_3x3()
    s = R.to_scale(); Rn = m.to_3x3().normalized()
    C = lambda v: Vector((v.x, -v.y, v.z))
    X = C(Rn.col[0]); Y = -C(Rn.col[1]); Z = C(Rn.col[2])
    pitch = math.degrees(math.atan2(X.z, math.hypot(X.x, X.y))); yaw = math.degrees(math.atan2(X.y, X.x))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw)); SY = Vector((-sy, cy, 0))
    roll = math.degrees(math.atan2(Z.dot(SY), Y.dot(SY)))
    return [round(t.x * 100, 2), round(-t.y * 100, 2), round(t.z * 100, 2), round(roll, 3), round(pitch, 3), round(yaw, 3),
            round(s.x, 4), round(s.y, 4), round(s.z, 4)]


G = {"__name__": "__jet__"}


def _REC(f, sid, lens):
    sc = bpy.context.scene
    bpy.context.view_layer.update()
    camo = sc.camera
    fr = {"shot": sid, "cam": ue_pose(camo.matrix_world @ CAMFIX), "lens": lens, "sensor": camo.data.sensor_width,
          "jet": ue_pose(G["jet"].matrix_world), "pools": {}}
    for pl in G["POOLS"]:
        for o in pl:
            s = o.scale
            if abs(s.x) + abs(s.y) + abs(s.z) > 1e-4 and not o.hide_render:
                fr["pools"].setdefault(o.data.name, []).append(ue_pose(o.matrix_world))
    oc = G["OCEAN"]
    fr["ocean"] = not oc.hide_render
    # детали самолёта, которые меняются по кадрам (форсаж, вспышки пушек, стекло) — поза относительно JET
    jinv = G["jet"].matrix_world.inverted()
    fr["parts"] = {o.name: ue_pose(jinv @ o.matrix_world) for o in _PARTS()}
    fr["cracked"] = G["windshield"].data.materials[0] == G["M"]["cracked"]
    if not fr["ocean"] and G.get("CRASH_TREES"):
        fr["ct"] = [ue_pose(o.matrix_world) for (o, _b, _y) in G["CRASH_TREES"]]
    DATA["frames"][str(f)] = fr


def _PARTS():
    if "_parts" not in G:
        G["_parts"] = [o for o in G["jet"].children_recursive if o.type == "MESH" and
                       (o.name.startswith(("ab_", "flash", "windshield")))]
    return G["_parts"]


G["_REC"] = _REC
sys.argv = [sys.argv[0], "--", VDIR + "/frames_ue_dummy", "1", "1200", "--force"] + extra
exec(compile(SRC, REC_DIR + "scene_real.py", "exec"), G)
G["main"]()

# статичная геометрия и образцы мешей пулов → glb
sc = bpy.context.scene
keep = set()
jet = G["jet"]
for o in jet.children_recursive:
    keep.add(o)
keep.add(jet)
for pl in G["POOLS"]:
    o = pl[0]; o.scale = (1, 1, 1); o.location = (0, 0, -50000 - 100 * len(keep)); o.rotation_euler = (0, 0, 0)
    o.name = "POOL_" + o.data.name
    keep.add(o)
LAND = not all(fr.get("ocean", True) for fr in DATA["frames"].values())   # над морем земля/деревья не нужны
TREES = {}
if LAND:
    for nm in ("land", "runway"):
        if nm in bpy.data.objects:
            keep.add(bpy.data.objects[nm])
    for o in bpy.data.objects:
        if o.name.startswith("hangar") and o.type == "MESH":
            keep.add(o)
    # 19 тыс. деревьев-карточек: в glb только по одному образцу меша, позиции → JSON (в UE — HISM-инстансы)
    ct = {id(t[0]) for t in G.get("CRASH_TREES", [])}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data.name.startswith("fircard") and id(o) not in ct and o.name[:1] in ("t", "u"):
            TREES.setdefault(o.data.name, []).append(ue_pose(o.matrix_world))
    for k, me in enumerate(sorted({o.data.name for o in bpy.data.objects if o.type == "MESH" and o.data.name.startswith("fircard")})):
        smp = bpy.data.objects.new("TREE_" + me, bpy.data.meshes[me]); sc.collection.objects.link(smp)
        smp.location = (0, 0, -60000 - 50 * k); keep.add(smp)
DATA["trees"] = TREES
DATA["ct_mesh"] = [t[0].data.name for t in G.get("CRASH_TREES", [])] if LAND else []
# стекло: обычное + треснувшее (в UE меняем по кадрам масштабом 0/1)
ws = G["windshield"]; ws.data.materials[0] = G["WS_MAT"]
wc = ws.copy(); wc.data = ws.data.copy(); wc.data.materials[0] = G["M"]["cracked"]; wc.name = "wscrk"
sc.collection.objects.link(wc); wc.parent = jet; wc.matrix_world = ws.matrix_world.copy(); keep.add(wc)
jet.matrix_world = jet.matrix_world.Identity(4)
for o in list(bpy.data.objects):
    o.select_set(o in keep)
bpy.ops.export_scene.gltf(filepath=OUTB + ".glb", export_format="GLB", use_selection=True, export_animations=False,
                          export_cameras=False, export_lights=False, export_apply=True, export_yup=True)
DATA["pool_names"] = {pl[0].data.name: len(pl) for pl in G["POOLS"]}
DATA["jet_children"] = [o.name for o in jet.children]
with open(OUTB + "_anim.json", "w") as fh:
    json.dump(DATA, fh)
print("JETREC " + json.dumps({"frames": len(DATA["frames"]), "glb_mb": round(os.path.getsize(OUTB + ".glb") / 1e6, 1),
                             "objects": len(keep)}))
