# -*- coding: utf-8 -*-
# hei(头发)槽按绑定姿 z 高度重分权重: 根→Head 中→Neck_1 梢→Spine_2/Spine_0, 平滑渐变杜绝拉丝
import bpy, sys, os, io, collections
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

SRC = r"G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\natives\STM\_Chainsaw\Character\ch\cha0\cha000\00\cha000_00.mesh.221108797"
OUT = r"E:\mod_make\RE4_Aha\run\out_hairgrad\cha000_00.mesh.221108797"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

# 梯度表: (z下限, z上限, 骨A, 骨B) z以下纯A, 以上纯B, 之间线性; 段间连续拼接
# 骨序列从高到低: Head -> Neck_1 -> Spine_2 -> Spine_0
SEGMENTS = [
    (1.45, 999, "Head", "Head"),
    (1.32, 1.45, "Neck_1", "Head"),
    (1.15, 1.32, "Neck_1", "Neck_1"),
    (1.00, 1.15, "Spine_2", "Neck_1"),
    (0.80, 1.00, "Spine_2", "Spine_2"),
    (0.60, 0.80, "Spine_0", "Spine_2"),
    (-999, 0.60, "Spine_0", "Spine_0"),
]

def weights_for(z):
    for z0, z1, ba, bb in SEGMENTS:
        if z0 <= z < z1:
            if ba == bb:
                return [(ba, 1.0)]
            t = (z - z0) / (z1 - z0)   # z0->纯A(下) z1->纯B(上)
            return [(ba, 1.0 - t), (bb, t)]
    return [("Head", 1.0)]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.re_mesh.importfile(filepath=SRC, directory=os.path.dirname(SRC),
                           files=[{"name": os.path.basename(SRC)}], loadMaterials=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
hei = next(o for o in meshes if "hei" in o.name)

need = {"Head", "Neck_1", "Spine_2", "Spine_0"}
for nm in need:
    if nm not in [vg.name for vg in hei.vertex_groups]:
        hei.vertex_groups.new(name=nm)
name2vg = {vg.name: vg for vg in hei.vertex_groups}

# 先清空全部顶点的所有权重组再按梯度REWRITE: 用逐顶点快照重设
n = 0
domstat = collections.Counter()
for v in hei.data.vertices:
    ws = weights_for(v.co.z)
    # 清旧权重: 所有组REPLACE 0再写目标值(先收集旧组避免遗漏)
    oldgs = [g.group for g in v.groups]
    for gi in oldgs:
        hei.vertex_groups[gi].add([v.index], 0.0, "REPLACE")
    for bn, w in ws:
        if w > 1e-4:
            name2vg[bn].add([v.index], w, "REPLACE")
    domstat[ws[0][0]] += 1
    n += 1
print("GRADIENT_APPLY", n, domstat.most_common())
# 删掉权重全0的空组没必要——保留即可(RE导出忽略0权重)

coll = next(c for c in bpy.data.collections if c.name.endswith(".mesh"))
bpy.ops.object.select_all(action="DESELECT")
for ob in coll.objects:
    ob.select_set(True)
bpy.context.view_layer.objects.active = hei
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
res = bpy.ops.re_mesh.exportfile(filepath=OUT, targetCollection=coll.name, exportAllLODs=False, useBlenderMaterialName=False)
print("EXPORT", res, os.path.getsize(OUT) if os.path.isfile(OUT) else 0)
print("DONE")
