"""Подготовка танка для Unreal (05.12, чат mcp-apps). Запуск: Blender -b --factory-startup --python tank_prep.py
env ALTRON_ARGS = {"glb": модель, "out": путь .glb, "seconds": 8, "fps": 24, "speed": 1.3 (м/с), "pitch": 0.0775 (ед. модели),
                   "track_mat": "M4_Firefly_Tracks", "scale": 2.03, "png": "" (необязательно — проверочный кадр EEVEE)}
Правило VIDEO_GUIDE 05.12: гусеница из glb — неподвижная сетка → вырезаем её, делаем СВОЮ ленту: одно звено (из кусков
настоящей гусеницы на нижней ветви) × N копий по замкнутому контуру (выпуклая оболочка гусеницы, сдвинутая внутрь),
сдвиг по контуру со скоростью танка; катки — отдельные объекты с вращением v/r. Танк едет вперёд (−Y), камера ведёт.
Выход: один .glb с анимацией сцены (узлы TRS) — Unreal (Interchange) делает из неё Level Sequence.
"""
import bpy, bmesh, json, math, os, sys
import numpy as np
from mathutils import Vector, Matrix, Euler

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
GLB = A.get("glb") or "<папка Альтрона>/memory/history/models/c903938af7f347dc9c64cda035e9f7ab/model.glb"
OUT = A.get("out") or "/tmp/tank_ue.glb"
SEC, FPS = float(A.get("seconds", 8)), int(A.get("fps", 24))
SPEED = float(A.get("speed", 1.3))            # м/с; ≤ ~0,4 трака за кадр, иначе стробоскоп
PITCH0 = float(A.get("pitch", 0.0775))
TMAT = A.get("track_mat", "M4_Firefly_Tracks")
SCALE = float(A.get("scale", 2.03))
NF = int(round(SEC * FPS))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, NF
bpy.ops.import_scene.gltf(filepath=GLB)
bpy.context.view_layer.update()

# 1) всё в мировые координаты модели, затем масштаб в метры и низ на z=0
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
mw = {o.name: o.matrix_world.copy() for o in meshes}
for o in meshes:
    if o.data.users > 1:
        o.data = o.data.copy()
    o.data.transform(mw[o.name])
for o in meshes:
    o.parent = None
    o.matrix_world = Matrix.Identity(4)
for o in [o for o in bpy.data.objects if o.type != "MESH"]:
    bpy.data.objects.remove(o)
zmin = min(min((v.co.z for v in o.data.vertices), default=0) for o in meshes)
S = Matrix.Translation((0, 0, -zmin * SCALE)) @ Matrix.Scale(SCALE, 4)
for o in meshes:
    o.data.transform(S)
P = PITCH0 * SCALE


def parts(me):
    """Связные куски сетки: список (индексы вершин, центр, мин, макс)."""
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    co = np.array([v.co[:] for v in bm.verts])
    seen = np.zeros(len(co), bool); out = []
    for v in bm.verts:
        if seen[v.index]:
            continue
        st = [v]; seen[v.index] = True; ids = []
        while st:
            x = st.pop(); ids.append(x.index)
            for e in x.link_edges:
                w = e.other_vert(x)
                if not seen[w.index]:
                    seen[w.index] = True; st.append(w)
        c = co[ids]
        out.append((ids, c.mean(0), c.min(0), c.max(0)))
    bm.free()
    return out, co


def submesh(src_list, name, origin):
    """Новый меш из выбранных кусков [(obj, set(vert ids))], сдвинут так, что origin → (0,0,0)."""
    bm = bmesh.new()
    for o, ids in src_list:
        b2 = bmesh.new(); b2.from_mesh(o.data); b2.verts.ensure_lookup_table()
        drop = [v for v in b2.verts if v.index not in ids]
        bmesh.ops.delete(b2, geom=drop, context="VERTS")
        tmp = bpy.data.meshes.new("tmp"); b2.to_mesh(tmp); b2.free()
        for m in o.data.materials:
            pass
        tmp.transform(Matrix.Translation(-Vector(origin)))
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in src_list[0][0].data.materials:
        me.materials.append(m)
    return me


def cut(o, ids):
    """Удалить вершины ids из объекта o."""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in ids], context="VERTS")
    bm.to_mesh(o.data); bm.free()


rig = bpy.data.objects.new("TankRig", None); sc.collection.objects.link(rig)

