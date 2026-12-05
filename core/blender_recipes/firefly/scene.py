# Firefly в бокаже Нормандии. Запуск: Blender -b -P scene.py -- shots.json out_dir [--stills 10,120] [--save f.blend]
import bpy, bmesh, sys, json, math, random
from mathutils import Vector, Quaternion, Euler, Matrix, noise
from bpy_extras import anim_utils

argv = sys.argv[sys.argv.index('--') + 1:]
SHOTS = json.load(open(argv[0]))
OUT = argv[1]
STILLS = [int(x) for x in argv[argv.index('--stills') + 1].split(',')] if '--stills' in argv else None
SAVE = argv[argv.index('--save') + 1] if '--save' in argv else None
LOWQ = '--lowq' in argv
FAST = '--fast' in argv   # быстрый режим: 720p, мало сэмплов, без размытия движения (апскейл в ffmpeg)
MODELS = '<папка Альтрона>/memory/history/models/'
FPS = int(argv[argv.index('--fps') + 1]) if '--fps' in argv else 30
R = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS


# ---------------- анимация: быстрые ключи ----------------
def fc_get(idb, path, index):
    ad = idb.animation_data or idb.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(idb.name + '_A')
    if ad.action_slot is None:
        ad.action_slot = ad.action.slots.new(idb.id_type, idb.name)
    cb = anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
    return cb.fcurves.find(path, index=index) or cb.fcurves.new(path, index=index)


def keys(idb, path, index, frames, values, interp=1):
    fc = fc_get(idb, path, index)
    n0 = len(fc.keyframe_points)
    fc.keyframe_points.add(len(frames))
    co = []
    for f, v in zip(frames, values):
        co += [f, v]
    allco = [0.0] * (2 * len(fc.keyframe_points))
    fc.keyframe_points.foreach_get('co', allco)
    allco[2 * n0:] = co
    fc.keyframe_points.foreach_set('co', allco)
    ip = [0] * len(fc.keyframe_points)
    fc.keyframe_points.foreach_get('interpolation', ip)
    ip[n0:] = [interp] * len(frames)
    fc.keyframe_points.foreach_set('interpolation', ip)
    fc.update()


# ---------------- материалы ----------------
def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt, nt.nodes, nt.links


def N(nodes, t, **kw):
    n = nodes.new(t)
    for k, v in kw.items():
        if k.startswith('i_'):
            key = k[2:]
            sock = next((x for x in n.inputs if x.identifier == key), None) or n.inputs[key.replace('_', ' ')]
            sock.default_value = v
        else:
            setattr(n, k, v)
    return n


def grass_mat():
    m, nt, n, l = mat('Grass')
    out = N(n, 'ShaderNodeOutputMaterial')
    bs = N(n, 'ShaderNodeBsdfPrincipled', i_Roughness=0.55)
    col = N(n, 'ShaderNodeAttribute', attribute_name='Col')
    rnd = N(n, 'ShaderNodeAttribute', attribute_name='rnd', attribute_type='INSTANCER')
    hue = N(n, 'ShaderNodeHueSaturation')
    mr = N(n, 'ShaderNodeMapRange', i_To_Min=-0.035, i_To_Max=0.045)
    l.new(rnd.outputs['Fac'], mr.inputs['Value'])
    add = N(n, 'ShaderNodeMath', operation='ADD', i_Value=0.5)
    l.new(mr.outputs[0], add.inputs[0])
    l.new(add.outputs[0], hue.inputs['Hue'])
    mr2 = N(n, 'ShaderNodeMapRange', i_To_Min=0.75, i_To_Max=1.2)
    l.new(rnd.outputs['Fac'], mr2.inputs['Value'])
    l.new(mr2.outputs[0], hue.inputs['Value'])
    l.new(col.outputs['Color'], hue.inputs['Color'])
    l.new(hue.outputs['Color'], bs.inputs['Base Color'])
    bs.inputs['Subsurface Weight'].default_value = 0.0
    tr = N(n, 'ShaderNodeBsdfTranslucent')
    l.new(hue.outputs['Color'], tr.inputs['Color'])
    mix = N(n, 'ShaderNodeMixShader', i_Fac=0.3)
    l.new(bs.outputs[0], mix.inputs[1]); l.new(tr.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs['Surface'])
    return m


