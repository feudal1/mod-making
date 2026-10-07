"""How far the skeleton sits in front of the mesh."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"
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
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
for name in ("MhBone_004", "MhBone_002", "MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"):
    bone = arm.data.bones[name]
    band = []
    for vert in mesh.data.vertices:
        if abs(vert.co.z - bone.head_local.z) < 0.04 and abs(vert.co.x) < 0.25:
            band.append(vert.co)
    if not band:
        print(name, "bone", tuple(round(c, 3) for c in bone.head_local), "no mesh")
        continue
    acc = sum(band, Vector()) / len(band)
    print(
        name,
        "bone_y", round(bone.head_local.y, 3),
        "mesh_y", round(acc.y, 3),
        "bone_minus_mesh", round(bone.head_local.y - acc.y, 3),
        "n", len(band),
    )
