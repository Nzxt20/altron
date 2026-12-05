# Low-poly "mystery" short: Grumman F11F Tiger shoots itself down (21.09.1956).
# Everything is built from primitives here (own geometry, no third-party assets).
# Blender -b -P scene.py -- <out_dir> <f0> <f1> [--half]
import bpy, bmesh, math, random, sys, json
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = argv[0] if argv else '/tmp/mj'
F0 = int(argv[1]) if len(argv) > 1 else 1
F1 = int(argv[2]) if len(argv) > 2 else 1
HALF = '--half' in argv
ONLY = [a.split('=')[1] for a in argv if a.startswith('--shots=')]
ONLY = ONLY[0].split(',') if ONLY else None
FPS = 30
TL = json.load(open(argv[argv.index('--tl') + 1])) if '--tl' in argv else None

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
R = random.Random(7)


def lin(hexs):
    h = hexs.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c) + (1.0,)


HAZE = lin('#CFE6FA')


def mat(name, col, rough=0.6, emit=0.0, alpha=None, haze=None, spec=0.3, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = lin(col) if isinstance(col, str) else col
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    try: p.inputs['Specular IOR Level'].default_value = spec
    except KeyError: pass
    if emit:
        p.inputs['Emission Color'].default_value = lin(col) if isinstance(col, str) else col
        p.inputs['Emission Strength'].default_value = emit
    if alpha is not None:
        p.inputs['Alpha'].default_value = alpha
        m.surface_render_method = 'BLENDED'
        try: m.use_transparency_overlap = True
        except AttributeError: pass
    if haze:   # aerial perspective: blend to haze colour with distance
        cd = nt.nodes.new('ShaderNodeCameraData')
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['From Min'].default_value = haze[0]; mr.inputs['From Max'].default_value = haze[1]
        mr.inputs['To Max'].default_value = haze[2]
        nt.links.new(cd.outputs['View Distance'], mr.inputs['Value'])
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
        nt.links.new(mr.outputs['Result'], mix.inputs['Factor'])
        src = p.inputs['Base Color']
        if src.is_linked:
            nt.links.new(src.links[0].from_socket, mix.inputs['A'])
        else:
            mix.inputs['A'].default_value = src.default_value
        mix.inputs['B'].default_value = HAZE
        nt.links.new(mix.outputs['Result'], p.inputs['Base Color'])
        m['haze_mix'] = mix.name
    return m


def obj_from_bm(name, bm, mats, parent=None, coll=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    o = bpy.data.objects.new(name, me); (coll or sc.collection).objects.link(o)
    if parent: o.parent = parent
    return o


# ---------------- materials ----------------
M = {
    'blue': mat('jet_blue', '#2F5597', 0.42, spec=0.5),
    'dark': mat('jet_dark', '#1C2230', 0.5),
    'black': mat('intake', '#0B0D12', 0.8),
    'glass': mat('glass', '#A9DDF7', 0.08, alpha=0.38, spec=0.8),
    'wind': mat('windshield', '#B4E3FA', 0.05, alpha=0.45, spec=0.9),
    'metal': mat('metal', '#7D8592', 0.35, metal=0.6),
    'white': mat('white', '#F2F2F2', 0.5),
    'red': mat('red', '#C8102E', 0.5),
    'ins_blue': mat('ins_blue', '#1E3C86', 0.5),
    'yellow': mat('yellow', '#F2C84B', 0.5),
    'helmet': mat('helmet', '#F4F4F0', 0.35),
    'visor': mat('visor', '#1A1F2A', 0.15, spec=0.9),
    'suit': mat('suit', '#B39A5F', 0.8),
    'skin': mat('skin', '#E0B48C', 0.7),
    'ab_in': mat('ab_in', '#FFE08A', emit=4.0),
    'ab_out': mat('ab_out', '#FF7A1F', emit=2.6, alpha=0.8),
    'flash': mat('flash', '#FFC23D', emit=5.0),
    'tracer': mat('tracer', '#FFB531', emit=5.0),
    'shell': mat('shell', '#8D939C', 0.35, metal=0.5),
    'band': mat('band', '#C8742F', 0.4, metal=0.5),
    'spark': mat('spark', '#FFD95A', emit=6.0),
    'debris': mat('debris', '#2B2E35', 0.7),
    'smoke': mat('smoke', '#9A9A9A', 1.0),
    'bsmoke': mat('bsmoke', '#2E2E30', 1.0),
    'fire': mat('fire', '#FF6A1A', emit=3.0),
    'dust': mat('dust', '#BFA57A', 1.0),
    'cloud': mat('cloud', '#FFFFFF', 1.0, spec=0.0, haze=(800, 9000, 0.55)),
    'sea': mat('sea', '#2C80D3', 0.22, spec=0.6, haze=(600, 14000, 0.85)),
    'trunk': mat('trunk', '#7A5230', 0.9),
    'leaf1': mat('leaf1', '#3F9A3C', 0.85, haze=(400, 6000, 0.7)),
    'leaf2': mat('leaf2', '#2F7F35', 0.85, haze=(400, 6000, 0.7)),
    'leaf3': mat('leaf3', '#5DAE3F', 0.85, haze=(400, 6000, 0.7)),
    'runway': mat('runway', '#6E7076', 0.85, haze=(300, 5000, 0.7)),
    'mark': mat('mark', '#F2F2F2', 0.8),
    'hangar': mat('hangar', '#B8BCC2', 0.6, haze=(300, 5000, 0.7)),
    'roofr': mat('roofr', '#A84C3A', 0.7, haze=(300, 5000, 0.7)),
    'speed': mat('speedline', '#FFFFFF', 0.5, emit=1.5, alpha=0.55),
}

# cracked windshield: white crazing lines over the glass
mc = bpy.data.materials.new('cracked'); mc.use_nodes = True
nt = mc.node_tree; p = nt.nodes['Principled BSDF']
vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.feature = 'DISTANCE_TO_EDGE'; vor.inputs['Scale'].default_value = 9
tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'], vor.inputs['Vector'])
ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = 0.0
ramp.color_ramp.elements[0].color = (1, 1, 1, 1); ramp.color_ramp.elements[1].position = 0.06
ramp.color_ramp.elements[1].color = lin('#9FD3EE')
nt.links.new(vor.outputs['Distance'], ramp.inputs['Fac'])
nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
p.inputs['Roughness'].default_value = 0.3
ra2 = nt.nodes.new('ShaderNodeMapRange'); ra2.inputs['From Max'].default_value = 0.06
ra2.inputs['To Min'].default_value = 0.95; ra2.inputs['To Max'].default_value = 0.55
nt.links.new(vor.outputs['Distance'], ra2.inputs['Value']); nt.links.new(ra2.outputs['Result'], p.inputs['Alpha'])
mc.surface_render_method = 'BLENDED'
M['cracked'] = mc

# terrain: fields patchwork by voronoi cells + sand near the coast
mt = bpy.data.materials.new('terrain'); mt.use_nodes = True
nt = mt.node_tree; p = nt.nodes['Principled BSDF']; p.inputs['Roughness'].default_value = 0.95
try: p.inputs['Specular IOR Level'].default_value = 0.1
except KeyError: pass
geo = nt.nodes.new('ShaderNodeNewGeometry')
vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 0.004
nt.links.new(geo.outputs['Position'], vor.inputs['Vector'])
cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.interpolation = 'CONSTANT'
els = cr.color_ramp.elements
cols = ['#6DBE4B', '#8CC955', '#5AA845', '#B8D35C', '#79B84E', '#A9C95A']
els[0].color = lin(cols[0]); els[1].position = 0.2; els[1].color = lin(cols[1])
for k, c in enumerate(cols[2:]):
    e = els.new(0.35 + 0.15 * k); e.color = lin(c)
vor.outputs['Color']
sep = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(vor.outputs['Color'], sep.inputs['Color'])
nt.links.new(sep.outputs['Red'], cr.inputs['Fac'])
sepz = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], sepz.inputs['Vector'])
mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 1.2; mr.inputs['From Max'].default_value = 2.2
nt.links.new(sepz.outputs['Z'], mr.inputs['Value'])
mixs = nt.nodes.new('ShaderNodeMix'); mixs.data_type = 'RGBA'
mixs.inputs['A'].default_value = lin('#EAD7A0'); nt.links.new(cr.outputs['Color'], mixs.inputs['B'])
nt.links.new(mr.outputs['Result'], mixs.inputs['Factor'])
nt.links.new(mixs.outputs['Result'], p.inputs['Base Color'])
M['terrain'] = mt
# add haze to terrain
cd = nt.nodes.new('ShaderNodeCameraData'); mrh = nt.nodes.new('ShaderNodeMapRange')
mrh.inputs['From Min'].default_value = 500; mrh.inputs['From Max'].default_value = 11000; mrh.inputs['To Max'].default_value = 0.8
nt.links.new(cd.outputs['View Distance'], mrh.inputs['Value'])
mh = nt.nodes.new('ShaderNodeMix'); mh.data_type = 'RGBA'; mh.inputs['B'].default_value = HAZE
nt.links.new(mixs.outputs['Result'], mh.inputs['A']); nt.links.new(mrh.outputs['Result'], mh.inputs['Factor'])
nt.links.new(mh.outputs['Result'], p.inputs['Base Color'])

