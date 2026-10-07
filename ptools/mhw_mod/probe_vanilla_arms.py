"""Vanilla hunter arm: where the mesh hangs relative to the bones."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
before = set(bpy.data.objects)
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(MOD3) + os.sep,
    files=[{"name": os.path.basename(MOD3)}],
    clearScene=True,
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")

for name in ("MhBone_005", "MhBone_006", "MhBone_007", "MhBone_008", "MhBone_009", "MhBone_010", "MhBone_011", "MhBone_012"):
    bone = arm.data.bones[name]
    y = (bone.matrix_local.to_3x3() @ Vector((0, 1, 0))).normalized()
    vg = mesh.vertex_groups.get(name)
    lo = Vector((9, 9, 9))
    hi = Vector((-9, -9, -9))
    acc = Vector((0, 0, 0))
    n = 0
    if vg is not None:
        for vert in mesh.data.vertices:
            w = 0.0
            for g in vert.groups:
                if g.group == vg.index:
                    w = g.weight
                    break
            if w < 0.5:
                continue
            n += 1
            acc += vert.co
            for i in range(3):
                lo[i] = min(lo[i], vert.co[i])
                hi[i] = max(hi[i], vert.co[i])
    center = acc / n if n else Vector()
    print(
        f"{name} n={n} y={tuple(round(c, 2) for c in y)} "
        f"head {tuple(round(c, 3) for c in bone.head_local)} "
        f"tail {tuple(round(c, 3) for c in bone.tail_local)} "
        f"center {tuple(round(c, 3) for c in center)}"
    )
