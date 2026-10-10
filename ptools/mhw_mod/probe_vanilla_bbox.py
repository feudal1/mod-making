# -*- coding: utf-8 -*-
"""诊断：原版猎人身体网格的包围盒（用来定身高与落地高度）。"""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\code\code\my_python\ptools\mhw_mod")
import write_back as wb  # noqa: E402

VANILLA = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip\pl038_0020"


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    created = wb.import_mod3(os.path.join(VANILLA, "body", "mod", "f_body038_0020.mod3"), clear=True)
    arm = next(o for o in created if o.type == "ARMATURE")
    meshes = [o for o in created if o.type == "MESH"]
    print("meshes " + ", ".join(f"{o.name}:{len(o.data.vertices)}" for o in meshes), flush=True)
    for axis, tag in ((0, "x"), (1, "y"), (2, "z")):
        lo = min((arm.matrix_world @ v.co)[axis] for o in meshes for v in o.data.vertices)
        hi = max((arm.matrix_world @ v.co)[axis] for o in meshes for v in o.data.vertices)
        print(f"vanilla body {tag} {lo:.4f} .. {hi:.4f}", flush=True)
    for bone in ("MhBone_000", "MhBone_013", "MhBone_004", "MhBone_017"):
        b = arm.data.bones.get(bone)
        if b:
            print(f"{bone} head {tuple(round(v, 4) for v in b.head_local)}", flush=True)


if __name__ == "__main__":
    main()
