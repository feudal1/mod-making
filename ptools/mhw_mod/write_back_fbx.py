# -*- coding: utf-8 -*-
"""花盛百杏（CH10027_01，FBX/blend 源）写回女猎人身体。

源不是 PMX，是 Unity bundle 抽出的带骨骼 FBX（Bip001 下划线骨名、4 部件 4 骨架）。
复用 write_back.py 的成熟管线，只适配：FBX 导入、多骨架合并、Bip001→MhBone 映射、
脚部权重上移小腿（洛茜绑法）、静立姿势不涉及（T 姿仅用于对齐）。

  blender --background --factory-startup --python write_back_fbx.py
"""
import os
import sys

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\code\code\my_python\ptools\mhw_mod")

import write_back as wb  # noqa: E402  (只复用函数，main 有 __main__ 守卫)

FBX = r"E:\edge下载\花盛百杏_by_mseryu_d74385531ed7cbea01067c787d6ecb91\CH10027_01_Rigged.fbx"
VANILLA_001 = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip\pl001_0000"
VANILLA_038 = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip\pl038_0020"
OUT_001 = r"C:\modemake\mhw_huasheng\run_20261009\mod\nativePC\pl\f_equip\pl001_0000"
OUT_038 = r"C:\modemake\mhw_huasheng\run_20261009\mod\nativePC\pl\f_equip\pl038_0020"
GAME_001 = r"G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl001_0000"
GAME_038 = r"G:\SteamLibrary\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl038_0020"

BODY_RIG = "Body_Rig"
HEAD_BONE = "Bip001_Head"
PELVIS_BONE = "Bip001_Pelvis"

# Bip001 下划线骨名 → MhBone 功能号（对照 MHW_MOD_GUIDE.md 骨头表）
BIP_MAP = {
    "Bip001": "MhBone_013",
    "Bip001_Pelvis": "MhBone_013",
    "Bip001_Spine": "MhBone_001",
    "Bip001_Spine1": "MhBone_002",
    "Bip001_Spine2": "MhBone_002",
    "Bip001_Neck": "MhBone_003",
    "Bip001_Head": "MhBone_004",
    "Bip001_L_Clavicle": "MhBone_010",
    "Bip001_R_Clavicle": "MhBone_006",
    "Bip001_L_UpperArm": "MhBone_010",
    "Bip001_R_UpperArm": "MhBone_006",
    "Bip001_L_Forearm": "MhBone_011",
    "Bip001_R_Forearm": "MhBone_007",
    "Bip001_L_Hand": "MhBone_012",
    "Bip001_R_Hand": "MhBone_008",
    "Bip001_L_Thigh": "MhBone_018",
    "Bip001_R_Thigh": "MhBone_014",
    "Bip001_L_Calf": "MhBone_019",
    "Bip001_R_Calf": "MhBone_015",
    "Bip001_L_Foot": "MhBone_020",
    "Bip001_R_Foot": "MhBone_016",
    "Bip001_L_Toe0": "MhBone_021",
    "Bip001_R_Toe0": "MhBone_017",
    "Bip001_L_Finger0": "MhBone_012",
    "Bip001_R_Finger0": "MhBone_008",
}

LEFT = {"010", "011", "012", "018", "019", "020", "021"}
ARM_BONES = ("Bip001_L_Clavicle", "Bip001_R_Clavicle",
             "Bip001_L_UpperArm", "Bip001_R_UpperArm",
             "Bip001_L_Forearm", "Bip001_R_Forearm",
             "Bip001_L_Hand", "Bip001_R_Hand")


def log(msg):
    print(msg, flush=True)