# ---------------- world / light / render ----------------
w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True
wn = w.node_tree; bg = wn.nodes['Background']
tcw = wn.nodes.new('ShaderNodeTexCoord'); sxyz = wn.nodes.new('ShaderNodeSeparateXYZ')
wn.links.new(tcw.outputs['Generated'], sxyz.inputs['Vector'])
wr = wn.nodes.new('ShaderNodeValToRGB')
wr.color_ramp.elements[0].position = 0.0; wr.color_ramp.elements[0].color = lin('#CFE6FA')
wr.color_ramp.elements[1].position = 0.55; wr.color_ramp.elements[1].color = lin('#3D8DE3')
e = wr.color_ramp.elements.new(0.12); e.color = lin('#9CCDF5')
mrw = wn.nodes.new('ShaderNodeMapRange'); mrw.inputs['From Min'].default_value = -0.05; mrw.inputs['From Max'].default_value = 1.0
wn.links.new(sxyz.outputs['Z'], mrw.inputs['Value']); wn.links.new(mrw.outputs['Result'], wr.inputs['Fac'])
wn.links.new(wr.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0

sun_d = bpy.data.lights.new('sun', 'SUN'); sun_d.energy = 3.2; sun_d.angle = math.radians(2.5)
sun_d.color = (1.0, 0.96, 0.9)
sun = bpy.data.objects.new('sun', sun_d); sc.collection.objects.link(sun)
sun.rotation_euler = (math.radians(42), 0, math.radians(-35))
fill_d = bpy.data.lights.new('fill', 'SUN'); fill_d.energy = 0.6; fill_d.color = (0.8, 0.88, 1.0)
fill = bpy.data.objects.new('fill', fill_d); sc.collection.objects.link(fill)
fill.rotation_euler = (math.radians(120), 0, math.radians(140))
try: fill_d.use_shadow = False
except AttributeError: pass

sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items.keys() else 'BLENDER_EEVEE_NEXT'
sc.eevee.taa_render_samples = 16
try:
    sc.eevee.use_shadows = True; sc.eevee.shadow_ray_count = 1; sc.eevee.shadow_step_count = 4
except AttributeError: pass
sc.render.resolution_x, sc.render.resolution_y = (540, 960) if HALF else (1080, 1920)
sc.render.fps = FPS
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'
sc.view_settings.exposure = 0.0
sc.render.image_settings.file_format = 'PNG'
sc.render.film_transparent = False

# ---------------- jet (F11F-1 Tiger, own low-poly build) ----------------
jet = bpy.data.objects.new('JET', None); sc.collection.objects.link(jet)
N = 10
ST = [  # y, half-width, half-height, z-centre
    (7.25, 0.03, 0.03, 0.05), (6.6, 0.28, 0.28, 0.05), (5.6, 0.55, 0.58, 0.04), (4.3, 0.74, 0.82, 0.02),
    (2.8, 0.80, 0.88, 0.0), (1.0, 0.82, 0.86, 0.0), (-1.0, 0.76, 0.80, 0.02), (-3.0, 0.72, 0.76, 0.06),
    (-5.2, 0.64, 0.66, 0.1), (-6.8, 0.56, 0.56, 0.12), (-7.15, 0.55, 0.55, 0.12)]
bm = bmesh.new(); rings = []
for y, hw, hh, zc in ST:
    ring = [bm.verts.new((hw * math.cos(2 * math.pi * k / N + math.pi / N), y, zc + hh * math.sin(2 * math.pi * k / N + math.pi / N))) for k in range(N)]
    rings.append(ring)
for a, b in zip(rings, rings[1:]):
    for k in range(N):
        bm.faces.new((a[k], a[(k + 1) % N], b[(k + 1) % N], b[k]))
bm.faces.new(list(reversed(rings[0])))
tail = bm.faces.new(rings[-1]); tail.material_index = 1
obj_from_bm('fuselage', bm, [M['blue'], M['dark']], jet)

# nozzle + dark exhaust ring
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=N, radius1=0.5, radius2=0.42, depth=0.5,
                      matrix=Matrix.Translation((0, -7.35, 0.12)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
obj_from_bm('nozzle', bm, [M['dark']], jet)


def prism(pts2d, plane, th, z0=0.0):
    """Extrude a 2D outline: plane 'xy' (thickness along z) or 'yz' (thickness along x)."""
    bm = bmesh.new(); top, bot = [], []
    for (a, b, t) in pts2d:
        h = th * t / 2
        if plane == 'xy':
            top.append(bm.verts.new((a, b, z0 + h))); bot.append(bm.verts.new((a, b, z0 - h)))
        else:
            top.append(bm.verts.new((h, a, b))); bot.append(bm.verts.new((-h, a, b)))
    n = len(top)
    bm.faces.new(top); bm.faces.new(list(reversed(bot)))
    for k in range(n):
        bm.faces.new((top[k], bot[k], bot[(k + 1) % n], top[(k + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


for s in (1, -1):
    wing = [(0.7 * s, 1.4, 1.0), (4.85 * s, -1.75, 0.45), (4.85 * s, -3.05, 0.45), (0.7 * s, -2.7, 1.0)]
    if s < 0: wing = wing[::-1]
    obj_from_bm('wing', prism(wing, 'xy', 0.2, -0.05), [M['blue']], jet)
    stab = [(0.5 * s, -4.9, 1.0), (2.75 * s, -6.35, 0.6), (2.75 * s, -7.25, 0.6), (0.5 * s, -6.95, 1.0)]
    if s < 0: stab = stab[::-1]
    obj_from_bm('stab', prism(stab, 'xy', 0.12, 0.2), [M['blue']], jet)
fin = [(-2.9, 0.6, 1.0), (-5.6, 3.25, 0.7), (-6.95, 3.25, 0.7), (-6.9, 0.6, 1.0)]
obj_from_bm('fin', prism(fin, 'yz', 0.16), [M['blue']], jet)

# intakes (left x<0, right x>0) with dark mouths
for s in (1, -1):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.44, radius2=0.40, depth=2.9,
                          matrix=Matrix.Translation((0.82 * s, 1.75, 0.02)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    obj_from_bm('intake', bm, [M['blue']], jet)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=8, radius=0.34,
                            matrix=Matrix.Translation((0.82 * s, 3.215, 0.02)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    obj_from_bm('mouth', bm, [M['black']], jet)

# guns: 4 x 20 mm under the intakes; muzzle points
MUZ = [Vector((0.62 * s, 2.95, z)) for s in (1, -1) for z in (-0.48, -0.66)]
for mz in MUZ:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.05, radius2=0.05, depth=0.5,
                          matrix=Matrix.Translation(mz - Vector((0, 0.2, 0))) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    obj_from_bm('gun', bm, [M['dark']], jet)

# canopy (glass) + windshield (separate, can crack) + frame
C = {'A': (-0.40, 5.05, 0.56), 'B': (0.40, 5.05, 0.56), 'Cc': (0.31, 4.45, 1.22), 'D': (-0.31, 4.45, 1.22),
     'E': (-0.31, 3.1, 1.30), 'F': (0.31, 3.1, 1.30), 'G': (-0.48, 3.1, 0.58), 'H': (0.48, 3.1, 0.58),
     'I': (0.18, 2.0, 0.98), 'J': (-0.18, 2.0, 0.98), 'K': (0.0, 1.5, 0.75)}
bm = bmesh.new(); V = {k: bm.verts.new(v) for k, v in C.items()}
for f in (('D', 'Cc', 'F', 'E'), ('A', 'D', 'E', 'G'), ('B', 'H', 'F', 'Cc'), ('E', 'F', 'I', 'J'), ('G', 'E', 'J', 'K'),
          ('H', 'K', 'I', 'F'), ('J', 'I', 'K')):
    bm.faces.new([V[k] for k in f])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
canopy = obj_from_bm('canopy', bm, [M['glass']], jet)
bm = bmesh.new(); V = {k: bm.verts.new(Vector(C[k]) + Vector((0, 0.01, 0.005))) for k in ('A', 'B', 'Cc', 'D')}
bm.faces.new([V['A'], V['B'], V['Cc'], V['D']])
windshield = obj_from_bm('windshield', bm, [M['wind']], jet)
# canopy frame bars
for a, b in (('D', 'Cc'), ('A', 'D'), ('B', 'Cc'), ('E', 'F')):
    pa, pb = Vector(C[a]), Vector(C[b]); d = pb - pa
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x * 0.05, v.co.y * d.length, v.co.z * 0.05))
    rot = d.to_track_quat('Y', 'Z').to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((pa + pb) / 2) @ rot, verts=bm.verts)
    obj_from_bm('frame', bm, [M['dark']], jet)

# pilot in cockpit
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.19, matrix=Matrix.Translation((0, 3.75, 1.0)))
obj_from_bm('helmet', bm, [M['helmet']], jet)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.12, matrix=Matrix.Translation((0, 3.88, 0.97)) @ Matrix.Diagonal((1.2, 0.8, 0.8, 1)))
obj_from_bm('visor', bm, [M['visor']], jet)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0, 3.65, 0.62)) @ Matrix.Diagonal((0.55, 0.35, 0.45, 1)))
obj_from_bm('torso', bm, [M['suit']], jet)