# 2) гусеницы: свои ленты
tracks = [o for o in meshes if any(m and m.name.startswith(TMAT) for m in o.data.materials)]
pts = {1: [], -1: []}
link_src = {1: [], -1: []}
for o in tracks:
    pp, co = parts(o.data)
    pts[1].append(co[co[:, 0] > 0][:, 1:]); pts[-1].append(co[co[:, 0] < 0][:, 1:])
    o["_parts"] = len(pp)
    globals().setdefault("_PP", {})[o.name] = (pp, co)
info = {"links": {}, "wheels": 0}


def hull(p):
    p = np.unique(np.round(p, 4), axis=0); p = p[np.lexsort((p[:, 1], p[:, 0]))]
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(tuple(q))
    for q in p[::-1]:
        while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0: up.pop()
        up.append(tuple(q))
    return np.array(lo[:-1] + up[:-1])   # против часовой (y вправо, z вверх): по низу идёт в +y


def resample(poly, n):
    q = np.vstack([poly, poly[:1]]); seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)]); L = s[-1]
    t = np.linspace(0, L, n, endpoint=False)
    return np.stack([np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])], 1), L


for side in ((1, -1) if tracks and not A.get("orig") else ()):
    yz = np.vstack(pts[side])
    zb = yz[:, 1].min()
    # звено: куски нижней ветви в окне [y0, y0+P) у середины
    ymid = float(np.median(yz[yz[:, 1] < zb + 0.06 * SCALE][:, 0]))
    sel, allv = [], []
    for o in tracks:
        pp, co = _PP[o.name]
        ids = set()
        for vid, c, mn, mx in pp:
            if c[0] * side > 0 and c[2] < zb + 0.07 * SCALE and ymid <= c[1] < ymid + P:
                ids.update(vid)
        if ids:
            sel.append((o, ids)); allv.append(co[list(ids)])
    av = np.vstack(allv)
    xs = av[:, 0]
    zc = float((av[:, 2].min() + av[:, 2].max()) / 2)
    origin = (float((xs.min() + xs.max()) / 2), ymid + P / 2, zc)
    lme = submesh(sel, f"Link_{'R' if side > 0 else 'L'}", origin)
    # контур по центру звеньев: оболочка гусеницы, сдвинутая внутрь на (zc − низ)
    h = zc - zb
    poly, _ = resample(hull(yz), 4000)
    k = 25
    tng = np.roll(poly, -k, 0) - np.roll(poly, k, 0); tng /= np.linalg.norm(tng, axis=1)[:, None]
    nrm = np.stack([tng[:, 1], -tng[:, 0]], 1)          # наружу у контура против часовой
    inner = poly - nrm * h
    path, L = resample(inner, 4000)
    q = np.vstack([path, path[:1]]); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]); L = s[-1]
    N = int(round(L / P)); pit = L / N
    tq = np.roll(path, -k, 0) - np.roll(path, k, 0); ang = np.unwrap(np.arctan2(tq[:, 1], tq[:, 0]))
    angq = np.concatenate([ang, ang[:1] + 2 * math.pi])
    def at(d):
        d = d % L
        y = np.interp(d, s, q[:, 0]); z = np.interp(d, s, q[:, 1]); a = np.interp(d, s, angq)
        return y, z, a
    info["links"]["R" if side > 0 else "L"] = {"n": N, "pitch_m": round(pit, 4), "loop_m": round(L, 3), "per_frame": round(SPEED / FPS / pit, 3)}
    # старт: звено 0 там, где было исходное (нижняя ветвь, ymid) — чтобы лента совпала с гусеницей
    d0 = s[np.argmin(np.hypot(q[:-1, 0] - (ymid + P / 2), q[:-1, 1] - zc) + (q[:-1, 1] > zc + 0.05) * 9)]
    for i in range(N):
        ob = bpy.data.objects.new(f"Trk{'R' if side > 0 else 'L'}_{i:03d}", lme); sc.collection.objects.link(ob)
        ob.parent = rig
        ob.scale = (1, pit / P, 1)
        ob.rotation_mode = "XYZ"
        for f in range(1, NF + 1):
            y, z, a = at(d0 + i * pit + SPEED * (f - 1) / FPS)
            ob.location = (origin[0], y, z); ob.rotation_euler = (a, 0, 0)
            ob.keyframe_insert("location", frame=f); ob.keyframe_insert("rotation_euler", frame=f)