def leaf_image(name, n=170, seed=1, size=1024):
    import numpy as np
    rng = np.random.default_rng(seed)
    H = W = size
    img = np.zeros((H, W, 4), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for k in range(n):
        cx, cy = rng.uniform(0.1, 0.9) * W, rng.uniform(0.1, 0.9) * H
        if (cx / W - 0.5) ** 2 + (cy / H - 0.5) ** 2 > 0.16 + 0.03 * rng.standard_normal(): continue
        a = rng.uniform(0, np.pi); L = rng.uniform(0.045, 0.07) * W; Wd = L * rng.uniform(0.38, 0.5)
        dx, dy = xx - cx, yy - cy
        u = (dx * np.cos(a) + dy * np.sin(a)) / L; v = (-dx * np.sin(a) + dy * np.cos(a)) / Wd
        m = (u ** 2 + (v / (1 - 0.6 * np.clip(u, 0, 1))) ** 2) < 1   # лист с острым кончиком
        g = rng.uniform(0.0, 1.0)
        base = np.array([0.05 + 0.16 * g, 0.11 + 0.17 * g, 0.02 + 0.04 * g]) * rng.uniform(0.75, 1.25)
        shade = (0.75 + 0.35 * (v * 0.5 + 0.5))[..., None] * (1 - 0.25 * (np.abs(v) < 0.08)[..., None])
        col = base[None, None, :] * shade
        img[m, :3] = col[m]; img[m, 3] = 1.0
    im = bpy.data.images.new(name, W, H, alpha=True)
    im.pixels.foreach_set(img[::-1].ravel())
    im.pack()
    return im


def leaf_card_mat(name, im):
    m, nt, n, l = mat(name)
    m.surface_render_method = 'DITHERED'
    m.use_transparent_shadow = False   # прозрачные тени листьев в 4 раза замедляют рендер
    out = N(n, 'ShaderNodeOutputMaterial')
    bs = N(n, 'ShaderNodeBsdfPrincipled', i_Roughness=0.55)
    tx = N(n, 'ShaderNodeTexImage', image=im)
    rnd = N(n, 'ShaderNodeAttribute', attribute_name='rnd', attribute_type='INSTANCER')
    hue = N(n, 'ShaderNodeHueSaturation')
    mr = N(n, 'ShaderNodeMapRange', i_To_Min=0.47, i_To_Max=0.53); l.new(rnd.outputs['Fac'], mr.inputs['Value']); l.new(mr.outputs[0], hue.inputs['Hue'])
    mr2 = N(n, 'ShaderNodeMapRange', i_To_Min=0.7, i_To_Max=1.3); l.new(rnd.outputs['Fac'], mr2.inputs['Value']); l.new(mr2.outputs[0], hue.inputs['Value'])
    l.new(tx.outputs['Color'], hue.inputs['Color'])
    l.new(hue.outputs['Color'], bs.inputs['Base Color']); l.new(tx.outputs['Alpha'], bs.inputs['Alpha'])
    tr = N(n, 'ShaderNodeBsdfTranslucent'); l.new(hue.outputs['Color'], tr.inputs['Color'])
    mix = N(n, 'ShaderNodeMixShader', i_Fac=0.3); l.new(bs.outputs[0], mix.inputs[1]); l.new(tr.outputs[0], mix.inputs[2])
    tm = N(n, 'ShaderNodeBsdfTransparent'); mx2 = N(n, 'ShaderNodeMixShader')
    l.new(tx.outputs['Alpha'], mx2.inputs['Fac']); l.new(tm.outputs[0], mx2.inputs[1]); l.new(mix.outputs[0], mx2.inputs[2])
    l.new(mx2.outputs[0], out.inputs['Surface'])
    return m


def card_obj(name, size):
    me = bpy.data.meshes.new(name)
    h = size / 2
    me.from_pydata([(-h, -h, 0.08 * size), (h, -h, 0.08 * size), (h, h, -0.05 * size), (-h, h, -0.05 * size), (0, 0, 0.12 * size)], [],
                   [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
    uv = me.uv_layers.new(name='UVMap')
    uvs = {0: (0, 0), 1: (1, 0), 2: (1, 1), 3: (0, 1), 4: (0.5, 0.5)}
    for lp in me.loops: uv.data[lp.index].uv = uvs[lp.vertex_index]
    return bpy.data.objects.new(name, me)


def leaf_mat(name, c1, c2):
    m, nt, n, l = mat(name)
    out = N(n, 'ShaderNodeOutputMaterial')
    bs = N(n, 'ShaderNodeBsdfPrincipled', i_Roughness=0.5)
    rnd = N(n, 'ShaderNodeAttribute', attribute_name='rnd', attribute_type='INSTANCER')
    ramp = N(n, 'ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = c1
    ramp.color_ramp.elements[1].color = c2
    l.new(rnd.outputs['Fac'], ramp.inputs['Fac'])
    l.new(ramp.outputs['Color'], bs.inputs['Base Color'])
    tr = N(n, 'ShaderNodeBsdfTranslucent')
    l.new(ramp.outputs['Color'], tr.inputs['Color'])
    mix = N(n, 'ShaderNodeMixShader', i_Fac=0.25)
    l.new(bs.outputs[0], mix.inputs[1]); l.new(tr.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs['Surface'])
    return m


def flat_mat(name, c, rough=0.8, bump=0.0, bscale=8.0):
    m, nt, n, l = mat(name)
    out = N(n, 'ShaderNodeOutputMaterial')
    bs = N(n, 'ShaderNodeBsdfPrincipled', i_Roughness=rough)
    bs.inputs['Base Color'].default_value = c
    l.new(bs.outputs[0], out.inputs['Surface'])
    if bump:
        nz = N(n, 'ShaderNodeTexNoise', i_Scale=bscale, i_Detail=8.0)
        bp = N(n, 'ShaderNodeBump', i_Strength=bump)
        l.new(nz.outputs['Fac'], bp.inputs['Height']); l.new(bp.outputs['Normal'], bs.inputs['Normal'])
    return m


def ground_mat():
    m, nt, n, l = mat('Ground')
    out = N(n, 'ShaderNodeOutputMaterial')
    bs = N(n, 'ShaderNodeBsdfPrincipled', i_Roughness=0.9)
    tc = N(n, 'ShaderNodeTexCoord')
    sep = N(n, 'ShaderNodeSeparateXYZ'); l.new(tc.outputs['Object'], sep.inputs[0])
    ab = N(n, 'ShaderNodeMath', operation='ABSOLUTE'); l.new(sep.outputs['Y'], ab.inputs[0])
    nz = N(n, 'ShaderNodeTexNoise', i_Scale=0.6, i_Detail=4.0); l.new(tc.outputs['Object'], nz.inputs['Vector'])
    off = N(n, 'ShaderNodeMath', operation='MULTIPLY_ADD', i_Value_001=1.2, i_Value_002=-0.6)
    l.new(nz.outputs['Fac'], off.inputs[0])
    ad = N(n, 'ShaderNodeMath', operation='ADD'); l.new(ab.outputs[0], ad.inputs[0]); l.new(off.outputs[0], ad.inputs[1])
    dirt = N(n, 'ShaderNodeMapRange', i_From_Min=2.35, i_From_Max=1.8)   # 1 = колея
    l.new(ad.outputs[0], dirt.inputs['Value'])
    # колеи от гусениц: |y| ~ 1.1
    rut = N(n, 'ShaderNodeMath', operation='SUBTRACT', i_Value_001=1.1); l.new(ab.outputs[0], rut.inputs[0])
    rab = N(n, 'ShaderNodeMath', operation='ABSOLUTE'); l.new(rut.outputs[0], rab.inputs[0])
    rmask = N(n, 'ShaderNodeMapRange', i_From_Min=0.38, i_From_Max=0.15); l.new(rab.outputs[0], rmask.inputs['Value'])
    nz2 = N(n, 'ShaderNodeTexNoise', i_Scale=6.0, i_Detail=10.0, i_Roughness=0.6); l.new(tc.outputs['Object'], nz2.inputs['Vector'])
    cr = N(n, 'ShaderNodeValToRGB')
    cr.color_ramp.elements[0].color = (0.085, 0.06, 0.04, 1); cr.color_ramp.elements[1].color = (0.22, 0.165, 0.11, 1)
    l.new(nz2.outputs['Fac'], cr.inputs['Fac'])
    wet = N(n, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    wet.inputs['Factor'].default_value = 0.0
    l.new(rmask.outputs[0], wet.inputs['Factor']); l.new(cr.outputs['Color'], wet.inputs[6])
    wet.inputs[7].default_value = (0.55, 0.5, 0.45, 1)
    nzt = N(n, 'ShaderNodeTexNoise', i_Scale=60.0, i_Detail=6.0); l.new(tc.outputs['Object'], nzt.inputs['Vector'])
    grass = N(n, 'ShaderNodeValToRGB')
    grass.color_ramp.elements[0].color = (0.05, 0.085, 0.022, 1); grass.color_ramp.elements[1].color = (0.15, 0.2, 0.055, 1)
    l.new(nzt.outputs['Fac'], grass.inputs['Fac'])
    mx = N(n, 'ShaderNodeMix', data_type='RGBA'); l.new(dirt.outputs[0], mx.inputs['Factor'])
    l.new(grass.outputs['Color'], mx.inputs[6]); l.new(wet.outputs[2], mx.inputs[7])
    l.new(mx.outputs[2], bs.inputs['Base Color'])
    nz3 = N(n, 'ShaderNodeTexNoise', i_Scale=14.0, i_Detail=12.0); l.new(tc.outputs['Object'], nz3.inputs['Vector'])
    vor = N(n, 'ShaderNodeTexVoronoi', i_Scale=3.5); l.new(tc.outputs['Object'], vor.inputs['Vector'])
    hm = N(n, 'ShaderNodeMath', operation='MULTIPLY_ADD', i_Value_001=0.4); l.new(vor.outputs['Distance'], hm.inputs[0]); l.new(nz3.outputs['Fac'], hm.inputs[2])
    bp = N(n, 'ShaderNodeBump', i_Strength=0.6, i_Distance=0.1); l.new(hm.outputs[0], bp.inputs['Height'])
    l.new(bp.outputs['Normal'], bs.inputs['Normal'])
    l.new(bs.outputs[0], out.inputs['Surface'])
    return m


def puff_mat(name, color, dens, nscale=1.6, lo=0.35, hi=0.75):
    m, nt, n, l = mat(name)
    out = N(n, 'ShaderNodeOutputMaterial')
    vol = N(n, 'ShaderNodeVolumePrincipled', i_Anisotropy=0.35)
    vol.inputs['Color'].default_value = color
    tc = N(n, 'ShaderNodeTexCoord')
    oi = N(n, 'ShaderNodeObjectInfo')
    ln = N(n, 'ShaderNodeVectorMath', operation='LENGTH'); l.new(tc.outputs['Object'], ln.inputs[0])
    fall = N(n, 'ShaderNodeMapRange', i_From_Min=1.0, i_From_Max=0.25, interpolation_type='SMOOTHSTEP')
    l.new(ln.outputs['Value'], fall.inputs['Value'])
    vo = N(n, 'ShaderNodeVectorMath', operation='ADD'); l.new(tc.outputs['Object'], vo.inputs[0])
    rv = N(n, 'ShaderNodeCombineXYZ'); l.new(oi.outputs['Random'], rv.inputs[0]); l.new(oi.outputs['Random'], rv.inputs[1])
    sc_ = N(n, 'ShaderNodeVectorMath', operation='SCALE'); sc_.inputs['Scale'].default_value = 40.0
    l.new(rv.outputs[0], sc_.inputs[0]); l.new(sc_.outputs[0], vo.inputs[1])
    nz = N(n, 'ShaderNodeTexNoise', i_Scale=nscale, i_Detail=8.0, i_Roughness=0.62); l.new(vo.outputs[0], nz.inputs['Vector'])
    nm = N(n, 'ShaderNodeMapRange', i_From_Min=lo, i_From_Max=hi); l.new(nz.outputs['Fac'], nm.inputs['Value'])
    m1 = N(n, 'ShaderNodeMath', operation='MULTIPLY'); l.new(fall.outputs[0], m1.inputs[0]); l.new(nm.outputs[0], m1.inputs[1])
    m2 = N(n, 'ShaderNodeMath', operation='MULTIPLY'); l.new(m1.outputs[0], m2.inputs[0]); l.new(oi.outputs['Alpha'], m2.inputs[1])
    m3 = N(n, 'ShaderNodeMath', operation='MULTIPLY', i_Value_001=dens); l.new(m2.outputs[0], m3.inputs[0])
    l.new(m3.outputs[0], vol.inputs['Density'])
    l.new(vol.outputs[0], out.inputs['Volume'])
    return m


def emit_mat(name, c, s):
    m, nt, n, l = mat(name)
    out = N(n, 'ShaderNodeOutputMaterial')
    em = N(n, 'ShaderNodeEmission', i_Strength=s)
    em.inputs['Color'].default_value = c
    l.new(em.outputs[0], out.inputs['Surface'])
    return m


# ---------------- мир: небо с облаками и дымка ----------------
def world():
    w = bpy.data.worlds.new('W'); sc.world = w
    w.use_nodes = True
    nt = w.node_tree; n = nt.nodes; l = nt.links; n.clear()
    out = N(n, 'ShaderNodeOutputWorld')
    sky = N(n, 'ShaderNodeTexSky', sky_type='MULTIPLE_SCATTERING')
    sky.sun_elevation = math.radians(24); sky.sun_rotation = math.radians(205)
    for a, v in (('air_density', 1.0), ('aerosol_density', 2.2), ('ozone_density', 1.0)):
        if hasattr(sky, a): setattr(sky, a, v)
    tc = N(n, 'ShaderNodeTexCoord')
    sep = N(n, 'ShaderNodeSeparateXYZ'); l.new(tc.outputs['Generated'], sep.inputs[0])
    zz = N(n, 'ShaderNodeMath', operation='ADD', i_Value_001=0.06); l.new(sep.outputs['Z'], zz.inputs[0])
    dx = N(n, 'ShaderNodeMath', operation='DIVIDE'); l.new(sep.outputs['X'], dx.inputs[0]); l.new(zz.outputs[0], dx.inputs[1])
    dy = N(n, 'ShaderNodeMath', operation='DIVIDE'); l.new(sep.outputs['Y'], dy.inputs[0]); l.new(zz.outputs[0], dy.inputs[1])
    cv = N(n, 'ShaderNodeCombineXYZ'); l.new(dx.outputs[0], cv.inputs[0]); l.new(dy.outputs[0], cv.inputs[1])
    nz = N(n, 'ShaderNodeTexNoise', i_Scale=0.55, i_Detail=7.0, i_Roughness=0.58, i_Distortion=0.15)
    l.new(cv.outputs[0], nz.inputs['Vector'])
    cm = N(n, 'ShaderNodeMapRange', i_From_Min=0.54, i_From_Max=0.6); l.new(nz.outputs['Fac'], cm.inputs['Value'])
    hz = N(n, 'ShaderNodeMapRange', i_From_Min=0.0, i_From_Max=0.12); l.new(sep.outputs['Z'], hz.inputs['Value'])
    cmask = N(n, 'ShaderNodeMath', operation='MULTIPLY'); l.new(cm.outputs[0], cmask.inputs[0]); l.new(hz.outputs[0], cmask.inputs[1])
    # тень внутри облака: второй шум
    sh = N(n, 'ShaderNodeMapRange', i_From_Min=0.56, i_From_Max=0.75, i_To_Min=1.0, i_To_Max=0.0); l.new(nz.outputs['Fac'], sh.inputs['Value'])
    ccol = N(n, 'ShaderNodeMix', data_type='RGBA'); l.new(sh.outputs[0], ccol.inputs['Factor'])
    ccol.inputs[6].default_value = (0.62, 0.66, 0.74, 1); ccol.inputs[7].default_value = (1.0, 0.97, 0.92, 1)
    bw = N(n, 'ShaderNodeRGBToBW'); l.new(sky.outputs['Color'], bw.inputs[0])
    cst = N(n, 'ShaderNodeMath', operation='MULTIPLY', i_Value_001=0.17 * 1.35); l.new(bw.outputs[0], cst.inputs[0])
    cb = N(n, 'ShaderNodeBackground'); l.new(ccol.outputs[2], cb.inputs['Color']); l.new(cst.outputs[0], cb.inputs['Strength'])
    sb = N(n, 'ShaderNodeBackground', i_Strength=0.17); l.new(sky.outputs['Color'], sb.inputs['Color'])
    mx = N(n, 'ShaderNodeMixShader'); l.new(cmask.outputs[0], mx.inputs['Fac']); l.new(sb.outputs[0], mx.inputs[1]); l.new(cb.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], out.inputs['Surface'])
    vol = N(n, 'ShaderNodeVolumePrincipled', i_Density=0.0035, i_Anisotropy=0.5)
    vol.inputs['Color'].default_value = (0.75, 0.82, 0.95, 1)
    sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = 4.2; sun.angle = math.radians(1.5)
    sun.color = (1.0, 0.9, 0.78)
    so = bpy.data.objects.new('Sun', sun); sc.collection.objects.link(so)
    so.rotation_euler = Euler((math.radians(90 - 24), 0, math.radians(205 + 90)), 'XYZ')


# ---------------- рельеф ----------------
HEDGES_Y = [6.2, -8.8]          # живые изгороди вдоль дороги


def height(x, y):
    ay = abs(y)
    h = 0.35 * noise.noise(Vector((x * 0.02, y * 0.02, 0.3))) + 0.08 * noise.noise(Vector((x * 0.2, y * 0.2, 1.7)))
    flat = min(1.0, max(0.0, (ay - 3.0) / 8.0))
    h *= 0.25 + 0.75 * flat
    if ay > 20:
        h += (ay - 20) * 0.04 + 2.5 * noise.noise(Vector((x * 0.008, y * 0.008, 5.0))) * min(1, (ay - 20) / 40)
    for hy in HEDGES_Y:                      # земляной вал под изгородью
        d = abs(y - hy)
        h += 1.0 * math.exp(-(d / 1.3) ** 2)
    # колеи
    r = abs(ay - 1.1)
    if ay < 2.2:
        pass   # колеи только в текстуре: в сетке они давали ступеньки света
    return h


def gdens(x, y):
    ay = abs(y)
    if ay < 1.95: return 0.0
    d = min(1.0, (ay - 1.95) / 0.9)
    if ay < 5.5: d *= 1.8
    if ay > 9: d *= 0.55
    if y > HEDGES_Y[0] + 1.5 or y < HEDGES_Y[1] - 1.5: d *= 0.12   # за изгородями почти не видно
    for hy in HEDGES_Y:
        if abs(y - hy) < 2.2: d *= 0.35
    if x < 0 or x > 230: d *= 0.2
    return d


def terrain():
    xs = [-160 + i * 1.0 for i in range(0, 461)]
    ys = []
    y = -140.0
    while y <= 140.0:
        ys.append(round(y, 3))
        ay = abs(y)
        y += 0.25 if ay < 4 else 0.6 if ay < 18 else 1.5 if ay < 45 else 4.0
    verts, faces, dens = [], [], []
    for y in ys:
        for x in xs:
            verts.append((x, y, height(x, y))); dens.append(gdens(x, y))
    nx = len(xs)
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    me = bpy.data.meshes.new('Terrain')
    me.from_pydata(verts, [], faces)
    at = me.attributes.new('gdens', 'FLOAT', 'POINT')
    at.data.foreach_set('value', dens)
    gs = [min(1.0, max(0.42, 0.42 + (abs(v[1]) - 5.0) / 3.0 * 0.58)) for v in verts]
    a2 = me.attributes.new('gscale', 'FLOAT', 'POINT'); a2.data.foreach_set('value', gs)
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new('Terrain', me); sc.collection.objects.link(ob)
    me.materials.append(ground_mat())
    return ob


# ---------------- трава ----------------
def grass_clump(name, nbl, hmin, hmax, kind):
    bm = bmesh.new()
    cl = bm.loops.layers.float_color.new('Col')
    rr = random.Random(hash(name) & 0xffff)
    for b in range(nbl):
        bx, by = rr.uniform(-0.16, 0.16), rr.uniform(-0.16, 0.16)
        h = rr.uniform(hmin, hmax)
        a = rr.uniform(0, 2 * math.pi)
        dvec = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-dvec.y, dvec.x, 0))
        lean = rr.uniform(0.1, 0.45)
        w0 = rr.uniform(0.014, 0.026)
        seg = 5
        rows = []
        for s in range(seg + 1):
            t = s / seg
            c = Vector((bx, by, 0)) + dvec * (lean * h * t * t) + Vector((0, 0, h * t * (1 - 0.18 * t * t)))
            w = w0 * (1 - t) ** 0.6 + 0.0015
            rows.append((bm.verts.new(c - side * w), bm.verts.new(c + side * w), t))
        dry = rr.random() < (0.35 if kind == 'dry' else 0.12)
        base = Vector((0.035, 0.065, 0.015)); tip = Vector((0.24, 0.32, 0.075)) if not dry else Vector((0.42, 0.36, 0.16))
        for s in range(seg):
            f = bm.faces.new((rows[s][0], rows[s][1], rows[s + 1][1], rows[s + 1][0]))
            for lp in f.loops:
                t = rows[s][2] if lp.vert in rows[s][:2] else rows[s + 1][2]
                c = base.lerp(tip, t ** 0.8)
                lp[cl] = (c.x, c.y, c.z, 1)
        if kind == 'seed' and rr.random() < 0.6:   # колоски
            top = rows[-1][0].co.copy()
            for k in range(3):
                q = top + Vector((0, 0, 0.03 + k * 0.035))
                vs = [bm.verts.new(q + Vector((dx, dy, dz))) for dx, dy, dz in ((-0.008, 0, 0), (0.008, 0, 0), (0, 0.006, 0.03), (0, -0.006, 0.03))]
                f = bm.faces.new((vs[0], vs[2], vs[1], vs[3]))
                for lp in f.loops: lp[cl] = (0.5, 0.45, 0.22, 1)
        if kind == 'flower' and rr.random() < 0.3:
            top = rows[-1][0].co.copy()
            col = (0.9, 0.85, 0.75, 1) if rr.random() < 0.6 else (0.85, 0.65, 0.05, 1)
            vs = [bm.verts.new(top + Vector((math.cos(k * 1.256) * 0.025, math.sin(k * 1.256) * 0.025, 0.004 * (k % 2)))) for k in range(5)]
            f = bm.faces.new(vs)
            for lp in f.loops: lp[cl] = col
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    me.materials.append(GRASS_M)
    return ob


def leaf_obj(name, size):
    me = bpy.data.meshes.new(name)
    s = size
    me.from_pydata([(0, -0.35 * s, 0), (0.5 * s, 0, 0.06 * s), (0, 0.35 * s, 0), (-0.5 * s, 0, 0.06 * s), (0.0, 0, 0.1 * s)], [],
                   [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
    ob = bpy.data.objects.new(name, me)
    return ob


def src_collection(name, objs):
    c = bpy.data.collections.new(name); sc.collection.children.link(c)
    for o in objs: c.objects.link(o)
    bpy.context.view_layer.layer_collection.children[name].exclude = True
    return c


def scatter_gn(target, coll, density, attr, smin, smax, tilt, wind, keep=True, rot_full=False, seed=0, align=False, cull=None):
    ng = bpy.data.node_groups.new(target.name + '_GN', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = ng.nodes; l = ng.links
    gi = n.new('NodeGroupInput'); go = n.new('NodeGroupOutput')
    dist = n.new('GeometryNodeDistributePointsOnFaces'); dist.distribute_method = 'RANDOM'
    dist.inputs['Seed'].default_value = seed
    l.new(gi.outputs[0], dist.inputs['Mesh'])
    if attr:
        na = n.new('GeometryNodeInputNamedAttribute'); na.data_type = 'FLOAT'; na.inputs['Name'].default_value = attr
        mul = n.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = density
        l.new(na.outputs['Attribute'], mul.inputs[0]); l.new(mul.outputs[0], dist.inputs['Density'])
    else:
        dist.inputs['Density'].default_value = density
    pts = dist.outputs['Points']
    CULL = None
    if cull is not None:   # без травы в радиусе 1.6 м от камеры (не закрывает кадр)
        oi = n.new('GeometryNodeObjectInfo'); oi.inputs['Object'].default_value = cull; oi.transform_space = 'RELATIVE'
        ps = n.new('GeometryNodeInputPosition')
        dv = n.new('ShaderNodeVectorMath'); dv.operation = 'DISTANCE'
        l.new(ps.outputs[0], dv.inputs[0]); l.new(oi.outputs['Location'], dv.inputs[1])
        cmp = n.new('FunctionNodeCompare'); cmp.data_type = 'FLOAT'; cmp.operation = 'LESS_THAN'; cmp.inputs['B'].default_value = 0.9
        l.new(dv.outputs['Value'], cmp.inputs['A'])
        CULL = cmp
    ci = n.new('GeometryNodeCollectionInfo'); ci.inputs['Collection'].default_value = coll
    ci.inputs['Separate Children'].default_value = True; ci.inputs['Reset Children'].default_value = True
    iop = n.new('GeometryNodeInstanceOnPoints'); iop.inputs['Pick Instance'].default_value = True
    l.new(pts, iop.inputs['Points']); l.new(ci.outputs[0], iop.inputs['Instance'])
    ri = n.new('FunctionNodeRandomValue'); ri.data_type = 'INT'; ri.inputs['Min'].default_value = 0; ri.inputs['Max'].default_value = 99
    ri.inputs['Seed'].default_value = seed + 1
    l.new(ri.outputs[0], iop.inputs['Instance Index'])
    rr_ = n.new('FunctionNodeRandomValue'); rr_.data_type = 'FLOAT_VECTOR'; rr_.inputs['Seed'].default_value = seed + 2
    t = 3.1416 if rot_full else tilt
    rr_.inputs[0].default_value = (-t, -t, 0); rr_.inputs[1].default_value = (t, t, 6.283)
    if rot_full: rr_.inputs[1].default_value = (6.283, 6.283, 6.283); rr_.inputs[0].default_value = (0, 0, 0)
    l.new(rr_.outputs[0], iop.inputs['Rotation'])
    rs = n.new('FunctionNodeRandomValue'); rs.data_type = 'FLOAT'; rs.inputs['Min'].default_value = smin; rs.inputs['Max'].default_value = smax
    rs.inputs['Seed'].default_value = seed + 3
    if attr == 'gdens':
        na2 = n.new('GeometryNodeInputNamedAttribute'); na2.data_type = 'FLOAT'; na2.inputs['Name'].default_value = 'gscale'
        ms = n.new('ShaderNodeMath'); ms.operation = 'MULTIPLY'
        l.new(rs.outputs[0], ms.inputs[0]); l.new(na2.outputs['Attribute'], ms.inputs[1])
        if CULL is not None:
            sw = n.new('GeometryNodeSwitch'); sw.input_type = 'FLOAT'
            l.new(CULL.outputs['Result'], sw.inputs['Switch']); l.new(ms.outputs[0], sw.inputs['False']); sw.inputs['True'].default_value = 0.0
            l.new(sw.outputs[0], iop.inputs['Scale'])
        else:
            l.new(ms.outputs[0], iop.inputs['Scale'])
    else:
        l.new(rs.outputs[0], iop.inputs['Scale'])
    sto = n.new('GeometryNodeStoreNamedAttribute'); sto.data_type = 'FLOAT'; sto.domain = 'INSTANCE'
    sto.inputs['Name'].default_value = 'rnd'
    rv = n.new('FunctionNodeRandomValue'); rv.data_type = 'FLOAT'; rv.inputs['Seed'].default_value = seed + 4
    l.new(iop.outputs[0], sto.inputs['Geometry']); l.new(rv.outputs[0], sto.inputs['Value'])
    last = sto.outputs[0]
    if wind:
        rot = n.new('GeometryNodeRotateInstances')
        pos = n.new('GeometryNodeInputPosition'); tm = n.new('GeometryNodeInputSceneTime')
        vm = n.new('ShaderNodeVectorMath'); vm.operation = 'SCALE'; vm.inputs['Scale'].default_value = 0.25
        l.new(pos.outputs[0], vm.inputs[0])
        nz = n.new('ShaderNodeTexNoise'); nz.noise_dimensions = '4D'; nz.inputs['Scale'].default_value = 1.0
        l.new(vm.outputs[0], nz.inputs['Vector'])
        tw = n.new('ShaderNodeMath'); tw.operation = 'MULTIPLY'; tw.inputs[1].default_value = 0.6
        l.new(tm.outputs['Seconds'], tw.inputs[0]); l.new(tw.outputs[0], nz.inputs['W'])
        sub = n.new('ShaderNodeVectorMath'); sub.operation = 'SUBTRACT'; sub.inputs[1].default_value = (0.5, 0.5, 0.5)
        l.new(nz.outputs['Color'], sub.inputs[0])
        sc2 = n.new('ShaderNodeVectorMath'); sc2.operation = 'MULTIPLY'; sc2.inputs[1].default_value = (wind, wind, 0)
        l.new(sub.outputs[0], sc2.inputs[0])
        l.new(last, rot.inputs['Instances']); l.new(sc2.outputs[0], rot.inputs['Rotation'])
        rot.inputs['Local Space'].default_value = False
        pv = n.new('GeometryNodeInputPosition'); l.new(pv.outputs[0], rot.inputs['Pivot Point'])
        last = rot.outputs[0]
    if keep:
        j = n.new('GeometryNodeJoinGeometry'); l.new(gi.outputs[0], j.inputs[0]); l.new(last, j.inputs[0])
        l.new(j.outputs[0], go.inputs[0])
    else:
        l.new(last, go.inputs[0])
    md = target.modifiers.new('scatter', 'NODES'); md.node_group = ng
    return md


# ---------------- изгороди и деревья ----------------
def blob(bm, c, r, sq=1.0, seed=0):
    res = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
    for v in res['verts']:
        p = v.co.copy()
        d = 1 + 0.28 * noise.noise(p * (1.6 / r) + Vector((seed, seed * 0.3, 0))) + 0.12 * noise.noise(p * (4 / r) + Vector((0, seed, 1)))
        v.co = Vector((p.x * d, p.y * d, p.z * d * sq)) + c


def vegetation():
    fol = bmesh.new(); trunks = bmesh.new(); far = bmesh.new()
    rr = random.Random(3)
    # кусты на валах
    for hy in HEDGES_Y:
        x = -60
        while x < 290:
            y = hy + rr.uniform(-0.7, 0.7)
            r = rr.uniform(1.2, 2.0)
            blob(fol, Vector((x, y, height(x, y) + 0.6 + r * 0.55)), r, 0.85, rr.random() * 50)
            x += rr.uniform(1.3, 2.2)
        x = -60 + rr.uniform(0, 10)
        while x < 290:   # деревья в изгороди
            y = hy + rr.uniform(-0.8, 0.8)
            th = rr.uniform(6, 10)
            z0 = height(x, y) + 0.5
            res = bmesh.ops.create_cone(trunks, cap_ends=True, segments=8, radius1=0.35, radius2=0.18, depth=th)
            for v in res['verts']: v.co += Vector((x, y, z0 + th / 2))
            W = rr.uniform(3.5, 5.0)
            for k in range(rr.randint(16, 24)):
                cr = rr.uniform(1.0, 1.9)
                a = rr.uniform(0, 6.283); rad = W * rr.random() ** 0.5
                zz = z0 + th - rr.uniform(-2.0, 5.5) * (1 - 0.3 * rad / W)
                blob(fol, Vector((x + math.cos(a) * rad, y + math.sin(a) * rad, zz)), cr, 0.85, rr.random() * 80)
            x += rr.uniform(9, 22)
    # поперечная изгородь далеко впереди и сзади
    for hx in (265.0, -120.0):
        y = -60
        while y < 60:
            if abs(y) > 3.5:
                r = rr.uniform(1.4, 2.2)
                blob(fol, Vector((hx + rr.uniform(-0.6, 0.6), y, height(hx, y) + 0.5 + r * 0.6)), r, 0.9, rr.random() * 50)
            y += rr.uniform(1.4, 2.2)
        for k in range(10):
            y = rr.uniform(-55, 55)
            if abs(y) < 6: continue
            z0 = height(hx, y); th = rr.uniform(8, 13)
            for j in range(4):
                cr = rr.uniform(2.4, 3.4)
                blob(fol, Vector((hx + rr.uniform(-2, 2), y + rr.uniform(-2, 2), z0 + th - rr.uniform(0, 3))), cr, 0.8, rr.random() * 80)
    # дальние поля: ряды деревьев (без листьев-карточек)
    for fy in (42, 78, 118, -48, -85, -125):
        x = -160
        while x < 300:
            y = fy + rr.uniform(-2, 2)
            cr = rr.uniform(3, 6)
            blob(far, Vector((x, y, height(x, y) + cr * 0.9 + rr.uniform(0, 4))), cr, 0.8, rr.random() * 90)
            x += rr.uniform(4, 8)
    for fx in (60, 160, -40):
        for side in (1, -1):
            y = 20 * side
            while abs(y) < 130:
                cr = rr.uniform(2.5, 5)
                blob(far, Vector((fx + rr.uniform(-2, 2), y, height(fx, y) + cr * 0.9 + rr.uniform(0, 3))), cr, 0.8, rr.random() * 90)
                y += rr.uniform(4, 7) * side

    def mk(bm, name, m):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = True
        ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); me.materials.append(m)
        return ob
    fo = mk(fol, 'Foliage', flat_mat('FolBase', (0.02, 0.035, 0.01, 1), 0.9, 0.4, 3))
    mk(trunks, 'Trunks', flat_mat('Bark', (0.035, 0.03, 0.025, 1), 0.95, 0.8, 6))
    fa = mk(far, 'FarTrees', flat_mat('FarFol', (0.045, 0.07, 0.025, 1), 0.85, 0.9, 1.2))
    return fo, fa


# ---------------- танк ----------------
TRACK_P = 0.0775   # шаг трака в единицах модели (≈0.157 м)
TRACK_NG = None


def track_scroll_ng():
    ng = bpy.data.node_groups.new('TrackScroll', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = ng.nodes; l = ng.links
    gi = n.new('NodeGroupInput'); go = n.new('NodeGroupOutput')
    ph = n.new('ShaderNodeValue'); ph.name = 'Phase'; ph.outputs[0].default_value = 0.0
    md = n.new('ShaderNodeMath'); md.operation = 'FLOORED_MODULO'; md.inputs[1].default_value = TRACK_P
    l.new(ph.outputs[0], md.inputs[0])
    pos = n.new('GeometryNodeInputPosition'); sep = n.new('ShaderNodeSeparateXYZ'); l.new(pos.outputs[0], sep.inputs[0])
    def cmp(sock, op, v):
        m = n.new('ShaderNodeMath'); m.operation = op; m.inputs[1].default_value = v; l.new(sock, m.inputs[0]); return m.outputs[0]
    def mul(a, b):
        m = n.new('ShaderNodeMath'); m.operation = 'MULTIPLY'; l.new(a, m.inputs[0]); l.new(b, m.inputs[1]); return m.outputs[0]
    bot = mul(mul(cmp(sep.outputs['Z'], 'LESS_THAN', -0.55), cmp(sep.outputs['Y'], 'GREATER_THAN', -0.85)), cmp(sep.outputs['Y'], 'LESS_THAN', 1.30))
    top = mul(mul(cmp(sep.outputs['Z'], 'GREATER_THAN', -0.17), cmp(sep.outputs['Y'], 'GREATER_THAN', -1.15)), cmp(sep.outputs['Y'], 'LESS_THAN', 1.60))
    dif = n.new('ShaderNodeMath'); dif.operation = 'SUBTRACT'; l.new(bot, dif.inputs[0]); l.new(top, dif.inputs[1])
    oy = mul(dif.outputs[0], md.outputs[0])
    cv = n.new('ShaderNodeCombineXYZ'); l.new(oy, cv.inputs['Y'])
    sp = n.new('GeometryNodeSetPosition'); l.new(gi.outputs[0], sp.inputs['Geometry']); l.new(cv.outputs[0], sp.inputs['Offset'])
    l.new(sp.outputs[0], go.inputs[0])
    return ng


def tank():
    bpy.ops.import_scene.gltf(filepath=MODELS + 'c903938af7f347dc9c64cda035e9f7ab/model.glb')
    root = bpy.data.objects['Sketchfab_model']
    for m in bpy.data.materials:   # [SOLID]: без прозрачности
        if m.name.startswith(('M4_', 'MG_', 'Bullet')):
            m.surface_render_method = 'DITHERED'
            if hasattr(m, 'blend_method'): m.blend_method = 'OPAQUE'
            for nd in m.node_tree.nodes:
                if nd.type == 'NORMAL_MAP':
                    nd.inputs['Strength'].default_value = 0.45
                if nd.type == 'BSDF_PRINCIPLED':
                    a = nd.inputs['Alpha']
                    for lk in list(a.links): m.node_tree.links.remove(lk)
                    a.default_value = 1.0
    bpy.context.view_layer.update()
    for nm in ('Object_110', 'Object_111'):
        ob = bpy.data.objects[nm]
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True); bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.separate(type='LOOSE'); bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Object_')]
    hold = bpy.data.objects.new('TankHold', None); sc.collection.objects.link(hold)
    root.parent = hold
    # гусеницы: запечь в координаты модели и двигать траки по прямым участкам (GN)
    global TRACK_NG
    TRACK_NG = track_scroll_ng()
    for o in [o for o in bpy.data.objects if o.type == 'MESH' and any(m and m.name.startswith('M4_Firefly_Tracks') for m in o.data.materials)]:
        mw = o.matrix_world.copy()
        o.parent = None
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)
        o.parent = hold
        md = o.modifiers.new('tracks', 'NODES'); md.node_group = TRACK_NG
    pivots = {}

    def wbb(o):
        b = [o.matrix_world @ Vector(c) for c in o.bound_box]
        return (Vector((min(v.x for v in b), min(v.y for v in b), min(v.z for v in b))),
                Vector((max(v.x for v in b), max(v.y for v in b), max(v.z for v in b))))

    def piv(o, name, at):
        p = bpy.data.objects.new(name, None); sc.collection.objects.link(p)
        p.parent = hold; p.location = at
        bpy.context.view_layer.update()
        e = o.parent if o.name == 'Object_143' else o  # ствол — через его узел; колёса — сам меш
        mw = e.matrix_world.copy()
        e.parent = p
        e.matrix_world = mw
        return p
    wheels = []
    barrel = None
    for o in meshes:
        mn, mx = wbb(o)
        s = mx - mn
        c = (mn + mx) / 2
        if o.name == 'Object_143' or (o.parent and o.parent.name.startswith('Cube.081')):
            barrel = (o, c)
        elif o.name.startswith(('Object_110', 'Object_111')) and 0.1 < s.y < 0.5 and abs(s.y - s.z) < 0.03 and s.x < 0.45:
            wheels.append((o, c, s.y / 2))
    print('WHEELS', len(wheels))
    bp = piv(barrel[0], 'BarrelPivot', Vector((0, 0, 0)))
    wp = []
    for o, c, r in wheels:
        wp.append((piv(o, 'Wheel_' + o.name, c), r))
    # реальный масштаб: Firefly с пушкой 7.85 м
    rig = bpy.data.objects.new('TankRig', None); sc.collection.objects.link(rig)
    hold.parent = rig
    hold.rotation_euler = (0, 0, math.radians(90)); hold.scale = (2.03, 2.03, 2.03); hold.location = (0, 0, 0.64 * 2.03 - 0.03)
    return rig, bp, wp


# ---------------- сборка ----------------
world()
# камера
cd = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cd); sc.collection.objects.link(cam); sc.camera = cam
cd.sensor_fit = 'AUTO'; cd.sensor_width = 36; cd.clip_start = 0.05; cd.clip_end = 1500
cd.dof.use_dof = True
cam.rotation_mode = 'QUATERNION'
GRASS_M = grass_mat()
ter = terrain()
clumps = [grass_clump('G%d' % i, 24, 0.25, 0.62, k) for i, k in enumerate(['green', 'green', 'dry', 'seed', 'flower', 'green', 'seed'])]
clumps += [grass_clump('GS%d' % i, 30, 0.14, 0.32, 'green') for i in range(3)]
gcol = src_collection('GrassSrc', clumps)
scatter_gn(ter, gcol, 3.0 if LOWQ else 20.0, 'gdens', 0.7, 1.25, 0.18, 0, keep=True, seed=11)
fo, fa = vegetation()
LIMG = [leaf_image('LeafImg%d' % k, seed=k + 1) for k in range(2)]
LMAT = [leaf_card_mat('LeafCard%d' % k, im) for k, im in enumerate(LIMG)]
leaves = [card_obj('L%d' % i, sz) for i, sz in enumerate((1.0, 1.25, 1.5, 1.1))]
for i, lf in enumerate(leaves): lf.data.materials.append(LMAT[i % 2])
lcol = src_collection('LeafSrc', leaves)
scatter_gn(fo, lcol, 1.0 if LOWQ else 2.6, None, 0.7, 1.4, 0, 0, keep=False, rot_full=True, seed=21)
fo.visible_shadow = False   # квадратные тени карточек → тень даёт сама форма кроны
fsh = bpy.data.objects.new('FoliageShadow', fo.data); sc.collection.objects.link(fsh)
fsh.visible_camera = False; fsh.visible_diffuse = False; fsh.visible_glossy = False; fsh.visible_volume_scatter = False
rig, barrel_pivot, wheel_pivots = tank()


# вспышка выстрела
def flash_mat():
    m, nt, n, l = mat('Flash')
    m.surface_render_method = 'BLENDED'
    out = N(n, 'ShaderNodeOutputMaterial')
    em = N(n, 'ShaderNodeEmission', i_Strength=45.0); em.inputs['Color'].default_value = (1.0, 0.5, 0.14, 1)
    lw = N(n, 'ShaderNodeLayerWeight', i_Blend=0.5)
    inv = N(n, 'ShaderNodeMath', operation='SUBTRACT', i_Value=1.0); l.new(lw.outputs['Facing'], inv.inputs[1])
    pw = N(n, 'ShaderNodeMath', operation='POWER', i_Value_001=2.5); l.new(inv.outputs[0], pw.inputs[0])
    tr = N(n, 'ShaderNodeBsdfTransparent'); mx = N(n, 'ShaderNodeMixShader')
    l.new(pw.outputs[0], mx.inputs['Fac']); l.new(tr.outputs[0], mx.inputs[1]); l.new(em.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], out.inputs['Surface'])
    return m
fl_m = flash_mat()
bmf = bmesh.new()
for (dx, dy, l, r) in ((1, 0, 1.7, 0.42), (0.15, 1, 1.0, 0.3), (0.15, -1, 1.0, 0.3), (1, 0.25, 1.1, 0.25), (1, -0.25, 1.1, 0.25)):
    res = bmesh.ops.create_cone(bmf, cap_ends=True, segments=12, radius1=r, radius2=0.02, depth=l)
    d = Vector((dx, dy, 0)).normalized()
    rot = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.transform(bmf, matrix=Matrix.Translation(d * l / 2) @ rot, verts=res['verts'])
bmesh.ops.create_icosphere(bmf, subdivisions=3, radius=0.42)
fme = bpy.data.meshes.new('Flash'); bmf.to_mesh(fme); bmf.free(); fme.materials.append(fl_m)
flash = bpy.data.objects.new('Flash', fme); sc.collection.objects.link(flash)
flash.parent = rig; flash.location = (4.2, 0, 2.26)
fll = bpy.data.lights.new('FlashL', 'POINT'); fll.color = (1, 0.6, 0.25); fll.shadow_soft_size = 0.5
flo = bpy.data.objects.new('FlashL', fll); sc.collection.objects.link(flo); flo.parent = rig; flo.location = (4.6, 0, 2.3)
MUZZLE = Vector((4.1, 0, 2.26))

DUST_M = puff_mat('Dust', (0.62, 0.52, 0.40, 1), 2.2)
SMOKE_M = puff_mat('Smoke', (0.66, 0.66, 0.64, 1), 1.0)
pbm = bmesh.new(); bmesh.ops.create_icosphere(pbm, subdivisions=2, radius=1.0)
PUFF_ME = bpy.data.meshes.new('Puff'); pbm.to_mesh(PUFF_ME); pbm.free()


# ---------------- кинематика ----------------
def smooth(t):
    t = min(1, max(0, t)); return t * t * (3 - 2 * t)


def shot_kin(s):
    """позиция танка по x от времени (сек от начала шота), с торможением."""
    v = s.get('v', 5.0); stop = s.get('stop'); brake = s.get('brake', 1.4); x0 = s.get('x0', 0.0)
    def x(t):
        if stop is None or t <= stop - brake:
            return x0 + v * t
        tb = min(t, stop) - (stop - brake)
        return x0 + v * (stop - brake) + v * (tb - tb * tb / (2 * brake))
    def spd(t):
        if stop is None or t <= stop - brake: return v
        if t >= stop: return 0.0
        return v * (1 - (t - (stop - brake)) / brake)
    return x, spd


def lerp(a, b, t): return [a[i] + (b[i] - a[i]) * t for i in range(len(a))]


def n1(t, seed): return noise.noise(Vector((t, seed, seed * 0.7)))


puff_id = [0]


def puff(mat_, frames, pos_fn, scale_fn, alpha_fn, f_show, f_hide):
    puff_id[0] += 1
    o = bpy.data.objects.new('P%d' % puff_id[0], PUFF_ME.copy() if False else PUFF_ME)
    o.data = PUFF_ME
    sc.collection.objects.link(o)
    o.material_slots and None
    if not o.data.materials: o.data.materials.append(DUST_M)
    o.active_material  # noqa
    o.material_slots[0].link = 'OBJECT'; o.material_slots[0].material = mat_
    o.rotation_euler = (R.random() * 6, R.random() * 6, R.random() * 6)
    fr = list(frames)
    ps = [pos_fn(f) for f in fr]; ss = [scale_fn(f) for f in fr]; al = [alpha_fn(f) for f in fr]
    for i in range(3):
        keys(o, 'location', i, fr, [p[i] for p in ps])
        keys(o, 'scale', i, fr, [s_ * (1.0 if i < 2 else 0.75) for s_ in ss])
    keys(o, 'color', 3, fr, al)
    keys(o, 'hide_render', -1 if False else 0, [f_show - 1, f_show, f_hide], [1, 0, 1], interp=0) if False else None
    o.hide_render = False
    keys_bool(o, f_show, f_hide)
    return o


def keys_bool(o, f0, f1):
    fc = fc_get(o, 'hide_render', 0)
    pts = [(0, 1), (f0 - 0.6, 1), (f0 - 0.5, 0), (f1 + 0.5, 0), (f1 + 0.6, 1)]
    if f0 - 0.6 <= 0: pts = [(min(0, f0 - 0.6) - 1, 0), (f1 + 0.5, 0), (f1 + 0.6, 1)]
    fc.keyframe_points.add(len(pts))
    for k, (f, v) in zip(fc.keyframe_points, pts):
        k.co = (f, v); k.interpolation = 'CONSTANT'
    fc.update()


# ---------------- доп. участники: колонна, Тигр, пехота, трассер, взрыв ----------------
def collect_tree(root, name):
    col = bpy.data.collections.new(name); sc.collection.children.link(col)
    for o in [root] + list(root.children_recursive):
        for c in list(o.users_collection): c.objects.unlink(o)
        col.objects.link(o)
    return col


FF_COL = collect_tree(rig, 'FireflyCol')
COLUMN = []
for k in range(2):
    e = bpy.data.objects.new('Column%d' % k, None); sc.collection.objects.link(e)
    e.instance_type = 'COLLECTION'; e.instance_collection = FF_COL; e.location = (0, 0, -500)
    COLUMN.append(e)


def import_glb(uid, holdname, rotz, scale, zoff):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=MODELS + uid + '/model.glb')
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type == 'MESH' and o.name.startswith('Icosphere'):
            bpy.data.objects.remove(o)
    new = [o for o in bpy.data.objects if o not in before]
    tops = [o for o in new if o.parent is None]
    hold = bpy.data.objects.new(holdname + 'Hold', None); sc.collection.objects.link(hold)
    for t in tops: t.parent = hold
    hold.rotation_euler = (0, 0, math.radians(rotz)); hold.scale = (scale,) * 3; hold.location = (0, 0, zoff)
    r = bpy.data.objects.new(holdname + 'Rig', None); sc.collection.objects.link(r); hold.parent = r
    r.location = (0, 0, -500)
    return r, new


