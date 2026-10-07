"""Bones, materials, and pose of the Agent PMX."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

PMX = r"C:\modemake\_Agent_代理人原皮_by_少女前线2：追放_51a75a405578a9940aed776272383a84\_Agent_代理人原皮\GirlsFrontline AgentSSR01.pmx"

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=PMX, scale=1.0, types={"MESH", "ARMATURE"})
mesh = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
print("verts", len(mesh.data.vertices), "bones", len(arm.data.bones), "mats", len(mesh.data.materials))
lo = Vector((999, 999, 999))
hi = Vector((-999, -999, -999))
for v in mesh.data.vertices:
    for i in range(3):
        lo[i] = min(lo[i], v.co[i])
        hi[i] = max(hi[i], v.co[i])
print("bbox", tuple(round(c, 2) for c in lo), tuple(round(c, 2) for c in hi))
for name in ("全ての親", "センター", "下半身", "上半身", "頭", "首", "肩.L", "腕.L", "ひじ.L", "手首.L", "足.L", "ひざ.L", "足首.L"):
    bone = arm.data.bones.get(name)
    if bone is None:
        print("missing", name)
    else:
        print(name, tuple(round(c, 2) for c in bone.head_local))
print("--- bones ---")
for bone in arm.data.bones:
    print(bone.name)
print("--- mats ---")
for mat in mesh.data.materials:
    print(mat.name)
