"""Tuck the toe bone into the boot, and park the arm-armor point inside the chest.

Vertex coordinates of the body are not moved. The tall boot shaft is rebound
from the ankle to the thigh and shin so it does not orbit the heel.
"""
import os
import shutil
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

RUN = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
BODIES = (
    ("pl038_0020", "f_body038_0020.mod3"),
    ("pl001_0000", "f_body001_0000.mod3"),
)
ARMS = (
    ("pl038_0020", "f_arm038_0020.mod3"),
    ("pl001_0000", "f_arm001_0000.mod3"),
)
# Inside the chest, off the skirt surface.
CHEST_POINT = Vector((0.0, 0.02, 0.28))


def log(msg):
    print(msg, flush=True)


def import_mod3(path, all_lods=False):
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
        importAllLODs=all_lods,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next(o for o in created if o.type == "ARMATURE")
    col = None
    for obj in created:
        for item in obj.users_collection:
            if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                col = item
    return meshes, arm, col


def export_mod3(col, path):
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
    log(f"export {os.path.basename(path)} {set(result)} {os.path.getsize(path)}")
    return "FINISHED" in set(result)


def group_weight(mesh, vert, vg):
    if vg is None:
        return 0.0
    for g in vert.groups:
        if g.group == vg.index:
            return g.weight
    return 0.0


def ensure_group(mesh, name):
    return mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)


def reweight(mesh, src_name, dst_name, indices):
    src = mesh.vertex_groups.get(src_name)
    if src is None or not indices:
        return 0
    dst = ensure_group(mesh, dst_name)
    src.remove(indices)
    dst.add(indices, 1.0, "REPLACE")
    return len(indices)


def fix_body(folder, filename):
    path = os.path.join(RUN, folder, "body", "mod", filename)
    meshes, arm, col = import_mod3(path)
    mesh = max(meshes, key=lambda item: len(item.data.vertices))
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    for thigh, shin, ankle, toe in sides:
        vg = mesh.vertex_groups.get(ankle)
        pts = [v for v in mesh.data.vertices if group_weight(mesh, v, vg) >= 0.5]
        if len(pts) < 10:
            log("skip " + ankle)
            continue
        sole = min(v.co.z for v in pts)
        knee_z = arm.data.bones[shin].head_local.z
        # Foot is the bottom of the boot. The shaft above the knee belongs to the thigh.
        foot_z = sole + 0.2
        to_thigh = [v.index for v in pts if v.co.z > knee_z]
        to_shin = [v.index for v in pts if foot_z < v.co.z <= knee_z]
        kept = [v for v in pts if v.co.z <= foot_z]
        log(f"{ankle} sole {sole:.3f} knee {knee_z:.3f} foot_z {foot_z:.3f} thigh {len(to_thigh)} shin {len(to_shin)} foot {len(kept)}")
        reweight(mesh, ankle, thigh, to_thigh)
        reweight(mesh, ankle, shin, to_shin)
        front = [v.co for v in kept if v.co.y < 0.0] or [v.co for v in kept]
        acc = sum(front, Vector()) / len(front)
        # Sit inside the toe, on the sole, not past the tip.
        tip = min(front, key=lambda p: p.y)
        target = Vector(((acc.x + tip.x) * 0.5, (acc.y + tip.y) * 0.5, sole))
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        toe_bone = arm.data.edit_bones[toe]
        toe_bone.use_connect = False
        toe_bone.head = target
        toe_bone.tail = target + Vector((0.0, 0.0, 0.05))
        bpy.ops.object.mode_set(mode="OBJECT")
        log(f"{toe} -> {tuple(round(c, 3) for c in target)}")
    if not export_mod3(col, path):
        raise SystemExit("body export failed " + filename)
    game = os.path.join(GAME, folder, "body", "mod", filename)
    os.makedirs(os.path.dirname(game), exist_ok=True)
    shutil.copy2(path, game)
    log("installed " + game)


def fix_arm(folder, filename):
    path = os.path.join(GAME, folder, "arm", "mod", filename)
    meshes, arm, col = import_mod3(path, all_lods=True)
    bone_name = "MhBone_002" if "MhBone_002" in arm.data.bones else arm.data.bones[0].name
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = CHEST_POINT
        mesh.vertex_groups.clear()
        mesh.vertex_groups.new(name=bone_name).add(list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        log(f"{filename} {mesh.name} parked {len(mesh.data.vertices)}")
    if not export_mod3(col, path):
        raise SystemExit("arm export failed " + filename)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, filename in BODIES:
        fix_body(folder, filename)
    for folder, filename in ARMS:
        fix_arm(folder, filename)


if __name__ == "__main__":
    main()
