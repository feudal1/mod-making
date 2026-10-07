"""How many meshes each installed mod file actually contains, and how wide they are."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC"
FILES = [
    r"pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3",
    r"pl\f_equip\pl038_0020\helm\mod\f_helm038_0020.mod3",
    r"pl\f_equip\pl038_0020\arm\mod\f_arm038_0020.mod3",
    r"pl\f_equip\pl038_0020\wst\mod\f_wst038_0020.mod3",
    r"pl\f_equip\pl038_0020\leg\mod\f_leg038_0020.mod3",
    r"pl\hair\hair105\mod\hair105.mod3",
    r"pl\f_face\face000\mod\f_face000.mod3",
]

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False

for rel in FILES:
    path = os.path.join(GAME, rel)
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
    meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    print(rel, "meshes", len(meshes))
    for mesh in meshes:
        if len(mesh.data.vertices) == 0:
            print(" ", mesh.name, "empty")
            continue
        lo = Vector((9, 9, 9))
        hi = Vector((-9, -9, -9))
        for vert in mesh.data.vertices:
            for i in range(3):
                lo[i] = min(lo[i], vert.co[i])
                hi[i] = max(hi[i], vert.co[i])
        span = hi - lo
        print(
            f"  {mesh.name} verts={len(mesh.data.vertices)} "
            f"span={tuple(round(c, 3) for c in span)}"
        )
