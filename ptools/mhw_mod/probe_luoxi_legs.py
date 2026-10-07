"""Compare Luoxi body/leg bones with vanilla and the Agent export."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

ROOT = next(
    os.path.join(r"C:\baidunetdiskdownload", name)
    for name in os.listdir(r"C:\baidunetdiskdownload")
    if name.startswith("[MHWI]") and os.path.isdir(os.path.join(r"C:\baidunetdiskdownload", name))
)
FILES = {
    "luoxi_body": os.path.join(ROOT, r"Sakura\nativePC\pl\f_equip\pl070_0000\body\mod\f_body070_0000.mod3"),
    "luoxi_leg": os.path.join(ROOT, r"Sakura\nativePC\pl\f_equip\pl070_0000\leg\mod\f_leg070_0000.mod3"),
    "vanilla_body": r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3",
    "agent_body": r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3",
}
BONES = ["MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"]

bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False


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
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next((o for o in created if o.type == "ARMATURE"), None)
    mesh = max(meshes, key=lambda o: len(o.data.vertices)) if meshes else None
    return mesh, arm


for label, path in FILES.items():
    mesh, arm = load(path)
    print("==", label, "verts", len(mesh.data.vertices) if mesh else 0, "bones", len(arm.data.bones) if arm else 0)
    if arm is None:
        continue
    for name in BONES:
        bone = arm.data.bones.get(name)
        if bone is None:
            print(" ", name, "missing")
            continue
        vg = mesh.vertex_groups.get(name) if mesh else None
        acc = Vector()
        n = 0
        if vg is not None:
            for vert in mesh.data.vertices:
                w = 0.0
                for g in vert.groups:
                    if g.group == vg.index:
                        w = g.weight
                        break
                if w >= 0.5:
                    acc += vert.co
                    n += 1
        center = acc / n if n else None
        print(
            f"  {name} n={n} head {tuple(round(c, 3) for c in bone.head_local)}"
            + (f" mesh {tuple(round(c, 3) for c in center)}" if center else "")
        )
