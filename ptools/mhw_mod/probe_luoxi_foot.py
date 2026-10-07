"""Which bones hold Luoxi's foot, and how far the mesh sits from each joint."""
import os
import sys
from collections import defaultdict

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

ROOT = next(
    os.path.join(r"C:\baidunetdiskdownload", name)
    for name in os.listdir(r"C:\baidunetdiskdownload")
    if name.startswith("[MHWI]") and os.path.isdir(os.path.join(r"C:\baidunetdiskdownload", name))
)
PATH = os.path.join(ROOT, r"Sakura\nativePC\pl\f_equip\pl070_0000\leg\mod\f_leg070_0000.mod3")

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
mesh = max((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: len(o.data.vertices))
arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
stats = defaultdict(lambda: [0, Vector((9, 9, 9)), Vector((-9, -9, -9)), Vector()])
for vert in mesh.data.vertices:
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = mesh.vertex_groups[g.group].name
    slot = stats[best]
    slot[0] += 1
    slot[3] += vert.co
    for i in range(3):
        slot[1][i] = min(slot[1][i], vert.co[i])
        slot[2][i] = max(slot[2][i], vert.co[i])
for name, (n, lo, hi, acc) in sorted(stats.items(), key=lambda item: -item[1][0]):
    if n < 8:
        continue
    center = acc / n
    bone = arm.data.bones.get(name)
    head = bone.head_local if bone else None
    delta = (center - head) if head is not None else None
    print(
        f"{name} n={n} center {tuple(round(c, 3) for c in center)} "
        f"z {lo.z:.3f}..{hi.z:.3f} "
        + (f"delta {tuple(round(c, 3) for c in delta)}" if delta else "no bone")
    )
