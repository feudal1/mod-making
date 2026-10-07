"""Lower-body verts that sit far from their bone. Those become the leftover shards."""
import os
import sys
from collections import defaultdict

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
before = set(bpy.data.objects)
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(MOD3) + os.sep,
    files=[{"name": os.path.basename(MOD3)}],
    clearScene=True,
    loadMaterials=True,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")

vert_mat = {}
for face in mesh.data.polygons:
    name = mesh.data.materials[face.material_index].name.split(".")[0] if mesh.data.materials else ""
    for vi in face.vertices:
        vert_mat.setdefault(vi, name)

by_bone = defaultdict(lambda: [0, 0.0])
by_mat = defaultdict(int)
samples = []
for vert in mesh.data.vertices:
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    bone = arm.data.bones.get(best) if best else None
    if bone is None:
        by_mat["(no bone)"] += 1
        continue
    dist = (vert.co - bone.head_local).length
    slot = by_bone[best]
    slot[0] += 1
    if dist > slot[1]:
        slot[1] = dist
    if dist < 0.22:
        continue
    mat = vert_mat.get(vert.index, "")
    by_mat[mat] += 1
    if len(samples) < 8:
        samples.append((round(dist, 3), best, mat, tuple(round(c, 3) for c in vert.co)))

print("far by material")
for name, count in sorted(by_mat.items(), key=lambda item: -item[1]):
    print(f"  {name} {count}")
print("all bones")
for name, (count, dist) in sorted(by_bone.items(), key=lambda item: -item[1][0]):
    head = arm.data.bones[name].head_local
    print(f"  {name} n={count} max={dist:.3f} head={tuple(round(c, 3) for c in head)}")
print("samples", samples)
print("above the joint")
for name in ("MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_001"):
    bone = arm.data.bones.get(name)
    vg = mesh.vertex_groups.get(name)
    if bone is None or vg is None:
        continue
    above = 0
    lo = Vector((9, 9, 9))
    hi = Vector((-9, -9, -9))
    for vert in mesh.data.vertices:
        w = 0.0
        for g in vert.groups:
            if g.group == vg.index:
                w = g.weight
                break
        if w < 0.5 or vert.co.z < bone.head_local.z + 0.12:
            continue
        above += 1
        for i in range(3):
            lo[i] = min(lo[i], vert.co[i])
            hi[i] = max(hi[i], vert.co[i])
    if above:
        print(f"  {name} above={above} bbox {tuple(round(c, 3) for c in lo)}..{tuple(round(c, 3) for c in hi)}")

