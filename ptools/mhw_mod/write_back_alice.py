# -*- coding: utf-8 -*-
"""爱丽丝（Tripo FBX）写回女猎人身体。

源是单网格、单贴图、T 姿的自动骨架，骨名是 L_/R_ + Twist，不是 PMX 也不是 Bip001。
网格先转到女猎人朝向（脸朝 -Y，角色左侧在 -X），再按头到骨盆统一换算单位。
保留源短腿比例，整个人落地并让腿关节适配网格；不要单独拉长腿。

  blender --background --factory-startup --python write_back_alice.py
"""
import os
import shutil
import sys
from math import isfinite, radians

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\code\mod-making\ptools\mhw_mod")

import write_back as wb  # noqa: E402

FBX = r"E:\edge下载\爱丽丝_by_糕冷阿影_44ea811417404e925a5f23fa573e7f0a\tripo_convert_37cdfc31-e441-4790-8468-02f3321d4709.fbx"
VANILLA = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip"
OUT = os.environ.get("ALICE_OUT", r"C:\modemake\mhw_alice\run_20261027\mod\nativePC\pl\f_equip")
GAME = r"G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC\pl\f_equip"
LOGS = os.environ.get("ALICE_LOGS", r"C:\modemake\mhw_alice\logs")

# 手甲空壳点在胸口里面。头盔点在头骨上，腰甲和腿甲点在骨盆上。
ARM_POINT = Vector((0.0, 0.02, 0.28))
FOLDERS = (
    ("pl001_0000", "001_0000"),
    ("pl038_0020", "038_0020"),
)
PARTS = ("helm", "arm", "wst", "leg")


def log(msg):
    print(msg, flush=True)


def world_fix(co):
    """Tripo 世界：脸朝 +X，左侧 +Y。女猎人：脸朝 -Y，左侧 -X。"""
    return Vector((-co.y, -co.x, co.z))


