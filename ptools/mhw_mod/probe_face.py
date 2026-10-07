"""Dump PMX face materials and hair-ornament bone weights. One-shot."""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout.reconfigure(encoding="utf-8")

import write_back

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=write_back.find_pmx(), scale=1.0, types={"MESH", "ARMATURE"})
new_objs = [o for o in bpy.data.objects if o not in before]
arm = next(o for o in new_objs if o.type == "ARMATURE")
mesh = next(o for o in new_objs if o.type == "MESH")
mapping, ignored = write_back.bone_map()

print("--- materials ---")
for mat in mesh.data.materials:
    imgs = []
    if mat and mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                imgs.append(node.image.name)
    blend = getattr(mat, "blend_method", "")
    print(f"MAT {mat.name} blend={blend} imgs={imgs}")

print("--- poly per material ---")
counts = {}
for poly in mesh.data.polygons:
    counts[poly.material_index] = counts.get(poly.material_index, 0) + 1
for i, n in sorted(counts.items()):
    mat = mesh.data.materials[i] if i < len(mesh.data.materials) else None
    name = mat.name if mat else "?"
    print(f"POLYS {n} {name}")

print("--- material bbox ---")
for index, mat in enumerate(mesh.data.materials):
    xs, ys, zs = [], [], []
    for poly in mesh.data.polygons:
        if poly.material_index != index:
            continue
        for vi in poly.vertices:
            co = mesh.data.vertices[vi].co
            xs.append(co.x)
            ys.append(co.y)
            zs.append(co.z)
    if not xs:
        continue
    print(
        f"BBOX {mat.name} n={len(xs)} "
        f"x {min(xs):.2f}..{max(xs):.2f} y {min(ys):.2f}..{max(ys):.2f} z {min(zs):.2f}..{max(zs):.2f}"
    )

print("--- high wide verts ---")
# Head is near z=16. Planes stick out in X.
from collections import Counter
band = Counter()
for poly in mesh.data.polygons:
    zs = [mesh.data.vertices[i].co.z for i in poly.vertices]
    xs = [mesh.data.vertices[i].co.x for i in poly.vertices]
    if min(zs) > 12 and max(abs(x) for x in xs) > 3.5:
        band[mesh.data.materials[poly.material_index].name] += 1
print(dict(band))

def top_groups(vert, limit=4):
    items = []
    for g in vert.groups:
        name = mesh.vertex_groups[g.group].name
        if name.startswith("mmd_"):
            continue
        items.append((g.weight, name))
    items.sort(reverse=True)
    return items[:limit]


print("--- shoe groups ---")
shoe = set()
for poly in mesh.data.polygons:
    name = mesh.data.materials[poly.material_index].name
    if "鞋" in name:
        shoe.update(poly.vertices)
print("shoe verts", len(shoe))
acc = Counter()
for vi in shoe:
    groups = top_groups(mesh.data.vertices[vi], 1)
    acc[groups[0][1] if groups else "NONE"] += 1
print(acc.most_common(20))

print("--- high cloth groups ---")
acc = Counter()
for poly in mesh.data.polygons:
    mat = mesh.data.materials[poly.material_index].name
    if mat.split(".")[0] not in ("衣1", "髪", "髮飾", "背帶"):
        continue
    zs = [mesh.data.vertices[i].co.z for i in poly.vertices]
    if max(zs) < 15.2:
        continue
    for vi in poly.vertices:
        groups = top_groups(mesh.data.vertices[vi], 1)
        key = (mat, groups[0][1] if groups else "NONE")
        acc[key] += 1
print("\n".join(f"{k} {v}" for k, v in acc.most_common(40)))
arm_keys = ("肩", "腕", "ひじ", "手首", "指")
mixed = 0
samples = []
for vert in mesh.data.vertices:
    names = [mesh.vertex_groups[g.group].name for g in vert.groups if g.weight > 0.05 and not mesh.vertex_groups[g.group].name.startswith("mmd_")]
    headish = any(any(k in n for k in ("頭", "髪", "髮")) for n in names)
    armish = [n for n in names if any(k in n for k in arm_keys)]
    if headish and armish:
        mixed += 1
        if len(samples) < 12:
            samples.append((tuple(round(c, 2) for c in vert.co), names[:6]))
print("mixed head+arm", mixed)
for row in samples:
    print("MIX", row)
raise SystemExit(0)

print("--- groups ---")
heavy = {}
for vg in mesh.vertex_groups:
    heavy[vg.index] = [vg.name, 0]
for vert in mesh.data.vertices:
    for g in vert.groups:
        if g.weight > 0.2 and g.group in heavy:
            heavy[g.group][1] += 1

def chain(name):
    out = []
    seen = set()
    cur = name
    while cur and cur not in seen:
        seen.add(cur)
        out.append(cur)
        bone = arm.data.bones.get(cur)
        if bone is None or bone.parent is None:
            break
        cur = bone.parent.name
    return out

for idx, (name, count) in heavy.items():
    if count <= 0:
        continue
    parents = chain(name)
    hit = None
    for node in parents:
        if node in ignored:
            hit = "IGNORED " + node
            break
        dst = mapping.get(node)
        if dst:
            hit = dst
            break
    hairish = any(k in name for k in ("髪", "发", "飾", "饰", "リボン", "花", "蝶", "羽", "結", "结"))
    if hit != "MhBone_004" or hairish or (isinstance(hit, str) and hit.startswith("IGNORED")) or hit is None:
        if count < 30 and not hairish and hit and not str(hit).startswith("IGNORED"):
            continue
        print(f"VG {name} n={count} -> {hit} chain={' / '.join(parents[:6])}")
