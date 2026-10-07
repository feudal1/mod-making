"""Collapse the hunter face and hair meshes so only the body mod shows.

  blender --background --factory-startup --python hide_head.py
"""
import os
import shutil
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

VANILLA = r"C:\modemake\mhw_fengjin\run_20261006\vanilla"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC"

FILES = [
    r"pl\hair\hair105\mod\hair105.mod3",
    r"pl\f_face\face000\mod\f_face000.mod3",
    r"pl\f_face\face000\mod\f_face000_eyelens.mod3",
    r"pl\f_face\face002\mod\f_face002.mod3",
    r"pl\f_face\face002\mod\f_face002_eyelens.mod3",
    r"pl\f_face\face003\mod\f_face003.mod3",
    r"pl\f_face\face003\mod\f_face003_eyelens.mod3",
    r"pl\f_face\face004\mod\f_face004.mod3",
    r"pl\f_face\face004\mod\f_face004_eyelens.mod3",
    r"pl\f_face\face005\mod\f_face005.mod3",
    r"pl\f_face\face005\mod\f_face005_eyelens.mod3",
]


def log(msg):
    print(msg, flush=True)


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for block in (bpy.data.meshes, bpy.data.armatures, bpy.data.collections):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def collapse(rel):
    src = os.path.join(VANILLA, rel)
    if not os.path.isfile(src):
        log("missing " + rel)
        return
    clear_scene()
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(src) + os.sep,
        files=[{"name": os.path.basename(src)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    col = None
    for obj in created:
        for item in obj.users_collection:
            if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                col = item
    if col is None or not meshes:
        log("skip " + rel)
        return
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = (0.0, 0.0, 0.0)
    dest = os.path.join(GAME, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    result = bpy.ops.mhw_mod3.export_mhw_mod3(
        filepath=dest,
        autoSolveRepeatedUVs=False,
        preserveSharpEdges=False,
        useBlenderMaterialName=True,
        invisibleMantlesModFix=False,
        exportAllLODs=False,
        selectedOnly=False,
        visibleOnly=False,
    )
    log(f"{rel} {set(result)} {os.path.getsize(dest) if os.path.isfile(dest) else 0}")


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for rel in FILES:
        collapse(rel)
    log("head hidden")


if __name__ == "__main__":
    main()
