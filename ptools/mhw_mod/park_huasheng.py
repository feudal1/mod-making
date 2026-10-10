# -*- coding: utf-8 -*-
"""花盛百杏：把原版头盔/手甲/腰甲/腿甲收成一个点。

身体换成整套新模型后，原版铠甲零件必须收掉，否则照常露在外面。
每个空壳网格：所有顶点收到自己那根骨头的头上，只留一个顶点组、权重 1；
面和 UV 原样保留（没有 UVMap 导出算切线会中止）。

  blender --background --factory-startup --python park_huasheng.py
"""
import os
import shutil
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

VANILLA = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip"
OUT = r"C:\modemake\mhw_huasheng\run_20261009\mod\nativePC\pl\f_equip"
GAME = r"G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
FOLDERS = (
    ("pl038_0020", "038_0020"),
    ("pl001_0000", "001_0000"),
)
PARTS = ("helm", "arm", "wst", "leg")


def log(msg):
    print(msg, flush=True)


def park_bone(arm, part):
    if part == "helm" and "MhBone_004" in arm.data.bones:
        return "MhBone_004"
    if "MhBone_013" in arm.data.bones:
        return "MhBone_013"
    if "MhBone_002" in arm.data.bones:
        return "MhBone_002"
    return arm.data.bones[0].name


def export_try(col, filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    for auto_uv, sharp in ((True, True), (False, True), (False, False)):
        if os.path.isfile(filepath):
            os.remove(filepath)
        result = bpy.ops.mhw_mod3.export_mhw_mod3(
            filepath=filepath,
            autoSolveRepeatedUVs=auto_uv,
            preserveSharpEdges=sharp,
            useBlenderMaterialName=True,
            invisibleMantlesModFix=False,
            exportAllLODs=False,
            selectedOnly=False,
            visibleOnly=False,
        )
        size = os.path.getsize(filepath) if os.path.isfile(filepath) else 0
        log(f"  export autoUV={auto_uv} sharp={sharp} {set(result)} size={size}")
        if "FINISHED" in result and size > 0:
            return True
    return False


def park(folder, suffix, part):
    filename = f"f_{part}{suffix}.mod3"
    src = os.path.join(VANILLA, folder, part, "mod", filename)
    if not os.path.isfile(src):
        log("missing " + src)
        return
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(src) + os.sep,
        files=[{"name": os.path.basename(src)}],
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
    bone_name = park_bone(arm, part)
    point = arm.data.bones[bone_name].head_local.copy()
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = point
        mesh.vertex_groups.clear()
        mesh.vertex_groups.new(name=bone_name).add(
            list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        log(f"{filename} {mesh.name} {len(mesh.data.vertices)} -> {bone_name}")
    if not export_try(col, src):
        raise SystemExit("export failed " + filename)
    for dest_root in (OUT, GAME):
        dest = os.path.join(dest_root, folder, part, "mod", filename)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)
        log("installed " + dest)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, suffix in FOLDERS:
        for part in PARTS:
            park(folder, suffix, part)
    log("done")


if __name__ == "__main__":
    main()