# US star insignia (upper left wing, lower right wing)
def insignia(cx, cy, z, flip):
    bm = bmesh.new(); r = 0.55
    c = bmesh.ops.create_circle(bm, cap_ends=True, segments=16, radius=r, matrix=Matrix.Translation((cx, cy, z)))
    for f in bm.faces: f.material_index = 0
    star = []
    for k in range(10):
        a = math.pi / 2 + k * math.pi / 5; rr = r * (0.95 if k % 2 == 0 else 0.38)
        star.append(bm.verts.new((cx + rr * math.cos(a), cy + rr * math.sin(a), z + 0.004 * flip)))
    f = bm.faces.new(star); f.material_index = 1
    for sx in (-1, 1):
        x0, x1 = cx + sx * r * 0.85, cx + sx * r * 1.85
        q = [bm.verts.new((x0, cy - 0.17, z + 0.003 * flip)), bm.verts.new((x1, cy - 0.17, z + 0.003 * flip)),
             bm.verts.new((x1, cy + 0.17, z + 0.003 * flip)), bm.verts.new((x0, cy + 0.17, z + 0.003 * flip))]
        f = bm.faces.new(q if sx > 0 else q[::-1]); f.material_index = 1
        q = [bm.verts.new((x0, cy - 0.06, z + 0.006 * flip)), bm.verts.new((x1, cy - 0.06, z + 0.006 * flip)),
             bm.verts.new((x1, cy + 0.06, z + 0.006 * flip)), bm.verts.new((x0, cy + 0.06, z + 0.006 * flip))]
        f = bm.faces.new(q if sx > 0 else q[::-1]); f.material_index = 2
    if flip < 0:
        for f in bm.faces: f.normal_flip()
    return bm


obj_from_bm('ins_top', insignia(-3.3, -1.75, 0.03, 1), [M['ins_blue'], M['white'], M['red']], jet)
obj_from_bm('ins_bot', insignia(3.3, -1.75, -0.13, -1), [M['ins_blue'], M['white'], M['red']], jet)

