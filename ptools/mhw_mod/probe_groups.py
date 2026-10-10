# -*- coding: utf-8 -*-
"""诊断：导出后各顶点组的顶点数与 Z 范围，找出掉到脚下的那批。"""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\code\code\my_python\ptools\mhw_mod")
import write_back as wb  # noqa: E402

MOD3 = r"C:\modemake\mhw_huasheng\run_20261009\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(MOD3) + os.sep,
        files=[{"name": os.path.basename(MOD3)}],
        clearScene=True,
        loadMaterials=False, loadMrl3Data=False, loadPhysics=False, importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next(o for o in created if o.type == "ARMATURE")
    print("bones: " + " ".join(sorted(b.name for b in arm.data.bones)), flush=True)

    for mesh in meshes:
        print(f"-- {mesh.name} verts {len(mesh.data.vertices)}", flush=True)
    names = {}
    span = {}
    for mesh in meshes:
        names.update({g.index: g.name for g in mesh.vertex_groups})
    for mesh in meshes:
        mw = mesh.matrix_world
        for v in mesh.data.vertices:
            best, w = None, 0.0
            for g in v.groups:
                if g.weight > w:
                    w, best = g.weight, g.group
            n = names.get(best, "?")
            z = (mw @ v.co).z
            lo, hi, c = span.get(n, (9e9, -9e9, 0))
            span[n] = (min(lo, z), max(hi, z), c + 1)
    allz = [lo for lo, hi, c in span.values()] + [hi for lo, hi, c in span.values()]
    print(f"ALL meshes z {min(allz):.3f} .. {max(allz):.3f}", flush=True)
    for n in sorted(span, key=lambda k: span[k][0]):
        lo, hi, c = span[n]
        print(f"  {n:12s} n={c:6d} z {lo:7.3f} .. {hi:7.3f}", flush=True)


if __name__ == "__main__":
    main()
