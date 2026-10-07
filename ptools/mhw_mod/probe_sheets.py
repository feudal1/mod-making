"""Which vertex groups form the flat sheets around the skirt."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

BODY = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
before = set(bpy.data.objects)
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(BODY) + os.sep,
    files=[{"name": os.path.basename(BODY)}],
    clearScene=True,
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
buckets = {}
for vert in mesh.data.vertices:
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    buckets.setdefault(best, []).append(vert.co)
rows = []
for name, pts in buckets.items():
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    size = hi - lo
    rows.append((size.x * size.y * size.z, name, len(pts), lo, hi, size))
rows.sort(reverse=True)
for _, name, n, lo, hi, size in rows[:18]:
    bone = arm.data.bones.get(name)
    head = tuple(round(c, 3) for c in bone.head_local) if bone else None
    print(
        f"{name} n {n} size {tuple(round(c, 3) for c in size)} "
        f"lo {tuple(round(c, 3) for c in lo)} hi {tuple(round(c, 3) for c in hi)} bone {head}",
        flush=True,
    )