# afterburner flame (scaled per frame)
AB = bpy.data.objects.new('AB', None); sc.collection.objects.link(AB); AB.parent = jet
AB.location = (0, -7.55, 0.12)
for nm, r, dp, m in (('ab_in', 0.36, 1.8, 'ab_in'), ('ab_out', 0.46, 3.2, 'ab_out')):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r, radius2=0.02, depth=dp,
                          matrix=Matrix.Translation((0, -dp / 2, 0)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    obj_from_bm(nm, bm, [M[m]], AB)

# muzzle flashes
FLASH = []
for mz in MUZ:
    e = bpy.data.objects.new('fl', None); sc.collection.objects.link(e); e.parent = jet; e.location = mz + Vector((0, 0.08, 0))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=0.22, radius2=0.0, depth=1.1,
                          matrix=Matrix.Translation((0, 0.55, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.2)
    obj_from_bm('flash', bm, [M['flash']], e)
    FLASH.append(e)


# ---------------- pools ----------------
def pool(name, n, build, mats):
    me = bpy.data.meshes.new(name); bm = build(); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    out = []
    for i in range(n):
        o = bpy.data.objects.new(f'{name}{i}', me); sc.collection.objects.link(o); o.scale = (0, 0, 0); out.append(o)
    return out


def b_shell():
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.07, radius2=0.07, depth=0.28,
                          matrix=Matrix.Rotation(math.radians(-90), 4, 'X'))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.07, radius2=0.0, depth=0.2,
                          matrix=Matrix.Translation((0, 0.24, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    n0 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.075, radius2=0.075, depth=0.05,
                          matrix=Matrix.Translation((0, -0.08, 0)) @ Matrix.Rotation(math.radians(-90), 4, 'X'))
    for f in list(bm.faces)[n0:]: f.material_index = 1
    n1 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.09, radius2=0.01, depth=1.6,
                          matrix=Matrix.Translation((0, -0.95, 0)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    for f in list(bm.faces)[n1:]: f.material_index = 2
    return bm


def b_ico(r, sub=1):
    def f():
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r); return bm
    return f


def b_tetra():
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=3, radius1=0.05, radius2=0.0, depth=0.35); return bm


def b_shard():
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=3, radius1=0.16, radius2=0.04, depth=0.08); return bm


def b_line():
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((0.012, 2.5, 0.012, 1))); return bm


SHELLS = pool('shell', 56, b_shell, [M['shell'], M['band'], M['tracer']])
SPARKS = pool('spark', 150, b_tetra, [M['spark']])
DEBRIS = pool('debris', 60, b_shard, [M['debris']])
SMOKE = pool('smoke', 40, b_ico(1.0, 2), [M['smoke']])
BSMOKE = pool('bsmoke', 140, b_ico(1.0, 2), [M['bsmoke']])
FIRE = pool('fire', 50, b_ico(1.0, 1), [M['fire']])
DUST = pool('dust', 60, b_ico(1.0, 2), [M['dust']])
LINES = pool('line', 40, b_line, [M['speed']])
POOLS = [SHELLS, SPARKS, DEBRIS, SMOKE, BSMOKE, FIRE, DUST, LINES]

# ---------------- environment ----------------
# sea
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=150000)
obj_from_bm('sea', bm, [M['sea']])
# terrain (Long Island): land north of y = 600, flat farmland, low-poly facets
GX, GY, S0 = 140, 140, 110.0
X0, Y0 = -7000, 200


def land_h(x, y):
    t = (y - 650) / 220
    base = 12.0 / (1 + math.exp(-t)) - 3.2
    n = 1.4 * math.sin(x * 0.0021 + y * 0.0013) + 0.9 * math.sin(x * 0.0049 - y * 0.0031) + 0.6 * math.cos(x * 0.011 + y * 0.008)
    return base + (n if y > 900 else n * 0.3)


bm = bmesh.new(); vs = []
for j in range(GY + 1):
    row = []
    for i in range(GX + 1):
        x = X0 + i * S0 + (R.uniform(-25, 25) if 0 < i < GX else 0); y = Y0 + j * S0 + (R.uniform(-25, 25) if 0 < j < GY else 0)
        row.append(bm.verts.new((x, y, land_h(x, y))))
    vs.append(row)
for j in range(GY):
    for i in range(GX):
        a, b, c, d = vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]
        if (i + j) % 2: bm.faces.new((a, b, c)); bm.faces.new((a, c, d))
        else: bm.faces.new((a, b, d)); bm.faces.new((b, c, d))
obj_from_bm('land', bm, [M['terrain']])

# clouds: low-poly puff clusters, one mesh
bm = bmesh.new()
CLOUD_C = []
for k in range(420):
    cx, cy, cz = R.uniform(-1600, 1600), R.uniform(-1500, 3200), R.uniform(250, 1500)
    CLOUD_C.append((cx, cy, cz))
    big = R.uniform(10, 34)
    for q in range(R.randint(5, 9)):
        r = big * R.uniform(0.45, 1.0)
        off = Vector((R.uniform(-1.6, 1.6) * big, R.uniform(-1.1, 1.1) * big, R.uniform(-0.15, 0.45) * big))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r,
                                   matrix=Matrix.Translation(Vector((cx, cy, cz)) + off) @ Matrix.Diagonal((1.25, 1.0, 0.72, 1)))
obj_from_bm('clouds', bm, [M['cloud']])

# crash site: forest, runway, hangars
CS = Vector((2600.0, 3600.0, 0.0)); CS.z = land_h(CS.x, CS.y)
GROUND = CS.z


def gz(x, y):
    return land_h(x, y)


def b_tree(h, r):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=0.35, radius2=0.25, depth=h * 0.35,
                          matrix=Matrix.Translation((0, 0, h * 0.175)))
    n0 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=7, radius1=r, radius2=0.0, depth=h * 0.55,
                          matrix=Matrix.Translation((0, 0, h * 0.35 + h * 0.27)))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=7, radius1=r * 0.75, radius2=0.0, depth=h * 0.45,
                          matrix=Matrix.Translation((0, 0, h * 0.62 + h * 0.22)))
    for f in list(bm.faces)[n0:]: f.material_index = 1
    return bm


def b_round_tree(h, r):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=0.35, radius2=0.28, depth=h * 0.45,
                          matrix=Matrix.Translation((0, 0, h * 0.22)))
    n0 = len(bm.faces)
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r, matrix=Matrix.Translation((0, 0, h * 0.68)))
    for f in list(bm.faces)[n0:]: f.material_index = 1
    return bm


TREE_ME = []
for k, (fn, h, r, lm) in enumerate(((b_tree, 15, 3.4, 'leaf2'), (b_tree, 12, 2.8, 'leaf1'), (b_round_tree, 13, 4.2, 'leaf1'),
                                     (b_round_tree, 11, 3.6, 'leaf3'), (b_tree, 17, 3.8, 'leaf2'))):
    me = bpy.data.meshes.new(f'tree{k}'); bmt = fn(h, r); bmt.to_mesh(me); bmt.free()
    me.materials.append(M['trunk']); me.materials.append(M[lm]); TREE_ME.append(me)
forest = bpy.data.collections.new('forest'); sc.collection.children.link(forest)
CRASH_TREES = []
RUN_Y0 = CS.y + 520   # runway threshold (compressed distance for the camera)
for k in range(5200):
    x = CS.x + R.uniform(-650, 650); y = CS.y + R.uniform(-1400, 470)
    if abs(x - CS.x) < 14 and CS.y - 25 < y < CS.y + 75:   # the jet's slide lane: own dynamic trees
        continue
    if (x - CS.x - 3) ** 2 + (y - CS.y - 40) ** 2 < 34 ** 2:   # clearing around the wreck
        continue
    o = bpy.data.objects.new('t', TREE_ME[R.randrange(5)]); forest.objects.link(o)
    s = R.uniform(0.8, 1.25)
    o.location = (x, y, gz(x, y) - 0.3); o.scale = (s, s, s); o.rotation_euler = (0, 0, R.uniform(0, 6.28))
