"""Простая сцена: объёмный текст + фигура, камера облетает, мягкий свет → mp4 (или png при out=*.png)."""
import json, math, os, shutil, subprocess, tempfile
import bpy

A = json.loads(os.environ.get("ALTRON_ARGS") or "{}")
OUT = A.get("out") or os.path.join(tempfile.gettempdir(), "altron_scene.mp4")
FPS, SEC = int(A.get("fps", 24)), float(A.get("seconds", 3))
W, H = int(A.get("width", 1080)), int(A.get("height", 1920))
N = max(1, int(FPS * SEC))
FF = next((p for p in [os.path.expanduser("~/.local/bin/ffmpeg"), shutil.which("ffmpeg") or ""] if p and os.path.exists(p)), "ffmpeg")


def hexcol(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (1,)


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.fps = W, H, FPS
sc.frame_start, sc.frame_end = 1, N
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.012, 0.02, 1)

mat = bpy.data.materials.new("m"); mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = hexcol(A.get("color", "#d08a2c"))
bsdf.inputs["Metallic"].default_value = 0.6; bsdf.inputs["Roughness"].default_value = 0.3

shape = A.get("shape", "cube")
add = {"cube": bpy.ops.mesh.primitive_cube_add, "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
       "cylinder": bpy.ops.mesh.primitive_cylinder_add, "cone": bpy.ops.mesh.primitive_cone_add,
       "torus": bpy.ops.mesh.primitive_torus_add, "monkey": bpy.ops.mesh.primitive_monkey_add}.get(shape, bpy.ops.mesh.primitive_cube_add)
add(location=(0, 0, 1))
obj = bpy.context.object; obj.data.materials.append(mat)
bpy.ops.object.shade_smooth()
obj.rotation_euler = (0, 0, 0); obj.keyframe_insert("rotation_euler", frame=1)
obj.rotation_euler = (0.3, 0, math.radians(120)); obj.keyframe_insert("rotation_euler", frame=N)

bpy.ops.mesh.primitive_plane_add(size=40)
fl = bpy.data.materials.new("f"); fl.use_nodes = True
fl.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1)
fl.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.2
bpy.context.object.data.materials.append(fl)

bpy.ops.object.text_add(location=(0, 0, 3.0))
tx = bpy.context.object; tx.data.body = str(A.get("text", "ALTRON"))[:40]
tx.data.align_x = "CENTER"; tx.data.extrude = 0.08; tx.data.size = 0.9
tx.rotation_euler = (math.radians(90), 0, 0)
for f in ("/System/Library/Fonts/Supplemental/Impact.ttf",):
    if os.path.exists(f):
        tx.data.font = bpy.data.fonts.load(f)
tm = bpy.data.materials.new("t"); tm.use_nodes = True
tm.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 0.95, 0.85, 1)
tm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 2.0
tx.data.materials.append(tm)

for loc, en, col in [((4, -4, 6), 900, (1, 0.85, 0.7)), ((-5, 2, 4), 400, (0.5, 0.7, 1)), ((0, 5, 3), 600, (1, 1, 1))]:
    L = bpy.data.lights.new("l", "AREA"); L.energy = en; L.color = col; L.size = 4
    o = bpy.data.objects.new("l", L); o.location = loc; sc.collection.objects.link(o)
    o.rotation_euler = (0, 0, 0)
    tr = o.constraints.new("TRACK_TO"); tr.target = obj

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 35
tgt = bpy.data.objects.new("tgt", None); tgt.location = (0, 0, 1.8); sc.collection.objects.link(tgt)
c = cam.constraints.new("TRACK_TO"); c.target = tgt
for fr, ang, r in [(1, -0.5, 11), (N, 0.5, 9)]:
    cam.location = (r * math.sin(ang), -r * math.cos(ang), 2.6); cam.keyframe_insert("location", frame=fr)

if OUT.lower().endswith(".png"):
    sc.frame_set(max(1, N // 2)); sc.render.filepath = OUT
    bpy.ops.render.render(write_still=True)
else:
    tmp = tempfile.mkdtemp(prefix="altron_bl_")
    sc.render.filepath = os.path.join(tmp, "f_")
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(animation=True)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    subprocess.run([FF, "-v", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f_%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-movflags", "+faststart", OUT], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
print("ALTRON_OUT", OUT)
