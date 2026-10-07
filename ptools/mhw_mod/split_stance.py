"""Split the installed Hyacine legs so the idle pose can stand them up."""
import os
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_back

sys.stdout.reconfigure(encoding="utf-8")

RUN = r"C:\modemake\mhw_fengjin\run_20261007\mod\nativePC\pl\f_equip"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
BODIES = (
    ("pl038_0020", "f_body038_0020.mod3"),
    ("pl001_0000", "f_body001_0000.mod3"),
)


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
        arm = next(o for o in created if o.type == "ARMATURE")
        col = None
        for obj in created:
            for item in obj.users_collection:
                if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                    col = item
        write_back.fit_leg_length(mesh, arm)
        write_back.split_leg_weights(mesh, arm)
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
        write_back.log(f"export {filename} {set(result)} {os.path.getsize(path)}")
        if "FINISHED" not in set(result):
            raise SystemExit("export failed " + filename)
        game = os.path.join(GAME, folder, "body", "mod", filename)
        shutil.copy2(path, game)
        write_back.log("installed " + game)


if __name__ == "__main__":
    main()