for k in range(10):   # trees in the slide lane that get knocked down
    x = CS.x + R.uniform(-7, 7); y = CS.y + R.uniform(-2, 34)
    o = bpy.data.objects.new('ct', TREE_ME[R.randrange(5)]); forest.objects.link(o)
    s = R.uniform(0.8, 1.2); o.location = (x, y, gz(x, y) - 0.3); o.scale = (s, s, s)
    o.rotation_euler = (0, 0, R.uniform(0, 6.28))
    CRASH_TREES.append((o, Vector((x, y, gz(x, y) - 0.3)), o.rotation_euler.z))
# runway + markings + hangars (Calverton)
rz = gz(CS.x, RUN_Y0) + 0.6
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((CS.x, RUN_Y0 + 1200, rz)) @ Matrix.Diagonal((60, 2400, 1.6, 1)))
obj_from_bm('runway', bm, [M['runway']])
bm = bmesh.new()
for k in range(40):
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((CS.x, RUN_Y0 + 60 + k * 60, rz + 0.82)) @ Matrix.Diagonal((1.2, 28, 0.05, 1)))
for k in range(8):
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((CS.x - 24 + k * 6.8, RUN_Y0 + 20, rz + 0.82)) @ Matrix.Diagonal((3, 30, 0.05, 1)))
obj_from_bm('marks', bm, [M['mark']])
bm = bmesh.new()
for k in range(5):
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((CS.x + 190 + 0 * k, RUN_Y0 + 200 + k * 140, rz + 9)) @ Matrix.Diagonal((70, 90, 18, 1)))
obj_from_bm('hangars', bm, [M['hangar']])
bm = bmesh.new()
for k in range(5):
    bmesh.ops.create_cone(bm, cap_ends=True, segments=3, radius1=48, radius2=0.0, depth=90,
                          matrix=Matrix.Translation((CS.x + 190, RUN_Y0 + 200 + k * 140, rz + 18 + 10)) @ Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Diagonal((0.75, 0.25, 1, 1)))
obj_from_bm('roofs', bm, [M['roofr']])

# standing pilot for the survival shot (sits on the wing)
PIL = bpy.data.objects.new('PILOT', None); sc.collection.objects.link(PIL)
parts = []
for nm, fn, mt_, M_ in (
        ('p_torso', lambda: bmesh.ops.create_cube, 'suit', Matrix.Translation((0, 0, 0.62)) @ Matrix.Diagonal((0.42, 0.3, 0.62, 1))),
        ('p_head', None, 'skin', Matrix.Translation((0, 0, 1.1))),
        ('p_helmet', None, 'helmet', Matrix.Translation((0, -0.02, 1.16))),
        ('p_legs', lambda: bmesh.ops.create_cube, 'suit', Matrix.Translation((0, 0.32, 0.18)) @ Matrix.Diagonal((0.4, 0.75, 0.22, 1)))):
    bm = bmesh.new()
    if nm == 'p_head': bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.15, matrix=M_)
    elif nm == 'p_helmet': bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.18, matrix=M_ @ Matrix.Diagonal((1, 1, 0.85, 1)))
    else: bmesh.ops.create_cube(bm, size=1, matrix=M_)
    obj_from_bm(nm, bm, [M[mt_]], PIL)
ARM = bpy.data.objects.new('ARM', None); sc.collection.objects.link(ARM); ARM.parent = PIL; ARM.location = (-0.26, 0, 0.88)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0, 0, 0.3)) @ Matrix.Diagonal((0.12, 0.12, 0.6, 1)))
obj_from_bm('p_arm', bm, [M['suit']], ARM)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0.26, 0.12, 0.62)) @ Matrix.Diagonal((0.12, 0.45, 0.12, 1)))
obj_from_bm('p_arm2', bm, [M['suit']], PIL)
PIL.location = (0, 0, -5000)

cam_d = bpy.data.cameras.new('cam'); cam_d.sensor_fit = 'VERTICAL'; cam_d.sensor_height = 24
cam_d.clip_start = 0.05; cam_d.clip_end = 60000
cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam


# ---------------- math helpers ----------------
def rot(yaw, pitch, roll):
    return (Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'X') @ Matrix.Rotation(roll, 4, 'Y'))


def flight(P0, yaw, pitch, roll, speed, t0=-4.0, t1=4.0, dt=1 / 240):
    """pitch/roll/speed: functions of t. Returns pose(t)->Matrix with position integrated from t=0 at P0."""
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


def L(a, b, u):
    return a + (b - a) * u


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
        o = P[i]; o.matrix_world = M_ @ Matrix.Diagonal((s, s, s, 1)) if not isinstance(s, tuple) else M_ @ Matrix.Diagonal(s + (1,))

    def finish(self):
        for P in POOLS:
            for o in P[self.use[id(P)]:]:
                o.matrix_world = Matrix.Translation((0, 0, -9000)) @ Matrix.Diagonal((0, 0, 0, 1))


def set_jet(Jm, ab=0.0, flash=False, t=0.0, cracked=False):
    jet.matrix_world = Jm
    fl = 0.85 + 0.15 * math.sin(t * 90) * math.sin(t * 53)
    AB.scale = (max(ab, 1e-4) * (0.9 + 0.1 * fl),) * 2 + (max(ab, 1e-4) * fl,)
    AB.scale = (AB.scale[0], AB.scale[2], AB.scale[1])
    for k, e in enumerate(FLASH):
        on = flash and (int(t * 60 + k * 1.7) % 3 != 2)
        r = hsh('fl', int(t * 60), k)
        e.scale = (r.uniform(0.7, 1.3),) * 3 if on else (1e-4,) * 3
        e.rotation_euler = (0, r.uniform(0, 6.28), 0)
    windshield.data.materials[0] = M['cracked'] if cracked else M['wind']


# ---------------- IMPACT simulation (jet frame) ----------------
VR = Vector((0, -19.0, 1.6))   # shells relative to the jet: coming from ahead, slightly below
HITS = [  # tau, local target, kind
    (0.08, (0.0, 4.75, 0.92), 'ws'), (0.36, (-0.35, 6.2, 0.25), 'nose'), (0.56, (0.3, 5.5, 0.45), 'nose'),
    (0.80, (0.15, 4.65, 1.0), 'ws'), (1.02, (-0.82, 3.25, 0.05), 'intake'), (1.22, (-0.2, 6.6, 0.1), 'nose'),
    (1.48, (-0.82, 3.25, 0.12), 'intake'), (1.70, (-0.1, 4.8, 0.85), 'ws'), (1.92, (0.35, 5.9, -0.1), 'nose'),
    (2.15, (-0.82, 3.25, -0.05), 'intake'), (-0.35, (0.4, 6.9, 0.0), 'nose'), (2.45, (0.0, 5.2, 0.7), 'nose')]