def opaque(objs):
    for o in objs:
        if o.type != 'MESH': continue
        for m in o.data.materials:
            if not m or not m.node_tree: continue
            m.surface_render_method = 'DITHERED'
            for nd in m.node_tree.nodes:
                if nd.type == 'BSDF_PRINCIPLED':
                    for lk in list(nd.inputs['Alpha'].links): m.node_tree.links.remove(lk)
                    nd.inputs['Alpha'].default_value = 1.0


TIGER, tnew = import_glb('5dde7ae017584613a823784f744935fc', 'Tiger', -90, 1.0, 0.05)
opaque(tnew)
TROOPS = []
for k in range(4):
    tr_, snew = import_glb('b320fed6bf7c465caee2bd239aa2d930', 'Gi%d' % k, 90, 1.0, 0.0)
    opaque(snew)
    arm = next(o for o in snew if o.type == 'ARMATURE')
    act = bpy.data.actions.get('MP_WALKF') or next(a for a in bpy.data.actions if 'WALK' in a.name.upper())
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    trk = ad.nla_tracks.new(); st = trk.strips.new('walk', int(k * 3), act); st.repeat = 400
    try: st.action_slot = act.slots[0]
    except Exception: pass
    TROOPS.append(tr_)

tracer_m = emit_mat('Tracer', (1.0, 0.75, 0.3, 1), 80)
tbm = bmesh.new(); res = bmesh.ops.create_cone(tbm, cap_ends=True, segments=8, radius1=0.05, radius2=0.05, depth=4.0)
bmesh.ops.rotate(tbm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'Y'), verts=res['verts'])
tme = bpy.data.meshes.new('Tracer'); tbm.to_mesh(tme); tbm.free(); tme.materials.append(tracer_m)
TRACER = bpy.data.objects.new('Tracer', tme); sc.collection.objects.link(TRACER); TRACER.location = (0, 0, -500)
FIRE_M = None


