"""Where the Hyacine leg mesh sits against the vanilla joints."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"C:\modemake\mhw_fengjin\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"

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
    importAllLODs=False,
)
created = [o for o in bpy.data.objects if o not in before]
mesh = max((o for o in created if o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in created if o.type == "ARMATURE")
for name in ("MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"):
    bone = arm.data.bones[name]
    print(name, "head", tuple(round(c, 3) for c in bone.head_local), "x", tuple(round(c, 3) for c in bone.x_axis), "y", tuple(round(c, 3) for c in bone.y_axis), "z", tuple(round(c, 3) for c in bone.z_axis), flush=True)

def dominant(vert):
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    return best

pts = [v.co for v in mesh.data.vertices if dominant(v) in {"MhBone_014", "MhBone_015", "MhBone_016"} and 0.02 < v.co.x < 0.22]
print("right leg n", len(pts), flush=True)
if pts:
    zs = sorted(p.z for p in pts)
    def at(frac):
        return zs[min(len(zs) - 1, int(frac * (len(zs) - 1)))]
    print("z min", round(zs[0], 3), "p25", round(at(0.25), 3), "p50", round(at(0.5), 3), "p75", round(at(0.75), 3), "max", round(zs[-1], 3), flush=True)
    for frac in (0.0, 0.35, 0.7, 1.0):
        z = at(frac)
        band = [p for p in pts if abs(p.z - z) < 0.04]
        if not band:
            continue
        acc = sum(band, Vector()) / len(band)
        print(f"frac {frac:.2f} z {z:.3f} n {len(band)} center {tuple(round(c, 3) for c in acc)}", flush=True)