MISS = []
rr = random.Random(11)
for k in range(46):
    tau = rr.uniform(-4.0, 3.5)
    side = rr.choice((-1, 1))
    MISS.append((tau, (side * rr.uniform(1.0, 5.5), rr.uniform(-2, 6), rr.uniform(-1.8, 2.4))))
WS_FIRST = min(h[0] for h in HITS if h[2] == 'ws')
INTAKE_FIRST = min(h[0] for h in HITS if h[2] == 'intake')
IMP_PATH = flight((0, 300, 900), 0.0, lambda t: math.radians(-17 - 0.6 * t), lambda t: math.radians(4 * math.sin(t * 0.9)),
                  lambda t: 185.0, -6, 6)


def impact_frame(fr, tau, J):
    """Shells, sparks, debris, smoke around the jet at impact time tau (jet-local)."""
    for (th, tgt, kind) in HITS:
        tgt = Vector(tgt)
        if tau < th:
            if th - tau < 4.0:
                p = tgt - VR * (th - tau) + Vector((0, 0.15, 0))
                fr.put(SHELLS, J @ Matrix.Translation(p) @ Matrix.Rotation(math.radians(-5), 4, 'X'), 1.6)
        else:
            a = tau - th; r = hsh('hit', th)
            if a < 0.45:
                for k in range(12):
                    d = Vector((r.uniform(-1, 1), r.uniform(-0.2, 1), r.uniform(-0.6, 1))).normalized()
                    v = d * r.uniform(6, 14) + Vector((0, -22, 0))
                    p = tgt + v * a + Vector((0, 0, -3)) * a * a
                    q = v.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                    fr.put(SPARKS, J @ Matrix.Translation(p) @ q, 1.6 * (1 - a / 0.45) + 0.2)
            if a < 0.9:
                for k in range(5):
                    d = Vector((r.uniform(-1, 1), r.uniform(-0.2, 1), r.uniform(-0.3, 1))).normalized()
                    v = d * r.uniform(3, 7) + Vector((0, -16, 0))
                    p = tgt + v * a + Vector((0, 0, -6)) * a * a
                    fr.put(DEBRIS, J @ Matrix.Translation(p) @ rot(a * 9 + k, a * 7, a * 5), 1.2)
            if a < 1.0:
                s = 0.25 + 1.3 * a
                p = tgt + Vector((0, -30, 0.3)) * a
                fr.put(SMOKE, J @ Matrix.Translation(p), s * (1 - a) + 0.05)
            if a < 0.12:   # flash at the hit point
                fr.put(FIRE, J @ Matrix.Translation(tgt), 0.32 * (1 - a / 0.12) + 0.06)
    for (th, off) in MISS:
        off = Vector(off); p = off - VR * (th - tau)
        if -12 < p.y < 70:
            fr.put(SHELLS, J @ Matrix.Translation(p) @ Matrix.Rotation(math.radians(-5), 4, 'X'), 1.6)
    if tau > INTAKE_FIRST:   # engine smoke out of the intake / nozzle (jet-local trail)
        a = tau - INTAKE_FIRST
        for k in range(int(min(a, 1.0) * 24)):
            age = k / 24.0
            if age > a: break
            p = Vector((-0.82, 3.0, 0.0)) + Vector((0, -32, 0.4)) * age
            fr.put(BSMOKE, J @ Matrix.Translation(p), 0.3 + 1.1 * age)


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
        p = p + Vector((r.uniform(-0.6, 0.6), r.uniform(-0.6, 0.6), r.uniform(-0.6, 0.6) + rise * age))
        fr.put(pool_, Matrix.Translation(p) @ rot(r.uniform(0, 6), r.uniform(0, 6), 0), s0 + (s1 - s0) * (age / life) ** 0.6)


# ---------------- shots ----------------
def deg(x): return math.radians(x)


CRUISE = flight((0, -200, 700), 0.0, lambda t: 0.0, lambda t: deg(8 * math.sin(t * 0.8)), lambda t: 170.0, -6, 6)
BANK = flight((40, 100, 720), lambda t: deg(-6 * t), lambda t: deg(3), lambda t: deg(-10 - 22 * ease(t / 1.4)), lambda t: 165.0, -6, 6)
OVER = flight((0, 520, 700), 0.0, lambda t: 0.0, lambda t: deg(-6 + 6 * math.sin(t)), lambda t: 170.0, -6, 6)
DIVE_IN = flight((0, 0, 820), 0.0, lambda t: deg(-24 * ease(t / 1.3)), lambda t: deg(-12 * math.sin(min(t, 1.3) / 1.3 * math.pi)),
                 lambda t: 175.0, -6, 6)
DIVE = flight((0, 100, 800), 0.0, lambda t: deg(-22), lambda t: deg(2 * math.sin(t * 2)), lambda t: 185.0, -6, 6)
FAST = flight((0, 200, 760), 0.0, lambda t: deg(-24 - 2 * t), lambda t: deg(5 * math.sin(t * 1.3)), lambda t: 190 + 25 * t, -6, 6)
GLIDE = flight((0, 900, 520), 0.0, lambda t: deg(-7), lambda t: deg(6 * math.sin(t * 1.7)), lambda t: 140.0, -6, 6)

CR_V = 72.0; SLOPE = math.tan(deg(8))


def crash_pose(s):
    """s = 0 at first contact with the treetops."""
    zc = GROUND + 15.0
    if s <= 0:
        p = Vector((CS.x, CS.y + CR_V * s, zc - CR_V * s * SLOPE))
        return Matrix.Translation(p) @ rot(0, deg(-8), deg(3 * math.sin(s * 2.1)))
    dist = CR_V * 0.55 * (1 - math.exp(-s / 0.55))
    y = CS.y + dist
    z = max(gz(CS.x, y) + 1.05, zc - min(dist, 12) * SLOPE * 1.6 - 14 * ease(s / 0.6))
    pitch = deg(-8 + 9 * ease(s / 0.7)); roll = deg(10 * ease(s / 0.9) + 2 * math.sin(s * 9) * math.exp(-s * 2))
    yaw = deg(-12 * ease(s / 1.0))
    return Matrix.Translation((CS.x + 3 * ease(s / 1.0), y, z)) @ rot(yaw, pitch, roll)