def export_try(col, filepath):
    """导出并在失败时回退选项。

    导出器会在克隆网格上跑「重叠 UV 处理」和「锐边分离」，这两步可能在图集 UV
    上制造孤立顶点，报 Loose Vertices On Sub Mesh。逐个关掉重试，哪个能过用哪个。
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    for auto_uv, sharp in ((True, True), (False, True), (False, False)):
        # 导出器校验失败时也返回 FINISHED，只留下上一次的旧文件。先删掉，
        # 这样 size > 0 才真的代表这一次写出了东西。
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


def map_bone(name):
    """Bip001/自定义骨 → MhBone。先查表，再按关键词规则兜底。"""
    if name in BIP_MAP:
        return BIP_MAP[name]
    n = name
    side = "L" if "_L_" in n or n.endswith("_L") else ("R" if "_R_" in n or n.endswith("_R") else "")
    column = "L" if side == "L" else ("R" if side == "R" else "")
    def pick(left, right):
        if column == "L":
            return left
        if column == "R":
            return right
        return None
    if "Thigh" in n or "Hip" in n:
        return pick("MhBone_018", "MhBone_014")
    if "Knee" in n or "Calf" in n:
        return pick("MhBone_019", "MhBone_015")
    if "Foot" in n:
        return pick("MhBone_020", "MhBone_016")
    if "Toe" in n:
        return pick("MhBone_021", "MhBone_017")
    if "UpperArm" in n or "Deltoid" in n:
        return pick("MhBone_010", "MhBone_006")
    if "Forearm" in n or "Elbow" in n:
        return pick("MhBone_011", "MhBone_007")
    if "Wrist" in n or "Hand" in n or "Finger" in n or "Thumb" in n:
        return pick("MhBone_012", "MhBone_008")
    if "Hair" in n:
        return "MhBone_004"
    if "Neck" in n:
        return "MhBone_003"
    if "Head" in n or "Eye" in n or "Cheek" in n or "Jaw" in n or "Face" in n \
            or "Mouth" in n or "Tongue" in n or "Chin" in n or "Teeth" in n or "Brow" in n:
        return "MhBone_004"
    if "Breast" in n or "Belly" in n or "Spine_Acc" in n:
        return "MhBone_002"
    if "Robe" in n or "Saya" in n or "Pelvis" in n or "Skirt" in n:
        return "MhBone_013"
    if "Weapon" in n or "Key" in n or "Blade" in n:
        return "MhBone_008"  # 武器 artifact 绑右手
    if "Rose" in n:
        return "MhBone_013"  # 腰后玫瑰饰品绑骨盆
    return None


def fit_legs_to_ground(mesh, arm):
    """洛茜的腿绑法，但允许把腿拉长。

    `skin_legs_like_luoxi` 只会缩短（鞋底太低时往上收）。这套模型相反：腿偏短，
    缩放后鞋底还悬在原版脚尖上方，必须往下补到地面，否则人在游戏里是飘着的。
    只改选中腿顶点的 Z，绕大腿骨头高度缩放，X、Y 一律不动。
    """
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    index_of = {g.index: g.name for g in mesh.vertex_groups}

    def dominant(vert):
        best, weight = None, 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight, best = g.weight, g.group
        return index_of.get(best)

    for thigh, shin, ankle, toe in sides:
        pivot_z = arm.data.bones[thigh].head_local.z
        knee_z = arm.data.bones[shin].head_local.z
        toe_z = arm.data.bones[toe].head_local.z
        verts = [v for v in mesh.data.vertices
                 if dominant(v) in {thigh, shin, ankle, toe}]
        if len(verts) < 200:
            log(f"skip {thigh} verts {len(verts)}")
            continue
        sole = min(v.co.z for v in verts)
        span = sole - pivot_z
        factor = (toe_z - pivot_z) / span if abs(span) > 1e-5 else 1.0
        if abs(factor - 1.0) > 0.005:
            for vert in verts:
                vert.co.z = pivot_z + (vert.co.z - pivot_z) * factor
            log(f"leg z-only {thigh} {factor:.3f} sole {sole:.3f} -> {toe_z:.3f} n {len(verts)}")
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


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    prefs = bpy.context.preferences.addons.get("MHW_Model_Editor")
    if prefs:
        prefs.preferences.showConsole = False

    # 1) 原版皮甲身体：骨架 + 材质盖章
    created = wb.import_mod3(os.path.join(VANILLA_001, "body", "mod", "f_body001_0000.mod3"), clear=True)
    mhw = next(o for o in created if o.type == "ARMATURE")
    leather_meshes = [o for o in created if o.type == "MESH"]
    col = wb.mod3_collection(created)
    leather_body = wb.primary_mesh(leather_meshes)
    log(f"hunter bones {len(mhw.data.bones)} src {leather_body.name}")

    # 2) 导入 FBX 源
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=FBX)
    new_objs = [o for o in bpy.data.objects if o not in before]
    src_meshes = [o for o in new_objs if o.type == "MESH"]
    body_rig = next(o for o in new_objs if o.type == "ARMATURE" and o.name == BODY_RIG)
    log(f"fbx meshes {[o.name for o in src_meshes]}")

    # 2b) 各部件归位。FBX 里 4 套骨架各自停在原点：Body 是完整的（z 0..1.689），
    #     Face / Rose / Arti 的网格都堆在原点，必须先按锚点骨搬到身体上的对应位置。
    #     Arti 是一把 2.3 长的刀，Rose 没有可对应的身体骨，两者都跳过不进 mod。
    from mathutils import Matrix

    def bone_world(rig_name, bone_name):
        arm = bpy.data.objects.get(rig_name)
        if arm is None:
            return None
        bone = arm.data.bones.get(bone_name)
        if bone is None:
            return None
        return arm.matrix_world @ bone.head_local

    def move_to(ob, target_world, anchor_world):
        if ob is None or target_world is None or anchor_world is None:
            return False
        delta = target_world - anchor_world
        ob.data.transform(Matrix.Translation(delta))
        ob.data.update()
        log(f"moved {ob.name} by {tuple(round(v, 3) for v in delta)}")
        return True

    body_head = bone_world(BODY_RIG, HEAD_BONE)
    face = bpy.data.objects.get("Face")
    move_to(face, body_head, bone_world("Face_Rig", HEAD_BONE))
    for gone in ("Rose", "Arti10027"):
        ob = bpy.data.objects.get(gone)
        if ob is not None:
            bpy.data.objects.remove(ob, do_unlink=True)
            log(f"dropped {gone} (no anchor bone on the body rig)")

    # 3) 手臂摆成 T（这套骨架父子链接是断的，逐骨独立对齐 ±X），再统一烘焙
    TPOSE = [
        ("Bip001_L_Clavicle", -1.0), ("Bip001_R_Clavicle", 1.0),
        ("Bip001_B_L_Deltoid", -1.0), ("Bip001_B_R_Deltoid", 1.0),
        ("Bip001_B_L_UpperArm_Twist", -1.0), ("Bip001_B_R_UpperArm_Twist", 1.0),
        ("Bip001_L_Forearm", -1.0), ("Bip001_R_Forearm", 1.0),
        ("Bip001_B_L_Elbow", -1.0), ("Bip001_B_R_Elbow", 1.0),
        ("Bip001_B_L_Wrist", -1.0), ("Bip001_B_R_Wrist", 1.0),
        ("Bip001_L_Hand", -1.0), ("Bip001_R_Hand", 1.0),
        ("Bone_Forearm_L_Acc_00", -1.0), ("Bone_Forearm_L_Acc_01", -1.0),
        ("Bone_Forearm_R_Acc_00", 1.0), ("Bone_Forearm_R_Acc_01", 1.0),
    ]
    wb.pose_t(body_rig, TPOSE)
    joined = bpy.data.objects.get("Body")
    for name in ("Face", "Rose", "Arti10027"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        ob.select_set(True)
        bpy.context.view_layer.objects.active = joined
        joined.select_set(True)
        bpy.ops.object.join()
    # 先烘焙（需要 4 套骨架都在场求值），取骨名/父链/头盆坐标快照，再删骨架对象
    wb.bake_armature(joined)
    bone_parents = {b.name: (b.parent.name if b.parent else "") for b in body_rig.data.bones}
    fbx_pelvis = wb.head_world(body_rig, PELVIS_BONE)
    fbx_head = wb.head_world(body_rig, HEAD_BONE)
    for o in list(bpy.data.objects):
        if o.type == "ARMATURE" and o.name.endswith("_Rig"):
            bpy.data.objects.remove(o, do_unlink=True)
    log(f"baked fbx verts {len(joined.data.vertices)}")

    # 4) 叠层清理（本模型没有 +/(Hide)/Emotions，删 0 面正常）
    wb.drop_overlays(joined)

    # 5) 头发材质整组 → 头
    hair_verts = wb.material_verts(joined, {"CH10027_01_Hair", "Body__CH10027_01_Hair"})
    log(f"hair verts {len(hair_verts)}")

    # 6) 图集
    atlas = wb.pack_atlas(joined)

    # 7) 骨名映射 → MhBone
    #    必须遍历「全部顶点组名」，不能只遍历 Body_Rig 的骨：Face / Rose / Arti 各有
    #    自己的骨架，它们的骨名不在 bone_parents 里，漏掉就会整批顶点无权重，
    #    导出后被塞进 MhBone_000（根骨），看起来就是掉在脚底的一坨。
    mapping = dict(BIP_MAP)
    for vg in list(joined.vertex_groups):
        if vg.name in mapping or vg.name in mhw.data.bones:
            continue
        dst = map_bone(vg.name)
        if dst:
            mapping[vg.name] = dst
    for src, dst in mapping.items():
        if dst in mhw.data.bones:
            wb.transfer_group(joined, src, dst)

    # 没映射到的组：沿父骨向上找；找不到就删
    pending = [vg.name for vg in joined.vertex_groups if vg.name not in mhw.data.bones]
    for name in pending:
        vg = joined.vertex_groups.get(name)
        if vg is None:
            continue
        seen = set()
        cur = name
        dst = None
        while cur and cur not in seen:
            seen.add(cur)
            if cur in mapping and mapping[cur] in mhw.data.bones:
                dst = mapping[cur]
                break
            if cur not in bone_parents or not bone_parents[cur]:
                break
            cur = bone_parents[cur]
        if not dst:
            joined.vertex_groups.remove(vg)
            continue
        dst_vg = joined.vertex_groups.get(dst)
        if dst_vg is None:
            vg.name = dst
            continue
        src_index = vg.index
        for vert in joined.data.vertices:
            weight = 0.0
            for g in vert.groups:
                if g.group == src_index:
                    weight = g.weight
                    break
            if weight:
                dst_vg.add([vert.index], weight, "ADD")
        joined.vertex_groups.remove(vg)

    # 7b) 兜底：删组后可能留下完全无权重的顶点，导出后会被算成挂在根骨 MhBone_000 上
    orphan = [v.index for v in joined.data.vertices if len(v.groups) == 0]
    if orphan:
        wb.rigid_bind(joined, orphan, "MhBone_004")
        log(f"orphan verts bound to head {len(orphan)}")

    # 头发强制整组到头
    head_vg = joined.vertex_groups.get("MhBone_004")
    if head_vg is None:
        head_vg = joined.vertex_groups.new(name="MhBone_004")
    for vi in hair_verts:
        vert = joined.data.vertices[vi]
        for name in [joined.vertex_groups[g.group].name for g in vert.groups]:
            joined.vertex_groups[name].remove([vi])
        head_vg.add([vi], 1.0, "REPLACE")
    log(f"hair bound to head {len(hair_verts)}")

    # 8) 脚部权重上移小腿（洛茜绑法：鞋子/脚不绑脚踝，避免站立后踢）
    moved = 0
    for ankle, toe, calf in (("MhBone_020", "MhBone_021", "MhBone_019"),
                             ("MhBone_016", "MhBone_017", "MhBone_015")):
        verts = []
        for vert in joined.data.vertices:
            main, main_w = None, 0.0
            for g in vert.groups:
                name = joined.vertex_groups[g.group].name
                if g.weight > main_w:
                    main, main_w = name, g.weight
            if main in (ankle, toe):
                verts.append(vert.index)
        if verts:
            wb.rigid_bind(joined, verts, calf)
            moved += len(verts)
    log(f"foot weights moved to calf {moved}")

    wb.normalize_weights(joined)

    heavy = []
    for vg in joined.vertex_groups:
        if not vg.name.startswith("MhBone_"):
            continue
        count = sum(1 for vert in joined.data.vertices
                    for g in vert.groups
                    if g.group == vg.index and g.weight > 0.2)
        if count:
            heavy.append((count, vg.name))
    heavy.sort(reverse=True)
    log("weights " + ", ".join(f"{name}:{count}" for count, name in heavy[:12]))

    # 9) 缩放到猎人身高并对齐骨盆。
    #    基准改用「头骨 → 脚底」的全身高，不是「头 → 骨盆」：这套模型腿只占 55%，
    #    女猎人骨架的腿占 68%，按头盆距离配出来的脚底会离地一大截。
    mhw_pelvis = wb.head_world(mhw, "MhBone_013")
    mhw_head = wb.head_world(mhw, "MhBone_004")
    mhw_toe = wb.head_world(mhw, "MhBone_017")
    fbx_sole = min((joined.matrix_world @ v.co).z for v in joined.data.vertices)
    mesh_scale = (mhw_head.z - mhw_toe.z) / (fbx_head.z - fbx_sole)
    log(f"height fit {mesh_scale:.4f}  src head {fbx_head.z:.3f} sole {fbx_sole:.3f} "
        f"-> hunter head {mhw_head.z:.3f} toe {mhw_toe.z:.3f}")
    wb.scale_bones(mhw, 1.0, mhw.data.bones["MhBone_017"].head_local.copy())
    mhw_pelvis = wb.head_world(mhw, "MhBone_013")
    inv = mhw.matrix_world.inverted()
    for vert in joined.data.vertices:
        world = joined.matrix_world @ vert.co
        vert.co = inv @ ((world - fbx_pelvis) * mesh_scale + mhw_pelvis)
    joined.parent = None
    joined.matrix_world = mhw.matrix_world.copy()

    fit_legs_to_ground(joined, mhw)
    wb.rebind_bracelets(joined)

    arm_n = 0
    upper = joined.vertex_groups.get("MhBone_006")
    if upper is not None:
        for vert in joined.data.vertices:
            for g in vert.groups:
                if g.group == upper.index and g.weight > 0.2:
                    arm_n += 1
                    break
    log(f"upper-arm verts {arm_n}")

    # 10) 顶点上限。mod3 顶点索引 16 位，超过 ~60000 才需要切开。
    #     绝不要写「反复对半切直到达标」的循环：旧写法用未删除的顶点算 zmid，
    #     值永远不变，下半片切不开，会无限复制直到 Blender 申请 16 GB 内存崩掉。
    def corner_count(o):
        return sum(len(poly.vertices) for poly in o.data.polygons)

    def split_by_corners(obj, budget=32000):
        """按面中心的 Z 排序后分块，每块角点数不超过 budget。

        导出器的 65535 上限算的是导出顶点数 ≈ 角点数（UV 缝会把顶点拆开），
        不是 Blender 里的顶点数。一次性分块，不做「反复对半切」——那种循环
        用未删除的顶点算中位，值永远不变，会无限复制直到 Blender 吃掉 16 GB 崩掉。
        """
        import bmesh

        polys = list(obj.data.polygons)
        order = sorted(range(len(polys)), key=lambda i: polys[i].center.z)
        chunks, cur, used = [], [], 0
        for i in order:
            cost = len(polys[i].vertices)
            if cur and used + cost > budget:
                chunks.append(cur)
                cur, used = [], 0
            cur.append(i)
            used += cost
        if cur:
            chunks.append(cur)
        if len(chunks) <= 1:
            return [obj]
        out = []
        for chunk in chunks:
            piece = obj.copy()
            piece.data = obj.data.copy()
            col.objects.link(piece)
            bm = bmesh.new()
            bm.from_mesh(piece.data)
            wanted = set(chunk)
            for face_index, face in enumerate(list(bm.faces)):
                if face_index not in wanted:
                    bm.faces.remove(face)
            for vert in list(bm.verts):
                if not vert.link_faces:
                    bm.verts.remove(vert)
            bm.to_mesh(piece.data)
            bm.free()
            piece.data.update()
            out.append(piece)
        bpy.data.objects.remove(obj, do_unlink=True)
        return out

    pieces = split_by_corners(joined)
    log(f"sub meshes {len(pieces)} verts {[len(o.data.vertices) for o in pieces]} "
        f"corners {[corner_count(o) for o in pieces]}")

    # 11) 盖章：图集材质 + Group_0_Sub_N 命名 + mod3 自定义属性
    import re
    mat_name_001 = (leather_body.data.materials[0].name if leather_body.data.materials else "Ch_Pl_Standard_Mt").split(".")[0]
    gmatch = re.search(r"Group_(\d+)", leather_body.name)
    group_id = gmatch.group(1) if gmatch else "0"
    for i, piece in enumerate(sorted(pieces, key=lambda o: o.name)):
        mat = bpy.data.materials.get(mat_name_001) or bpy.data.materials.new(mat_name_001)
        piece.data.materials.clear()
        piece.data.materials.append(mat)
        piece.name = f"Group_{group_id}_Sub_{i}__{mat_name_001}"
        for key in ("Mod3_Mesh_ShadowFlag", "Mod3_Mesh_RenderMode", "Mod3_Mesh_Unkn", "Mod3_Mesh_Index"):
            if key in leather_body.data:
                piece.data[key] = leather_body.data[key]
        piece.parent = None
        for old in list(piece.users_collection):
            old.objects.unlink(piece)
        col.objects.link(piece)
        mod = piece.modifiers.new("Armature", "ARMATURE")
        mod.object = mhw
    for mesh in leather_meshes:
        bpy.data.objects.remove(mesh, do_unlink=True)

    body_001 = os.path.join(OUT_001, "body", "mod", "f_body001_0000.mod3")
    if not export_try(col, body_001):
        raise SystemExit("leather export failed")

    tex_path = None
    if atlas is not None:
        tex_path = os.path.join(OUT_001, "body", "mod", "f_body001_0000_BML.tex")
        try:
            wb.atlas_to_tex(atlas, tex_path)
        except Exception as exc:
            log("tex failed " + str(exc))
            tex_path = None

    # 12) 索拉身体：换盖章材质名（__N 不同）+ 索拉骨架，重新导出
    created038 = wb.import_mod3(os.path.join(VANILLA_038, "body", "mod", "f_body038_0020.mod3"), clear=False)
    mhw038 = next(o for o in created038 if o.type == "ARMATURE")
    foot038 = mhw038.data.bones["MhBone_017"].head_local.copy()
    wb.scale_bones(mhw038, 1.0, foot038)
    col038 = wb.mod3_collection(created038)
    meshes038 = [o for o in created038 if o.type == "MESH"]
    src038 = wb.primary_mesh(meshes038)
    mat_name_038 = (src038.data.materials[0].name if src038.data.materials else mat_name_001).split(".")[0]
    props038 = {key: src038.data[key] for key in ("Mod3_Mesh_ShadowFlag", "Mod3_Mesh_RenderMode", "Mod3_Mesh_Unkn", "Mod3_Mesh_Index") if key in src038.data}
    pieces038 = sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(f"Group_{group_id}_Sub_")], key=lambda o: o.name)
    for i, piece in enumerate(pieces038):
        piece.name = f"Group_{group_id}_Sub_{i}__{mat_name_038}"
        mat = bpy.data.materials.get(mat_name_038) or bpy.data.materials.new(mat_name_038)
        piece.data.materials.clear()
        piece.data.materials.append(mat)
        for key, val in props038.items():
            piece.data[key] = val
        piece.parent = None
        for old in list(piece.users_collection):
            old.objects.unlink(piece)
        col038.objects.link(piece)
        for mod in list(piece.modifiers):
            if mod.type == "ARMATURE":
                mod.object = mhw038
    for mesh in meshes038:
        bpy.data.objects.remove(mesh, do_unlink=True)
    os.makedirs(os.path.join(OUT_038, "body", "mod"), exist_ok=True)
    body_038 = os.path.join(OUT_038, "body", "mod", "f_body038_0020.mod3")
    if not export_try(col038, body_038):
        raise SystemExit("zorah export failed")

    # 13) 安装进游戏（nativePC 松散文件）
    wb.install_body(body_001, tex_path, OUT_001, GAME_001, "f_body001_0000.mod3", "f_body001_0000_BML.tex")
    tex_038 = None
    if tex_path:
        tex_038 = os.path.join(OUT_038, "body", "mod", "f_body038_0020_BML.tex")
        import shutil
        shutil.copy2(tex_path, tex_038)
    wb.install_body(body_038, tex_038, OUT_038, GAME_038, "f_body038_0020.mod3", "f_body038_0020_BML.tex")
    log("done")


if __name__ == "__main__":
    main()
