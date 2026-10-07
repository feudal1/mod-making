"""Compare leg-bone rest rotations: our body, vanilla body, Luoxi leg."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

FILES = {
    "ours": r"C:\modemake\mhw_fengjin\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3",
    "vanilla": r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3",
    "luoxi": r"C:\baidunetdiskdownload\[MHWI] 洛茜（四合一）\Sakura\nativePC\pl\f_equip\pl070_0000\leg\mod\f_leg070_0000.mod3",
}
NAMES = ("MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017")


def load(path):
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
    arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    return arm


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    for tag, path in FILES.items():
        if not os.path.isfile(path):
            print("missing", tag, path, flush=True)
            continue
        arm = load(path)
        print("==", tag, flush=True)
        for name in NAMES:
            bone = arm.data.bones.get(name)
            if bone is None:
                print(name, "absent", flush=True)
                continue
            q = bone.matrix_local.to_quaternion()
            print(
                name,
                "q", tuple(round(c, 4) for c in q),
                "head", tuple(round(c, 3) for c in bone.head_local),
                flush=True,
            )


if __name__ == "__main__":
    main()
