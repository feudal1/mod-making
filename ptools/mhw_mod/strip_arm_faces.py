"""Stop the arm-armor mesh stretching between bones. That stretch is the mirror sheet."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC"
FILES = [
    r"pl\f_equip\pl038_0020\arm\mod\f_arm038_0020.mod3",
    r"pl\f_equip\pl001_0000\arm\mod\f_arm001_0000.mod3",
]


def log(msg):
    print(msg, flush=True)


def bind_one_bone(rel):
    path = os.path.join(GAME, rel)
    if not os.path.isfile(path):
        log("missing " + rel)
        return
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
    col = None
    for obj in created:
        for item in obj.users_collection:
            if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                col = item
    if col is None or not meshes or arm is None:
        log("skip " + rel)
        return
    bone_name = "MhBone_013" if "MhBone_013" in arm.data.bones else arm.data.bones[0].name
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = (0.0, 0.0, 0.0)
        mesh.vertex_groups.clear()
        vg = mesh.vertex_groups.new(name=bone_name)
        vg.add(list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        log(f"{mesh.name} bound {len(mesh.data.vertices)} verts to {bone_name}")
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    result = bpy.ops.mhw_mod3.export_mhw_mod3(
        filepath=path,
        autoSolveRepeatedUVs=False,
        preserveSharpEdges=False,
        useBlenderMaterialName=True,
        invisibleMantlesModFix=False,
        exportAllLODs=False,
        selectedOnly=False,
        visibleOnly=False,
    )
    log(f"{rel} {set(result)} {os.path.getsize(path)}")


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for rel in FILES:
        bind_one_bone(rel)


if __name__ == "__main__":
    main()
