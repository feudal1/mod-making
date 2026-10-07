"""Pose the exported body like the in-game stance and see what flies off."""
import os
import sys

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
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
rest = [v.co.copy() for v in mesh.data.vertices]

def pose(pairs):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.transforms_clear()
    for name, x, y, z in pairs:
        pb = arm.pose.bones.get(name)
        if pb is None:
            print("missing", name)
            continue
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (x, y, z)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

def flyers(tag):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(deps)
    shaped = ev.to_mesh()
    bones = {}
    for vert, co0 in zip(mesh.data.vertices, rest):
        co = shaped.vertices[vert.index].co
        if (co - co0).length < 0.35:
            continue
        if abs(co.x) < 0.35 and abs(co.y) < 0.45 and co.z < 0.7:
            continue
        best = None
        w = 0.0
        for g in vert.groups:
            if g.weight > w:
                w = g.weight
                best = mesh.vertex_groups[g.group].name
        bones[best] = bones.get(best, 0) + 1
    ev.to_mesh_clear()
    ranked = sorted(bones.items(), key=lambda item: -item[1])[:12]
    print(tag, ranked)

# Arm raised behind the head, similar to the weapon pose.
pose([
    ("MhBone_009", -1.2, 0.4, 0.8),
    ("MhBone_010", -0.6, 0.0, 0.4),
    ("MhBone_005", 1.2, -0.4, -0.8),
    ("MhBone_006", 0.6, 0.0, -0.4),
])
flyers("arms")

pose([
    ("MhBone_014", 1.1, 0.0, 0.0),
    ("MhBone_015", -1.6, 0.0, 0.0),
    ("MhBone_018", 0.4, 0.0, 0.0),
    ("MhBone_019", -0.5, 0.0, 0.0),
])
flyers("legs")

# Where the shoe sits versus the ankle after the leg pose.
deps = bpy.context.evaluated_depsgraph_get()
ev = mesh.evaluated_get(deps)
shaped = ev.to_mesh()
for bone_name in ("MhBone_016", "MhBone_020", "MhBone_015", "MhBone_019"):
    vg = mesh.vertex_groups.get(bone_name)
    pb = arm.pose.bones[bone_name]
    acc = Vector((0, 0, 0))
    n = 0
    for vert in mesh.data.vertices:
        for g in vert.groups:
            if g.group == vg.index and g.weight > 0.5:
                acc += shaped.vertices[vert.index].co
                n += 1
                break
    center = acc / max(n, 1)
    print(bone_name, "n", n, "mesh", tuple(round(c, 3) for c in center), "bone", tuple(round(c, 3) for c in pb.head))
ev.to_mesh_clear()
