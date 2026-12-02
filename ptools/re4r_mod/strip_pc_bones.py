# -*- coding: utf-8 -*-
# 无物理基线修复: Pc网格骨权重全部并入各自链的核心锚骨, 删Pc骨, 重导出
# 同时按锚骨分区输出顶点色 + 渲染分区图 + 导出分区统计json(给mod监控页面)
import bpy, sys, os, io, collections, json, math
from mathutils import Vector
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

SRC = r"G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\natives\STM\_Chainsaw\Character\ch\cha0\cha000\00\cha000_00.mesh.221108797"
OUT = r"E:\mod_make\RE4_Aha\run\out_nophys\cha000_00.mesh.221108797"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.re_mesh.importfile(filepath=SRC, directory=os.path.dirname(SRC),
                           files=[{"name": os.path.basename(SRC)}], loadMaterials=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")

# Pc骨 -> 核心锚骨: 沿父链爬第一个非Pc骨
anchor_of = {}
for b in arm.data.bones:
    if not b.name.startswith("Pc"):
        continue
    cur = b
    while cur is not None and cur.name.startswith("Pc"):
        cur = cur.parent
    anchor_of[b.name] = cur.name if cur else "Hip"
anchors_used = collections.Counter(anchor_of.values())
print("ANCHORS", anchors_used.most_common())

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
zone_stat = collections.Counter()   # (slot, anchor) -> verts 给页面
fix_stat = collections.Counter()

for o in meshes:
    vg_names = [vg.name for vg in o.vertex_groups]
    pc_vgs = [vg for vg in o.vertex_groups if vg.name.startswith("Pc")]
    if not pc_vgs:
        continue
    # 确保锚骨顶点组存在
    for anch in set(anchor_of.values()):
        if anch not in vg_names:
            o.vertex_groups.new(name=anch)
            vg_names.append(anch)
    idx2vg = {vg.index: vg.name for vg in o.vertex_groups}
    name2vg = {vg.name: vg for vg in o.vertex_groups}
    n_fixed = 0
    for v in o.data.vertices:
        pcw = 0.0
        anch_w = collections.Counter()
        for g in v.groups:
            nm = idx2vg.get(g.group, "")
            if nm.startswith("Pc") and g.weight > 1e-5:
                anch_w[anchor_of.get(nm, "Hip")] += g.weight
                pcw += g.weight
        if pcw <= 0:
            continue
        n_fixed += 1
        # 并入锚骨(可能多条链→多锚,按原比例)
        for anch, w in anch_w.items():
            name2vg[anch].add([v.index], w, "ADD")
        dom_anch = anch_w.most_common(1)[0][0]
        zone_stat[(o.name, dom_anch)] += 1
    fix_stat[o.name] = n_fixed
    print("FIX", o.name, n_fixed, "verts remapped of", len(o.data.vertices))
    # 归一化: 每顶点权重和压到1
    over = 0
    for v in o.data.vertices:
        tot = sum(g.weight for g in v.groups)
        if tot > 1.0001 and tot > 0:
            sc = 1.0 / tot
            # 逐组缩放只能REWRITE: 收集后重设
            snap = [(g.group, g.weight * sc) for g in v.groups]
            for gi, w in snap:
                o.vertex_groups[gi].add([v.index], w, "REPLACE")
            over += 1
    print("NORM", o.name, over, "verts rescaled")
    # 删除Pc顶点组
    for vg in pc_vgs:
        o.vertex_groups.remove(vg)

# 删Pc骨骼(编辑模式)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for b in list(arm.data.edit_bones):
    if b.name.startswith("Pc"):
        arm.data.edit_bones.remove(b)
bpy.ops.object.mode_set(mode="OBJECT")
print("BONES_LEFT", len(arm.data.bones), "pc_left", sum(1 for b in arm.data.bones if b.name.startswith("Pc")))

# 导出
coll = next(c for c in bpy.data.collections if c.name.endswith(".mesh"))
bpy.ops.object.select_all(action="DESELECT")
for ob in coll.objects:
    ob.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
res = bpy.ops.re_mesh.exportfile(filepath=OUT, targetCollection=coll.name, exportAllLODs=False, useBlenderMaterialName=False)
print("EXPORT", res, os.path.getsize(OUT) if os.path.isfile(OUT) else 0)

json.dump({"anchors": anchors_used.most_common(), "fix": dict(fix_stat),
           "zones": {f"{k[0]}|{k[1]}": v for k, v in zone_stat.items()}},
          open(r"E:\mod_make\RE4_Aha\run\strip_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE")
