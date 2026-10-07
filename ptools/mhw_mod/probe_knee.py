"""Compare leg bone chain to vanilla, and see if the mesh knee is already bent."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

CUR = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"
VAN = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"
NAMES = ("MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017")


def log(msg):
    print(msg, flush=True)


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
    mesh = max((o for o in created if o.type == "MESH"), key=lambda o: len(o.data.vertices), default=None)
    arm = next(o for o in created if o.type == "ARMATURE")
    return mesh, arm


def dump_arm(tag, arm):
    log("== " + tag)
    for name in NAMES:
        bone = arm.data.bones[name]
        head = bone.head_local
        axis = bone.y_axis
        log(
            f"{name} head {tuple(round(c, 3) for c in head)} "
            f"y_axis {tuple(round(c, 3) for c in axis)} roll_parent {bone.parent.name if bone.parent else '-'}"
        )
    hip = arm.data.bones["MhBone_014"].head_local
    knee = arm.data.bones["MhBone_015"].head_local
    ankle = arm.data.bones["MhBone_016"].head_local
    toe = arm.data.bones["MhBone_017"].head_local
    thigh = knee - hip
    shin = ankle - knee
    log(f"thigh len {thigh.length:.3f} dir {tuple(round(c, 3) for c in thigh.normalized())}")
    log(f"shin len {shin.length:.3f} dir {tuple(round(c, 3) for c in shin.normalized())}")
    log(f"knee angle {thigh.angle(shin, 0):.3f} rad  toe {tuple(round(c, 3) for c in toe)}")


def mesh_slices(mesh):
    # Right leg only, away from the skirt's wide panels.
    buckets = {}
    for vert in mesh.data.vertices:
        if not (0.04 < vert.co.x < 0.16):
            continue
        key = round(vert.co.z / 0.05)
        buckets.setdefault(key, []).append(vert.co)
    log("== mesh x 0.04..0.16")
    for key in sorted(buckets, reverse=True):
        pts = buckets[key]
        if len(pts) < 8:
            continue
        acc = sum(pts, Vector()) / len(pts)
        log(f"z {key * 0.05:.2f} n {len(pts):4d} center {tuple(round(c, 3) for c in acc)}")


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    mesh, arm = load(CUR)
    dump_arm("current", arm)
    mesh_slices(mesh)
    _, van = load(VAN)
    dump_arm("vanilla", van)


if __name__ == "__main__":
    main()
