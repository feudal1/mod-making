"""Park helm, waist and leg armor on one bone.

Those meshes were scaled to the origin but still weighted across the
skirt and leg bones. Sitting rotates those bones, and the faces stretch
from the origin into mirror sheets. One bone and one point stays a point.
"""
import os
import shutil
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
RUN = r"C:\modemake\mhw_fengjin\run_20261007\mod\nativePC\pl\f_equip"
PARTS = ("helm", "wst", "leg")
FOLDERS = (
    ("pl038_0020", "038"),
    ("pl001_0000", "001"),
)
def park_bone(arm, part):
    if part == "helm" and "MhBone_004" in arm.data.bones:
        return "MhBone_004"
    if "MhBone_013" in arm.data.bones:
        return "MhBone_013"
    if "MhBone_002" in arm.data.bones:
        return "MhBone_002"
    return arm.data.bones[0].name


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
    ok = "FINISHED" in set(result)
    log(f"export {os.path.basename(path)} {set(result)} {os.path.getsize(path) if ok else 0}")
    return ok


def park(folder, code, part):
    filename = f"f_{part}{code}_0000.mod3" if code == "001" else f"f_{part}{code}_0020.mod3"
    path = os.path.join(GAME, folder, part, "mod", filename)
    if not os.path.isfile(path):
        log("missing " + path)
        return
    meshes, arm, col = import_mod3(path)
    bone_name = park_bone(arm, part)
    point = arm.data.bones[bone_name].head_local.copy()
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = point
        mesh.vertex_groups.clear()
        mesh.vertex_groups.new(name=bone_name).add(list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        log(f"{filename} {mesh.name} {len(mesh.data.vertices)} -> {bone_name} {tuple(round(c, 3) for c in point)}")
    if not export_mod3(col, path):
        raise SystemExit("export failed " + filename)
    run_path = os.path.join(RUN, folder, part, "mod", filename)
    if os.path.isdir(os.path.dirname(run_path)):
        shutil.copy2(path, run_path)
        log("copied " + run_path)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, code in FOLDERS:
        for part in PARTS:
            park(folder, code, part)


if __name__ == "__main__":
    main()
