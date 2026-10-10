# -*- coding: utf-8 -*-
"""诊断：FBX 导入后的实际顶点组名 / 骨名，以及映射命中情况。"""
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

FBX = r"E:\edge下载\花盛百杏_by_mseryu_d74385531ed7cbea01067c787d6ecb91\CH10027_01_Rigged.fbx"


def main():
    bpy.ops.import_scene.fbx(filepath=FBX)
    for name in ("Body", "Face", "Rose", "Arti10027"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            print(f"{name}: MISSING", flush=True)
            continue
        groups = [g.name for g in ob.vertex_groups]
        print(f"== {name} vgroups {len(groups)}", flush=True)
        if name != "Body":
            print("   " + " | ".join(groups), flush=True)
        coords = [ob.matrix_world @ v.co for v in ob.data.vertices]
        for axis in (0, 1, 2):
            vals = [c[axis] for c in coords]
            print(f"   world axis{axis} {min(vals):.3f} .. {max(vals):.3f}", flush=True)
    for rig_name, bone_name in (("Body_Rig", "Bip001_Head"),
                                ("Face_Rig", "Bip001_Head"),
                                ("Rose_Rig", "Bone_Rose_00"),
                                ("Arti10027_Rig", "Bone_Weapon_00")):
        arm = bpy.data.objects.get(rig_name)
        if not arm:
            print(f"{rig_name}: MISSING", flush=True)
            continue
        b = arm.data.bones.get(bone_name)
        if b is None:
            print(f"{rig_name}.{bone_name}: no such bone", flush=True)
            continue
        w = arm.matrix_world @ b.head_local
        print(f"{rig_name}.{bone_name} world {w[0]:.4f} {w[1]:.4f} {w[2]:.4f}", flush=True)
    arm = bpy.data.objects.get("Body_Rig")
    if arm:
        for bone in ("Bip001_Pelvis", "Bip001_Head", "Bip001_Spine"):
            b = arm.data.bones.get(bone)
            if b:
                w = arm.matrix_world @ b.head_local
                print(f"bone {bone} world {w[0]:.3f} {w[1]:.3f} {w[2]:.3f}", flush=True)
    for arm in (o for o in bpy.data.objects if o.type == "ARMATURE"):
        print(f"== armature {arm.name} ({len(arm.data.bones)})", flush=True)


if __name__ == "__main__":
    main()