def crash_world(fr, s):
    """trees falling, dust, fire, debris along the slide."""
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
            if age < 0 or age > 1.3: continue
            p = crash_pose(ts_).translation; r = hsh('dust', k)
            p = p + Vector((r.choice((-1, 1)) * r.uniform(3, 6), r.uniform(-3, 1), 0.5 + 1.5 * age))
            fr.put(DUST, Matrix.Translation(p), (0.5 + 1.6 * age ** 0.5) * min(1, (1.3 - age) * 2.5))
        for k in range(10):
            r = hsh('cf', k); t0_ = r.uniform(0.05, 0.7); age = s - t0_
            if 0 < age < 0.9:
                p = crash_pose(t0_).translation + Vector((r.uniform(-2, 2), r.uniform(-4, 0), 1.0 + 3 * age))
                fr.put(FIRE, Matrix.Translation(p), (0.5 + 1.2 * age) * (1 - age / 0.9) + 0.05)
        for k in range(30):
            r = hsh('cd', k); t0_ = r.uniform(0, 0.8); age = s - t0_
            if 0 < age < 1.6:
                v = Vector((r.uniform(-12, 12), r.uniform(5, 25), r.uniform(6, 16)))
                p = crash_pose(t0_).translation + v * age + Vector((0, 0, -9.8)) * age * age
                if p.z > gz(p.x, p.y):
                    fr.put(DEBRIS, Matrix.Translation(p) @ rot(age * 8, age * 6, k), 1.8)
        # black smoke from the tail, drifting away from the camera
        for k in range(70):
            t0_ = 0.5 + k * 0.07; age = s - t0_
            if age < 0 or age > 3.5: continue
            r = hsh('col', k)
            p = crash_pose(3).translation + Vector((r.uniform(-0.6, 0.6) + 1.8 * age, 2 + 2.2 * age + r.uniform(-0.6, 0.6), 1.2 + 3.6 * age))
            fr.put(BSMOKE, Matrix.Translation(p) @ rot(k, k * 2, 0), 0.6 + 1.0 * age)


def shot_A(u, fr, tau0=0.0, cam=None):
    tau = tau0 + u
    J = IMP_PATH(tau)
    set_jet(J, ab=0.9, t=tau, cracked=tau >= WS_FIRST)
    impact_frame(fr, tau, J)
    shake = 0.05 + 0.12 * max([math.exp(-max(0, tau - h[0]) * 8) if tau >= h[0] else 0 for h in HITS] + [0])
    off, tgt, lens, um = cam or ((-4.4, 9.4, 1.9), (0.0, 4.4, 0.55), 26, 1.0)
    return cam_rel(J, off, tgt, um, shake, tau), lens


def shot_cruise(path, off0, off1, tgt0, tgt1, lens, um=0.6, ab=0.6, shake=0.02, tlen=1.5, t0=0.0, cracked=False):
    def h(u, fr):
        t = t0 + u; J = path(t); set_jet(J, ab=ab, t=t, cracked=cracked)
        a = ease(u / tlen)
        return cam_rel(J, lerpv(off0, off1, a), lerpv(tgt0, tgt1, a), um, shake, t), lens
    return h


FIRE_BURSTS = {'C2': [(0.15, 1.6)], 'C3': [(0.05, 1.05)]}


def shot_fire(path, bursts, off0, off1, tgt, lens, um=1.0, tlen=1.5):
    MV = 330.0

    def h(u, fr):
        J = path(u); firing = any(a <= u <= b for a, b in bursts)
        set_jet(J, ab=0.7, flash=firing, t=u)
        for gi, mz in enumerate(MUZ):
            for (a, b) in bursts:
                k = 0
                while True:
                    ts_ = a + k / 16.0 + gi * 0.015; k += 1
                    if ts_ > min(b, u): break
                    age = u - ts_
                    if age > 1.2: continue
                    Js = path(ts_); fwd = Js.to_3x3() @ Vector((0, 1, 0))
                    v0 = fwd * (185 + MV)
                    p = Js @ (mz + Vector((0, 0.6, 0))) + v0 * age + Vector((0, 0, -4.9)) * age * age
                    q = Js.to_3x3().to_4x4()
                    fr.put(SHELLS, Matrix.Translation(p) @ q, 2.2)
        cm = cam_rel(J, lerpv(off0, off1, ease(u / tlen)), tgt, um, 0.04 if firing else 0.01, u)
        return cm, lens
    return h


def shot_D3(u, fr):
    J = FAST(u); set_jet(J, ab=1.1, t=u)
    p0 = FAST(0.0) @ Vector((7, 34, -4))
    fwd0 = FAST(0.0).to_3x3() @ Vector((0, 1, 0))
    cp = p0 + fwd0 * (175 * u)
    return look(cp, J @ Vector((0, 1.5, 0))), 30


STREAM = flight((0, 300, 850), 0.0, lambda t: deg(-20), lambda t: 0.0, lambda t: 185.0, -6, 6)


def shot_E1(u, fr):
    """camera over the jet's shoulder; tracers ahead first race away, then slow, hang and sag."""
    J = STREAM(u); set_jet(J, ab=0.9, t=u)
    rr = random.Random(5)
    for k in range(18):
        y0 = rr.uniform(8, 20); x0 = rr.uniform(-1.2, 1.2); z0 = rr.uniform(-1.0, 0.2); dl = rr.uniform(0, 0.15)
        uu = max(0, u - dl)
        y = y0 + 58 * (1 - math.exp(-uu / 0.42)) - 17 * uu
        z = z0 - 2.6 * uu * uu
        pitch = -math.atan2(5.2 * uu, 58 / 0.42 * math.exp(-uu / 0.42) + 1)
        fr.put(SHELLS, J @ Matrix.Translation((x0, y, z)) @ Matrix.Rotation(pitch, 4, 'X'), 2.6)
    return cam_rel(J, lerpv((2.2, -17, 3.6), (1.6, -15, 3.0), u / 2), (0, 40, -2.5), 0.8, 0.02, u), 34


def shot_E2(u, fr):
    """close-up of one 20 mm shell: it slows (speed lines thin out) and tips nose-down."""
    S = STREAM(u * 0.6)
    jet.matrix_world = Matrix.Translation((0, 0, -8000))
    tilt = deg(-3 - 13 * ease(u / 1.6)); drop = -0.08 * u * u
    Msh = S @ Matrix.Translation((0, 0, drop)) @ Matrix.Rotation(tilt, 4, 'X')
    fr.put(SHELLS, Msh, 1.0)
    rr = random.Random(9)
    speed = 34 * (1 - 0.55 * ease(u / 1.6))
    for k in range(30):
        y0 = rr.uniform(-6, 6); x = rr.uniform(-1.6, 1.6); z = rr.uniform(-1.4, 1.4)
        if abs(x) < 0.35 and abs(z) < 0.35: x += 0.8
        y = ((y0 - speed * u) + 6) % 12 - 6
        fr.put(LINES, S @ Matrix.Translation((x, y, z)), (1, 0.4 + speed / 40, 1))
    cm = look(S @ Vector((-1.25, 0.15, 0.18)), S @ Vector((0, -0.25, -0.04)), S.to_3x3() @ Vector((0, 0, 1)))
    return cm, 20


def shot_F0(u, fr):
    tau = -1.55 + u
    J = IMP_PATH(tau); set_jet(J, ab=0.9, t=tau); impact_frame(fr, tau, J)
    return cam_rel(J, (-27 + 3 * u, 9, 2.5), (0, 8, -0.5), 0.0, 0.03, tau), 34


