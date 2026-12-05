# REALISTIC "mystery" short: Grumman F11F Tiger shoots itself down (21.09.1956).
# Model: "Grumman F11 Tiger" by helijah (Sketchfab, CC BY) repainted to a 1956 Navy test-jet scheme, gear removed
#        (memory/history/models/951715eed614475f8df72da9211f544e/f11f_clean.blend, made by prep step).
# Sky: Poly Haven "Kloofendal 48d Partly Cloudy (Pure Sky)" CC0. Trees/ground: Poly Haven CC0.
# Blender -b -P scene_real.py -- <out_dir> <f0> <f1> [--half] [--frames=..] [--force]
import bpy, bmesh, math, random, sys, json, os
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = argv[0] if argv else '/tmp/mj'
F0 = int(argv[1]) if len(argv) > 1 else 1
F1 = int(argv[2]) if len(argv) > 2 else 1
HALF = '--half' in argv
FPS = 30
A = '<папка Альтрона>/assets/'
MODEL = '<папка Альтрона>/memory/history/models/951715eed614475f8df72da9211f544e/f11f_clean.blend'

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
R = random.Random(7)


def lin(hexs):
    h = hexs.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c) + (1.0,)


def pmat(name, col, rough=0.5, metal=0.0, emit=0.0, ecol=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = lin(col)
    p.inputs['Roughness'].default_value = rough; p.inputs['Metallic'].default_value = metal
    if emit:
        p.inputs['Emission Color'].default_value = lin(ecol or col); p.inputs['Emission Strength'].default_value = emit
    return m


def vmat(name, col, dens, emit=0.0, ecol='#FF7A20', aniso=0.2, scale=1.6, contrast=1.0):
    """volumetric puff: density = noise shaped by a soft sphere (object space, unit radius)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type == 'BSDF_PRINCIPLED': nt.nodes.remove(n)
    out = nt.nodes['Material Output']
    pv = nt.nodes.new('ShaderNodeVolumePrincipled')
    pv.inputs['Color'].default_value = lin(col); pv.inputs['Anisotropy'].default_value = aniso
    tc = nt.nodes.new('ShaderNodeTexCoord')
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 10
    nz.inputs['Roughness'].default_value = 0.6
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    ln = nt.nodes.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'; nt.links.new(tc.outputs['Object'], ln.inputs[0])
    sub = nt.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'
    nt.links.new(nz.outputs['Fac'], sub.inputs[0]); nt.links.new(ln.outputs['Value'], sub.inputs[1])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -0.3; mr.inputs['From Max'].default_value = 0.05 * contrast
    mr.inputs['To Max'].default_value = dens
    nt.links.new(sub.outputs['Value'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], pv.inputs['Density'])
    if emit:
        pv.inputs['Emission Color'].default_value = lin(ecol)
        em = nt.nodes.new('ShaderNodeMath'); em.operation = 'MULTIPLY'; em.inputs[1].default_value = emit / max(dens, 1e-3)
        nt.links.new(mr.outputs['Result'], em.inputs[0]); nt.links.new(em.outputs['Value'], pv.inputs['Emission Strength'])
    nt.links.new(pv.outputs['Volume'], out.inputs['Volume'])
    return m


M = {
    'tracer': pmat('tracer', '#FF4A1A', 0.4, emit=9.0, ecol='#FF4A18'),
    'tracer_core': pmat('tracer_core', '#FFB070', 0.4, emit=12.0, ecol='#FF9A50'),
    'shell': pmat('shell', '#6E737A', 0.32, metal=0.85),
    'band': pmat('band', '#B4652E', 0.3, metal=0.9),
    'shellnose': pmat('shellnose', '#C9A23A', 0.4, metal=0.3),
    'spark': pmat('spark', '#FFB850', 0.4, emit=14.0, ecol='#FFB040'),
    'debris': pmat('debris', '#22262C', 0.55, metal=0.6),
    'flash': pmat('flash', '#FF9A30', 0.5, emit=10.0, ecol='#FF9A30'),
    'ab_in': pmat('ab_in', '#FFE6A8', 0.5, emit=18.0, ecol='#FFD58A'),
    'helmet': pmat('helmet', '#E8E8E4', 0.3),
    'visor': pmat('visor', '#16181C', 0.08, metal=0.5),
    'smoke': vmat('smoke', '#B8B8B8', 1.4, scale=2.4),
    'bsmoke': vmat('bsmoke', '#262422', 3.0, scale=2.4),
    'smoke2': vmat('smoke2', '#4A4642', 1.3, scale=2.2),
    'fire': vmat('fire', '#3A2010', 3.0, emit=5.0, ecol='#FF4E08', scale=2.8),
    'dust': vmat('dust', '#9C8A6A', 0.9),
    'cloud': vmat('cloud', '#FFFFFF', 0.06, aniso=0.55, scale=1.1, contrast=0.4),
}
# afterburner: transparent emission, bright at the nozzle, fading to the tip and at grazing angles
mab = bpy.data.materials.new('ab_out'); mab.use_nodes = True; nt = mab.node_tree
for n in list(nt.nodes):
    if n.type == 'BSDF_PRINCIPLED': nt.nodes.remove(n)
tcA = nt.nodes.new('ShaderNodeTexCoord'); sxA = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tcA.outputs['Object'], sxA.inputs['Vector'])
fA = nt.nodes.new('ShaderNodeMapRange'); fA.inputs['From Min'].default_value = 0.0; fA.inputs['From Max'].default_value = -3.4
fA.inputs['To Min'].default_value = 1.0; fA.inputs['To Max'].default_value = 0.0
nt.links.new(sxA.outputs['Y'], fA.inputs['Value'])
lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.5
inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
nt.links.new(lw.outputs['Facing'], inv.inputs[1])
al = nt.nodes.new('ShaderNodeMath'); al.operation = 'MULTIPLY'; nt.links.new(fA.outputs['Result'], al.inputs[0]); nt.links.new(inv.outputs['Value'], al.inputs[1])
al2 = nt.nodes.new('ShaderNodeMath'); al2.operation = 'POWER'; al2.inputs[1].default_value = 1.6; nt.links.new(al.outputs['Value'], al2.inputs[0])
em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 5.0
cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = lin('#FF4A10'); cr.color_ramp.elements[1].color = lin('#FFC870')
nt.links.new(fA.outputs['Result'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], em.inputs['Color'])
tr = nt.nodes.new('ShaderNodeBsdfTransparent'); ms = nt.nodes.new('ShaderNodeMixShader')
nt.links.new(al2.outputs['Value'], ms.inputs['Fac']); nt.links.new(tr.outputs['BSDF'], ms.inputs[1]); nt.links.new(em.outputs['Emission'], ms.inputs[2])
nt.links.new(ms.outputs['Shader'], nt.nodes['Material Output'].inputs['Surface'])
mab.surface_render_method = 'BLENDED'
M['ab_out'] = mab
M['ab_in'] = mab

# cracked windshield
mc = bpy.data.materials.new('cracked'); mc.use_nodes = True
nt = mc.node_tree; p = nt.nodes['Principled BSDF']
vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.feature = 'DISTANCE_TO_EDGE'; vor.inputs['Scale'].default_value = 7
tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'], vor.inputs['Vector'])
ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (0.95, 0.97, 1, 1)
ramp.color_ramp.elements[1].position = 0.025; ramp.color_ramp.elements[1].color = (0.25, 0.3, 0.35, 1)
nt.links.new(vor.outputs['Distance'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
p.inputs['Roughness'].default_value = 0.15
ra2 = nt.nodes.new('ShaderNodeMapRange'); ra2.inputs['From Max'].default_value = 0.025
ra2.inputs['To Min'].default_value = 0.95; ra2.inputs['To Max'].default_value = 0.25
nt.links.new(vor.outputs['Distance'], ra2.inputs['Value']); nt.links.new(ra2.outputs['Result'], p.inputs['Alpha'])
mc.surface_render_method = 'BLENDED'
M['cracked'] = mc

# ---------------- world: photo sky (camera rays: 8k JPG, light: 2k HDR) ----------------
w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True; wn = w.node_tree
bg = wn.nodes['Background']
tcw = wn.nodes.new('ShaderNodeTexCoord'); mp = wn.nodes.new('ShaderNodeMapping')
wn.links.new(tcw.outputs['Generated'], mp.inputs['Vector'])
hdr = wn.nodes.new('ShaderNodeTexEnvironment'); hdr.image = bpy.data.images.load(A + 'hdri/kloofendal_48d_puresky_2k.hdr')
jpg = wn.nodes.new('ShaderNodeTexEnvironment'); jpg.image = bpy.data.images.load(A + 'hdri/kloofendal_48d_puresky_16k.jpg')
for e in (hdr, jpg): wn.links.new(mp.outputs['Vector'], e.inputs['Vector'])
lp = wn.nodes.new('ShaderNodeLightPath')
# below the horizon the pure-sky has no ground: tint toward sea haze
sep = wn.nodes.new('ShaderNodeSeparateXYZ'); wn.links.new(tcw.outputs['Generated'], sep.inputs['Vector'])
hz = wn.nodes.new('ShaderNodeMapRange'); hz.inputs['From Min'].default_value = 0.02; hz.inputs['From Max'].default_value = -0.08
wn.links.new(sep.outputs['Z'], hz.inputs['Value'])
mixh = wn.nodes.new('ShaderNodeMix'); mixh.data_type = 'RGBA'; mixh.inputs['B'].default_value = lin('#5E7F9E')
wn.links.new(hz.outputs['Result'], mixh.inputs['Factor']); wn.links.new(jpg.outputs['Color'], mixh.inputs['A'])
gain = wn.nodes.new('ShaderNodeMix'); gain.data_type = 'RGBA'; gain.blend_type = 'MULTIPLY'; gain.inputs['Factor'].default_value = 1.0
gain.inputs['B'].default_value = (1.35, 1.35, 1.35, 1)
wn.links.new(mixh.outputs['Result'], gain.inputs['A'])
mixc = wn.nodes.new('ShaderNodeMix'); mixc.data_type = 'RGBA'
wn.links.new(lp.outputs['Is Camera Ray'], mixc.inputs['Factor'])
wn.links.new(hdr.outputs['Color'], mixc.inputs['A']); wn.links.new(gain.outputs['Result'], mixc.inputs['B'])
wn.links.new(mixc.outputs['Result'], bg.inputs['Color'])
# rotate the HDRI so its sun comes from the front-left of the flight direction (+Y), i.e. lights the left flank
img = hdr.image; W_, H_ = img.size; px = img.pixels[:]
best, bi = -1, 0
for j in range(H_ // 2, H_, 2):
    for i in range(0, W_, 2):
        k = (j * W_ + i) * 4; v = px[k] + px[k + 1] + px[k + 2]
        if v > best: best, bi = v, (i, j)
u_, v_ = bi[0] / W_, bi[1] / H_
az_sun = (u_ - 0.5) * 2 * math.pi   # blender equirect: u=0.5 looks -Y? -> handled by measuring
el_sun = (v_ - 0.5) * math.pi
want = math.atan2(0.45, -0.75)
# environment lookup: direction d -> u = atan2(d.y, -d.x)/(2pi) + 0.5
cur = math.atan2(-math.sin(az_sun), -math.cos(az_sun))
dir_now = math.atan2(math.sin(az_sun), -math.cos(az_sun))   # azimuth of sun direction for u
mp.inputs['Rotation'].default_value[2] = want - dir_now
print('SUN', bi, round(math.degrees(el_sun), 1), 'rot', round(math.degrees(want - dir_now), 1))
try:
    w.sun_threshold = 3.0; w.sun_angle = math.radians(1.5); w.use_sun_shadow = True
except AttributeError:
    pass
bg.inputs['Strength'].default_value = 1.0

# ---------------- render ----------------
sc.render.engine = 'BLENDER_EEVEE'
ee = sc.eevee
ee.taa_render_samples = 16
for k, v in (('use_shadows', True), ('shadow_ray_count', 2), ('shadow_step_count', 6), ('use_volumetric_shadows', True),
             ('volumetric_tile_size', '8'), ('volumetric_samples', 64), ('volumetric_end', 2500.0), ('volumetric_start', 0.3),
             ('volumetric_shadow_samples', 8), ('use_raytracing', False), ('fast_gi_method', 'GLOBAL_ILLUMINATION')):
    try: setattr(ee, k, v)
    except Exception as e: print('eevee', k, e)
if '--fast' in argv:   # 05.12 Owner: speed up. Lighter fog/shadows, picture nearly the same
    ee.taa_render_samples = 12
    for k, v in (('volumetric_tile_size', '16'), ('volumetric_samples', 32), ('volumetric_shadow_samples', 4), ('shadow_step_count', 4)):
        try: setattr(ee, k, v)
        except Exception as e: print('eevee', k, e)
sc.render.resolution_x, sc.render.resolution_y = (540, 960) if HALF else ((720, 1280) if '--r720' in argv else (1080, 1920))
sc.render.fps = FPS
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'
sc.view_settings.exposure = 0.15
sc.render.image_settings.file_format = 'PNG'
sc.render.film_transparent = False
# bloom via compositor (tracers, sparks, flashes)
try:
    tree = bpy.data.node_groups.new('comp', 'CompositorNodeTree'); sc.compositing_node_group = tree
    rl = tree.nodes.new('CompositorNodeRLayers')
    gl = tree.nodes.new('CompositorNodeGlare')
    gl.inputs['Type'].default_value = 'Bloom'
    for nm_, v in (('Threshold', 1.5), ('Size', 0.55), ('Strength', 0.5)):
        if nm_ in gl.inputs: gl.inputs[nm_].default_value = v
    go = tree.nodes.new('NodeGroupOutput'); tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    tree.links.new(rl.outputs['Image'], gl.inputs['Image']); tree.links.new(gl.outputs['Image'], go.inputs[0])
    sc.render.use_compositing = True
except Exception as e:
    print('compositor', e)

# ---------------- jet ----------------
with bpy.data.libraries.load(MODEL) as (src, dst):
    dst.objects = list(src.objects)
jet = bpy.data.objects.new('JET', None); sc.collection.objects.link(jet)
windshield = None
for o in dst.objects:
    sc.collection.objects.link(o); o.parent = jet
    if o.name.startswith('windshield'): windshield = o
WS_MAT = windshield.data.materials[0]
# brighter glossy paint
for m in bpy.data.materials:
    if m.name.startswith('DefaultWhite') and m.use_nodes:
        p = m.node_tree.nodes.get('Principled BSDF')
        if p and m.name == 'DefaultWhite':
            p.inputs['Roughness'].default_value = 0.28
            try: p.inputs['Specular IOR Level'].default_value = 0.6
            except KeyError: pass


def add_mesh(name, bm, mats, parent=None, smooth=False):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    if smooth:
        for pl in me.polygons: pl.use_smooth = True
    for m in mats: me.materials.append(m)
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    if parent: o.parent = parent
    return o


bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=0.16, matrix=Matrix.Translation((0, 3.05, 0.12)))
add_mesh('helmet', bm, [M['helmet']], jet, True)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=0.11,
                                            matrix=Matrix.Translation((0, 3.16, 0.1)) @ Matrix.Diagonal((1.15, 0.7, 0.7, 1)))
add_mesh('visor', bm, [M['visor']], jet, True)

NOZ = Vector((0, -6.1, -0.39))
AB = bpy.data.objects.new('AB', None); sc.collection.objects.link(AB); AB.parent = jet; AB.location = NOZ
for nm, r, dp, m in (('ab_in', 0.3, 1.6, 'ab_in'), ('ab_out', 0.44, 3.4, 'ab_out')):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=r, radius2=0.03, depth=dp,
                          matrix=Matrix.Translation((0, -dp / 2, 0)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    add_mesh(nm, bm, [M[m]], AB, True)

MUZ = [Vector((0.72 * s, 2.9, z)) for s in (1, -1) for z in (-1.0, -1.18)]
FLASH = []
for mz in MUZ:
    e = bpy.data.objects.new('fl', None); sc.collection.objects.link(e); e.parent = jet; e.location = mz + Vector((0, 0.05, 0))
    bm = bmesh.new()
    for k in range(5):
        a = k * 2 * math.pi / 5
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.04, radius2=0.0, depth=0.4,
                              matrix=Matrix.Rotation(a, 4, 'Y') @ Matrix.Translation((0, 0.1, 0.25)) @ Matrix.Rotation(math.radians(-25), 4, 'X'))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.12, radius2=0.0, depth=0.9,
                          matrix=Matrix.Translation((0, 0.45, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    add_mesh('flash', bm, [M['flash']], e, True)
    FLASH.append(e)


# ---------------- pools ----------------
def pool(name, n, build, mats, smooth=True):
    me = bpy.data.meshes.new(name); bm = build(); bm.to_mesh(me); bm.free()
    if smooth:
        for pl in me.polygons: pl.use_smooth = True
    for m in mats: me.materials.append(m)
    out = []
    for i in range(n):
        o = bpy.data.objects.new(f'{name}{i}', me); sc.collection.objects.link(o); o.scale = (0, 0, 0); out.append(o)
    return out


def b_shell(trail=1.4):   # 20 mm HE-T round: steel body, copper band, yellow nose, red tracer glow at the base
    bm = bmesh.new()

    def part(idx, **kw):
        r = bmesh.ops.create_cone(bm, cap_ends=True, **kw) if 'segments' in kw else bmesh.ops.create_uvsphere(bm, **kw)
        for v in r['verts']:
            for f in v.link_faces: f.material_index = idx
    part(0, segments=16, radius1=0.05, radius2=0.05, depth=0.2, matrix=Matrix.Rotation(math.radians(-90), 4, 'X'))
    part(2, segments=16, radius1=0.05, radius2=0.004, depth=0.14, matrix=Matrix.Translation((0, 0.17, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    part(1, segments=16, radius1=0.053, radius2=0.053, depth=0.035, matrix=Matrix.Translation((0, -0.06, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    part(3, segments=10, radius1=0.04, radius2=0.004, depth=trail, matrix=Matrix.Translation((0, -0.16 - trail / 2, 0)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    part(4, u_segments=10, v_segments=6, radius=0.042, matrix=Matrix.Translation((0, -0.17, 0)))
    return bm


def b_ico(r, sub=2):
    def f():
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r); return bm
    return f


def b_streak():
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=0.018, radius2=0.0, depth=0.5,
                                            matrix=Matrix.Translation((0, 0, -0.25))); return bm


def b_shard():
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in ((0, 0, 0), (0.22, 0.03, 0), (0.1, 0.18, 0.01), (0.05, 0.08, 0.03))]
    for f in ((0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2)): bm.faces.new([vs[i] for i in f])
    return bm


SHELLS = pool('shell', 60, b_shell, [M['shell'], M['band'], M['shellnose'], M['tracer'], M['tracer_core']])
SHELLS_S = pool('shell_s', 60, lambda: b_shell(0.4), [M['shell'], M['band'], M['shellnose'], M['tracer'], M['tracer_core']])
SPARKS = pool('spark', 160, b_streak, [M['spark']], False)
DEBRIS = pool('debris', 70, b_shard, [M['debris']], False)
SMOKE = pool('smoke', 40, b_ico(1.0), [M['smoke']])
BSMOKE = pool('bsmoke', 120, b_ico(1.0), [M['bsmoke']])
SMOKE2 = pool('smoke2', 70, b_ico(1.0), [M['smoke2']])
FIRE = pool('fire', 40, b_ico(1.0), [M['fire']])
DUST = pool('dust', 40, b_ico(1.0), [M['dust']])
LINES = pool('line', 1, b_streak, [M['spark']], False)
POOLS = [SHELLS, SHELLS_S, SPARKS, DEBRIS, SMOKE, BSMOKE, SMOKE2, FIRE, DUST, LINES]

# ---------------- environment ----------------
# ocean: deep blue, glossy, wave normals; fades into horizon haze
mo = bpy.data.materials.new('ocean'); mo.use_nodes = True; nt = mo.node_tree; p = nt.nodes['Principled BSDF']
p.inputs['Base Color'].default_value = lin('#0B2F4E'); p.inputs['Roughness'].default_value = 0.2
try: p.inputs['Specular IOR Level'].default_value = 0.6
except KeyError: pass
geo = nt.nodes.new('ShaderNodeNewGeometry')
for sc_, st in ((0.012, 0.25), (0.05, 0.35), (0.2, 0.25), (0.7, 0.08)):
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = sc_; nz.inputs['Detail'].default_value = 8
    nt.links.new(geo.outputs['Position'], nz.inputs['Vector'])
    bmp = nt.nodes.new('ShaderNodeBump'); bmp.inputs['Strength'].default_value = st
    nt.links.new(nz.outputs['Fac'], bmp.inputs['Height'])
    if p.inputs['Normal'].is_linked:
        nt.links.new(p.inputs['Normal'].links[0].from_socket, bmp.inputs['Normal'])
    nt.links.new(bmp.outputs['Normal'], p.inputs['Normal'])
cdn = nt.nodes.new('ShaderNodeCameraData'); mrh = nt.nodes.new('ShaderNodeMapRange')
mrh.inputs['From Min'].default_value = 800; mrh.inputs['From Max'].default_value = 25000; mrh.inputs['To Max'].default_value = 1.0
nt.links.new(cdn.outputs['View Distance'], mrh.inputs['Value'])
mh = nt.nodes.new('ShaderNodeMix'); mh.data_type = 'RGBA'; mh.inputs['A'].default_value = lin('#0B2F4E'); mh.inputs['B'].default_value = lin('#7F9DB8')
nt.links.new(mrh.outputs['Result'], mh.inputs['Factor']); nt.links.new(mh.outputs['Result'], p.inputs['Base Color'])
rr_ = nt.nodes.new('ShaderNodeMapRange'); rr_.inputs['From Min'].default_value = 2000; rr_.inputs['From Max'].default_value = 40000
rr_.inputs['To Min'].default_value = 0.2; rr_.inputs['To Max'].default_value = 0.6
nt.links.new(cdn.outputs['View Distance'], rr_.inputs['Value']); nt.links.new(rr_.outputs['Result'], p.inputs['Roughness'])
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=120000)
sea = add_mesh('sea', bm, [mo])
sea.location.z = -0.6
# near ocean: real wave geometry (Ocean modifier), tiled and moved under the camera each frame
oc_me = bpy.data.meshes.new('ocean'); OCEAN = bpy.data.objects.new('ocean', oc_me); sc.collection.objects.link(OCEAN)
oc_me.materials.append(mo)
om = OCEAN.modifiers.new('ocean', 'OCEAN')
om.geometry_mode = 'GENERATE'; om.spatial_size = 200; om.resolution = 12; om.repeat_x = 24; om.repeat_y = 24
om.wave_scale = 1.6; om.choppiness = 1.1; om.wind_velocity = 14; om.wave_alignment = 0.3; om.size = 1.0
OC_TILE = 200.0
om.time = 20.0

CLOUDS = []

# crash site: land, forest, runway (built only around the crash point)
CS = Vector((0.0, 30000.0, 4.0))
GROUND = CS.z


def gz(x, y):
    return GROUND + 0.6 * math.sin(x * 0.05) * math.sin(y * 0.043)


mg = bpy.data.materials.new('ground'); mg.use_nodes = True; nt = mg.node_tree; p = nt.nodes['Principled BSDF']
tci = nt.nodes.new('ShaderNodeTexCoord'); mpi = nt.nodes.new('ShaderNodeMapping'); mpi.inputs['Scale'].default_value = (0.18, 0.18, 0.18)
nt.links.new(tci.outputs['Object'], mpi.inputs['Vector'])
ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = bpy.data.images.load(A + 'polyhaven/forest_ground_04.jpg')
nt.links.new(mpi.outputs['Vector'], ti.inputs['Vector'])
nzg = nt.nodes.new('ShaderNodeTexNoise'); nzg.inputs['Scale'].default_value = 0.02
nt.links.new(tci.outputs['Object'], nzg.inputs['Vector'])
mxg = nt.nodes.new('ShaderNodeMix'); mxg.data_type = 'RGBA'; mxg.blend_type = 'MULTIPLY'
nt.links.new(nzg.outputs['Fac'], mxg.inputs['Factor']); nt.links.new(ti.outputs['Color'], mxg.inputs['A'])
mxg.inputs['B'].default_value = lin('#7A8A50')
tg = nt.nodes.new('ShaderNodeTexImage'); tg.image = bpy.data.images.load(A + 'polyhaven/leafy_grass.jpg')
mpg = nt.nodes.new('ShaderNodeMapping'); mpg.inputs['Scale'].default_value = (0.25, 0.25, 0.25)
nt.links.new(tci.outputs['Object'], mpg.inputs['Vector']); nt.links.new(mpg.outputs['Vector'], tg.inputs['Vector'])
nz2 = nt.nodes.new('ShaderNodeTexNoise'); nz2.inputs['Scale'].default_value = 0.06; nz2.inputs['Detail'].default_value = 4
nt.links.new(tci.outputs['Object'], nz2.inputs['Vector'])
mr2 = nt.nodes.new('ShaderNodeMapRange'); mr2.inputs['From Min'].default_value = 0.42; mr2.inputs['From Max'].default_value = 0.52
nt.links.new(nz2.outputs['Fac'], mr2.inputs['Value'])
mxv = nt.nodes.new('ShaderNodeMix'); mxv.data_type = 'RGBA'
nt.links.new(mr2.outputs['Result'], mxv.inputs['Factor']); nt.links.new(mxg.outputs['Result'], mxv.inputs['A']); nt.links.new(tg.outputs['Color'], mxv.inputs['B'])
nt.links.new(mxv.outputs['Result'], p.inputs['Base Color']); p.inputs['Roughness'].default_value = 0.95
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=60, y_segments=60, size=1500)
for v in bm.verts: v.co.z = gz(v.co.x + CS.x, v.co.y + CS.y) - GROUND
land = add_mesh('land', bm, [mg]); land.location = (CS.x, CS.y, GROUND)

# trees: impostor cards rendered from Poly Haven fir_tree_01 (CC0), two crossed quads per tree
TREE_ME = []
if os.path.exists(A + 'polyhaven/fir_cards.json') and '--notrees' not in argv:
    for k, c in enumerate(json.load(open(A + 'polyhaven/fir_cards.json'))):
        m = bpy.data.materials.new(f'fir{k}'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
        ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = bpy.data.images.load(A + 'polyhaven/' + c['file'])
        ti.interpolation = 'Cubic'
        nt.links.new(ti.outputs['Color'], p.inputs['Base Color']); nt.links.new(ti.outputs['Alpha'], p.inputs['Alpha'])
        p.inputs['Roughness'].default_value = 0.9
        m.surface_render_method = 'DITHERED'
        me = bpy.data.meshes.new(f'fircard{k}'); bm = bmesh.new(); uv = bm.loops.layers.uv.new()
        w2, h = c['w'] / 2, c['h']
        for ang in (0, math.pi / 2):
            ca, sa = math.cos(ang), math.sin(ang)
            vs = [bm.verts.new((-w2 * ca, -w2 * sa, 0)), bm.verts.new((w2 * ca, w2 * sa, 0)),
                  bm.verts.new((w2 * ca, w2 * sa, h)), bm.verts.new((-w2 * ca, -w2 * sa, h))]
            f = bm.faces.new(vs)
            for lp_, (u_, v_) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): lp_[uv].uv = (u_, v_)
        bm.to_mesh(me); bm.free(); me.materials.append(m); TREE_ME.append(me)
forest = bpy.data.collections.new('forest'); sc.collection.children.link(forest)
CRASH_TREES = []
RUN_Y0 = CS.y + 600


def tree_inst(x, y, s, rz, name='t'):
    o = bpy.data.objects.new(name, TREE_ME[R.randrange(len(TREE_ME))])
    forest.objects.link(o); o.location = (x, y, gz(x, y) - 0.2); o.scale = (s, s, s); o.rotation_euler = (0, 0, rz)
    return o


if TREE_ME:
    for k in range(14000):
        x = CS.x + R.uniform(-450, 450); y = CS.y + R.uniform(-750, 420)
        if abs(x - CS.x) < 12 and CS.y - 25 < y < CS.y + 75: continue
        if (x - CS.x - 3) ** 2 + (y - CS.y - 40) ** 2 < 15 ** 2: continue
        tree_inst(x, y, R.uniform(0.85, 1.25), R.uniform(0, 6.28))
    for k in range(5000):   # understory: young pines 2-4 m (pine barrens scrub)
        x = CS.x + R.uniform(-160, 160); y = CS.y + R.uniform(-300, 160)
        if abs(x - CS.x) < 5 and CS.y - 25 < y < CS.y + 60: continue
        if (x - CS.x - 3) ** 2 + (y - CS.y - 40) ** 2 < 9 ** 2: continue
        tree_inst(x, y, R.uniform(0.12, 0.22), R.uniform(0, 6.28), 'u')
    for k in range(10):
        x = CS.x + R.uniform(-7, 7); y = CS.y + R.uniform(-2, 34)
        o = tree_inst(x, y, R.uniform(0.9, 1.2), R.uniform(0, 6.28), 'ct')
        CRASH_TREES.append((o, Vector((x, y, gz(x, y) - 0.2)), o.rotation_euler.z))
# runway (asphalt) + hangars far ahead
ma = bpy.data.materials.new('asphalt'); ma.use_nodes = True; nt = ma.node_tree; p = nt.nodes['Principled BSDF']
tci = nt.nodes.new('ShaderNodeTexCoord'); mpi = nt.nodes.new('ShaderNodeMapping'); mpi.inputs['Scale'].default_value = (0.08, 0.08, 0.08)
nt.links.new(tci.outputs['Object'], mpi.inputs['Vector'])
ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = bpy.data.images.load(A + 'polyhaven/aerial_asphalt_01.jpg')
nt.links.new(mpi.outputs['Vector'], ti.inputs['Vector']); nt.links.new(ti.outputs['Color'], p.inputs['Base Color'])
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0)
rw = add_mesh('runway', bm, [ma]); rw.location = (CS.x, RUN_Y0 + 1200, GROUND + 0.15); rw.scale = (30, 1200, 1)
mh_ = pmat('hangar', '#9EA3A8', 0.5, metal=0.4)
for k in range(4):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    o = add_mesh('hangar', bm, [mh_]); o.location = (CS.x + 160, RUN_Y0 + 150 + k * 130, GROUND + 9); o.scale = (60, 80, 18)

cam_d = bpy.data.cameras.new('cam'); cam_d.sensor_fit = 'VERTICAL'; cam_d.sensor_height = 24
cam_d.clip_start = 0.05; cam_d.clip_end = 80000
cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam


# ---------------- math helpers ----------------
def rot(yaw, pitch, roll):
    return Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'X') @ Matrix.Rotation(roll, 4, 'Y')


def flight(P0, yaw, pitch, roll, speed, t0=-6.0, t1=6.0, dt=1 / 240):
    ts, ps = [0.0], [Vector(P0)]
    for direction in (1, -1):
        t, p = 0.0, Vector(P0)
        while (t < t1) if direction > 0 else (t > t0):
            f = rot(yaw(t) if callable(yaw) else yaw, pitch(t), 0).to_3x3() @ Vector((0, 1, 0))
            p = p + f * speed(t) * dt * direction; t += dt * direction
            ts.append(t); ps.append(p.copy())
    order = sorted(range(len(ts)), key=lambda i: ts[i]); ts = [ts[i] for i in order]; ps = [ps[i] for i in order]

    def pose(t):
        i = max(0, min(len(ts) - 2, int((t - ts[0]) / dt)))
        a = (t - ts[i]) / dt; p = ps[i].lerp(ps[i + 1], max(0, min(1, a)))
        return Matrix.Translation(p) @ rot(yaw(t) if callable(yaw) else yaw, pitch(t), roll(t))
    return pose


def look(pos, tgt, up=Vector((0, 0, 1))):
    f = (Vector(tgt) - Vector(pos)).normalized()
    r = f.cross(up)
    if r.length < 1e-4: r = f.cross(Vector((0, 1, 0)))
    r.normalize(); u = r.cross(f)
    m = Matrix((r, u, -f)).transposed().to_4x4(); m.translation = pos
    return m


def cam_rel(J, off, tgt, up_mix=0.6, shake=0.0, t=0.0):
    pos = J @ Vector(off); tg = J @ Vector(tgt)
    up = (Vector((0, 0, 1)).lerp(J.to_3x3() @ Vector((0, 0, 1)), up_mix)).normalized()
    if shake:
        pos = pos + Vector((math.sin(t * 37) * shake, math.sin(t * 29 + 1) * shake, math.sin(t * 41 + 2) * shake))
    return look(pos, tg, up)


def lerpv(a, b, u):
    return Vector(a).lerp(Vector(b), u)


def ease(u):
    u = max(0.0, min(1.0, u)); return u * u * (3 - 2 * u)


def hsh(*a):
    return random.Random(hash(a) & 0xffffffff)


class Frame:
    def __init__(self):
        self.use = {id(p): 0 for p in POOLS}

    def put(self, P, M_, s):
        i = self.use[id(P)]
        if i >= len(P): return
        self.use[id(P)] = i + 1
        o = P[i]; o.matrix_world = M_ @ (Matrix.Diagonal((s, s, s, 1)) if not isinstance(s, tuple) else Matrix.Diagonal(s + (1,)))

    def finish(self):
        for P in POOLS:
            for o in P[self.use[id(P)]:]:
                o.matrix_world = Matrix.Translation((0, 0, -9000)) @ Matrix.Diagonal((0, 0, 0, 1))


def set_jet(Jm, ab=0.0, flash=False, t=0.0, cracked=False):
    jet.matrix_world = Jm
    fl = 0.88 + 0.12 * math.sin(t * 90) * math.sin(t * 53)
    a = max(ab, 1e-4)
    AB.scale = (a * (0.92 + 0.08 * fl), a * fl, a * (0.92 + 0.08 * fl))
    for k, e in enumerate(FLASH):
        on = flash and (int(t * 60 + k * 1.7) % 3 != 2)
        r = hsh('fl', int(t * 60), k)
        e.scale = (r.uniform(0.7, 1.3),) * 3 if on else (1e-4,) * 3
        e.rotation_euler = (0, r.uniform(0, 6.28), 0)
    windshield.data.materials[0] = M['cracked'] if cracked else WS_MAT


# ---------------- IMPACT simulation (jet frame) ----------------
VR = Vector((0, -19.0, 1.6))
HITS = [
    (0.08, (0.0, 4.15, 0.12), 'ws'), (0.36, (-0.32, 5.6, -0.62), 'nose'), (0.56, (0.28, 5.2, -0.45), 'nose'),
    (0.80, (0.12, 4.05, 0.2), 'ws'), (1.02, (-0.8, 2.85, -0.4), 'intake'), (1.22, (-0.15, 6.3, -0.8), 'nose'),
    (1.48, (-0.8, 2.85, -0.55), 'intake'), (1.70, (-0.1, 4.2, 0.05), 'ws'), (1.92, (0.3, 6.0, -0.85), 'nose'),
    (2.15, (-0.78, 2.85, -0.3), 'intake'), (-0.35, (0.3, 6.6, -0.85), 'nose'), (2.45, (0.0, 5.0, -0.3), 'nose')]
MISS = []
rr = random.Random(11)
for k in range(46):
    tau = rr.uniform(-4.0, 3.5)
    side = rr.choice((-1, 1))
    MISS.append((tau, (side * rr.uniform(1.0, 5.5), rr.uniform(-2, 6), rr.uniform(-2.2, 1.8))))
WS_FIRST = min(h[0] for h in HITS if h[2] == 'ws')
INTAKE_FIRST = min(h[0] for h in HITS if h[2] == 'intake')
IMP_PATH = flight((0, 300, 380), 0.0, lambda t: math.radians(-17 - 0.6 * t), lambda t: math.radians(4 * math.sin(t * 0.9)),
                  lambda t: 185.0)
SH_ROT = Matrix.Rotation(math.radians(-5), 4, 'X')


def impact_frame(fr, tau, J):
    for (th, tgt, kind) in HITS:
        tgt = Vector(tgt)
        if tau < th:
            if th - tau < 4.0:
                dist = (VR * (th - tau)).length
                p = tgt - VR * (th - tau) + Vector((0, 0.1, 0))
                fr.put(SHELLS_S, J @ Matrix.Translation(p) @ SH_ROT, 1.5)   # relative speed is low: short streak
        else:
            a = tau - th; r = hsh('hit', th)
            if a < 0.4:
                for k in range(14):
                    d = Vector((r.uniform(-1, 1), r.uniform(-0.2, 1), r.uniform(-0.6, 1))).normalized()
                    v = d * r.uniform(7, 16) + Vector((0, -24, 0))
                    p = tgt + v * a + Vector((0, 0, -3)) * a * a
                    q = v.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                    fr.put(SPARKS, J @ Matrix.Translation(p) @ q, (1.0, 1.0, 1.2 + 2.0 * (1 - a / 0.4)))
            if a < 0.9:
                for k in range(5):
                    d = Vector((r.uniform(-1, 1), r.uniform(-0.2, 1), r.uniform(-0.3, 1))).normalized()
                    v = d * r.uniform(3, 7) + Vector((0, -16, 0))
                    p = tgt + v * a + Vector((0, 0, -6)) * a * a
                    fr.put(DEBRIS, J @ Matrix.Translation(p) @ rot(a * 9 + k, a * 7, a * 5), 1.0)
            if a < 1.0:
                s = 0.3 + 1.2 * a
                p = tgt + Vector((0, -28, 0.3)) * a
                fr.put(SMOKE, J @ Matrix.Translation(p) @ rot(th * 7, th * 3, 0), s * (1 - 0.5 * a))
            if a < 0.1:
                fr.put(FIRE, J @ Matrix.Translation(tgt), 0.45 * (1 - a / 0.1) + 0.1)
    for (th, off) in MISS:
        off = Vector(off); p = off - VR * (th - tau)
        if -12 < p.y < 70:
            fr.put(SHELLS_S, J @ Matrix.Translation(p) @ SH_ROT, 1.5)
    if tau > INTAKE_FIRST:
        a = tau - INTAKE_FIRST
        for k in range(int(min(a, 1.0) * 20)):
            age = k / 20.0
            if age > a: break
            p = Vector((-0.8, 2.6, -0.45)) + Vector((0, -30, 0.4)) * age
            fr.put(BSMOKE, J @ Matrix.Translation(p) @ rot(k, k * 2, 0), 0.35 + 1.0 * age)


def smoke_trail(fr, pose, t, src, rate=22, life=2.2, s0=0.5, s1=4.5, pool_=None, rise=0.0, t_start=-99):
    pool_ = pool_ or BSMOKE
    n = int(life * rate)
    for k in range(n):
        ts_ = math.floor(t * rate - k) / rate
        if ts_ < t_start: break
        age = t - ts_
        if age < 0 or age > life: continue
        p = pose(ts_) @ Vector(src)
        r = hsh('st', round(ts_ * rate))
        p = p + Vector((r.uniform(-0.5, 0.5), r.uniform(-0.5, 0.5), r.uniform(-0.5, 0.5) + rise * age))
        fr.put(pool_, Matrix.Translation(p) @ rot(r.uniform(0, 6), r.uniform(0, 6), 0), s0 + (s1 - s0) * (age / life) ** 0.6)


def deg(x): return math.radians(x)


CRUISE = flight((0, -200, 260), 0.0, lambda t: 0.0, lambda t: deg(8 * math.sin(t * 0.8)), lambda t: 170.0)
BANK = flight((40, 100, 280), lambda t: deg(-6 * t), lambda t: deg(3), lambda t: deg(-10 - 22 * ease(t / 1.4)), lambda t: 165.0)
OVER = flight((0, 520, 300), 0.0, lambda t: 0.0, lambda t: deg(-6 + 6 * math.sin(t)), lambda t: 170.0)
DIVE_IN = flight((0, 0, 330), 0.0, lambda t: deg(-24 * ease(t / 1.3)), lambda t: deg(-12 * math.sin(min(t, 1.3) / 1.3 * math.pi)),
                 lambda t: 175.0)
DIVE = flight((0, 100, 360), 0.0, lambda t: deg(-22), lambda t: deg(2 * math.sin(t * 2)), lambda t: 185.0)
FAST = flight((0, 200, 420), 0.0, lambda t: deg(-24 - 2 * t), lambda t: deg(5 * math.sin(t * 1.3)), lambda t: 190 + 25 * t)
GLIDE = flight((0, 900, 200), 0.0, lambda t: deg(-7), lambda t: deg(6 * math.sin(t * 1.7)), lambda t: 140.0)
STREAM = flight((0, 300, 360), 0.0, lambda t: deg(-20), lambda t: 0.0, lambda t: 185.0)

CR_V = 72.0; SLOPE = math.tan(deg(8))


def crash_pose(s):
    zc = GROUND + 16.0
    if s <= 0:
        p = Vector((CS.x, CS.y + CR_V * s, zc - CR_V * s * SLOPE))
        return Matrix.Translation(p) @ rot(0, deg(-8), deg(3 * math.sin(s * 2.1)))
    dist = CR_V * 0.55 * (1 - math.exp(-s / 0.55))
    y = CS.y + dist
    z = max(gz(CS.x, y) + 1.05, zc - min(dist, 12) * SLOPE * 1.6 - 15 * ease(s / 0.6))
    pitch = deg(-8 + 5 * ease(s / 0.7)); roll = deg(16 * ease(s / 0.9) + 2 * math.sin(s * 9) * math.exp(-s * 2))
    yaw = deg(-12 * ease(s / 1.0))
    return Matrix.Translation((CS.x + 3 * ease(s / 1.0), y, z)) @ rot(yaw, pitch, roll)


def crash_world(fr, s):
    jp = crash_pose(min(s, 3)).translation
    for (o, base, yz) in CRASH_TREES:
        if s > -0.3 and base.y < jp.y + 3:
            tpass = ((base.y - CS.y) / max(1, CR_V)) if base.y > CS.y else -0.2
            a = ease((s - tpass) * 2.5)
            side = 1 if base.x >= CS.x else -1
            o.rotation_euler = (deg(-12) * a, deg(82 * side) * a, yz * (1 - a))
        else:
            o.rotation_euler = (0, 0, yz)
    if s > 0:
        for k in range(int(min(s, 0.8) * 14)):
            ts_ = k / 14.0; age = s - ts_
            if age < 0 or age > 1.5: continue
            p = crash_pose(ts_).translation; r = hsh('dust', k)
            p = p + Vector((r.choice((-1, 1)) * r.uniform(3, 6), r.uniform(-3, 1), 0.5 + 1.5 * age))
            fr.put(DUST, Matrix.Translation(p) @ rot(k, k, 0), (0.8 + 2.0 * age ** 0.5) * min(1, (1.5 - age) * 2.5))
        for k in range(0):   # no fireball: the 1956 wreck slid into the pines
            r = hsh('cf', k); t0_ = r.uniform(0.05, 0.7); age = s - t0_
            if 0 < age < 1.0:
                p = crash_pose(t0_).translation + Vector((r.uniform(-2, 2), r.uniform(-4, 0), 1.0 + 3 * age))
                fr.put(FIRE, Matrix.Translation(p) @ rot(k, k * 3, 0), (0.6 + 1.1 * age) * (1 - age / 1.0) + 0.1)
        for k in range(10):
            r = hsh('cd', k); t0_ = r.uniform(0, 0.5); age = s - t0_
            if 0 < age < 1.6:
                v = Vector((r.uniform(-8, 8), r.uniform(5, 18), r.uniform(3, 8)))
                p = crash_pose(t0_).translation + v * age + Vector((0, 0, -9.8)) * age * age
                if p.z > gz(p.x, p.y):
                    fr.put(DEBRIS, Matrix.Translation(p) @ rot(age * 8, age * 6, k), 1.1)
        for k in range(18):   # torn panels lying along the slide
            r = hsh('wr', k); t0_ = r.uniform(0.05, 1.2)
            if s > t0_:
                p = crash_pose(t0_).translation; p = Vector((p.x + r.uniform(-6, 6), p.y + r.uniform(-3, 3), gz(p.x, p.y) + 0.05))
                fr.put(DEBRIS, Matrix.Translation(p) @ rot(r.uniform(0, 6), r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3)), r.uniform(2.0, 4.0))
        for k in range(70):
            t0_ = 0.2 + k * 0.05; age = s - t0_
            if age < 0 or age > 3.5: continue
            r = hsh('col', k)
            p = (crash_pose(min(t0_, 3.0)) @ Vector((0, -4.5, 0.2))) + Vector((r.uniform(-0.6, 0.6) - 2.4 * age, -0.6 * age + r.uniform(-0.6, 0.6), 0.8 + 4.2 * age))
            fr.put(SMOKE2 if k % 3 else BSMOKE, Matrix.Translation(p) @ rot(k, k * 2, 0), 0.9 + 1.1 * age)


# ---------------- shots ----------------
def shot_A(u, fr, tau0=0.0, camv=None):
    tau = tau0 + u
    J = IMP_PATH(tau)
    set_jet(J, ab=0.0, t=tau, cracked=tau >= WS_FIRST)
    impact_frame(fr, tau, J)
    shake = 0.04 + 0.1 * max([math.exp(-max(0, tau - h[0]) * 8) if tau >= h[0] else 0 for h in HITS] + [0])
    off, tgt, lens, um = camv or ((-4.4, 8.8, 0.9), (0.0, 4.0, -0.35), 26, 1.0)
    return cam_rel(J, off, tgt, um, shake, tau), lens


def shot_cruise(path, off0, off1, tgt0, tgt1, lens, um=0.6, ab=0.0, shake=0.02, tlen=1.5, t0=0.0, cracked=False):
    def h(u, fr):
        t = t0 + u; J = path(t); set_jet(J, ab=ab, t=t, cracked=cracked)
        a = ease(u / tlen)
        return cam_rel(J, lerpv(off0, off1, a), lerpv(tgt0, tgt1, a), um, shake, t), lens
    return h


def shot_fire(path, bursts, off0, off1, tgt, lens, um=1.0, tlen=1.5):
    MV = 330.0

    def h(u, fr):
        J = path(u); firing = any(a <= u <= b for a, b in bursts)
        set_jet(J, ab=0.0, flash=firing, t=u)
        for gi, mz in enumerate(MUZ):
            for (a, b) in bursts:
                k = 0
                while True:
                    ts_ = a + k / 16.0 + gi * 0.015; k += 1
                    if ts_ > min(b, u): break
                    age = u - ts_
                    if age > 1.2: continue
                    Js = path(ts_); fwd = Js.to_3x3() @ Vector((0, 1, 0))
                    p = Js @ (mz + Vector((0, 0.6, 0))) + fwd * (185 + MV) * age + Vector((0, 0, -4.9)) * age * age
                    fr.put(SHELLS, Matrix.Translation(p) @ Js.to_3x3().to_4x4(), 2.4)
        cm = cam_rel(J, lerpv(off0, off1, ease(u / tlen)), tgt, um, 0.04 if firing else 0.01, u)
        return cm, lens
    return h


def shot_D3(u, fr):
    J = FAST(u); set_jet(J, ab=1.1, t=u)
    p0 = FAST(0.0) @ Vector((7, 34, -4))
    fwd0 = FAST(0.0).to_3x3() @ Vector((0, 1, 0))
    return look(p0 + fwd0 * (175 * u), J @ Vector((0, 1.0, -0.4))), 30


def shot_E1(u, fr):
    J = STREAM(u); set_jet(J, ab=0.0, t=u)
    rr = random.Random(5)
    for k in range(18):
        y0 = rr.uniform(22, 40); x0 = rr.uniform(-1.2, 1.2); z0 = rr.uniform(-1.6, -0.4); dl = rr.uniform(0, 0.15)
        uu = max(0, u - dl)
        y = y0 + 58 * (1 - math.exp(-uu / 0.42)) - 17 * uu
        z = z0 - 2.6 * uu * uu
        pitch = -math.atan2(5.2 * uu, 58 / 0.42 * math.exp(-uu / 0.42) + 1)
        fr.put(SHELLS, J @ Matrix.Translation((x0, y, z)) @ Matrix.Rotation(pitch, 4, 'X'), 2.2)
    return cam_rel(J, lerpv((-3.0, -17, 3.6), (-2.6, -15.5, 3.2), u / 2), (0, 30, -2.5), 0.7, 0.02, u), 30


def shot_E2(u, fr):
    S = STREAM(u * 0.6)
    jet.matrix_world = Matrix.Translation((0, 0, -8000))
    tilt = deg(-3 - 13 * ease(u / 1.6)); drop = -0.08 * u * u
    fr.put(SHELLS, S @ Matrix.Translation((0, 0, drop)) @ Matrix.Rotation(tilt, 4, 'X'), 1.0)
    cm = look(S @ Vector((-1.7, 0.35, 0.25)), S @ Vector((0, -0.35, -0.05)), S.to_3x3() @ Vector((0, 0, 1)))
    return cm, 30


def shot_F0(u, fr):
    tau = -1.55 + u
    J = IMP_PATH(tau); set_jet(J, ab=0.0, t=tau); impact_frame(fr, tau, J)
    return cam_rel(J, lerpv((-6.0, 14, 0.9), (-5.6, 12, 0.8), u / 1.2), (0, 3.5, -0.6), 0.5, 0.03, tau), 22


def shot_G1(u, fr):
    J = GLIDE(u); set_jet(J, ab=0.0, t=u, cracked=True)
    smoke_trail(fr, GLIDE, u, tuple(NOZ + Vector((0, -0.3, 0))), rate=40, life=2.2, s0=0.9, s1=5.5)
    smoke_trail(fr, GLIDE, u, (-0.8, 2.4, -0.45), rate=10, life=1.2, s0=0.3, s1=1.6, pool_=SMOKE)
    return cam_rel(J, lerpv((-11, 13, 1.2), (-12, 7, 0.8), u / 1.7), (0, -3, -0.4), 0.3, 0.03, u), 20


def shot_G2(u, fr):
    s = -2.75 + u
    J = crash_pose(s); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    smoke_trail(fr, crash_pose, s, tuple(NOZ + Vector((0, -0.5, 0))), rate=20, life=2.0, s0=0.6, s1=4.0)
    return cam_rel(J, lerpv((-15, 7, 1.4), (-14, 2, 0.6), u / 1.3), (0, 0.5, -0.8), 0.0, 0.03, s), 24


def shot_G3(u, fr):
    s = -0.3 + u
    J = crash_pose(s); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    smoke_trail(fr, crash_pose, min(s, 0.0), tuple(NOZ + Vector((0, -0.5, 0))), rate=20, life=1.6, s0=0.6, s1=4.0)
    jp = J.translation
    sh = 0.22 * math.exp(-max(0, s) * 2.0) if s > 0 else 0.02
    e_ = ease(max(0.0, s) / 1.3)
    cp = jp + Vector((-3.5 - 2 * e_ + math.sin(s * 40) * sh, -15.5 - 3 * e_, 4.6 + 7 * e_ + math.sin(s * 33) * sh))
    return look(cp, jp + Vector((0, 6 - 3 * e_, -1.0))), 28


def shot_G4(u, fr):
    s = 2.4 + u
    J = crash_pose(3.0); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    c = J.translation
    a = deg(58 + 10 * u)
    cp = c + Vector((math.cos(a) * 15.0, math.sin(a) * 15.0, 4.2 - 0.3 * u))
    return look(cp, c + Vector((-1.0, -2.0, 1.4))), 22


SHOTS = {
    'A': lambda u, fr: shot_A(u, fr),
    'B1': shot_cruise(CRUISE, (-24, 12, 2.2), (-21, -3, 1.4), (0, 1, -1.4), (0, 0, -1.4), 22, um=0.2, tlen=1.5),
    'B2': shot_cruise(BANK, (9, 24, -2.2), (11, 15, -1.2), (0, 1, -0.6), (0, -1, -0.6), 36, um=0.15, tlen=1.4),
    'B3': shot_cruise(OVER, (-2.6, 2.0, 1.4), (-2.3, 2.4, 1.3), (0, 3.4, 0.05), (0, 3.4, 0.05), 22, um=1.0, tlen=1.3),
    'B4': shot_cruise(CRUISE, (3.5, -23, 6.2), (2.0, -20, 4.8), (0, 3, -1.2), (0, 3, -1.2), 34, um=0.5, tlen=1.3, t0=2.0),
    'B5': shot_cruise(OVER, (-9, 15, 5.5), (-10, 10, 4.5), (0, 0.5, -0.6), (0, 0, -0.6), 26, um=0.3, tlen=1.3, t0=1.5),
    'C1': shot_cruise(DIVE_IN, (-24, 4, -0.2), (-22, 0, -0.6), (0, 1, -0.6), (0, 1, -0.6), 22, um=0.0, tlen=1.4),
    'C2': shot_fire(DIVE, [(0.15, 1.6)], (3.2, 12.5, -3.2), (2.6, 10.5, -2.8), (0, 2.5, -1.1), 24),
    'C3': shot_fire(DIVE, [(0.05, 1.05)], (-12, -11, 5), (-11, -12, 4.2), (0, 2.5, -1.0), 22, um=0.6),
    'D1': shot_cruise(FAST, (-3.2, -11.5, 0.3), (-2.6, -10.5, 0.0), (0, -6.5, -0.4), (0, -6.5, -0.4), 28, um=1.0, ab=1.0, shake=0.05, tlen=1.3),
    'D2': shot_cruise(FAST, (-11, 12, -2.0), (-13, 3, -1.4), (0, 0, -0.5), (0, -1, -0.5), 20, um=0.4, ab=1.0, shake=0.05, tlen=1.0, t0=1.0),
    'D3': shot_D3,
    'E1': shot_E1,
    'E2': shot_E2,
    'F0': shot_F0,
    'F1': lambda u, fr: shot_A(u, fr, -1.55, ((0.0, 0.8, 1.05), (0.0, 30, -0.6), 22, 1.0)),
    'F2': lambda u, fr: shot_A(u, fr, -1.0, ((-1.6, 7.8, 0.95), (0.0, 4.2, 0.0), 28, 1.0)),
    'F3': lambda u, fr: shot_A(u, fr, 0.15, ((-4.6, 7.2, -0.3), (0.0, 5.5, -0.6), 28, 1.0)),
    'F4': lambda u, fr: shot_A(u, fr, 0.85, ((-3.6, 5.6, -0.8), (-0.8, 2.8, -0.5), 26, 1.0)),
    'G1': shot_G1,
    'G2': shot_G2,
    'G3': shot_G3,
    'G4': shot_G4,
    'H1': lambda u, fr: shot_A(u, fr, -3.05, ((-10.5, -4.0, 3.0), (0.0, 3.0, -0.6), 24, 0.6)),
}


def main():
    TL = argv[argv.index('--tl') + 1] if '--tl' in argv else OUT.rstrip('/').rsplit('/', 1)[0] + '/shots.json'
    shots = json.load(open(TL))['shots']
    os.makedirs(OUT, exist_ok=True)
    FL = [a.split('=')[1] for a in argv if a.startswith('--frames=')]
    rng_ = [int(x) for x in FL[0].split(',')] if FL else range(F0, F1 + 1)
    for f in rng_:
        t = (f - 1) / FPS
        sh = next((s for s in shots if s['a'] <= t < s['b']), shots[-1])
        if sh['id'] == 'DIAG': continue
        SK = [a.split('=')[1].split(',') for a in argv if a.startswith('--skip=')]
        ON = [a.split('=')[1].split(',') for a in argv if a.startswith('--only=')]
        if (SK and sh['id'] in SK[0]) or (ON and sh['id'] not in ON[0]): continue
        out = f'{OUT}/f_{f:04d}.png'
        if os.path.exists(out) and '--force' not in argv: continue
        u = t - sh['a']
        fr = Frame()
        for (o, base, yz) in CRASH_TREES: o.rotation_euler = (0, 0, yz)
        if sh['id'] == 'H2':
            cm, lens = shot_A(u, fr, -(sh['b'] - sh['a']))
        else:
            cm, lens = SHOTS[sh['id']](u, fr)
        fr.finish()
        cam.matrix_world = cm; cam_d.lens = lens
        cpos = cm.translation
        OCEAN.location = (math.floor(cpos.x / OC_TILE) * OC_TILE - 12 * OC_TILE, math.floor(cpos.y / OC_TILE) * OC_TILE - 12 * OC_TILE, 0)
        hid = bool(cpos.z > 2500 or abs(cpos.y - CS.y) < 3000)
        if OCEAN.hide_render != hid: OCEAN.hide_render = hid
        sc.render.filepath = out
        bpy.ops.render.render(write_still=True)
        print('FRAME', f, sh['id'], flush=True)


main()