if A.get("orig"):
    tracks = []
meshes = [o for o in meshes if o not in tracks]
for o in tracks:
    bpy.data.objects.remove(o)

# 3) катки: круглые куски подвески — отдельные объекты, вращение v/r вокруг X
susp = [o for o in meshes if any(m and "Suspension" in m.name for m in o.data.materials)]
wheels = []
for o in susp:
    pp, co = parts(o.data)
    wl = [(vid, c, mn, mx) for vid, c, mn, mx in pp
          if 0.1 * SCALE < (mx - mn)[1] < 0.5 * SCALE and abs((mx - mn)[1] - (mx - mn)[2]) < 0.03 * SCALE and (mx - mn)[0] < 0.45 * SCALE]
    take = set()
    for vid, c, mn, mx in wl:
        r = (mx - mn)[1] / 2
        ids = set(vid)
        for vid2, c2, mn2, mx2 in pp:   # болты/ступица внутри круга катка — вместе с ним
            if abs(c2[0] - c[0]) < 0.12 * SCALE and max(math.hypot(yy - c[1], zz - c[2]) for yy in (mn2[1], mx2[1]) for zz in (mn2[2], mx2[2])) < r * 1.02:
                ids.update(vid2)
        ids -= take
        if not ids:
            continue
        take |= ids
        wheels.append((o, ids, c.copy(), r))
    for ow, ids, c, r in [w for w in wheels if w[0] is o]:
        pass
    grp = []   # куски одного катка (шина, диск, ступица) — общий центр → один объект
    for ow, ids, c, r in [w for w in wheels if w[0] is o]:
        for gg in grp:
            if np.linalg.norm(gg[2] - c) < 0.03 * SCALE:
                gg[1].update(ids); gg[3] = max(gg[3], r); break
        else:
            grp.append([ow, set(ids), c, r])
    wheel_objs = []
    for ow, ids, c, r in grp:
        me = submesh([(o, ids)], f"Wheel_{len(wheel_objs)}", c)
        ob = bpy.data.objects.new(f"Wheel_{o.name}_{len(wheel_objs):02d}", me); sc.collection.objects.link(ob)
        ob.parent = rig; ob.location = Vector(c); ob.rotation_mode = "XYZ"
        for f in range(1, NF + 1):
            ob.rotation_euler = (SPEED * (f - 1) / FPS / r, 0, 0); ob.keyframe_insert("rotation_euler", frame=f)
        wheel_objs.append(ob)
    if take:
        cut(o, list(take))
    info["wheels"] += len(wheel_objs)
for o in meshes:
    if o.parent is None:
        o.parent = rig

# 4) танк едет вперёд (−Y)
for f in range(1, NF + 1):
    rig.location = (0, -SPEED * (f - 1) / FPS, 0); rig.keyframe_insert("location", frame=f)

