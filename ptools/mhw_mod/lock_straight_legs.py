"""Bind calf and foot to the thigh so the standing pose cannot fold the knee."""
import os
import shutil
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

RUN = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
BODIES = (
    ("pl038_0020", "f_body038_0020.mod3"),
    ("pl001_0000", "f_body001_0000.mod3"),
)
PAIRS = (
    ("MhBone_015", "MhBone_014"),
    ("MhBone_016", "MhBone_014"),
    ("MhBone_017", "MhBone_014"),
    ("MhBone_019", "MhBone_018"),
    ("MhBone_020", "MhBone_018"),
    ("MhBone_021", "MhBone_018"),
)


def log(msg):
    print(msg, flush=True)


def lock(mesh):
    for src_name, dst_name in PAIRS:
        src = mesh.vertex_groups.get(src_name)
        if src is None:
            continue
        ids = []
        for vert in mesh.data.vertices:
            best = None
            weight = 0.0
            for g in vert.groups:
                if g.weight > weight:
                    weight = g.weight
                    best = g.group
            if best == src.index:
                ids.append(vert.index)
        if not ids:
            continue
        for vert_index in ids:
            for group in list(mesh.data.vertices[vert_index].groups):
                mesh.vertex_groups[group.group].remove([vert_index])
        dst = mesh.vertex_groups.get(dst_name) or mesh.vertex_groups.new(name=dst_name)
        dst.add(ids, 1.0, "REPLACE")
        log(f"lock {src_name} -> {dst_name} {len(ids)}")


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for folder, filename in BODIES:
        path = os.path.join(RUN, folder, "body", "mod", filename)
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
        col = None
        for obj in created:
            for item in obj.users_collection:
                if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                    col = item
        lock(mesh)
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
        shutil.copy2(path, game)
        log("installed " + game)


if __name__ == "__main__":
    main()
