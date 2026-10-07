"""Find small disconnected islands in the exported body. One of them is the floating bracelet."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"C:\modemake\mhw_fengjin\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
before = set(bpy.data.objects)
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(PATH) + os.sep,
    files=[{"name": os.path.basename(PATH)}],
    clearScene=True,
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
parent = list(range(len(mesh.data.vertices)))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


for edge in mesh.data.edges:
    a, b = edge.vertices
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[rb] = ra
groups = {}
for i in range(len(mesh.data.vertices)):
    groups.setdefault(find(i), []).append(i)


def bone_name(vert):
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    return best


rows = []
for ids in groups.values():
    if len(ids) > 800:
        continue
    acc = Vector()
    lo = Vector((9, 9, 9))
    hi = Vector((-9, -9, -9))
    bones = {}
    for i in ids:
        co = mesh.data.vertices[i].co
        acc += co
        for axis in range(3):
            lo[axis] = min(lo[axis], co[axis])
            hi[axis] = max(hi[axis], co[axis])
        name = bone_name(mesh.data.vertices[i])
        bones[name] = bones.get(name, 0) + 1
    center = acc / len(ids)
    top = sorted(bones.items(), key=lambda item: -item[1])[:3]
    rows.append((len(ids), center, hi - lo, top))
rows.sort()
for n, center, size, top in rows:
    print(
        f"n={n:4d} center {tuple(round(c, 3) for c in center)} "
        f"size {tuple(round(c, 3) for c in size)} {top}",
        flush=True,
    )