# 4б) кроп-проверка (VIDEO_GUIDE 05.12): камера едет с танком, 2 соседних кадра, область гусеницы должна меняться, корпус — нет
if A.get("check"):
    from bpy_extras.object_utils import world_to_camera_view
    ck = bpy.data.objects.new("CheckCam", bpy.data.cameras.new("CheckCam")); sc.collection.objects.link(ck)
    ck.data.lens = 50; ck.parent = rig; ck.location = (7.5, 0.4, 1.0); ck.rotation_euler = (math.radians(86), 0, math.radians(90))
    sc.camera = ck
    eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in eng else "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 540, 100
    sc.eevee.taa_render_samples = 4
    w = bpy.data.worlds.new("W"); sc.world = w
    sl = bpy.data.objects.new("CkSun", bpy.data.lights.new("CkSun", "SUN")); sc.collection.objects.link(sl)
    sl.rotation_euler = (math.radians(40), 0, math.radians(60)); sl.data.energy = 4
    for o in bpy.data.objects:   # катки крутятся сами — в проверке гусеницы их прячем
        if o.name.startswith("Wheel_"): o.hide_render = True
    f1 = int(A.get("check_frame", NF // 2)); ims = []
    for f in (f1, f1 + 1):
        sc.frame_set(f); fp = os.path.splitext(OUT)[0] + f"_check_{f:03d}.png"
        sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(fp); a = np.array(im.pixels[:]).reshape(im.size[1], im.size[0], 4)[::-1, :, :3]; ims.append(a)
    sc.frame_set(f1); bpy.context.view_layer.update()
    def box(objs):
        pp = []
        for o in objs:
            for c in o.bound_box:
                v = world_to_camera_view(sc, ck, o.matrix_world @ Vector(c)); pp.append((v.x, 1 - v.y))
        pp = np.array(pp); Wd, Hd = sc.render.resolution_x, sc.render.resolution_y
        x0, y0 = np.clip(pp.min(0), 0, 1); x1, y1 = np.clip(pp.max(0), 0, 1)
        return int(x0 * Wd), int(y0 * Hd), int(x1 * Wd), int(y1 * Hd)
    tb = box([o for o in bpy.data.objects if o.name.startswith("TrkR_")] or [o for o in meshes if "Track" in str(o.data.materials[:])])
    hb = (tb[0] + (tb[2] - tb[0]) // 4, max(0, tb[1] - (tb[3] - tb[1])), tb[2] - (tb[2] - tb[0]) // 4, tb[1])
    def diff(b):
        x0, y0, x1, y1 = b
        return float(np.abs(ims[1][y0:y1, x0:x1] - ims[0][y0:y1, x0:x1]).mean()) if x1 > x0 and y1 > y0 else 0.0
    td, hd = diff(tb), diff(hb)
    print("TRACKCHECK " + json.dumps({"frames": [f1, f1 + 1], "track_box": tb, "hull_box": hb, "track_diff": round(td, 4),
                                       "hull_diff": round(hd, 4), "ok": td > max(0.004, 3 * hd)}))
    for o in (ck, sl):
        bpy.data.objects.remove(o)
    for o in bpy.data.objects:
        o.hide_render = False
    sc.world = None

# 5) земля с текстурой (чтобы было видно движение)
rng = np.random.default_rng(7); R = 512
img = np.zeros((R, R)); amp = 1.0
for o in (8, 16, 32, 64, 128):
    g = rng.random((o, o)); g = np.kron(g, np.ones((R // o, R // o))); img += g * amp; amp *= 0.6
img = (img - img.min()) / (img.max() - img.min())
col = np.stack([0.22 + 0.18 * img, 0.18 + 0.14 * img, 0.11 + 0.10 * img, np.ones_like(img)], -1).astype(np.float32)
im = bpy.data.images.new("Dirt", R, R); im.pixels.foreach_set(col.ravel()); im.file_format = "PNG"
im.filepath_raw = os.path.splitext(OUT)[0] + "_dirt.png"; im.save()
bpy.ops.mesh.primitive_plane_add(size=120, location=(0, -20, 0)); g = bpy.context.object; g.name = "Ground"
for l in g.data.uv_layers[0].data:
    l.uv = (l.uv[0] * 30, l.uv[1] * 30)
mat = bpy.data.materials.new("Dirt"); nt = mat.node_tree if mat.node_tree else None
if nt is None:
    mat.use_nodes = True; nt = mat.node_tree
bs = nt.nodes.get("Principled BSDF"); tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = im
nt.links.new(tx.outputs[0], bs.inputs["Base Color"]); bs.inputs["Roughness"].default_value = 0.95
g.data.materials.append(mat)

# 6) камера: низко у гусеницы, танк проезжает мимо, взгляд на гусеницу
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera")); sc.collection.objects.link(cam)
cam.data.lens = float(A.get("lens", 35)); cam.data.sensor_width = 36
sc.camera = cam
dist = SPEED * SEC
for f in range(1, NF + 1):
    ty = -SPEED * (f - 1) / FPS
    cp = Vector((5.2, ty * 0.55 - dist * 0.15 - 1.5, 1.0))
    tg = Vector((1.1, ty + 0.3, 0.75))
    cam.location = cp
    cam.rotation_euler = (tg - cp).to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun)
sun.rotation_euler = (math.radians(50), 0, math.radians(35)); sun.data.energy = 4

if A.get("png"):   # проверочный кадр (лёгкий EEVEE)
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1280, 720, 50
    w = bpy.data.worlds.new("W"); sc.world = w
    for f in A.get("png_frames", [1, 2]):
        sc.frame_set(f); sc.render.filepath = A["png"].replace(".png", f"_{f:03d}.png"); bpy.ops.render.render(write_still=True)

# 7) анимация для Unreal отдельным JSON (Interchange берёт из glb только анимацию камеры):
#    UE = (x, −y, z)·100 см; поворот → FRotator (roll, pitch, yaw) по формуле FMatrix::Rotator; local — относительно родителя
def ue_pose(m):
    t = m.to_translation(); R = m.to_3x3().normalized()
    C = lambda v: Vector((v.x, -v.y, v.z))
    X = C(R.col[0]); Y = -C(R.col[1]); Z = C(R.col[2])
    pitch = math.degrees(math.atan2(X.z, math.hypot(X.x, X.y))); yaw = math.degrees(math.atan2(X.y, X.x))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw)); SY = Vector((-sy, cy, 0))
    roll = math.degrees(math.atan2(Z.dot(SY), Y.dot(SY)))
    return [t.x * 100, -t.y * 100, t.z * 100, roll, pitch, yaw]
animated = [o for o in bpy.data.objects if o.name.startswith(("Trk", "Wheel_")) or o.name == "TankRig"]
tracks_ue = {o.name: {"parent": o.parent.name if o.parent else "", "local": [], "world": []} for o in animated}
for f in range(1, NF + 1):
    sc.frame_set(f)
    for o in animated:
        tracks_ue[o.name]["local"].append(ue_pose(o.matrix_local)); tracks_ue[o.name]["world"].append(ue_pose(o.matrix_world))
for v in tracks_ue.values():
    for k in ("local", "world"):
        a = np.array(v[k]); a[:, 3:] = np.degrees(np.unwrap(np.radians(a[:, 3:]), axis=0)); v[k] = np.round(a, 3).tolist()
with open(os.path.splitext(OUT)[0] + "_anim.json", "w") as fh:
    json.dump({"fps": FPS, "frames": NF, "objects": tracks_ue}, fh)

bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_animations=True, export_animation_mode="SCENE",
                          export_cameras=True, export_lights=False, export_force_sampling=True, export_frame_range=True,
                          export_apply=False, export_yup=True)
info.update(frames=NF, fps=FPS, seconds=SEC, speed=SPEED, out=OUT, size_mb=round(os.path.getsize(OUT) / 1e6, 1))
print("TANKPREP " + json.dumps(info))

# 8) формат «как у самолёта» (ue_jet.py → свой уровень, Movable-копии, рендер отдельным процессом -game; 05.12):
#    JET = корпус (TankRig), траки и катки — «пулы» по одному слоту с мировыми позами, камера — поза по кадрам.
if A.get("jetfmt"):
    CAMFIX = Matrix(((0, -1, 0, 0), (0, 0, 1, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))

    def pose9(m):
        s = m.to_scale()
        return [round(v, 3) for v in ue_pose(m)] + [round(s.x, 4), round(s.y, 4), round(s.z, 4)]
    movers = [o for o in bpy.data.objects if o.name.startswith(("Trk", "Wheel_")) and o.type == "MESH"]
    JF = {}
    for f in range(1, NF + 1):
        sc.frame_set(f)
        JF[str(f)] = {"shot": "1", "cam": pose9(cam.matrix_world @ CAMFIX)[:6], "lens": cam.data.lens, "jet": pose9(rig.matrix_world),
                      "pools": {o.name: [pose9(o.matrix_world)] for o in movers}, "ocean": False}
    sc.frame_set(1)
    for o in bpy.data.objects:   # без анимации в glb: позы берёт Sequencer из JSON
        o.animation_data_clear()
    for o in movers:
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw; o.name = "POOL_" + o.name
        o.location = (0, 0, -500); o.rotation_euler = (0, 0, 0); o.scale = (1, 1, 1)
    for o in list(bpy.data.objects):
        if o.type == "CAMERA" or o.type == "LIGHT":
            bpy.data.objects.remove(o)
    rig.name = "JET"; rig.matrix_world = Matrix.Identity(4)
    if "Ground" in bpy.data.objects:
        bpy.data.objects["Ground"].name = "land_ground"
    jb = os.path.splitext(OUT)[0] + "_jet"
    bpy.ops.export_scene.gltf(filepath=jb + ".glb", export_format="GLB", export_animations=False, export_cameras=False,
                              export_lights=False, export_apply=True, export_yup=True)
    with open(jb + "_anim.json", "w") as fh:
        json.dump({"fps": FPS, "frames": JF, "pool_names": {o.name[5:]: 1 for o in movers}}, fh)
    print("TANKJET " + json.dumps({"glb": jb + ".glb", "frames": NF, "movers": len(movers)}))
