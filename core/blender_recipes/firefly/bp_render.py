# Ортографический чертёж Firefly сбоку и сверху (Workbench, контуры) → ins/bp_side.png, ins/bp_top.png + рамки в json
import bpy, math, json, sys
from mathutils import Vector
OUT = '/private/tmp/claude-501/-Users-Owner-Altron-chat/6b109eb1-f029-439c-9fff-cae0a0709c1d/scratchpad/bl/ins/'
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath='<папка Альтрона>/memory/history/models/c903938af7f347dc9c64cda035e9f7ab/model.glb')
root = bpy.data.objects['Sketchfab_model']
hold = bpy.data.objects.new('H', None); sc.collection.objects.link(hold); root.parent = hold
hold.rotation_euler = (0, 0, math.radians(90)); hold.scale = (2.03,) * 3
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == 'MESH' for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
print('BBOX', tuple(mn), tuple(mx))
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.9, 0.9, 0.9)
sh.show_object_outline = True; sh.object_outline_color = (0, 0, 0)
sh.show_cavity = True; sh.cavity_type = 'BOTH'
sc.render.film_transparent = True
sc.display.render_aa = '16'
cd = bpy.data.cameras.new('C'); cd.type = 'ORTHO'
cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
info = {'mn': list(mn), 'mx': list(mx)}
W, H = 1600, 800
sc.render.resolution_x, sc.render.resolution_y = W, H
c = (mn + mx) / 2
for name, loc, rot, spanx, spany in (('side', (c.x, mn.y - 20, c.z), (math.radians(90), 0, 0), mx.x - mn.x, mx.z - mn.z),
                                      ('top', (c.x, c.y, mx.z + 20), (0, 0, 0), mx.x - mn.x, mx.y - mn.y)):
    sz = max(spanx * 1.08, spany * 1.08 * W / H)
    cd.ortho_scale = sz
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = OUT + 'bp_%s.png' % name
    bpy.ops.render.render(write_still=True)
    info[name] = {'center': list(c), 'scale': sz, 'W': W, 'H': H}
json.dump(info, open(OUT + 'bp.json', 'w'))
