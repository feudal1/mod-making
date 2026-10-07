"""Show which bones own the wide pieces in the exported body."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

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
print(f"mesh {mesh.name} verts {len(mesh.data.vertices)} bones {len(arm.data.bones)}")

rows = []
for vg in mesh.vertex_groups:
    xs, ys, zs = [], [], []
    for vert in mesh.data.vertices:
        for g in vert.groups:
            if g.group == vg.index and g.weight > 0.5:
                xs.append(vert.co.x)
                ys.append(vert.co.y)
                zs.append(vert.co.z)
                break
    if len(xs) < 20:
        continue
    span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    rows.append((span, len(xs), vg.name, min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
rows.sort(reverse=True)
print("--- widest bones ---")
for span, n, name, x0, x1, y0, y1, z0, z1 in rows[:18]:
    bone = arm.data.bones.get(name)
    head = tuple(round(c, 3) for c in bone.head_local) if bone else None
    print(f"{name} n={n} span={span:.3f} x {x0:.3f}..{x1:.3f} y {y0:.3f}..{y1:.3f} z {z0:.3f}..{z1:.3f} bone {head}")

print("--- beside the head ---")
from collections import Counter
acc = Counter()
for vert in mesh.data.vertices:
    if vert.co.z < 0.32 or abs(vert.co.x) < 0.22:
        continue
    best = None
    w = 0
    for g in vert.groups:
        if g.weight > w:
            w = g.weight
            best = mesh.vertex_groups[g.group].name
    acc[best] += 1
print(acc.most_common(12))
print("count", sum(acc.values()))
for name in ("MhBone_016", "MhBone_020", "MhBone_017", "MhBone_021", "MhBone_015", "MhBone_019"):
    bone = arm.data.bones.get(name)
    if bone is None:
        print("missing", name)
        continue
    print(f"BONE {name} head {tuple(round(c, 3) for c in bone.head_local)} tail {tuple(round(c, 3) for c in bone.tail_local)}")