def export_try(col, filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    for auto_uv, sharp in ((True, True), (False, True), (False, False)):
        if os.path.isfile(filepath):
            os.remove(filepath)
        result = bpy.ops.mhw_mod3.export_mhw_mod3(
            filepath=filepath,
            autoSolveRepeatedUVs=auto_uv,
            preserveSharpEdges=sharp,
            useBlenderMaterialName=True,
            invisibleMantlesModFix=False,
            exportAllLODs=False,
            selectedOnly=False,
            visibleOnly=False,
        )
        size = os.path.getsize(filepath) if os.path.isfile(filepath) else 0
        log(f"export {os.path.basename(filepath)} autoUV={auto_uv} sharp={sharp} "
            f"{set(result)} size={size}")
        if "FINISHED" in result and size > 0:
            return True
    return False


def map_name(name):
    side = "L" if name.startswith("L_") else ("R" if name.startswith("R_") else "")

    def pick(left, right):
        if side == "L":
            return left
        if side == "R":
            return right
        return None

    if "Toe" in name:
        return pick("MhBone_021", "MhBone_017")
    if name.endswith("Foot") or "Foot" in name:
        return pick("MhBone_020", "MhBone_016")
    if "Calf" in name:
        return pick("MhBone_019", "MhBone_015")
    if "Thigh" in name:
        return pick("MhBone_018", "MhBone_014")
    if "Hand" in name:
        return pick("MhBone_012", "MhBone_008")
    if "Forearm" in name:
        return pick("MhBone_011", "MhBone_007")
    if "Upperarm" in name or "Clavicle" in name:
        return pick("MhBone_010", "MhBone_006")
    if name == "Head" or name.startswith("Neck"):
        return "MhBone_004"
    if name == "Spine02":
        return "MhBone_002"
    if name == "Spine01":
        return "MhBone_001"
    if name in ("Waist", "Hip", "Pelvis", "Root"):
        return "MhBone_013"
    return None


def dominant_of(mesh):
    index_of = {g.index: g.name for g in mesh.vertex_groups}

    def dominant(vert):
        best, weight = None, 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight, best = g.weight, g.group
        return index_of.get(best)

    return dominant


def head_seeds(mesh):
    """Tripo 写在头和脖子上的点，后面整片跟头，不要再拆到胸口。"""
    dominant = dominant_of(mesh)
    seeds = set()
    for vert in mesh.data.vertices:
        name = dominant(vert) or ""
        if name in ("Head", "Neck") or name.startswith("Neck") or "Hair" in name:
            seeds.add(vert.index)
    log(f"head seeds {len(seeds)}")
    return seeds


def remap_groups(mesh, mhw):
    planned = []
    for vg in mesh.vertex_groups:
        dst = map_name(vg.name)
        if dst and dst in mhw.data.bones:
            planned.append((vg.name, dst))
        else:
            log("unmapped " + vg.name)
    for src, dst in planned:
        wb.transfer_group(mesh, src, dst)
    for vg in list(mesh.vertex_groups):
        if not vg.name.startswith("MhBone_") or vg.name not in mhw.data.bones:
            mesh.vertex_groups.remove(vg)
    orphans = [v.index for v in mesh.data.vertices if not v.groups]
    if orphans:
        wb.rigid_bind(mesh, orphans, "MhBone_013")
        log(f"orphans -> pelvis {len(orphans)}")


def rebind_arms(mesh, arm, protected=None):
    """只重绑袖子。离手臂轴远的点是肚子和头发，跟着大臂走就会被拉开。"""
    protected = set(protected or ())
    claimed = set()
    for upper, elbow, hand in (
        ("MhBone_006", "MhBone_007", "MhBone_008"),
        ("MhBone_010", "MhBone_011", "MhBone_012"),
    ):
        shoulder = arm.data.bones[upper].head_local
        wrist = arm.data.bones[hand].head_local
        axis = wrist - shoulder
        length = axis.length
        if length < 1e-4:
            continue
        direction = axis / length
        verts = []
        shoulder_verts = []
        for vert in mesh.data.vertices:
            if vert.index in protected or not (0.18 <= vert.co.z <= 0.58):
                continue
            along = (vert.co - shoulder).dot(direction)
            t = along / length
            if t < 0.10 or t > 1.45:
                continue
            dist = (vert.co - (shoulder + direction * along)).length
            # 企鹅袖是扁的，只收轴心会把袖子表面留在身上，摆臂拉成翅膀。
            if dist > 0.18:
                continue
            if vert.co.y > 0.16 and dist > 0.08:
                continue
            if t < 0.28:
                shoulder_verts.append(vert)
            else:
                verts.append(vert)
        if len(verts) < 20:
            raise RuntimeError(f"arm selection too small {upper} n={len(verts)}")
        claimed.update(v.index for v in verts)
        claimed.update(v.index for v in shoulder_verts)
        shoulder = arm.data.bones[upper].head_local
        wrist = arm.data.bones[hand].head_local
        elb = arm.data.bones[elbow].head_local
        axis = wrist - shoulder
        length = axis.length
        if length < 1e-4:
            continue
        direction = axis / length
        elbow_t = (elb - shoulder).dot(direction) / length
        along_before = {
            vert.index: (vert.co - shoulder).dot(direction)
            for vert in verts
        }
        far = max(along_before.values()) / length
        log(f"arm {upper} n={len(verts)} elbow_t={elbow_t:.2f} far={far:.2f}")
        # 只收肩线以外的袖子。肩线本身不动，腋下才不会裂开。
        short = 0.55
        anchor = 0.28 * length
        for vert in verts:
            along = along_before[vert.index]
            extra = along - anchor
            if extra > 0.0:
                vert.co = vert.co + direction * extra * (short - 1.0)
        log(f"arm short {upper} {short:.2f}")
        band = 0.08
        hand_t = max(elbow_t + band * 1.5, far - 0.10)
        elbow_hand_start = max(elbow_t + band, hand_t - 0.12)
        buckets = {upper: [], elbow: [], hand: [], "ue": [], "eh": []}
        for vert in verts:
            t = along_before[vert.index] / length
            if t < elbow_t - band:
                buckets[upper].append(vert.index)
            elif t < elbow_t + band:
                buckets["ue"].append(vert.index)
            elif t < elbow_hand_start:
                buckets[elbow].append(vert.index)
            elif t < hand_t:
                buckets["eh"].append(vert.index)
            else:
                buckets[hand].append(vert.index)
        for vert in verts:
            for group in list(vert.groups):
                mesh.vertex_groups[group.group].remove([vert.index])
        groups = {
            upper: mesh.vertex_groups.get(upper) or mesh.vertex_groups.new(name=upper),
            elbow: mesh.vertex_groups.get(elbow) or mesh.vertex_groups.new(name=elbow),
            hand: mesh.vertex_groups.get(hand) or mesh.vertex_groups.new(name=hand),
        }
        if buckets[upper]:
            groups[upper].add(buckets[upper], 1.0, "REPLACE")
        if buckets[elbow]:
            groups[elbow].add(buckets[elbow], 1.0, "REPLACE")
        if not buckets[hand]:
            raise RuntimeError(f"{hand} received no sleeve vertices")
        if buckets[hand]:
            groups[hand].add(buckets[hand], 1.0, "REPLACE")
        for vert_index in buckets["ue"]:
            t = (along_before[vert_index] / length - (elbow_t - band)) / (band * 2.0)
            t = min(1.0, max(0.0, t))
            groups[upper].add([vert_index], 1.0 - t, "REPLACE")
            groups[elbow].add([vert_index], t, "ADD")
        for vert_index in buckets["eh"]:
            t = (along_before[vert_index] / length - elbow_hand_start) / max(
                hand_t - elbow_hand_start, 1e-6)
            t = min(1.0, max(0.0, t))
            groups[elbow].add([vert_index], 1.0 - t, "REPLACE")
            groups[hand].add([vert_index], t, "ADD")
        log(f"arm skin {upper} upper {len(buckets[upper])} elbow {len(buckets[elbow])} "
            f"hand {len(buckets[hand])}")
        chest_group = mesh.vertex_groups.get("MhBone_002") or mesh.vertex_groups.new(name="MhBone_002")
        for vert in shoulder_verts:
            for group in list(vert.groups):
                mesh.vertex_groups[group.group].remove([vert.index])
            t = (vert.co - shoulder).dot(direction) / length
            w = min(1.0, max(0.0, (t - 0.10) / 0.18))
            chest_group.add([vert.index], 1.0 - w, "REPLACE")
            groups[upper].add([vert.index], w, "ADD")
        log(f"shoulder blend {upper} {len(shoulder_verts)}")
    return claimed


def bind_torso(mesh, arm, arm_ids, leg_ids, seeds):
    """明确绑定胸部和腹部/盆骨区域到对应骨骼。

    这些区域不在 rebind_arms (z=0.18-0.58) 和 fit_legs_to_ground (z<0.0) 范围内，
    会保留 Tripo 的原始权重映射，导致缩放后权重不匹配。
    """
    protected = seeds | arm_ids | leg_ids
    chest = arm.data.bones["MhBone_002"].head_local  # (0, 0, 0.154)
    pelvis = arm.data.bones["MhBone_013"].head_local  # (0, 0, 0)

    chest_group = mesh.vertex_groups.get("MhBone_002") or mesh.vertex_groups.new(name="MhBone_002")
    pelvis_group = mesh.vertex_groups.get("MhBone_013") or mesh.vertex_groups.new(name="MhBone_013")

    chest_verts = []
    pelvis_verts = []

    for vert in mesh.data.vertices:
        if vert.index in protected:
            continue
        z = vert.co.z
        # 胸部区域：z=0.05 到 0.25，靠近 chest 骨骼 (z=0.154)
        if 0.05 <= z <= 0.25:
            # 检查是否距离胸部骨骼较近（不是手臂）
            dist_to_chest = (vert.co - chest).length
            if dist_to_chest < 0.25:  # 25cm 半径内
                chest_verts.append(vert.index)
        # 腹部/盆骨区域：z=-0.08 到 0.12，靠近 pelvis 骨骼 (z=0)
        elif -0.08 <= z <= 0.12:
            dist_to_pelvis = (vert.co - pelvis).length
            if dist_to_pelvis < 0.20:  # 20cm 半径内
                pelvis_verts.append(vert.index)

    # 清除这些顶点的旧权重
    for vert_index in chest_verts + pelvis_verts:
        vert = mesh.data.vertices[vert_index]
        for group in list(vert.groups):
            mesh.vertex_groups[group.group].remove([vert_index])

    # 绑定到对应骨骼
    if chest_verts:
        chest_group.add(chest_verts, 1.0, "REPLACE")
    if pelvis_verts:
        pelvis_group.add(pelvis_verts, 1.0, "REPLACE")

    log(f"torso bind chest {len(chest_verts)} pelvis {len(pelvis_verts)}")


def fit_legs_to_ground(mesh, arm, source_joints):
    """保留腿部几何，大腿绑大腿，小腿和脚绑小腿。

    只重绑腿部的点。帽子和肚子如果被写进腿骨，先拿回来。
    """
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    dominant = dominant_of(mesh)
    head_z = arm.data.bones["MhBone_004"].head_local.z
    pelvis_z = arm.data.bones["MhBone_013"].head_local.z
    log(f"fit_legs head {head_z:.3f} pelvis {pelvis_z:.3f}")
    leg_ids = set()
    for thigh, shin, ankle, toe in sides:
        pivot_z = arm.data.bones[thigh].head_local.z
        knee_z = source_joints[shin].z
        toe_z = arm.data.bones[toe].head_local.z
        log(f"leg bone {thigh} pivot {pivot_z:.3f} knee {knee_z:.3f} toe {toe_z:.3f}")
        tagged = [v for v in mesh.data.vertices if dominant(v) in {thigh, shin, ankle, toe}]
        if len(tagged) < 40:
            log(f"skip {thigh} verts {len(tagged)}")
            continue
        tagged_zs = [v.co.z for v in tagged]
        log(f"leg tagged {thigh} n={len(tagged)} z {min(tagged_zs):.3f}..{max(tagged_zs):.3f}")
        reclaim = {"MhBone_004": [], "MhBone_002": [], "MhBone_013": []}
        verts = []
        for vert in tagged:
            if vert.co.z > head_z - 0.08:
                reclaim["MhBone_004"].append(vert.index)
            elif vert.co.z > 0.15:
                reclaim["MhBone_002"].append(vert.index)
            else:
                verts.append(vert)
        for bone_name, ids in reclaim.items():
            if ids:
                wb.rigid_bind(mesh, ids, bone_name)
        log(f"leg reclaim {thigh} head {len(reclaim['MhBone_004'])} "
            f"chest {len(reclaim['MhBone_002'])} pelvis {len(reclaim['MhBone_013'])} "
            f"keep {len(verts)}")
        if len(verts) < 30:
            log(f"skip {thigh} verts {len(verts)}")
            continue
        leg_ids.update(v.index for v in verts)
        log(f"leg preserved {thigh} z {min(v.co.z for v in verts):.3f}.."
            f"{max(v.co.z for v in verts):.3f} factor 1.000 knee {knee_z:.3f}")
        band = 0.04
        buckets = {thigh: [], shin: [], "blend": []}
        for vert in verts:
            if vert.co.z > knee_z + band:
                buckets[thigh].append(vert.index)
            elif vert.co.z < knee_z - band:
                buckets[shin].append(vert.index)
            else:
                buckets["blend"].append(vert.index)
        for vert in verts:
            for group in list(vert.groups):
                mesh.vertex_groups[group.group].remove([vert.index])
        thigh_group = mesh.vertex_groups.get(thigh) or mesh.vertex_groups.new(name=thigh)
        shin_group = mesh.vertex_groups.get(shin) or mesh.vertex_groups.new(name=shin)
        if buckets[thigh]:
            thigh_group.add(buckets[thigh], 1.0, "REPLACE")
        if buckets[shin]:
            shin_group.add(buckets[shin], 1.0, "REPLACE")
        for vert_index in buckets["blend"]:
            z = mesh.data.vertices[vert_index].co.z
            t = min(1.0, max(0.0, (knee_z + band - z) / (band * 2.0)))
            thigh_group.add([vert_index], 1.0 - t, "REPLACE")
            shin_group.add([vert_index], t, "ADD")
        log(f"skin {thigh} n {len(verts)} thigh {len(buckets[thigh])} "
            f"blend {len(buckets['blend'])} shin {len(buckets[shin])}")
    return leg_ids


def fit_short_leg_skeleton(arm, source_joints, ground_offset):
    """Move rest pivots onto the source legs, retaining native axes and hierarchy.

    Upper body pivots follow the same ground translation as the whole mesh.
    Helpers follow their nearest adapted leg ancestor rather than staying behind.
    """
    shifts = {}
    original = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    # Native helper pivots sit at the corresponding joint, even when their
    # parent is the preceding segment (or the pelvis for the thigh helper).
    helpers = {"MhBone_074": "MhBone_014", "MhBone_075": "MhBone_015",
               "MhBone_084": "MhBone_016", "MhBone_076": "MhBone_018",
               "MhBone_077": "MhBone_019", "MhBone_085": "MhBone_020"}
    for bone in arm.data.bones:
        ancestor = arm.data.bones[helpers[bone.name]] if bone.name in helpers else bone
        while ancestor and ancestor.name not in source_joints:
            ancestor = ancestor.parent
        if ancestor:
            shifts[bone.name] = source_joints[ancestor.name] - ancestor.head_local
        else:
            shifts[bone.name] = Vector((0, 0, 0))
        # Keep the animation root and independent control roots at native origin.
        if bone.parent is not None:
            shifts[bone.name].z += ground_offset
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    # Disconnect before moving any parent so connected children cannot be moved twice.
    for bone in arm.data.edit_bones:
        bone.use_connect = False
    for bone in arm.data.edit_bones:
        bone.head += shifts[bone.name]
        bone.tail += shifts[bone.name]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    for bone in arm.data.bones:
        before = original[bone.name]
        if any(abs(bone.matrix_local[r][c] - before[r][c]) > 1e-5
               for r in range(3) for c in range(3)):
            raise RuntimeError(f"bone axis changed: {bone.name}")
    for name, point in source_joints.items():
        expected = point + Vector((0, 0, ground_offset))
        if (arm.data.bones[name].head_local - expected).length > 1e-5:
            raise RuntimeError(f"leg pivot mismatch: {name}")
    for thigh, shin, ankle in (("MhBone_014", "MhBone_015", "MhBone_016"),
                               ("MhBone_018", "MhBone_019", "MhBone_020")):
        thigh_length = (arm.data.bones[shin].head_local - arm.data.bones[thigh].head_local).length
        shin_length = (arm.data.bones[ankle].head_local - arm.data.bones[shin].head_local).length
        if thigh_length >= 0.4 or shin_length >= 0.36:
            raise RuntimeError("source leg adaptation unexpectedly lengthened the hunter legs")
        log(f"short-leg skeleton {thigh} thigh {thigh_length:.3f} shin {shin_length:.3f}")


def seal_hair_and_body(mesh, arm_ids, leg_ids, seeds):
    """脸、头套、头发整片绑头。身体剩下的绑胸口。

    头发如果一半在头上、一半在胸口或大臂上，点头和摆臂会把发丝拉开。
    肚子如果拆在脊柱、骨盆和大臂上，也会被拧开。脖子这一圈是隔断，
    泛洪到这里就停，避免顺着脖子把整件衣服都绑到头上。
    """
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.verts.ensure_lookup_table()

    # The face shares a connected shell with the hood and chest bib.  Its chin
    # reaches z~0.41 in this selection frame: the old 0.44..0.50 transition cut
    # through the mouth.  Find this shell by topology/source weights so lowering
    # its transition does not also bind the shoulders to the head.
    pending = set(range(len(bm.verts)))
    head_shell = set()
    while pending:
        start = pending.pop()
        component, stack = {start}, [start]
        while stack:
            vert = bm.verts[stack.pop()]
            for edge in vert.link_edges:
                other = edge.other_vert(vert).index
                if other in pending:
                    pending.remove(other)
                    component.add(other)
                    stack.append(other)
        if len(component & seeds) > len(head_shell & seeds):
            head_shell = component
    if len(head_shell & seeds) < 1000:
        bm.free()
        raise RuntimeError("cannot identify Alice face/hood shell")
    chin_floor = 0.40
    collar_floor = 0.32

    blocked = set()
    grown = set()
    # Tripo's Head group also contains the chest bib.  Treat seeds below the
    # neckline as torso, otherwise a nod lifts the front of the whole suit.
    neckline = 0.44
    seeded_head = {i for i in seeds if mesh.data.vertices[i].co.z >= neckline} - arm_ids - leg_ids
    for vert in mesh.data.vertices:
        if vert.index in arm_ids or vert.index in leg_ids:
            continue
        # 下巴在脸的前面。隔断如果把它算进脖子，点头时下巴会留在胸口。
        face = vert.co.y < -0.05 and abs(vert.co.x) < 0.16 and vert.co.z >= neckline
        if vert.co.z > 0.52 or face or vert.index in seeded_head:
            grown.add(vert.index)
        if vert.index in head_shell and vert.co.z >= collar_floor:
            grown.add(vert.index)
        if vert.co.z < neckline:
            blocked.add(vert.index)
    seen = set()
    stack = [bm.verts[i] for i in grown if i not in arm_ids and i not in leg_ids]
    while stack:
        vert = stack.pop()
        if vert.index in seen or vert.index in arm_ids or vert.index in leg_ids:
            continue
        if vert.index in blocked and vert.index not in grown:
            continue
        seen.add(vert.index)
        for edge in vert.link_edges:
            other = edge.other_vert(vert)
            if other.index not in seen:
                stack.append(other)
    bm.free()
    chest = []
    for vert in mesh.data.vertices:
        if vert.index in arm_ids or vert.index in leg_ids or vert.index in seen:
            continue
        chest.append(vert.index)
    if seen:
        wb.rigid_bind(mesh, list(seen), "MhBone_004")
        for index in seen:
            z = mesh.data.vertices[index].co.z
            bottom, top = ((collar_floor, chin_floor) if index in head_shell
                           else (neckline, neckline + 0.06))
            t = min(1.0, max(0.0, (z - bottom) / (top - bottom)))
            t = t * t * (3.0 - 2.0 * t)
            if t < 1.0:
                mesh.vertex_groups["MhBone_004"].add([index], t, "REPLACE")
                chest_group = mesh.vertex_groups.get("MhBone_002") or mesh.vertex_groups.new(name="MhBone_002")
                chest_group.add([index], 1.0 - t, "REPLACE")
    if chest:
        wb.rigid_bind(mesh, chest, "MhBone_002")
    rigid_face = head_shell - arm_ids - leg_ids
    rigid_face = {i for i in rigid_face if mesh.data.vertices[i].co.z >= chin_floor}
    head_index = mesh.vertex_groups["MhBone_004"].index
    for index in rigid_face:
        weights = {g.group: g.weight for g in mesh.data.vertices[index].groups if g.weight > 1e-6}
        if len(weights) != 1 or abs(weights.get(head_index, 0.0) - 1.0) > 1e-6:
            raise RuntimeError(f"face/chin has non-head influence: {index}")
    log(f"face/hood rigid head {len(rigid_face)}; collar transition {collar_floor:.2f}..{chin_floor:.2f}")
    log(f"seal head {len(seen)} chest {len(chest)} arm {len(arm_ids)} leg {len(leg_ids)}")


def lower_hood(mesh, arm, factor=1.0):
    """整组缩小头套、脸和下巴；头骨是旋转轴心，不是目标头顶。"""
    if not 0.5 <= factor <= 1.0:
        raise ValueError(f"unsafe hood scale {factor}; refusing collapsed/inverted head")
    head = arm.data.bones["MhBone_004"].head_local.copy()
    dominant = dominant_of(mesh)
    selected = [v for v in mesh.data.vertices if dominant(v) == "MhBone_004"]
    if len(selected) < 100:
        raise RuntimeError(f"head selection too small: {len(selected)}")
    top_before = max(v.co.z for v in selected)
    before = [v.co.copy() for v in mesh.data.vertices]
    for vert in selected:
        vert.co = head + (vert.co - head) * factor
    # A valid shrink must not collapse previously visible edges at the selection boundary.
    for edge in mesh.data.edges:
        a, b = edge.vertices
        old_length = (before[a] - before[b]).length
        new_length = (mesh.data.vertices[a].co - mesh.data.vertices[b].co).length
        if old_length > 1e-5 and new_length < old_length * 0.1:
            raise RuntimeError(f"hood collapsed edge {edge.index}")
    log(f"hood whole head {len(selected)} factor {factor:.3f} "
        f"top {top_before:.3f} -> {max(v.co.z for v in selected):.3f}")


def bulk_body(mesh):
    """肚子加粗，接近原模型。肩膀和领口不撑，否则和袖子、头发断开。"""
    dominant = dominant_of(mesh)
    full = 1.4
    n = 0
    for vert in mesh.data.vertices:
        if dominant(vert) not in ("MhBone_002", "MhBone_013", "MhBone_001"):
            continue
        if vert.co.z > 0.38:
            continue
        t = min(1.0, max(0.0, (0.36 - vert.co.z) / 0.16))
        t = t * t * (3.0 - 2.0 * t)
        factor = 1.0 + (full - 1.0) * t
        if factor <= 1.001:
            continue
        vert.co.x *= factor
        vert.co.y = 0.02 + (vert.co.y - 0.02) * factor
        n += 1
    log(f"body bulk {n} up to {full:.2f}")


def fit_mesh_height(mesh, target_height):
    """Restore the FBX's head-to-sole height without moving the ground plane."""
    verts = mesh.data.vertices
    used_indices = {index for poly in mesh.data.polygons for index in poly.vertices}
    used_verts = [verts[index] for index in used_indices]
    if not used_verts:
        raise RuntimeError("cannot fit height of a mesh without faces")
    min_x = min(v.co.x for v in used_verts)
    max_x = max(v.co.x for v in used_verts)
    min_y = min(v.co.y for v in used_verts)
    max_y = max(v.co.y for v in used_verts)
    min_z = min(v.co.z for v in used_verts)
    max_z = max(v.co.z for v in used_verts)
    current_height = max_z - min_z
    if current_height < 1e-5 or target_height <= 0.0:
        raise RuntimeError(f"invalid height current={current_height:.6f} target={target_height:.6f}")

    factor = target_height / current_height
    anchor = Vector(((min_x + max_x) * 0.5, (min_y + max_y) * 0.5, min_z))
    for vert in verts:
        vert.co = anchor + (vert.co - anchor) * factor
    log(f"height restore {current_height:.3f} -> {target_height:.3f} "
        f"factor {factor:.4f} ground {min_z:.3f}")


def blend_abdomen(mesh):
    """Let the abdomen follow the pelvis continuously into the chest."""
    dominant = dominant_of(mesh)
    chest = mesh.vertex_groups.get("MhBone_002")
    pelvis = mesh.vertex_groups.get("MhBone_013") or mesh.vertex_groups.new(name="MhBone_013")
    count = 0
    for vert in mesh.data.vertices:
        if dominant(vert) not in {"MhBone_002", "MhBone_013", "MhBone_001"}:
            continue
        t = min(1.0, max(0.0, (vert.co.z + 0.18) / 0.42))
        t = t * t * (3.0 - 2.0 * t)
        for membership in list(vert.groups):
            mesh.vertex_groups[membership.group].remove([vert.index])
        if t > 0.0:
            chest.add([vert.index], t, "REPLACE")
        if t < 1.0:
            pelvis.add([vert.index], 1.0 - t, "REPLACE")
        count += 1
    if count < 100:
        raise RuntimeError(f"abdomen selection too small: {count}")
    log(f"abdomen pelvis-chest smooth blend {count}")


def blend_leg_hips(mesh, source_joints, selection_shift):
    """Blend upper leg weights into the same torso weights used at the seam."""
    names = {g.index: g.name for g in mesh.vertex_groups}
    count = 0
    for vert in mesh.data.vertices:
        weights = {names[g.group]: g.weight for g in vert.groups if g.weight > 0}
        thigh = next((name for name in ("MhBone_014", "MhBone_018") if name in weights), None)
        if thigh is None:
            continue
        hip_z = source_joints[thigh].z - selection_shift
        torso = min(1.0, max(0.0, (vert.co.z - hip_z + 0.08) / 0.16))
        torso = torso * torso * (3.0 - 2.0 * torso)
        if torso <= 0:
            continue
        chest = min(1.0, max(0.0, (vert.co.z + 0.18) / 0.42))
        chest = chest * chest * (3.0 - 2.0 * chest)
        for group in list(vert.groups):
            mesh.vertex_groups[group.group].remove([vert.index])
        for name, weight in weights.items():
            if weight * (1.0 - torso) > 1e-6:
                mesh.vertex_groups[name].add([vert.index], weight * (1.0 - torso), "REPLACE")
        for name, weight in (("MhBone_013", torso * (1.0 - chest)),
                             ("MhBone_002", torso * chest)):
            if weight > 1e-6:
                mesh.vertex_groups[name].add([vert.index], weight, "ADD")
        count += 1
    log(f"hip transition to torso {count}")
    # Tripo has split vertices along the suit panels.  Smooth spatially across
    # those seams as well as connected edges, without moving any geometry.
    vertices = [v for v in mesh.data.vertices if -0.32 < v.co.z < 0.08]
    tree = KDTree(len(vertices))
    for index, vert in enumerate(vertices):
        tree.insert(vert.co, index)
    tree.balance()
    values = [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in vertices]
    neighbors = [tree.find_range(v.co, 0.045) for v in vertices]
    for _ in range(4):
        averaged = []
        for local in neighbors:
            combined = {}
            total = 0.0
            for _, index, distance in local:
                influence = (1.0 - distance / 0.045) ** 2
                total += influence
                for name, weight in values[index].items():
                    combined[name] = combined.get(name, 0.0) + weight * influence
            averaged.append({name: weight / total for name, weight in combined.items()})
        values = averaged
    for vert, weights in zip(vertices, values):
        for group in list(vert.groups):
            mesh.vertex_groups[group.group].remove([vert.index])
        # The export format accepts four influences per vertex.
        strongest = sorted(weights.items(), key=lambda item: item[1], reverse=True)[:4]
        total = sum(weight for _, weight in strongest)
        for name, weight in strongest:
            mesh.vertex_groups[name].add([vert.index], weight / total, "REPLACE")
    log(f"hip panel seam weights smoothed {len(vertices)}")


def hide_hair(mesh, arm):
    """删除独立侧发、头顶毛团和后背发片，不碰焊在头套上的发根。"""
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.faces.ensure_lookup_table()

    def face_islands():
        pending = set(bm.faces)
        islands = []
        while pending:
            start = pending.pop()
            stack = [start]
            faces = [start]
            while stack:
                face = stack.pop()
                for edge in face.edges:
                    for other in edge.link_faces:
                        if other in pending:
                            pending.remove(other)
                            faces.append(other)
                            stack.append(other)
            islands.append(faces)
        return islands

    def island_bounds(faces):
        verts = {loop.vert for face in faces for loop in face.loops}
        coords = [vert.co for vert in verts]
        return (
            min(co.x for co in coords), max(co.x for co in coords),
            min(co.y for co in coords), max(co.y for co in coords),
            min(co.z for co in coords), max(co.z for co in coords),
        )

    def is_side_hair(faces, bounds):
        min_x, max_x, min_y, max_y, min_z, max_z = bounds
        side = max_x < -0.075 or min_x > 0.075
        cond = (80 <= len(faces) <= 800 and side and min_y > -0.20 and max_y < 0.10
                and min_z > -0.02 and max_z > 0.36 and max_z - min_z > 0.30)
        if 80 <= len(faces) <= 800 and not cond:
            log(f"  island n={len(faces)} side={side} y={min_y:.2f}..{max_y:.2f} z={min_z:.2f}..{max_z:.2f} span={max_z-min_z:.2f}")
        return cond

    def is_top_tuft(faces, bounds):
        min_x, max_x, min_y, max_y, min_z, max_z = bounds
        cond = (80 <= len(faces) <= 400 and max_x - min_x < 0.16
                and max_y - min_y < 0.15 and min_z >= 0.76
                and max_z - min_z <= 0.18)
        if 80 <= len(faces) <= 400 and not cond:
            log(f"  island n={len(faces)} x_span={max_x-min_x:.2f} y_span={max_y-min_y:.2f} min_z={min_z:.2f} z_span={max_z-min_z:.2f}")
        return cond

    def is_head_island(faces):
        bounds = island_bounds(faces)
        return len(faces) > 800 and bounds[4] >= -0.12 and bounds[5] > 0.61

    def is_back_sheet_face(face):
        center = sum((loop.vert.co for loop in face.loops), Vector((0.0, 0.0, 0.0))) / len(face.loops)
        return center.y > 0.13 and 0.00 < center.z < 0.30 and abs(center.x) < 0.38

    islands = face_islands()
    side_islands = []
    tuft_islands = []
    for faces in islands:
        bounds = island_bounds(faces)
        if is_side_hair(faces, bounds):
            side_islands.append(faces)
        elif is_top_tuft(faces, bounds):
            tuft_islands.append(faces)
    if len(side_islands) != 2:
        bm.free()
        raise RuntimeError(f"expected 2 detached side-hair islands, got {len(side_islands)}")
    if len(tuft_islands) != 3:
        bm.free()
        raise RuntimeError(f"expected 3 top-tuft islands, got {len(tuft_islands)}")

    head_islands = [faces for faces in islands if is_head_island(faces)]
    if len(head_islands) != 1:
        bm.free()
        raise RuntimeError(f"expected 1 head island for back-hair selection, got {len(head_islands)}")
    remove_faces = {face for faces in side_islands + tuft_islands for face in faces}
    back_faces = {face for face in head_islands[0] if is_back_sheet_face(face)}
    if not back_faces:
        bm.free()
        raise RuntimeError("back-hair centroid selection found no faces")
    side_face_count = sum(len(faces) for faces in side_islands)
    tuft_face_count = sum(len(faces) for faces in tuft_islands)
    remove_faces.update(back_faces)
    bmesh.ops.delete(bm, geom=list(remove_faces), context="FACES")
    loose = [vert for vert in bm.verts if not vert.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    # Close only small boundary loops on the back of the torso.  Preserve
    # the large neckline/open hem and the remaining hood hair root.
    pending_edges = {e for e in bm.edges if e.is_boundary}
    patched = 0
    while pending_edges:
        edge = pending_edges.pop()
        component = {edge}
        stack = [edge]
        while stack:
            for vert in stack.pop().verts:
                for other in vert.link_edges:
                    if other in pending_edges:
                        pending_edges.remove(other)
                        component.add(other)
                        stack.append(other)
        vertices = {v for e in component for v in e.verts}
        closed = all(sum(e in component for e in v.link_edges) == 2 for v in vertices)
        if (closed and 3 <= len(component) <= 24
                and all(v.co.y > 0.08 and -0.05 < v.co.z < 0.45 for v in vertices)):
            result = bmesh.ops.holes_fill(bm, edges=list(component), sides=24)
            patched += len(result.get("faces", []))
    log(f"back small-hole patches {patched}")

    residual_side = sum(
        1 for faces in face_islands()
        if is_side_hair(faces, island_bounds(faces))
    )
    residual_tuft = sum(
        1 for faces in face_islands()
        if is_top_tuft(faces, island_bounds(faces))
    )
    residual_back = sum(
        1 for faces in face_islands() if is_head_island(faces)
        for face in faces if is_back_sheet_face(face)
    )
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    log(f"hair removed side islands {len(side_islands)} faces {side_face_count}; "
        f"top islands {len(tuft_islands)} faces {tuft_face_count}; "
        f"back faces {len(back_faces)} loose verts {len(loose)}; "
        f"residual side={residual_side} top={residual_tuft} back={residual_back}")
    if residual_side or residual_tuft or residual_back:
        raise RuntimeError("hair removal left target faces behind")


def flip_faces(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    if not getattr(mesh.data, "has_custom_normals", False):
        return
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.mode_set(mode="OBJECT")


def resize_albedo(mesh):
    """单张贴图，不进 512 图集。压到 2048，怪猎身体贴图能吃下。"""
    mat = mesh.data.materials[0] if mesh.data.materials else None
    image = wb.material_image(mat)
    if image is None:
        log("no albedo")
        return None
    if max(image.size) > 2048:
        image.scale(2048, 2048)
        log(f"albedo scaled {image.size[0]}x{image.size[1]}")
    return image


def weight_report(mesh):
    rows = []
    for vg in mesh.vertex_groups:
        count = sum(1 for vert in mesh.data.vertices
                    for g in vert.groups
                    if g.group == vg.index and g.weight > 0.2)
        if count:
            rows.append((count, vg.name))
    rows.sort(reverse=True)
    log("weights " + ", ".join(f"{name}:{count}" for count, name in rows[:14]))


def verify_export(path, reference, expected_mesh=None):
    """回读实际 mod3，拒绝头部塌陷、退化面和丢失的权重/骨架。"""
    objects = wb.import_mod3(path, clear=False)
    arm = next(o for o in objects if o.type == "ARMATURE")
    meshes = [o for o in objects if o.type == "MESH"]
    if len(arm.data.bones) != len(reference.data.bones):
        raise RuntimeError(f"bone count changed in {path}")
    for bone in reference.data.bones:
        actual = arm.data.bones.get(bone.name)
        if (actual is None or (actual.parent.name if actual.parent else None) !=
                (bone.parent.name if bone.parent else None) or
                any(abs(actual.matrix_local[row][col] - bone.matrix_local[row][col]) > 1e-4
                    for row in range(4) for col in range(4))):
            raise RuntimeError(f"rest skeleton changed: {bone.name} in {path}")
    head_coords = []
    bad_faces = total_faces = 0
    expected_tree = None
    if expected_mesh is not None:
        expected_tree = KDTree(len(expected_mesh.data.vertices))
        for vert in expected_mesh.data.vertices:
            expected_tree.insert(vert.co, vert.index)
        expected_tree.balance()
    for mesh in meshes:
        head_group = mesh.vertex_groups.get("MhBone_004")
        for vert in mesh.data.vertices:
            if not all(isfinite(c) for c in vert.co):
                raise RuntimeError(f"nonfinite vertex in {path}")
            if expected_tree is not None and expected_tree.find(vert.co)[2] > 1e-4:
                raise RuntimeError(f"exported vertex differs from fitted source: {vert.index} in {path}")
            weights = [g for g in vert.groups if g.weight > 0.0]
            if abs(sum(g.weight for g in weights) - 1.0) > 0.02:
                raise RuntimeError(f"invalid weight sum: {vert.index} in {path}")
            if expected_tree is not None:
                expected_index = expected_tree.find(vert.co)[1]
                expected_head = expected_mesh.vertex_groups.get("MhBone_004")
                if expected_head and any(g.group == expected_head.index and g.weight > 0.999
                                         for g in expected_mesh.data.vertices[expected_index].groups):
                    actual_head = sum(g.weight for g in weights
                                      if head_group and g.group == head_group.index)
                    if actual_head < 0.98:
                        raise RuntimeError(f"export lost rigid face/head weight: {vert.index} in {path}")
            if head_group and any(g.group == head_group.index and g.weight > 0.5 for g in weights):
                head_coords.append(vert.co.copy())
        mesh.data.calc_loop_triangles()
        for tri in mesh.data.loop_triangles:
            a, b, c = (mesh.data.vertices[i].co for i in tri.vertices)
            bad_faces += (b - a).cross(c - a).length < 1e-10
            total_faces += 1
    if not head_coords or bad_faces > total_faces * 0.01:
        raise RuntimeError(f"collapsed body: head={len(head_coords)} degenerate={bad_faces}/{total_faces} in {path}")
    spans = [max(co[i] for co in head_coords) - min(co[i] for co in head_coords) for i in range(3)]
    if any(span < limit for span, limit in zip(spans, (0.2, 0.1, 0.25))):
        raise RuntimeError(f"collapsed head bounds {spans} in {path}")
    log(f"verified {os.path.basename(path)} bones={len(arm.data.bones)} "
        f"head spans={tuple(round(v, 3) for v in spans)} degenerate={bad_faces}/{total_faces}")
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)


def render_views(meshes, tag):
    os.makedirs(LOGS, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 700
    scene.render.resolution_y = 1000
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    coords = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
    center = Vector(tuple((min(c[i] for c in coords) + max(c[i] for c in coords)) / 2 for i in range(3)))
    span = max(max(c[i] for c in coords) - min(c[i] for c in coords) for i in range(3))
    views = {
        "front": Vector((0, -1, 0)),
        "side": Vector((1, 0, 0)),
        "back": Vector((0, 1, 0)),
    }
    hidden = []
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj not in meshes and not obj.hide_render:
            obj.hide_render = True
            hidden.append(obj)
    for name, direction in views.items():
        cam_data = bpy.data.cameras.new(tag + name)
        cam = bpy.data.objects.new(tag + name, cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam
        cam.location = center + direction * span * 1.6
        cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = span * 1.15
        scene.render.filepath = os.path.join(LOGS, f"{tag}_{name}.png")
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
    for obj in hidden:
        obj.hide_render = False
    log("rendered " + tag)


def park_part(folder, suffix, part):
    filename = f"f_{part}{suffix}.mod3"
    src = os.path.join(VANILLA, folder, part, "mod", filename)
    if not os.path.isfile(src):
        log("missing " + src)
        return
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(src) + os.sep,
        files=[{"name": os.path.basename(src)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=True,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next(o for o in created if o.type == "ARMATURE")
    col = None
    for obj in created:
        for item in obj.users_collection:
            if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                col = item
    if part == "arm" and "MhBone_002" in arm.data.bones:
        bone_name = "MhBone_002"
        point = ARM_POINT.copy()
    elif part == "helm" and "MhBone_004" in arm.data.bones:
        bone_name = "MhBone_004"
        point = arm.data.bones[bone_name].head_local.copy()
    elif "MhBone_013" in arm.data.bones:
        bone_name = "MhBone_013"
        point = arm.data.bones[bone_name].head_local.copy()
    else:
        log("no park bone " + filename)
        return
    for mesh in meshes:
        for vert in mesh.data.vertices:
            vert.co = point
        mesh.vertex_groups.clear()
        mesh.vertex_groups.new(name=bone_name).add(
            list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        log(f"park {filename} {mesh.name} {len(mesh.data.vertices)} -> {bone_name} "
            f"{tuple(round(c, 3) for c in point)}")
    dest = os.path.join(OUT, folder, part, "mod", filename)
    if not export_try(col, dest):
        raise SystemExit("park export failed " + filename)
    game_dest = os.path.join(GAME, folder, part, "mod", filename)
    os.makedirs(os.path.dirname(game_dest), exist_ok=True)
    shutil.copy2(dest, game_dest)
    log("installed " + game_dest)


def render_arms_down(mesh, arm):
    """把大臂收到体侧再拍一张。休息姿势看不出权重撕开，摆臂才看得出来。"""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for name, angle in (("MhBone_006", radians(-75)), ("MhBone_010", radians(75))):
        pose_bone = arm.pose.bones[name]
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0.0, 0.0, angle)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    hand = arm.matrix_world @ arm.pose.bones["MhBone_008"].head
    log(f"arms down hand {tuple(round(c, 3) for c in hand)}")
    render_views([mesh], "pose")
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for pose_bone in arm.pose.bones:
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    arm.pose.bones["MhBone_004"].rotation_euler = (radians(28), 0.0, 0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    render_views([mesh], "nod")
    arm.pose.bones["MhBone_004"].rotation_euler = (0.0, radians(40), 0.0)
    bpy.context.view_layer.update()
    render_views([mesh], "turn")
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for pose_bone in arm.pose.bones:
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.location = (0.0, 0.0, 0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    for name, angle in (("MhBone_014", 30), ("MhBone_015", -50),
                        ("MhBone_018", -15), ("MhBone_019", -20)):
        arm.pose.bones[name].rotation_euler.x = radians(angle)
    bpy.context.view_layer.update()
    render_views([mesh], "stride")
    for pose_bone in arm.pose.bones:
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    prefs = bpy.context.preferences.addons.get("MHW_Model_Editor")
    if prefs:
        prefs.preferences.showConsole = False

    created = wb.import_mod3(os.path.join(VANILLA, "pl001_0000", "body", "mod", "f_body001_0000.mod3"), clear=True)
    mhw = next(o for o in created if o.type == "ARMATURE")
    leather_meshes = [o for o in created if o.type == "MESH"]
    col = wb.mod3_collection(created)
    leather_body = wb.primary_mesh(leather_meshes)
    log(f"hunter bones {len(mhw.data.bones)} mesh {leather_body.name}")
    hunter_zs = [v.co.z for v in leather_body.data.vertices]
    log(f"hunter mesh z {min(hunter_zs):.3f}..{max(hunter_zs):.3f}")
    for bone_name in ("MhBone_004", "MhBone_002", "MhBone_013", "MhBone_006", "MhBone_008",
                      "MhBone_014", "MhBone_015", "MhBone_017"):
        bone = mhw.data.bones[bone_name]
        log(f"  {bone_name} {tuple(round(c, 3) for c in bone.head_local)}")

    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=FBX)
    new_objs = [o for o in bpy.data.objects if o not in before]
    mesh = next(o for o in new_objs if o.type == "MESH")
    src_arm = next(o for o in new_objs if o.type == "ARMATURE")
    for mod in list(mesh.modifiers):
        mesh.modifiers.remove(mod)

    amw = src_arm.matrix_world.copy()
    fbx_head = world_fix(amw @ src_arm.data.bones["Head"].head_local)
    pelvis_bone = src_arm.data.bones.get("Pelvis") or src_arm.data.bones["Hip"]
    fbx_pelvis = world_fix(amw @ pelvis_bone.head_local)
    source_joints = {
        map_name(b.name): world_fix(amw @ b.head_local)
        for b in src_arm.data.bones
        if map_name(b.name) in {f"MhBone_{i:03d}" for i in range(14, 22)}
        and "Twist" not in b.name
    }
    if len(source_joints) != 8:
        raise RuntimeError(f"missing source leg joints: {sorted(source_joints)}")
    mw = mesh.matrix_world.copy()
    for vert in mesh.data.vertices:
        vert.co = world_fix(mw @ vert.co)
    mesh.parent = None
    mesh.matrix_world = Matrix.Identity(4)
    flip_faces(mesh)
    for obj in new_objs:
        if obj is not mesh:
            bpy.data.objects.remove(obj, do_unlink=True)
    fbx_sole = min(v.co.z for v in mesh.data.vertices)
    fbx_height = max(v.co.z for v in mesh.data.vertices) - fbx_sole
    left = [v.co.x for v in mesh.data.vertices if v.co.x < 0]
    log(f"axis face y {min(v.co.y for v in mesh.data.vertices):.3f} "
        f"left x {min(left):.3f} sole {fbx_sole:.3f} source height {fbx_height:.3f} "
        f"head {tuple(round(c, 3) for c in fbx_head)}")

    seeds = head_seeds(mesh)
    remap_groups(mesh, mhw)

    mhw_pelvis = wb.head_world(mhw, "MhBone_013")
    mhw_head = wb.head_world(mhw, "MhBone_004")
    span = fbx_head.z - fbx_pelvis.z
    if abs(span) < 1e-4:
        raise SystemExit("pelvis and head overlap")
    mesh_scale = (mhw_head.z - mhw_pelvis.z) / span
    target_height = fbx_height * mesh_scale
    log(f"height head-pelvis {mesh_scale:.4f} src {span:.3f} "
        f"hunter {mhw_head.z - mhw_pelvis.z:.3f}; full-body target {target_height:.3f}")
    inv = mhw.matrix_world.inverted()
    source_joints = {name: inv @ ((point - fbx_pelvis) * mesh_scale + mhw_pelvis)
                     for name, point in source_joints.items()}
    for vert in mesh.data.vertices:
        world = mesh.matrix_world @ vert.co
        vert.co = inv @ ((world - fbx_pelvis) * mesh_scale + mhw_pelvis)
    mesh.parent = None
    mesh.matrix_world = mhw.matrix_world.copy()
    # 记录缩放后盆骨对齐后的范围
    zs_after_scale = [v.co.z for v in mesh.data.vertices]
    log(f"after scale z {min(zs_after_scale):.3f}..{max(zs_after_scale):.3f}")

    arm_ids = rebind_arms(mesh, mhw, protected=seeds)
    natural_coords = [v.co.copy() for v in mesh.data.vertices]
    leg_ids = fit_legs_to_ground(mesh, mhw, source_joints)
    if any((mesh.data.vertices[i].co - natural_coords[i]).length > 1e-6 for i in leg_ids):
        raise RuntimeError("leg binding changed the source proportions")

    # Hair removal and torso binding use the historical upper-body coordinate frame.
    # Move the WHOLE mesh temporarily; restore it before grounding mesh and skeleton.
    leg_top_z = max((mesh.data.vertices[i].co.z for i in leg_ids), default=0.0)
    pelvis_shift = leg_top_z - mhw.data.bones["MhBone_013"].head_local.z
    for vert in mesh.data.vertices:
        vert.co.z -= pelvis_shift
    log(f"temporary selection frame down {pelvis_shift:.3f}")

    # 记录下移后的范围
    zs_after_shift = [v.co.z for v in mesh.data.vertices]
    log(f"after shift z {min(zs_after_shift):.3f}..{max(zs_after_shift):.3f}")

    bind_torso(mesh, mhw, arm_ids, leg_ids, seeds)
    seal_hair_and_body(mesh, arm_ids, leg_ids, seeds)
    hide_hair(mesh, mhw)
    # 记录删发后的范围
    zs_after_hide = [v.co.z for v in mesh.data.vertices]
    log(f"after hide_hair z {min(zs_after_hide):.3f}..{max(zs_after_hide):.3f}")

    # The hood, collar and bib share vertices.  Keep their fitted shape;
    # independently shrinking the head or widening the torso tears those seams.
    lower_hood(mesh, mhw)
    blend_abdomen(mesh)
    blend_leg_hips(mesh, source_joints, pelvis_shift)
    wb.normalize_weights(mesh)
    weight_report(mesh)
    for vert in mesh.data.vertices:
        vert.co.z += pelvis_shift
    ground_z = mhw.data.bones["MhBone_017"].head_local.z
    ground_offset = ground_z - min(v.co.z for v in mesh.data.vertices)
    for vert in mesh.data.vertices:
        vert.co.z += ground_offset
    fit_short_leg_skeleton(mhw, source_joints, ground_offset)
    log(f"whole character grounded offset {ground_offset:.3f}; source leg scale 1.000")
    zs = [v.co.z for v in mesh.data.vertices]
    log(f"fitted z {min(zs):.3f}..{max(zs):.3f} toe {mhw.data.bones['MhBone_017'].head_local.z:.3f}")

    render_views([mesh], "preview")
    albedo = resize_albedo(mesh)

    import re
    mat_name_001 = (leather_body.data.materials[0].name if leather_body.data.materials else "Ch_Pl_Standard_Mt").split(".")[0]
    gmatch = re.search(r"Group_(\d+)", leather_body.name)
    group_id = gmatch.group(1) if gmatch else "0"
    mat = bpy.data.materials.get(mat_name_001) or bpy.data.materials.new(mat_name_001)
    mesh.data.materials.clear()
    mesh.data.materials.append(mat)
    mesh.name = f"Group_{group_id}_Sub_0__{mat_name_001}"
    for key in ("Mod3_Mesh_ShadowFlag", "Mod3_Mesh_RenderMode", "Mod3_Mesh_Unkn", "Mod3_Mesh_Index"):
        if key in leather_body.data:
            mesh.data[key] = leather_body.data[key]
    mesh.parent = None
    for old in list(mesh.users_collection):
        old.objects.unlink(mesh)
    col.objects.link(mesh)
    modifier = mesh.modifiers.new("Armature", "ARMATURE")
    modifier.object = mhw
    render_arms_down(mesh, mhw)
    for old_mesh in leather_meshes:
        bpy.data.objects.remove(old_mesh, do_unlink=True)
    log(f"stamp {mesh.name} corners {sum(len(p.vertices) for p in mesh.data.polygons)}")

    body_001 = os.path.join(OUT, "pl001_0000", "body", "mod", "f_body001_0000.mod3")
    if not export_try(col, body_001):
        raise SystemExit("leather export failed")
    tex_path = None
    if albedo is not None:
        tex_path = os.path.join(OUT, "pl001_0000", "body", "mod", "f_body001_0000_BML.tex")
        wb.atlas_to_tex(albedo, tex_path)

    created038 = wb.import_mod3(
        os.path.join(VANILLA, "pl038_0020", "body", "mod", "f_body038_0020.mod3"), clear=False)
    mhw038 = next(o for o in created038 if o.type == "ARMATURE")
    fit_short_leg_skeleton(mhw038, source_joints, ground_offset)
    col038 = wb.mod3_collection(created038)
    meshes038 = [o for o in created038 if o.type == "MESH"]
    src038 = wb.primary_mesh(meshes038)
    mat_name_038 = (src038.data.materials[0].name if src038.data.materials else mat_name_001).split(".")[0]
    mesh.name = f"Group_{group_id}_Sub_0__{mat_name_038}"
    mat038 = bpy.data.materials.get(mat_name_038) or bpy.data.materials.new(mat_name_038)
    mesh.data.materials.clear()
    mesh.data.materials.append(mat038)
    for key in ("Mod3_Mesh_ShadowFlag", "Mod3_Mesh_RenderMode", "Mod3_Mesh_Unkn", "Mod3_Mesh_Index"):
        if key in src038.data:
            mesh.data[key] = src038.data[key]
    for old in list(mesh.users_collection):
        old.objects.unlink(mesh)
    col038.objects.link(mesh)
    for mod in list(mesh.modifiers):
        if mod.type == "ARMATURE":
            mod.object = mhw038
    for old_mesh in meshes038:
        bpy.data.objects.remove(old_mesh, do_unlink=True)

    body_038 = os.path.join(OUT, "pl038_0020", "body", "mod", "f_body038_0020.mod3")
    if not export_try(col038, body_038):
        raise SystemExit("zorah export failed")
    tex_038 = None
    if tex_path:
        tex_038 = os.path.join(OUT, "pl038_0020", "body", "mod", "f_body038_0020_BML.tex")
        shutil.copy2(tex_path, tex_038)

    for path, reference in ((body_001, mhw), (body_038, mhw038)):
        verify_export(path, reference, mesh)

    if os.environ.get("ALICE_STAGE_ONLY") == "1":
        log("staged bodies only; game installation skipped")
        return

    wb.install_body(body_001, tex_path, os.path.join(OUT, "pl001_0000"), os.path.join(GAME, "pl001_0000"),
                    "f_body001_0000.mod3", "f_body001_0000_BML.tex")
    wb.install_body(body_038, tex_038, os.path.join(OUT, "pl038_0020"), os.path.join(GAME, "pl038_0020"),
                    "f_body038_0020.mod3", "f_body038_0020_BML.tex")

    if os.environ.get("ALICE_SKIP_PARK") == "1":
        log("skip park")
    else:
        for folder, suffix in FOLDERS:
            for part in PARTS:
                park_part(folder, suffix, part)
    install_flat_maps()
    if os.environ.get("ALICE_SKIP_FACE") == "1":
        log("skip face")
    else:
        hide_hunter_faces()
    log("done")


# 法线朝正上、粗糙度拉满、金属度为 0。盖掉护甲自带的 NM/RMT，肚子上的金属划痕才会消失。
FLAT_MAPS = {
    "NM": ((128, 128, 255, 255), 7),
    "RMT": ((255, 0, 0, 255), 7),
    "CMM": ((255, 255, 255, 255), 7),
    "EM": ((0, 0, 0, 255), 7),
    "XM": ((0, 0, 0, 255), 7),
}
FACE_FILES = [
    r"pl\f_face\face000\mod\f_face000.mod3",
    r"pl\f_face\face000\mod\f_face000_eyelens.mod3",
    r"pl\f_face\face002\mod\f_face002.mod3",
    r"pl\f_face\face002\mod\f_face002_eyelens.mod3",
    r"pl\f_face\face003\mod\f_face003.mod3",
    r"pl\f_face\face003\mod\f_face003_eyelens.mod3",
    r"pl\f_face\face004\mod\f_face004.mod3",
    r"pl\f_face\face004\mod\f_face004_eyelens.mod3",
    r"pl\f_face\face005\mod\f_face005.mod3",
    r"pl\f_face\face005\mod\f_face005_eyelens.mod3",
]


def write_solid_tex(path, rgba, tex_format):
    from MHW_Model_Editor.addons.MHW_Model_Editor.modules.tex.tex_function import DDSToTex

    w = h = 8
    body = bytes(rgba) * (w * h)

    class Pix:
        dwFourCC = 0

    class Head:
        dwFlags = 0x100F
        dwMipMapCount = 1
        dwWidth = w
        dwHeight = h
        dwDepth = 1
        ddpfPixelFormat = Pix()
        dx10Header = None

    class Fake:
        header = Head()
        data = body

    tex = DDSToTex([Fake()])
    tex.tex.header.format = tex_format
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tex.write(path)
    log(f"flat {os.path.basename(path)} fmt {tex_format} {os.path.getsize(path)}")


def install_flat_maps():
    """身体仍挂在原版材质槽上，但法线、金属、自发光换成平面，不再用护甲那套。"""
    for folder, suffix in FOLDERS:
        body = f"f_body{suffix}"
        for kind, (rgba, tex_format) in FLAT_MAPS.items():
            name = f"{body}_{kind}.tex"
            dest = os.path.join(OUT, folder, "body", "mod", name)
            write_solid_tex(dest, rgba, tex_format)
            game_dest = os.path.join(GAME, folder, "body", "mod", name)
            os.makedirs(os.path.dirname(game_dest), exist_ok=True)
            shutil.copy2(dest, game_dest)
            log("installed " + game_dest)


def hide_hunter_faces():
    """女猎人的脸和眼片收到头骨上的一个点。权重只留这一根，否则一动就拉成镜片。"""
    vanilla_root = r"D:\mhw_huasheng\old_machine\vanilla"
    root = os.path.join(vanilla_root, "pl", "f_face")
    if not os.path.isdir(root):
        log("no face vanilla")
        return
    for rel in FACE_FILES:
        src = os.path.join(vanilla_root, rel)
        if not os.path.isfile(src):
            log("missing " + rel)
            continue
        before = set(bpy.data.objects)
        bpy.ops.mhw_mod3.import_mhw_mod3(
            directory=os.path.dirname(src) + os.sep,
            files=[{"name": os.path.basename(src)}],
            clearScene=True,
            loadMaterials=False,
            loadMrl3Data=False,
            loadPhysics=False,
            importAllLODs=True,
        )
        created = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in created if o.type == "MESH"]
        arm = next((o for o in created if o.type == "ARMATURE"), None)
        col = None
        for obj in created:
            for item in obj.users_collection:
                if item.get("~TYPE") == "MHW_MOD3_COLLECTION":
                    col = item
        if arm is None or col is None or not meshes:
            log("skip " + rel)
            continue
        bone = arm.data.bones.get("MhBone_004") or arm.data.bones[0]
        point = bone.head_local.copy()
        for mesh in meshes:
            for vert in mesh.data.vertices:
                vert.co = point
            mesh.vertex_groups.clear()
            mesh.vertex_groups.new(name=bone.name).add(
                list(range(len(mesh.data.vertices))), 1.0, "REPLACE")
        native_root = os.path.dirname(os.path.dirname(OUT))
        dest = os.path.join(native_root, rel)
        if not export_try(col, dest):
            raise SystemExit("face export failed " + rel)
        game_dest = os.path.join(
            r"G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC", rel)
        os.makedirs(os.path.dirname(game_dest), exist_ok=True)
        shutil.copy2(dest, game_dest)
        log(f"hid {rel} -> {bone.name} {tuple(round(c, 3) for c in point)}")


if __name__ == "__main__":
    main()