def fire_mat():
    m, nt, n, l = mat('FireVol')
    out = N(n, 'ShaderNodeOutputMaterial')
    vol = N(n, 'ShaderNodeVolumePrincipled')
    vol.inputs['Color'].default_value = (0.08, 0.07, 0.06, 1)
    vol.inputs['Emission Color'].default_value = (1.0, 0.42, 0.08, 1)
    tc = N(n, 'ShaderNodeTexCoord'); oi = N(n, 'ShaderNodeObjectInfo')
    ln = N(n, 'ShaderNodeVectorMath', operation='LENGTH'); l.new(tc.outputs['Object'], ln.inputs[0])
    fall = N(n, 'ShaderNodeMapRange', i_From_Min=1.0, i_From_Max=0.2, interpolation_type='SMOOTHSTEP'); l.new(ln.outputs['Value'], fall.inputs['Value'])
    nz = N(n, 'ShaderNodeTexNoise', i_Scale=3.2, i_Detail=8.0, i_Distortion=0.6); l.new(tc.outputs['Object'], nz.inputs['Vector'])
    nzc = N(n, 'ShaderNodeMapRange', i_From_Min=0.45, i_From_Max=0.65); l.new(nz.outputs['Fac'], nzc.inputs['Value'])
    m1 = N(n, 'ShaderNodeMath', operation='MULTIPLY'); l.new(fall.outputs[0], m1.inputs[0]); l.new(nzc.outputs[0], m1.inputs[1])
    d = N(n, 'ShaderNodeMath', operation='MULTIPLY', i_Value_001=3.0); l.new(m1.outputs[0], d.inputs[0])
    l.new(d.outputs[0], vol.inputs['Density'])
    # цвет пламени по плотности: края тёмно-красные, середина оранжевая, ядро жёлто-белое
    cr = N(n, 'ShaderNodeValToRGB'); l.new(m1.outputs[0], cr.inputs['Fac'])
    els = cr.color_ramp.elements
    els[0].position = 0.0; els[0].color = (0.55, 0.06, 0.01, 1)
    els[1].position = 0.85; els[1].color = (1.0, 0.85, 0.45, 1)
    e_mid = els.new(0.45); e_mid.color = (1.0, 0.33, 0.04, 1)
    l.new(cr.outputs['Color'], vol.inputs['Emission Color'])
    e = N(n, 'ShaderNodeMath', operation='MULTIPLY', i_Value_001=70.0); l.new(m1.outputs[0], e.inputs[0])
    e2 = N(n, 'ShaderNodeMath', operation='MULTIPLY'); l.new(e.outputs[0], e2.inputs[0]); l.new(oi.outputs['Alpha'], e2.inputs[1])
    l.new(e2.outputs[0], vol.inputs['Emission Strength'])
    l.new(vol.outputs[0], out.inputs['Volume'])
    return m


