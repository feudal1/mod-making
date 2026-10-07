"""Calf centerline versus the straight shin joints."""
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
leg = {"MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"}
print("knee", tuple(round(c, 3) for c in arm.data.bones["MhBone_015"].head_local))
print("ankle", tuple(round(c, 3) for c in arm.data.bones["MhBone_016"].head_local))
print("bone y", tuple(round(c, 2) for c in (arm.data.bones["MhBone_015"].matrix_local.to_3x3() @ Vector((0, 1, 0)))))
for z0 in (-0.25, -0.40, -0.55, -0.70, -0.85, -1.00):
    acc = Vector()
    n = 0
    bones = {}
    for vert in mesh.data.vertices:
        if vert.co.x < 0.02 or not (z0 <= vert.co.z < z0 + 0.15):
            continue
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = mesh.vertex_groups[g.group].name
        if best not in leg:
            continue
        acc += vert.co
        n += 1
        bones[best] = bones.get(best, 0) + 1
    if n:
        c = acc / n
        print(f"z {z0:.2f} n={n} center {tuple(round(v, 3) for v in c)} {bones}")
