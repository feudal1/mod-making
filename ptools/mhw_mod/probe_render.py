"""Render the exported body from the front and compare arm bones with vanilla."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

OUT = r"C:\modemake\mhw_agent\run_20261007\tools\export_front.png"
MOD3 = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"
VANILLA = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl001_0000\body\mod\f_body001_0000.mod3"

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False


def load(path):
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(path) + os.sep,
        files=[{"name": os.path.basename(path)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    return arm


arm = load(MOD3)
print("export elbow", tuple(round(c, 3) for c in arm.data.bones["MhBone_007"].head_local))
print("export shoulder", tuple(round(c, 3) for c in arm.data.bones["MhBone_006"].head_local))
arm = load(VANILLA)
print("vanilla elbow", tuple(round(c, 3) for c in arm.data.bones["MhBone_007"].head_local))
print("vanilla shoulder", tuple(round(c, 3) for c in arm.data.bones["MhBone_006"].head_local))

# Reload export for the picture. Vanilla load cleared the scene.
arm = load(MOD3)
mesh = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
for mat in mesh.data.materials:
    if mat:
        mat.diffuse_color = (0.85, 0.75, 0.7, 1)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 720
scene.render.resolution_y = 960
scene.render.film_transparent = False
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.filepath = OUT

cam_data = bpy.data.cameras.new("front")
cam = bpy.data.objects.new("front", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
# Model faces -Y in this export. Look from the front.
def shoot(name, location, rotation):
    cam.location = location
    cam.rotation_euler = rotation
    scene.render.filepath = os.path.join(os.path.dirname(OUT), name)
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    print("wrote", scene.render.filepath)

shoot("export_front.png", (0.02, -3.4, 0.05), (1.45, 0, 0))
shoot("export_side.png", (2.2, 0.2, -0.2), (1.5708, 0, 1.5708))
shoot("export_feet.png", (0.02, -0.8, -1.15), (1.35, 0, 0))

bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="POSE")
for name, angle in (("MhBone_014", 0.8), ("MhBone_015", -1.2), ("MhBone_018", 0.8), ("MhBone_019", -1.2)):
    pb = arm.pose.bones.get(name)
    if pb is None:
        print("missing", name)
        continue
    pb.rotation_mode = "XYZ"
    pb.rotation_euler.x = angle
bpy.ops.object.mode_set(mode="OBJECT")
shoot("export_feet_bent.png", (1.4, -0.6, -0.9), (1.4, 0, 1.2))