FIRE_M = fire_mat()
BLACK_M = puff_mat('BlackSmoke', (0.06, 0.055, 0.05, 1), 5.0, 2.8, 0.42, 0.68)
hitl = bpy.data.lights.new('HitL', 'POINT'); hitl.color = (1, 0.55, 0.2); hitl.shadow_soft_size = 1.0
HITL = bpy.data.objects.new('HitL', hitl); sc.collection.objects.link(HITL)


def far_keys(ob, frames):
    for i, v in enumerate((-3000.0, 0.0, -500.0)):
        keys(ob, 'location', i, frames, [v] * len(frames))


def build_shots():
    total = 0
    for si, s in enumerate(SHOTS):
        f0, f1 = s['f0'], s['f1']
        x, spd = shot_kin(s)
        fire = s.get('fire')  # секунды «сценового» времени от начала шота
        sl = s.get('slow', 1.0)
        ts = lambda f, f0=f0, sl=sl: (f - f0) / FPS * sl
        frames = [f0 - 0.45] + list(range(f0, f1 + 1)) + [f1 + 0.45]
        Y0 = s.get('y', 0.0)
        rec = s.get('recoil', 0.26)
        # танк
        X, Z, RY, RX = [], [], [], []
        for f in frames:
            t = ts(f)
            sp = spd(t)
            mv = min(1, sp / 3)
            z = mv * (0.025 * math.sin(2 * math.pi * 1.6 * t) + 0.02 * n1(t * 2, 3))
            ry = mv * math.radians(0.6) * n1(t * 1.5, 5)
            rx = mv * math.radians(0.5) * n1(t * 1.3, 9)
            if s.get('stop') is not None:
                tb = t - s['stop']
                if -s.get('brake', 1.4) < tb < 1.2:
                    ry += math.radians(1.4) * math.exp(-((tb + 0.1) / 0.35) ** 2)
            if fire is not None:
                tf = t - fire
                if tf > 0:
                    k_ = s.get('kick', 1.0)
                    ry += -math.radians(2.6 * k_) * math.exp(-tf * 3.2) * math.sin(tf * 15 + 0.35)
                    z += 0.05 * k_ * math.exp(-tf * 4) * math.sin(tf * 15)
            X.append(x(t)); Z.append(z); RY.append(ry); RX.append(rx)
        if s.get('no_ff'):
            far_keys(rig, frames)
        else:
            keys(rig, 'location', 0, frames, X); keys(rig, 'location', 1, frames, [Y0] * len(frames))
            keys(rig, 'location', 2, frames, Z)
        keys(rig, 'rotation_euler', 1, frames, RY); keys(rig, 'rotation_euler', 0, frames, RX)
        keys(rig, 'rotation_euler', 2, frames, [0.0] * len(frames))
        for p, r in wheel_pivots:
            # видимая скорость вращения ограничена (иначе стробоскоп: катки «стоят»)
            A, a = [], 0.0
            for i in range(len(X)):
                st = (X[i] - X[i - 1]) / (r * 2.03) if i else 0.0
                a -= math.copysign(min(abs(st), 0.2 * abs(frames[i] - frames[i - 1] if i else 0)), st) if st else 0.0
                A.append(a)
            keys(p, 'rotation_euler', 0, frames, A)
        # траки: ~0.3 шага за кадр в нужную сторону (настоящие 1 трак/кадр выглядят как стоп)
        PH, ph = [], 0.0
        for i in range(len(X)):
            if i:
                dx = X[i] - X[i - 1]
                ph += math.copysign(min(abs(dx) / 2.03, 0.31 * TRACK_P * abs(frames[i] - frames[i - 1])), dx) if dx else 0.0
            PH.append(ph)
        keys(TRACK_NG, 'nodes["Phase"].outputs[0].default_value', 0, frames, PH)
        # колонна
        col = s.get('column', [])
        for k, e in enumerate(COLUMN):
            if k < len(col):
                for i, v in enumerate((col[k][0], col[k][1], 0.0)):
                    keys(e, 'location', i, frames, [v] * len(frames))
            else:
                for i, v in enumerate((0.0, 0.0, -500.0)):
                    keys(e, 'location', i, frames, [v] * len(frames))
        # Тигр
        tg_ = s.get('tiger')
        if tg_:
            tx, tsp = shot_kin({'x0': tg_['x0'], 'v': -abs(tg_.get('v', 0.0)), 'stop': tg_.get('stop'), 'brake': tg_.get('brake', 1.0)})
            TX = [tx(ts(f)) for f in frames]
            keys(TIGER, 'location', 0, frames, TX); keys(TIGER, 'location', 1, frames, [tg_.get('y', 0.0)] * len(frames))
            TZ = []
            for f in frames:
                t = ts(f); z = 0.0
                if tg_.get('v'): z = 0.02 * math.sin(2 * math.pi * 1.3 * t)
                if s.get('hit') is not None and t > s['hit']:
                    th = t - s['hit']; z += 0.06 * math.exp(-th * 5) * math.sin(th * 30)
                TZ.append(z)
            keys(TIGER, 'location', 2, frames, TZ)
        else:
            far_keys(TIGER, frames)
        # пехота рядом с танком
        tro = s.get('troops', [])
        for k, ob in enumerate(TROOPS):
            if k < len(tro):
                dx, dy = tro[k][:2]
                if len(tro[k]) > 2:   # своя скорость (идут по обочине, танк обгоняет)
                    PX = [x(0) + dx + tro[k][2] * ts(f) for f in frames]
                else:
                    PX = [x(ts(f)) + dx for f in frames]
                keys(ob, 'location', 0, frames, PX); keys(ob, 'location', 1, frames, [Y0 + dy] * len(frames))
                keys(ob, 'location', 2, frames, [height(px, Y0 + dy) - 0.02 for px in PX])
            else:
                far_keys(ob, frames)
        # ствол: откат
        BX = []
        for f in frames:
            t = ts(f); b = 0.0
            if fire is not None:
                tf = t - fire
                if 0 <= tf < 0.06: b = rec * tf / 0.06
                elif tf >= 0.06: b = rec * math.exp(-(tf - 0.06) * 5.0)
            BX.append(b)
        keys(barrel_pivot, 'location', 1, frames, BX)
        # вспышка
        fl_s, fl_e = [], []
        for f in frames:
            t = ts(f)
            if fire is not None and 0 <= t - fire < 0.11:
                k = 1 - (t - fire) / 0.11
                fl_s.append(0.3 + 1.0 * k); fl_e.append(60000 * k * k)
            else:
                fl_s.append(0.0); fl_e.append(0.0)
        for i in range(3): keys(flash, 'scale', i, frames, fl_s)
        keys(fll, 'energy', 0, frames, fl_e)
        # трассер и попадание
        hit = s.get('hit')
        TRX, TRZ = [], []
        HE = []
        for f in frames:
            t = ts(f)
            if s.get('bounce') and hit is not None and hit < t <= hit + 0.25:
                u = (t - hit) / 0.25; hx0 = (tx(hit) if tg_ else x(fire) + 60) - 3.5
                TRX.append(hx0 - 14 * u); TRZ.append(MUZZLE.z - 0.3 + 9 * u)
            elif fire is not None and hit is not None and fire <= t <= hit:
                u = (t - fire) / max(1e-3, hit - fire)
                mx_ = x(fire) + MUZZLE.x; hx = (tx(hit) if tg_ else mx_ + 60) - 3.5
                TRX.append(mx_ + (hx - mx_) * u); TRZ.append(MUZZLE.z - (MUZZLE.z - 1.35) * u)
            else:
                TRX.append(-3000.0); TRZ.append(-500.0)
            he = (40000 if s.get('bounce') else 250000) * math.exp(-(t - hit) * (25 if s.get('bounce') else 9)) if hit is not None and t >= hit else 0.0
            if hit is not None and not s.get('bounce') and t > hit + 0.08:   # горит: свет мерцает на корпусе
                he += 9000 * (0.75 + 0.15 * math.sin(t * 37) + 0.1 * math.sin(t * 61 + 1))
            HE.append(he)
        keys(TRACER, 'location', 0, frames, TRX); keys(TRACER, 'location', 1, frames, [Y0] * len(frames)); keys(TRACER, 'location', 2, frames, TRZ)
        if hit is not None:
            hp = Vector(((tx(hit) if tg_ else x(fire) + 60) - 3.3, tg_.get('y', 0.0) if tg_ else Y0, 1.35))
            deck = Vector((hp.x + 5.1, hp.y, 2.6))   # над моторным отсеком
            HP = [hp if ts(f) < hit + 0.08 or s.get('bounce') else deck for f in frames]
            for i in range(3): keys(HITL, 'location', i, frames, [q[i] for q in HP])
        keys(hitl, 'energy', 0, frames, HE)
        # камера
        cA, cB = s['cam'], s.get('cam2', s['cam'])
        tA, tB = s.get('tgt', [0, 0, 1.4]), s.get('tgt2', s.get('tgt', [0, 0, 1.4]))
        follow = s.get('follow', True)
        anchor_x = x(s.get('anchor_t', 0.0))
        on_tiger = s.get('cam_on') == 'tiger'
        L, Q, FD = [], [], []
        prevq = None
        dur = (f1 - f0) / FPS * sl
        for f in frames:
            t = ts(f)
            u = smooth(t / dur) if s.get('ease', True) else min(1, max(0, t / dur))
            off = lerp(cA, cB, u); tg = lerp(tA, tB, u)
            if on_tiger:
                bx = tx(t); base = Vector((bx, tg_.get('y', 0.0), 0)); tbase = base.copy()
            else:
                if type(follow) is float:   # камера отстаёт: танк заметно едет в кадре
                    base = Vector((follow * x(t) + (1 - follow) * anchor_x, Y0, 0))
                else:
                    base = Vector((x(t) if follow else anchor_x, Y0, 0))
                tbase = Vector((x(t), Y0, 0))
            if s.get('look') == 'tiger':
                tbase = Vector((tx(t), tg_.get('y', 0.0), 0))
            elif s.get('look') == 'ff':
                tbase = Vector((x(t), Y0, 0))
            hh = s.get('hand', 0.03)
            sh = Vector((n1(t * 0.9, 21), n1(t * 0.9, 22), n1(t * 0.9, 23))) * hh
            for ev in (fire, hit):
                if ev is not None and t > ev:
                    tf = t - ev
                    amp = 0.12 if ev == fire else s.get('hit_shake', 0.08)
                    sh += Vector((n1(t * 14, 31), n1(t * 14, 32), n1(t * 14, 33))) * amp * math.exp(-tf * 5)
            p = base + Vector(off) + sh
            p.z = max(p.z, height(p.x, p.y) + 0.25) if s.get('clamp', True) else p.z
            tgt = tbase + Vector(tg)
            q = (tgt - p).to_track_quat('-Z', 'Y')
            if s.get('roll'):
                q = q @ Quaternion((0, 0, 1), math.radians(s['roll']))
            if prevq is not None and q.dot(prevq) < 0: q.negate()
            prevq = q
            L.append(p); Q.append(q); FD.append((tgt - p).length + s.get('focus_bias', 0.0))
        for i in range(3): keys(cam, 'location', i, frames, [p[i] for p in L])
        for i in range(4): keys(cam, 'rotation_quaternion', i, frames, [q[i] for q in Q])
        l0 = s.get('lens', 28); l1 = s.get('lens2', l0)
        keys(cd, 'lens', 0, frames, [l0 + (l1 - l0) * smooth(ts(f) / dur) for f in frames])
        keys(cd, 'dof.focus_distance', 0, frames, FD)
        keys(cd, 'dof.aperture_fstop', 0, frames, [s.get('fstop', 2.8)] * len(frames))
        # пыль из-под гусениц (с запасом до начала шота); для колонны — у каждой машины
        if s.get('dust', True) and not s.get('no_ff'):
            step = 3 if not LOWQ else 6
            life = int(s.get('dust_life', 80) / sl)
            offs = [(0.0, 0.0)]
            for fs in range(f0 - life, f1 + 1, step):
                t0 = ts(fs)
                if spd(t0) < 0.8: continue
                for ox, oy in offs:
                    for side in (-1, 1):
                        x0 = x(t0) + ox - 3.0 + R.uniform(-0.4, 0.4)
                        y0 = Y0 + oy + side * (1.25 + R.uniform(0, 0.3))
                        vx, vy = R.uniform(-0.3, 0.4), side * R.uniform(0.15, 0.5)
                        sz0, sz1 = R.uniform(0.35, 0.6), R.uniform(1.6, 2.8) * min(1.2, spd(t0) / 5)
                        a0 = R.uniform(0.55, 0.9) * min(1, spd(t0) / 4)
                        fe = fs + life
                        fr = [ff for ff in range(fs, fe + 1, 4)] + ([fe] if (fe - fs) % 4 else [])
                        fr = [ff for ff in fr if f0 - 1 <= ff <= f1 + 1]
                        if not fr: continue
                        if fr[0] > f0 - 1 and fs < f0 - 1: fr = [f0 - 1] + fr
                        def pf(ff, x0=x0, y0=y0, vx=vx, vy=vy, fs=fs):
                            tt = (ff - fs) / FPS * sl
                            return (x0 + vx * tt, y0 + vy * tt, 0.25 + 0.35 * tt + 0.3 * (1 - math.exp(-tt * 2)))
                        def sf(ff, fs=fs, sz0=sz0, sz1=sz1):
                            u = (ff - fs) / life; return sz0 + (sz1 - sz0) * (1 - (1 - u) ** 2)
                        def af(ff, fs=fs, a0=a0):
                            u = (ff - fs) / life; return a0 * min(1, u * 6) * (1 - u) ** 1.5
                        puff(DUST_M, fr, pf, sf, af, max(fs, f0 - 1), min(fe, f1 + 1))
        # дым выстрела
        def burst(specs, ff0, lifes=(70, 110)):
            for (m_, p0, v0, s0, s1, *rise) in specs:
                life = int(R.uniform(*lifes) / sl)
                fe = min(ff0 + life, f1 + 1)
                if fe <= ff0: continue
                fr = list(range(ff0, fe + 1, 2))
                rz = rise[0] if rise else 0.35
                def pf(ff, p0=p0, v0=v0, rz=rz, ff0=ff0):
                    tt = (ff - ff0) / FPS * sl
                    k = (1 - math.exp(-tt * 3.0)) / 3.0
                    return tuple(p0 + v0 * k + Vector((0.4, 0, rz)) * tt)
                def sf(ff, s0=s0, s1=s1, life=life, ff0=ff0):
                    u = (ff - ff0) / life; return s0 + (s1 - s0) * (1 - (1 - min(1, u * 1.4)) ** 3)
                if m_ is FIRE_M:
                    def af(ff, life=life, ff0=ff0):
                        u = (ff - ff0) / life; return min(1.0, u * 6) * max(0.0, 1 - u) ** 1.6
                else:
                    def af(ff, life=life, ff0=ff0):
                        u = (ff - ff0) / life; return 1.0 * (1 - u) ** 1.3
                puff(m_, fr, pf, sf, af, ff0, fe)
        if fire is not None and not s.get('no_ff'):
            ff0 = int(f0 + fire * FPS / sl)
            mz = Vector((x(fire), Y0, 0)) + MUZZLE
            specs = []
            for k in range(9):
                specs.append((SMOKE_M, mz + Vector((0.6 + k * 0.5, 0, 0)), Vector((R.uniform(2, 6), R.uniform(-0.6, 0.6), R.uniform(0.2, 1.0))), R.uniform(0.5, 0.9), R.uniform(1.6, 2.6)))
            for side in (-1, 1):
                for k in range(4):
                    specs.append((SMOKE_M, mz + Vector((0.2, side * (0.5 + k * 0.4), 0)), Vector((R.uniform(0.5, 2), side * R.uniform(3, 7), R.uniform(0, 1))), R.uniform(0.5, 0.9), R.uniform(1.8, 3.0)))
            for k in range(5):
                a = R.uniform(-1.4, 1.4)
                d = Vector((math.cos(a), math.sin(a), 0))
                specs.append((DUST_M, Vector((mz.x + 1.0, mz.y, 0.4)) + d * R.uniform(0.5, 2.5), d * R.uniform(2, 4) + Vector((0, 0, 0.6)), R.uniform(0.6, 1.0), R.uniform(1.8, 2.8)))
            burst(specs, ff0, (50, 80))
        if hit is not None and s.get('bounce'):
            fh = int(f0 + hit * FPS / sl)
            burst([(SMOKE_M, hp + Vector((R.uniform(-0.3, 0.3), R.uniform(-0.3, 0.3), R.uniform(-0.2, 0.3))), Vector((R.uniform(-3, 0), R.uniform(-2, 2), R.uniform(0, 2))), 0.3, R.uniform(1.0, 1.6)) for k in range(5)], fh, (40, 60))
        elif hit is not None:
            fh = int(f0 + hit * FPS / sl)
            specs = []
            # вспышка попадания на лобовом листе — короткая
            for k in range(4):
                specs.append((FIRE_M, hp + Vector((R.uniform(-0.3, 0.3), R.uniform(-0.6, 0.6), R.uniform(-0.2, 0.4))), Vector((R.uniform(-2.5, -0.5), R.uniform(-1.5, 1.5), R.uniform(0.3, 1.0))), R.uniform(0.35, 0.5), R.uniform(0.8, 1.1), 0.3))
            burst(specs, fh, (8, 14)); specs = []
            # пожар над моторным отсеком: языки пламени рождаются непрерывно и быстро уходят вверх
            dk = Vector((hp.x + 5.0, hp.y, 1.85))
            for fs_ in range(fh + 3, f1 + 1, 2):
                for k in range(3):
                    burst([(FIRE_M, dk + Vector((R.uniform(-1.0, 1.0), R.uniform(-0.9, 0.9), 0)), Vector((R.uniform(-0.3, 0.3), R.uniform(-0.3, 0.3), R.uniform(1.0, 2.0))),
                            R.uniform(0.45, 0.6), R.uniform(0.9, 1.3), 1.2)], fs_, (14, 22))
                if (fs_ - fh) % 6 == 3:   # столб чёрного дыма над огнём
                    burst([(BLACK_M, dk + Vector((R.uniform(-0.5, 0.5), R.uniform(-0.5, 0.5), 1.2)), Vector((R.uniform(-0.3, 0.6), R.uniform(-0.4, 0.4), R.uniform(1.0, 1.8))),
                            R.uniform(0.6, 0.8), R.uniform(1.6, 2.4), 1.3)], fs_, (60, 90))
            for k in range(0):
                a = R.uniform(0, 6.28); d = Vector((math.cos(a), math.sin(a), 0))
                specs.append((DUST_M, Vector((hp.x, hp.y, 0.3)) + d * 2, d * R.uniform(3, 6), R.uniform(0.8, 1.2), R.uniform(2.5, 3.5)))
            burst(specs, fh, (90, 140))
        total = max(total, f1)
    return total


