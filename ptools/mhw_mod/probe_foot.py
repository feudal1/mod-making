"""Foot bone vs boot mesh, and where the arm-armor verts actually sit."""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

BODY = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020\body\mod\f_body038_0020.mod3"
ARM = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl038_0020\arm\mod\f_arm038_0020.mod3"


def log(msg):
    print(msg, flush=True)


def import_mod3(path):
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
    mesh = max((o for o in created if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    arm = next(o for o in created if o.type == "ARMATURE")
    return mesh, arm


def bbox(verts):
    if not verts:
        return None
    lo = Vector((min(v.x for v in verts), min(v.y for v in verts), min(v.z for v in verts)))
    hi = Vector((max(v.x for v in verts), max(v.y for v in verts), max(v.z for v in verts)))
    return lo, hi


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    mesh, arm = import_mod3(BODY)
    names = (
        "MhBone_013", "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017",
        "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021",
    )
    for name in names:
        bone = arm.data.bones[name]
        log(f"{name} head {tuple(round(c, 3) for c in bone.head_local)} tail {tuple(round(c, 3) for c in bone.tail_local)}")
    for ankle, toe in (("MhBone_016", "MhBone_017"), ("MhBone_020", "MhBone_021")):
        vg = mesh.vertex_groups.get(ankle)
        pts = []
        if vg is not None:
            for vert in mesh.data.vertices:
                weight = 0.0
                for g in vert.groups:
                    if g.group == vg.index and g.weight > weight:
                        weight = g.weight
                if weight >= 0.5:
                    pts.append(vert.co)
        lo, hi = bbox(pts)
        front = min(pts, key=lambda v: v.y)
        sole = min(pts, key=lambda v: v.z)
        log(
            f"{ankle} n {len(pts)} bbox {tuple(round(c, 3) for c in lo)} .. {tuple(round(c, 3) for c in hi)} "
            f"front {tuple(round(c, 3) for c in front)} sole {tuple(round(c, 3) for c in sole)}"
        )
        bone = arm.data.bones[toe].head_local
        log(f"  {toe} minus front {(bone - front).x:.3f} {(bone - front).y:.3f} {(bone - front).z:.3f}")

    mesh, arm = import_mod3(ARM)
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        vs = [v.co for v in obj.data.vertices]
        if not vs:
            continue
        lo, hi = bbox(vs)
        uvs = [u.name for u in obj.data.uv_layers]
        log(f"arm {obj.name} bbox {tuple(round(c, 3) for c in lo)} .. {tuple(round(c, 3) for c in hi)} uv {uvs}")


if __name__ == "__main__":
    main()
