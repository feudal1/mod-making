"""Confirm whether the arm armor still has faces."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl038_0020\arm\mod\f_arm038_0020.mod3"
bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
before = set(bpy.data.objects)
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(PATH) + os.sep,
    files=[{"name": os.path.basename(PATH)}],
    clearScene=True,
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=True,
)
for mesh in [o for o in bpy.data.objects if o not in before and o.type == "MESH"]:
    names = sorted({mesh.vertex_groups[g.group].name for v in mesh.data.vertices for g in v.groups})
    print(mesh.name, "faces", len(mesh.data.polygons), "groups", names)
