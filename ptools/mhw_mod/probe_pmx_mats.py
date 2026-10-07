"""List PMX materials and where they sit, so the leftover shards can be named."""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout.reconfigure(encoding="utf-8")
import write_back

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=write_back.find_pmx(), scale=1.0, types={"MESH", "ARMATURE"})
mesh = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")
for index, mat in enumerate(mesh.data.materials):
    lo = Vector((999, 999, 999))
    hi = Vector((-999, -999, -999))
    n = 0
    for face in mesh.data.polygons:
        if face.material_index != index:
            continue
        n += 1
        for vi in face.vertices:
            co = mesh.data.vertices[vi].co
            for i in range(3):
                lo[i] = min(lo[i], co[i])
                hi[i] = max(hi[i], co[i])
    if n:
        print(f"{mat.name} faces={n} z {lo.z:.1f}..{hi.z:.1f} x {lo.x:.1f}..{hi.x:.1f} y {lo.y:.1f}..{hi.y:.1f}")
