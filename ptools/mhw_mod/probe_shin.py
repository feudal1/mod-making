"""Leg bone axes versus the calf mesh on the exported Agent body."""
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

names = [f"MhBone_{i:03d}" for i in range(13, 22)]
for name in names:
    bone = arm.data.bones.get(name)
    if bone is None:
        print("missing", name)
        continue
    y = (bone.matrix_local.to_3x3() @ Vector((0, 1, 0))).normalized()
    vg = mesh.vertex_groups.get(name)
    acc = Vector()
    n = 0
    if vg is not None:
        for vert in mesh.data.vertices:
            w = 0.0
            for g in vert.groups:
                if g.group == vg.index:
                    w = g.weight
                    break
            if w < 0.5:
                continue
            acc += vert.co
            n += 1
    center = acc / n if n else Vector()
    print("below knee")
for side, thigh, shin, ankle in (("L", "MhBone_014", "MhBone_015", "MhBone_016"), ("R", "MhBone_018", "MhBone_019", "MhBone_020")):
    knee_z = arm.data.bones[shin].head_local.z
    groups = {}
    for name in (thigh, shin, ankle, "MhBone_013", "MhBone_001"):
        vg = mesh.vertex_groups.get(name)
        if vg:
            groups[name] = vg.index
    counts = {name: 0 for name in groups}
    for vert in mesh.data.vertices:
        if vert.co.z > knee_z:
            continue
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = mesh.vertex_groups[g.group].name
        if best in counts:
            counts[best] += 1
    print(side, "knee_z", round(knee_z, 3), counts)

