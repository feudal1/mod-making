"""Restore vanilla leg-bone lengths so the knee can lock straight.

The mesh is not moved. Calf and foot weights are split on the vanilla joints.
"""
import os
import shutil
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

RUN = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
VANILLA = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip"
BODIES = (
    ("pl038_0020", "f_body038_0020.mod3"),
    ("pl001_0000", "f_body001_0000.mod3"),
)
LEG = (
    "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017",
    "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021",
)
SIDES = (
    ("MhBone_014", "MhBone_015", "MhBone_016"),
    ("MhBone_018", "MhBone_019", "MhBone_020"),
)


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
        importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    mesh = max((o for o in created if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    arm = next(o for o in created if o.type == "ARMATURE")
    col = None
    for obj in created:
        for item in obj.users_collection:
            if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                col = item
    return mesh, arm, col


def vanilla_legs(path):
    _, arm, _ = import_mod3(path)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    snap = {}
    for name in LEG:
        bone = arm.data.edit_bones[name]
        snap[name] = (bone.head.copy(), bone.tail.copy(), bone.roll)
    bpy.ops.object.mode_set(mode="OBJECT")
    return snap


def dominant(mesh, vert):
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    return best


def rebind_leg(mesh, arm):
    joints = {}
    for thigh, shin, ankle in SIDES:
        joints[thigh] = arm.data.bones[shin].head_local.z
        joints[shin] = arm.data.bones[shin].head_local.z
        joints[ankle] = arm.data.bones[ankle].head_local.z
    moves = {name: [] for _, shin, ankle in SIDES for name in (_, shin, ankle)}
    # map current group -> destination group name
    plan = []
    for vert in mesh.data.vertices:
        name = dominant(mesh, vert)
        if name not in joints:
            continue
        side = next(s for s in SIDES if name in s)
        thigh, shin, ankle = side
        knee_z = joints[shin]
        ankle_z = joints[ankle]
        if vert.co.z <= ankle_z:
            target = ankle
        elif vert.co.z <= knee_z:
            target = shin
        else:
            target = thigh
        if target != name:
            plan.append((vert.index, name, target))
    buckets = {}
    for vi, src, dst in plan:
        buckets.setdefault((src, dst), []).append(vi)
    for (src, dst), ids in buckets.items():
        mesh.vertex_groups[src].remove(ids)
        group = mesh.vertex_groups.get(dst) or mesh.vertex_groups.new(name=dst)
        group.add(ids, 1.0, "REPLACE")
        log(f"rebind {src} -> {dst} {len(ids)}")


def restore(folder, filename):
    snap = vanilla_legs(os.path.join(VANILLA, folder, "body", "mod", filename))
    path = os.path.join(RUN, folder, "body", "mod", filename)
    mesh, arm, col = import_mod3(path)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (head, tail, roll) in snap.items():
        bone = arm.data.edit_bones[name]
        bone.use_connect = False
        before = bone.head.copy()
        bone.head = head
        bone.tail = tail
        bone.roll = roll
        log(f"{name} {tuple(round(c, 3) for c in before)} -> {tuple(round(c, 3) for c in head)}")
    bpy.ops.object.mode_set(mode="OBJECT")
    rebind_leg(mesh, arm)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    result = bpy.ops.mhw_mod3.export_mhw_mod3(
        filepath=path,
        autoSolveRepeatedUVs=True,
        preserveSharpEdges=True,
        useBlenderMaterialName=True,
        invisibleMantlesModFix=False,
        exportAllLODs=False,
        selectedOnly=False,
        visibleOnly=False,
    )
    log(f"export {filename} {set(result)} {os.path.getsize(path)}")
    if "FINISHED" not in set(result):
        raise SystemExit("export failed " + filename)
    game = os.path.join(GAME, folder, "body", "mod", filename)
    os.makedirs(os.path.dirname(game), exist_ok=True)
    shutil.copy2(path, game)
    log("installed " + game)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, filename in BODIES:
        restore(folder, filename)


if __name__ == "__main__":
    main()
