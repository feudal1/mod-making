"""Find faces that balloon when the hunter sits.

Sitting folds the thighs. Faces whose vertices sit on different bones
stretch into the mirror sheets the user sees only in that pose.
"""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
PARTS = [
    ("pl038_0020", "body", "f_body038_0020.mod3"),
    ("pl038_0020", "helm", "f_helm038_0020.mod3"),
    ("pl038_0020", "arm", "f_arm038_0020.mod3"),
    ("pl038_0020", "wst", "f_wst038_0020.mod3"),
    ("pl038_0020", "leg", "f_leg038_0020.mod3"),
]


def log(msg):
    print(msg, flush=True)


def import_mod3(path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(path) + os.sep,
        files=[{"name": os.path.basename(path)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=True,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next((o for o in created if o.type == "ARMATURE"), None)
    return meshes, arm


def dominant_map(mesh):
    names = {}
    for vert in mesh.data.vertices:
        best = None
        weight = 0.0
        bones = []
        for g in vert.groups:
            if g.weight > 0.05:
                bones.append(mesh.vertex_groups[g.group].name)
            if g.weight > weight:
                weight = g.weight
                best = g.group
        names[vert.index] = (
            mesh.vertex_groups[best].name if best is not None else "none",
            tuple(sorted(set(bones))),
        )
    return names


def mesh_report(mesh, arm):
    groups = {}
    for vert in mesh.data.vertices:
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = g.group
        name = mesh.vertex_groups[best].name if best is not None else "none"
        groups.setdefault(name, []).append(vert.co.copy())
    log(f"  mesh {mesh.name} verts {len(mesh.data.vertices)} faces {len(mesh.data.polygons)} groups {len(groups)}")
    rows = []
    for name, pts in groups.items():
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        rows.append((len(pts), name, hi - lo, lo, hi))
    rows.sort(reverse=True)
    for n, name, size, lo, hi in rows[:8]:
        head = None
        if arm and name in arm.data.bones:
            head = tuple(round(c, 3) for c in arm.data.bones[name].head_local)
        log(
            f"    {name} n {n} size {tuple(round(c, 3) for c in size)} "
            f"lo {tuple(round(c, 3) for c in lo)} hi {tuple(round(c, 3) for c in hi)} bone {head}"
        )


def sit_balloons(mesh, arm):
    """Rotate both thighs forward, the way a sit folds the lap, and rank faces by area."""
    if arm is None or not mesh.data.polygons:
        return
    dom = dominant_map(mesh)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for name in ("MhBone_014", "MhBone_018"):
        pb = arm.pose.bones.get(name)
        if pb is None:
            continue
        pb.rotation_mode = "XYZ"
        pb.rotation_euler.x -= 1.4
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(deps)
    shaped = ev.to_mesh()
    scored = []
    for poly in shaped.polygons:
        area = poly.area
        if area < 0.002:
            continue
        bones = []
        for vi in poly.vertices:
            bones.append(dom[vi][0])
        key = tuple(sorted(set(bones)))
        center = Vector((0.0, 0.0, 0.0))
        for vi in poly.vertices:
            center += shaped.vertices[vi].co
        center /= len(poly.vertices)
        scored.append((area, key, tuple(round(c, 3) for c in center), len(poly.vertices)))
    ev.to_mesh_clear()
    bpy.ops.pose.transforms_clear()
    bpy.ops.object.mode_set(mode="OBJECT")
    scored.sort(reverse=True)
    buckets = {}
    for area, key, center, n in scored:
        buckets.setdefault(key, [0.0, 0, center])
        buckets[key][0] += area
        buckets[key][1] += 1
    rows = sorted(((v[0], k, v[1], v[2]) for k, v in buckets.items()), reverse=True)
    log(f"  sit faces area>0.002: {len(scored)} bone-pairs {len(rows)}")
    for area, key, count, center in rows[:12]:
        log(f"    area {area:.4f} faces {count} bones {key} sample {center}")


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, part, filename in PARTS:
        path = os.path.join(GAME, folder, part, "mod", filename)
        log(f"== {part} exists {os.path.isfile(path)} size {os.path.getsize(path) if os.path.isfile(path) else 0}")
        if not os.path.isfile(path):
            continue
        meshes, arm = import_mod3(path)
        for mesh in meshes:
            mesh_report(mesh, arm)
        body = max(meshes, key=lambda o: len(o.data.polygons)) if meshes else None
        if part == "body" and body is not None:
            sit_balloons(body, arm)


if __name__ == "__main__":
    main()
