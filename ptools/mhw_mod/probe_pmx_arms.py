"""PMX arm groups: where the mesh sits before any hunter retarget."""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import write_back

sys.stdout.reconfigure(encoding="utf-8")

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=write_back.find_pmx(), scale=1.0, types={"MESH", "ARMATURE"})
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")

keys = ("肩", "腕", "ひじ", "肘", "手首", "指", "肌", "袖", "手套")
for vg in mesh.vertex_groups:
    if not any(k in vg.name for k in keys):
        continue
    lo = Vector((999, 999, 999))
    hi = Vector((-999, -999, -999))
    n = 0
    for vert in mesh.data.vertices:
        w = 0.0
        for g in vert.groups:
            if g.group == vg.index:
                w = g.weight
                break
        if w < 0.5:
            continue
        n += 1
        for i in range(3):
            lo[i] = min(lo[i], vert.co[i])
            hi[i] = max(hi[i], vert.co[i])
    bone = arm.data.bones.get(vg.name)
    bh = tuple(round(c, 2) for c in bone.head_local) if bone else None
    if n:
        print(f"{vg.name} n={n} bbox {tuple(round(c, 2) for c in lo)}..{tuple(round(c, 2) for c in hi)} bone {bh}")
