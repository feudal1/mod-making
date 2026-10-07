"""Background probe: import leather body mod3 and the Hyacine PMX."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")


def enable(mod):
    try:
        bpy.ops.preferences.addon_enable(module=mod)
        print("enabled", mod)
    except Exception as exc:
        print("enable failed", mod, exc)


enable("mmd_tools")
enable("MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
print("console off", flush=True)

body = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl001_0000\body\mod\f_body001_0000.mod3"
bpy.ops.mhw_mod3.import_mhw_mod3(
    directory=os.path.dirname(body) + os.sep,
    files=[{"name": os.path.basename(body)}],
    clearScene=True,
    loadMaterials=False,
    loadMrl3Data=False,
    loadPhysics=False,
    importAllLODs=False,
)
print("--- after mod3 ---")
for obj in bpy.data.objects:
    if obj.type == "ARMATURE":
        bones = [b.name for b in obj.data.bones]
        print("ARM", obj.name, "bones", len(bones))
        print(" ", " ".join(bones[:40]))
    elif obj.type == "MESH":
        print("MESH", obj.name, "verts", len(obj.data.vertices))

root = r"C:\modemake"
pmx = None
for name in os.listdir(root):
    if name.endswith("d6edf925001c0ecc0fa8a021934b1683"):
        folder = os.path.join(root, name)
        for fn in os.listdir(folder):
            if fn.lower().endswith(".pmx") and "杖" not in fn:
                pmx = os.path.join(folder, fn)
print("PMX", pmx)
if pmx:
    before = set(bpy.data.objects)
    bpy.ops.mmd_tools.import_model(filepath=pmx, scale=1.0, types={"MESH", "ARMATURE"})
    print("--- after pmx ---")
    for obj in bpy.data.objects:
        if obj not in before and obj.type == "ARMATURE":
            bones = [b.name for b in obj.data.bones]
            print("PMX ARM", obj.name, "bones", len(bones))
            print(" ", " ".join(bones[:50]))
        elif obj not in before and obj.type == "MESH":
            vs = [obj.matrix_world @ v.co for v in obj.data.vertices]
            if not vs:
                continue
            zs = [v.z for v in vs]
            print("PMX MESH", obj.name, "verts", len(vs), "z", round(min(zs), 3), round(max(zs), 3))