END = build_shots()
print('PUFFS', puff_id[0])

# ---------------- рендер ----------------
sc.render.engine = 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.resolution_percentage = 50 if LOWQ else (67 if FAST else 100)
ee = sc.eevee
ee.taa_render_samples = int(argv[argv.index('--taa') + 1]) if '--taa' in argv else (16 if LOWQ else (12 if FAST else 24))
sc.render.use_motion_blur = not FAST
sc.render.motion_blur_shutter = 0.6
ee.motion_blur_steps = 1
ee.use_shadows = True
ee.use_raytracing = False
ee.volumetric_tile_size = '16' if FAST else '8'
ee.volumetric_samples = 24 if FAST else 64
ee.volumetric_end = 400
ee.bokeh_max_size = 40
ee.use_volumetric_shadows = True
ee.shadow_resolution_scale = 0.5 if FAST else 1.0
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
sc.view_settings.exposure = 0.0
try:
    ct = bpy.data.node_groups.new('Comp', 'CompositorNodeTree')
    ct.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    rl = ct.nodes.new('CompositorNodeRLayers'); gl = ct.nodes.new('CompositorNodeGlare'); go_ = ct.nodes.new('NodeGroupOutput')
    try: gl.glare_type = 'BLOOM'
    except Exception: gl.inputs['Type'].default_value = 'Bloom'
    for k, v in (('Threshold', 1.2), ('Strength', 0.35), ('Size', 0.6)):
        if k in gl.inputs: gl.inputs[k].default_value = v
    ct.links.new(rl.outputs['Image'], gl.inputs['Image']); ct.links.new(gl.outputs['Image'], go_.inputs[0])
    sc.compositing_node_group = ct
    print('BLOOM ok')
except Exception as e:
    print('BLOOM fail', e)
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_depth = '8'
sc.frame_start = SHOTS[0]['f0']; sc.frame_end = END
if '--from' in argv: sc.frame_start = int(argv[argv.index('--from') + 1])
if '--to' in argv: sc.frame_end = int(argv[argv.index('--to') + 1])
if SAVE:
    bpy.ops.wm.save_as_mainfile(filepath=SAVE)
if STILLS:
    import time
    for f in STILLS:
        t0 = time.time()
        sc.frame_set(f)
        sc.render.filepath = f'{OUT}/still_{f:04d}.png'
        bpy.ops.render.render(write_still=True)
        print('FRAMETIME', f, round(time.time() - t0, 1))
elif '--anim' in argv and '--ranges' in argv:   # несколько диапазонов за одну сборку сцены: --ranges 10-50,90-120
    sc.render.filepath = OUT + '/f_'
    for r_ in argv[argv.index('--ranges') + 1].split(','):
        a_, b_ = r_.split('-'); sc.frame_start, sc.frame_end = int(a_), int(b_)
        bpy.ops.render.render(animation=True)
elif '--anim' in argv:
    sc.render.filepath = OUT + '/f_'
    bpy.ops.render.render(animation=True)
