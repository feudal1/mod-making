# -*- coding: utf-8 -*-
"""花盛百杏：把导出的身体 mod3 渲成正面/侧面 PNG，用来核对绑骨和比例。

  blender --background --factory-startup --python render_check.py
"""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_huasheng\run_20261009\mod\nativePC\pl\f_equip\pl001_0000\body\mod\f_body001_0000.mod3"
OUT = r"C:\modemake\mhw_huasheng\logs"


def setup_scene():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 700
    scene.render.resolution_y = 1000
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "MATERIAL"


def render(meshes, name, axis):
    coords = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
    center = Vector(tuple((min(c[i] for c in coords) + max(c[i] for c in coords)) / 2 for i in range(3)))
    span = max(max(c[i] for c in coords) - min(c[i] for c in coords) for i in range(3))
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    if axis == "FRONT":
        direction = Vector((0, -1, 0))
    else:
        direction = Vector((1, 0, 0))
    cam.location = center + direction * span * 1.6 + Vector((0, 0, span * 0.05))
    cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * 1.15
    bpy.context.scene.render.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(MOD3) + os.sep,
        files=[{"name": os.path.basename(MOD3)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    arm = next(o for o in created if o.type == "ARMATURE")
    print("meshes " + ", ".join(f"{o.name}:{len(o.data.vertices)}" for o in meshes), flush=True)
    print("bones " + str(len(arm.data.bones)), flush=True)

    coords = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
    for axis, tag in ((0, "x"), (1, "y"), (2, "z")):
        vals = [c[axis] for c in coords]
        print(f"{tag} {min(vals):.3f}..{max(vals):.3f}", end="  ", flush=True)
    print("", flush=True)
    for bone in ("MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017", "MhBone_004"):
        b = arm.data.bones.get(bone)
        if b:
            print(f"{bone} head {tuple(round(v, 3) for v in b.head_local)}", flush=True)

    setup_scene()
    render(meshes, "check_front.png", "FRONT")
    render(meshes, "check_side.png", "SIDE")
    print("rendered", flush=True)


if __name__ == "__main__":
    main()
