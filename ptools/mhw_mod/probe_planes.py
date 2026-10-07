"""See which faces become the side planes, before and after the arm bake."""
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
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")

wing = write_back.material_verts(mesh, {"背帶", "背帶+"})
for vg in mesh.vertex_groups:
    if "披肩" not in vg.name:
        continue
    for vert in mesh.data.vertices:
        for g in vert.groups:
            if g.group == vg.index and g.weight > 0.001:
                wing.add(vert.index)
                break

def span(ids):
    xs, ys, zs = [], [], []
    for i in ids:
        co = mesh.data.vertices[i].co
        xs.append(co.x)
        ys.append(co.y)
        zs.append(co.z)
    if not xs:
        return "empty"
    return f"n={len(xs)} x {min(xs):.2f}..{max(xs):.2f} y {min(ys):.2f}..{max(ys):.2f} z {min(zs):.2f}..{max(zs):.2f}"

print("WING rest", span(wing))

# Largest faces in the rest pose. Mirror sheets are big and flat.
faces = []
for poly in mesh.data.polygons:
    faces.append((poly.area, poly.index))
faces.sort(reverse=True)
print("--- biggest rest faces ---")
for area, index in faces[:15]:
    poly = mesh.data.polygons[index]
    mat = mesh.data.materials[poly.material_index].name
    xs = [mesh.data.vertices[i].co.x for i in poly.vertices]
    zs = [mesh.data.vertices[i].co.z for i in poly.vertices]
    print(f"FACE {mat} area={area:.2f} x {min(xs):.2f}..{max(xs):.2f} z {min(zs):.2f}..{max(zs):.2f} n={poly.normal[:]}")

pairs = []
for side, sign, prefix in ((".L", 1.0, "左"), (".R", -1.0, "右")):
    for key in ("肩", "腕", "ひじ", "手首"):
        pairs.append((key + side, sign))
        pairs.append((prefix + key, sign))
write_back.pose_t(arm, pairs)
write_back.bake_armature(mesh)
print("WING baked", span(wing))

# Faces that stick out sideways after the bake.
print("--- wide baked faces ---")
wide = []
for poly in mesh.data.polygons:
    xs = [mesh.data.vertices[i].co.x for i in poly.vertices]
    zs = [mesh.data.vertices[i].co.z for i in poly.vertices]
    if max(abs(x) for x in xs) > 3.2 and min(zs) > 8:
        mat = mesh.data.materials[poly.material_index].name
        wide.append((max(xs) - min(xs), mat, min(xs), max(xs), min(zs), max(zs)))
wide.sort(reverse=True)
mats = {}
for width, mat, x0, x1, z0, z1 in wide:
    mats[mat] = mats.get(mat, 0) + 1
print("wide mats", mats)
for row in wide[:12]:
    print("WIDE", row)

# Shoe vs ankle after bake.
for side, bone in (("L", "足首D.L"), ("R", "足首D.R")):
    ids = []
    for vi in write_back.material_verts(mesh, {"鞋"}):
        names = write_back.weight_names(mesh, mesh.data.vertices[vi])
        if any(n.endswith("." + side) for n in names):
            ids.append(vi)
    ankle = arm.matrix_world @ arm.data.bones[bone].head_local
    acc = Vector((0, 0, 0))
    for i in ids:
        acc += mesh.matrix_world @ mesh.data.vertices[i].co
    center = acc / max(len(ids), 1)
    print(f"SHOE {side} n={len(ids)} center={tuple(round(c, 2) for c in center)} ankle={tuple(round(c, 2) for c in ankle)} delta={tuple(round(c, 2) for c in (center - ankle))}")
