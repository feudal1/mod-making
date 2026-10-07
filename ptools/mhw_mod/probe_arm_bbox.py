"""Where do arm-weighted vertices actually sit in the exported body?"""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

MOD3 = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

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

names = [f"MhBone_{i:03d}" for i in (5, 6, 7, 8, 9, 10, 11, 12, 80, 81, 82, 83)]
for name in names:
    vg = mesh.vertex_groups.get(name)
    bone = arm.data.bones.get(name)
    if vg is None or bone is None:
        print(name, "missing")
        continue
    lo = Vector((9, 9, 9))
    hi = Vector((-9, -9, -9))
    n = 0
    far = 0
    for vert in mesh.data.vertices:
        w = 0.0
        for g in vert.groups:
            if g.group == vg.index:
                w = g.weight
                break
        if w < 0.5:
            continue
        n += 1
        lo.x = min(lo.x, vert.co.x)
        lo.y = min(lo.y, vert.co.y)
        lo.z = min(lo.z, vert.co.z)
        hi.x = max(hi.x, vert.co.x)
        hi.y = max(hi.y, vert.co.y)
        hi.z = max(hi.z, vert.co.z)
        if (vert.co - bone.head_local).length > 0.25:
            far += 1
    if n == 0:
        print(f"{name} n=0 bone {tuple(round(c, 3) for c in bone.head_local)}")
        continue
    print(
        f"{name} n={n} far={far} "
        f"bbox {tuple(round(c, 3) for c in lo)}..{tuple(round(c, 3) for c in hi)} "
        f"bone {tuple(round(c, 3) for c in bone.head_local)}"
    )