def shot_G1(u, fr):
    J = GLIDE(u); set_jet(J, ab=0.0, t=u, cracked=True)
    smoke_trail(fr, GLIDE, u, (0, -7.4, 0.1), rate=24, life=2.4, s0=0.6, s1=5.0)
    smoke_trail(fr, GLIDE, u, (-0.82, 2.0, 0.0), rate=10, life=1.2, s0=0.3, s1=1.8, pool_=SMOKE)
    return cam_rel(J, lerpv((-6, -21, 3.2), (-5, -19, 2.5), u / 1.7), (0, 2, 0), 0.4, 0.03, u), 34


def shot_G2(u, fr):
    s = -2.75 + u
    J = crash_pose(s); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    smoke_trail(fr, crash_pose, s, (0, -7.4, 0.1), rate=20, life=2.0, s0=0.6, s1=4.5)
    return cam_rel(J, lerpv((-15, 7, 2.0), (-14, 2, 1.2), u / 1.3), (0, 0.5, -0.5), 0.0, 0.03, s), 24


def shot_G3(u, fr):
    s = -0.3 + u
    J = crash_pose(s); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    smoke_trail(fr, crash_pose, min(s, 0.0), (0, -7.4, 0.1), rate=20, life=1.6, s0=0.6, s1=4.0)
    jp = J.translation
    sh = 0.22 * math.exp(-max(0, s) * 2.0) if s > 0 else 0.02
    cp = jp + Vector((-3.5 + math.sin(s * 40) * sh, -15.5, 5.0 + math.sin(s * 33) * sh))
    return look(cp, jp + Vector((0, 6, -0.6))), 28


REST = None


def shot_G4(u, fr):
    s = 2.4 + u
    J = crash_pose(3.0); set_jet(J, ab=0.0, t=s, cracked=True); crash_world(fr, s)
    canopy.hide_render = False
    PIL.matrix_world = J @ Matrix.Translation((-1.5, 2.6, 0.08)) @ Matrix.Rotation(deg(-90), 4, 'Z')
    ARM.rotation_euler = (0, deg(-150 + 18 * math.sin(u * 7)), 0)
    c = J.translation
    a = deg(112 + 12 * u)
    cp = c + Vector((math.cos(a) * 8.0, math.sin(a) * 8.0, 2.6 - 0.3 * u))
    return look(cp, c + Vector((-1.0, 1.0, 0.5))), 28


def shot_DIAG(u, fr):
    return None, None


SHOTS = {
    'A': lambda u, fr: shot_A(u, fr),
    'B1': shot_cruise(CRUISE, (-24, 12, 3.0), (-21, -3, 2.0), (0, 1, -1), (0, 0, -1), 22, um=0.2, tlen=1.5),
    'B2': shot_cruise(BANK, (9, 24, -1.5), (11, 15, -0.5), (0, 1, 0), (0, -1, 0), 36, um=0.15, tlen=1.4),
    'B3': shot_cruise(OVER, (-2.6, 2.2, 2.3), (-2.3, 2.6, 2.1), (0, 3.9, 0.9), (0, 3.9, 0.9), 22, um=1.0, tlen=1.3),
    'B4': shot_cruise(CRUISE, (3.5, -23, 7), (2.0, -20, 5.5), (0, 3, -0.5), (0, 3, -0.5), 34, um=0.5, tlen=1.3, t0=2.0),
    'B5': shot_cruise(OVER, (0.5, -3.5, 26), (0.2, -2.0, 23), (0, 1.0, 0), (0, 1.5, 0), 30, um=1.0, tlen=1.0, t0=1.5),
    'C1': shot_cruise(DIVE_IN, (-24, 4, 0.5), (-22, 0, 0.0), (0, 1, 0), (0, 1, 0), 22, um=0.0, tlen=1.4),
    'C2': shot_fire(DIVE, FIRE_BURSTS['C2'], (3.2, 12.5, -2.4), (2.6, 10.5, -2.0), (0, 2.5, -0.4), 24),
    'C3': shot_fire(DIVE, FIRE_BURSTS['C3'], (1.8, -21, 4.0), (1.5, -19, 3.4), (0, 30, -2.0), 36),
    'D1': shot_cruise(FAST, (-3.2, -11.5, 1.0), (-2.6, -10.5, 0.7), (0, -6.5, 0.2), (0, -6.5, 0.2), 28, um=1.0, ab=1.3, shake=0.05, tlen=1.3),
    'D2': shot_cruise(FAST, (-4.5, -15, -1.8), (-4, -21, -1.2), (0, 3, 0), (0, 3, 0), 32, um=0.6, ab=1.3, shake=0.05, tlen=1.0, t0=1.0),
    'D3': shot_D3,
    'E1': shot_E1,
    'E2': shot_E2,
    'DIAG': shot_DIAG,
    'F0': shot_F0,
    'F1': lambda u, fr: shot_A(u, fr, -1.55, ((0.0, 0.6, 1.95), (0.0, 30, 0.3), 22, 1.0)),
    'F2': lambda u, fr: shot_A(u, fr, -1.0, ((-1.6, 8.4, 1.9), (0.0, 4.7, 0.9), 28, 1.0)),
    'F3': lambda u, fr: shot_A(u, fr, 0.15, ((-4.6, 7.4, 0.6), (0.0, 5.6, 0.2), 28, 1.0)),
    'F4': lambda u, fr: shot_A(u, fr, 0.85, ((-3.6, 5.6, -0.2), (-0.8, 2.8, 0.0), 26, 1.0)),
    'G1': shot_G1,
    'G2': shot_G2,
    'G3': shot_G3,
    'G4': shot_G4,
    'H1': lambda u, fr: shot_A(u, fr, -3.05, ((-9.5, -3.5, 3.8), (0.0, 7.0, 0.0), 30, 0.6)),
    'H2': None,   # set from timeline: same camera as A, ends right before A's first frame
}


def main():
    tl = TL or json.load(open(OUT.rstrip('/').rsplit('/', 1)[0] + '/shots.json'))
    shots = tl['shots']
    import os
    os.makedirs(OUT, exist_ok=True)
    FL = [a.split('=')[1] for a in argv if a.startswith('--frames=')]
    rng_ = [int(x) for x in FL[0].split(',')] if FL else range(F0, F1 + 1)
    for f in rng_:
        t = (f - 1) / FPS
        sh = next((s for s in shots if s['a'] <= t < s['b']), shots[-1])
        if ONLY and sh['id'] not in ONLY: continue
        if sh['id'] == 'DIAG': continue
        out = f'{OUT}/f_{f:04d}.png'
        if os.path.exists(out) and '--force' not in argv: continue
        u = t - sh['a']
        fr = Frame()
        canopy.hide_render = False
        PIL.matrix_world = Matrix.Translation((0, 0, -5000))
        for (o, base, yz) in CRASH_TREES: o.rotation_euler = (0, 0, yz)
        if sh['id'] == 'H2':
            cm, lens = shot_A(u, fr, -(sh['b'] - sh['a']))
        else:
            cm, lens = SHOTS[sh['id']](u, fr)
        fr.finish()
        cam.matrix_world = cm; cam_d.lens = lens
        sc.render.filepath = out
        bpy.ops.render.render(write_still=True)
        print('FRAME', f, sh['id'], flush=True)


main()
