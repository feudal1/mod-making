# -*- coding: utf-8 -*-
# 阿哈面具杖替换小刀 wp5000:
# 1. 导入小刀网格取骨架/集合; 2. 导入假面pmx; 3. 多材质UV按网格排列合图;
# 4. 几何重定向(杖身沿-Y, 握点在原点); 5. 全绑_00; 6. 单材质CombatKnife_Mat导出
import bpy, sys, os, io, math
import numpy as np
from mathutils import Matrix, Vector
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

KNIFE = r"E:\mod_make\RE4_Aha\extract\RE4_EXTRACT\re_chunk_000\natives\STM\_Chainsaw\Character\wp\wp50\wp5000\00\wp5000_00.mesh.221108797"
PROP = r"E:\mod_make\RE4_Aha\input\skin_utf8\假面.pmx"
TEXDIR = r"E:\mod_make\RE4_Aha\input\skin_utf8"
OUTMESH = r"E:\mod_make\RE4_Aha\run\out_cane\wp5000_00.mesh.221108797"
OUTATLAS = r"E:\mod_make\RE4_Aha\run\out_cane\cane_atlas.png"
os.makedirs(os.path.dirname(OUTMESH), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.preferences.addon_enable(module="mmd_tools")

# 小刀骨架与集合格式
bpy.ops.re_mesh.importfile(filepath=KNIFE, directory=os.path.dirname(KNIFE),
                           files=[{"name": os.path.basename(KNIFE)}], loadMaterials=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    bpy.data.objects.remove(o, do_unlink=True)
coll = next(c for c in bpy.data.collections if c.name.endswith(".mesh"))
print("COLL", coll.name, "armature bones", [b.name for b in arm.data.bones])

# 手杖 PMX
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=PROP, scale=0.08)
newobjs = [o for o in bpy.data.objects if o not in before]
scene_coll = bpy.context.scene.collection
for o in newobjs:
    if o.name not in scene_coll.objects:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        scene_coll.objects.link(o)
    o.hide_set(False)
meshes = []
for o in newobjs:
    if o.type != "MESH":
        continue
    mn = [m.name if m else "" for m in o.data.materials]
    rigid_only = mn and all(m.startswith("mmd_tools_rigid") for m in mn)
    print("MESH_CAND", o.name, len(o.data.vertices), mn, "SKIP" if rigid_only else "KEEP")
    if not rigid_only:
        meshes.append(o)
for o in newobjs:
    if o.type != "MESH":
        bpy.data.objects.remove(o, do_unlink=True)

# 材质/贴图清单
mat_tex = {}
for o in meshes:
    for m in o.data.materials:
        if not m or m.name in mat_tex:
            continue
        tex = None
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    tex = n.image.filepath or n.image.name
                    break
        mat_tex[m.name] = tex
print("MATS", mat_tex)

# 几何先全部变换烘平到世界
for o in meshes:
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_basis = Matrix.Identity(4)
    o.data.transform(mw)

# 合并为一个物体(保留材质槽索引供 UV 重映射)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
print("JOINED", obj.name, len(obj.data.vertices), "mats", [m.name if m else None for m in obj.data.materials])

# --- UV 合图重映射: 每个材质一个格子 ---
mats = [m for m in obj.data.materials if m]
n = max(1, len(mats))
g = math.ceil(math.sqrt(n))
cell = 1.0 / g
# 材质名 -> 格子索引
slot_of = {m.name: i for i, m in enumerate(mats)}
# 逐面的材质索引 -> uv 缩放偏移; 需按 loop 处理
uv = obj.data.uv_layers.active
# 面材质索引数组
face_mat = np.zeros(len(obj.data.polygons), dtype=np.int32)
obj.data.polygons.foreach_get("material_index", face_mat)
# loop -> 所属面的材质
loop_uv = np.zeros(len(uv.data) * 2, dtype=np.float64)
uv.data.foreach_get("uv", loop_uv)
loop_uv = loop_uv.reshape(-1, 2)
pi = np.zeros(len(obj.data.loops), dtype=np.int32)
obj.data.loops.foreach_get("polygon_index" if hasattr(obj.data.loops, "foreach_get") else "polygon_index", pi) if False else None
# blender 没有 loop->poly 直取, 用 polygon.loop_indices 建映射
l2p = np.zeros(len(obj.data.loops), dtype=np.int32)
for p in obj.data.polygons:
    for li in p.loop_indices:
        l2p[li] = p.index
midx = face_mat[l2p]
for li in range(len(uv.data)):
    mi = int(midx[li])
    if mi >= len(mats):
        continue
    si = slot_of[mats[mi].name]
    gx, gy = si % g, si // g
    u, v = loop_uv[li]
    # wrap 到 0-1 防止平铺越界
    u = u % 1.0
    v = v % 1.0
    loop_uv[li] = (gx + u) * cell, (gy + v) * cell
uv.data.foreach_set("uv", loop_uv.reshape(-1))
print("UV_REMAP grid", g, "slots", slot_of)

# --- 合成贴图 ---
SIZE = 2048
cs = SIZE // g
atlas = np.zeros((SIZE, SIZE, 4), dtype=np.float32)
atlas[..., 3] = 1.0
def load_rgba(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(h, w, 4), w, h
def srgb_to_lin_nop(x):  # 不做色彩变换, 直接拷
    return x
info = []
for m in mats:
    si = slot_of[m.name]
    gx, gy = si % g, si // g
    tex = mat_tex.get(m.name)
    arr = None
    if tex:
        # 相对路径补全
        tp = tex
        if not os.path.isabs(tp):
            tp = os.path.join(TEXDIR, tp)
        tp = tp.replace("/", os.sep)
        if not os.path.isfile(tp):
            base = os.path.basename(tp)
            alt = os.path.join(TEXDIR, base)
            tp = alt if os.path.isfile(alt) else tp
        if os.path.isfile(tp):
            try:
                arr, w, h = load_rgba(tp)
            except Exception as e:
                print("TEXLOAD_FAIL", m.name, tp, e)
    if arr is None:
        arr = np.zeros((4, 4, 4), dtype=np.float32)
        arr[..., :3] = 0.8
        arr[..., 3] = 1.0
        w = h = 4
    # 最近邻缩放到 cell
    h0, w0 = arr.shape[:2]
    ys = (np.arange(cs) * h0 / cs).astype(np.int32).clip(0, h0 - 1)
    xs = (np.arange(cs) * w0 / cs).astype(np.int32).clip(0, w0 - 1)
    small = arr[ys][:, xs]
    # blender 图像像素自下而上; 直接按数组摆, 导出png翻正即可, 行列对调无害(uv也按同套逻辑)
    y0 = gy * cs
    x0 = gx * cs
    atlas[y0:y0 + cs, x0:x0 + cs] = small
    info.append((m.name, tex, (w0, h0), si))
print("ATLAS_INFO", info)
# blender png 保存: pixels 自下而上, 需翻转行; UV 的 v 已按 blender 约定处理, 图直接按 blender 内存布局写
outimg = bpy.data.images.new("cane_atlas", SIZE, SIZE, alpha=True)
flat = atlas.reshape(-1)
outimg.pixels.foreach_set(flat)
outimg.filepath_raw = OUTATLAS
outimg.file_format = "PNG"
outimg.save()
print("ATLAS_SAVED", OUTATLAS, os.path.getsize(OUTATLAS))

# --- 几何重定向: 杖身沿 -Y, 握点在原点 ---
zs = [v.co.z for v in obj.data.vertices]
zmin, zmax = min(zs), max(zs)
L = zmax - zmin
grip_z = zmin + 0.30 * L
scale = 0.38 / L if L > 0 else 1.0
print("CANE_DIM z", round(zmin, 3), round(zmax, 3), "L", round(L, 3), "grip_z", round(grip_z, 3), "scale", round(scale, 3))
T = Matrix.Translation(Vector((0, 0, -grip_z)))
R = Matrix.Rotation(math.radians(90.0), 4, "X")
S = Matrix.Scale(scale, 4)
obj.data.transform(S @ R @ T)
ys2 = [v.co.y for v in obj.data.vertices]
print("CANE_AFTER y", round(min(ys2), 3), round(max(ys2), 3))

# --- 单材质 CombatKnife_Mat ---
mat = bpy.data.materials.get("CombatKnife_Mat") or bpy.data.materials.new("CombatKnife_Mat")
obj.data.materials.clear()
obj.data.materials.append(mat)
for p in obj.data.polygons:
    p.material_index = 0

# --- 权重全绑 _00, 挂小刀骨架 ---
for vg in list(obj.vertex_groups):
    obj.vertex_groups.remove(vg)
vg = obj.vertex_groups.new(name="_00")
vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
obj.parent = arm
for m in list(obj.modifiers):
    obj.modifiers.remove(m)
mod = obj.modifiers.new("Armature", "ARMATURE")
mod.object = arm
obj.name = "Group_0_Sub_0__CombatKnife_Mat"

# 挪进导出集合
for c in list(obj.users_collection):
    c.objects.unlink(obj)
coll.objects.link(obj)
if arm.name not in coll.objects:
    for c in list(arm.users_collection):
        c.objects.unlink(arm)
    coll.objects.link(arm)

# 保证UV层名
if len(obj.data.uv_layers) == 1:
    obj.data.uv_layers.active.name = "UVMap"

bpy.ops.object.select_all(action="DESELECT")
for o in coll.objects:
    o.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

ys3 = [v.co.y for v in obj.data.vertices]
zs3 = [v.co.z for v in obj.data.vertices]
print("PRE_EXPORT local y", round(min(ys3), 3), round(max(ys3), 3), "z", round(min(zs3), 3), round(max(zs3), 3),
      "basis_id", obj.matrix_basis.is_identity, "pinv_id", obj.matrix_parent_inverse.is_identity,
      "arm_mw", [round(x, 2) for x in arm.matrix_world.translation],
      "obj_mods", [(m.type, getattr(m, "object", None) and m.object.name) for m in obj.modifiers],
      "mw_rot", [round(x, 2) for x in obj.matrix_world.to_euler()])
dg = bpy.context.evaluated_depsgraph_get()
ev = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
eys = [v.co.y for v in ev.vertices]
ezs = [v.co.z for v in ev.vertices]
print("EVAL_MESH y", round(min(eys), 3), round(max(eys), 3), "z", round(min(ezs), 3), round(max(ezs), 3), "n", len(ev.vertices))
print("SHAPEKEYS", obj.data.shape_keys.key_blocks.keys() if obj.data.shape_keys else None)
if obj.data.shape_keys:
    bpy.context.view_layer.objects.active = obj
    obj.shape_key_clear()
    print("SHAPEKEYS_CLEARED")
bpy.context.view_layer.update()
dg2 = bpy.context.evaluated_depsgraph_get()
ev2 = bpy.data.meshes.new_from_object(obj.evaluated_get(dg2))
eys2 = [v.co.y for v in ev2.vertices]
ezs2 = [v.co.z for v in ev2.vertices]
print("EVAL_FIXED y", round(min(eys2), 3), round(max(eys2), 3), "z", round(min(ezs2), 3), round(max(ezs2), 3))
res = bpy.ops.re_mesh.exportfile(filepath=OUTMESH, targetCollection=coll.name, exportAllLODs=False, useBlenderMaterialName=False)
print("EXPORT", res, os.path.getsize(OUTMESH) if os.path.isfile(OUTMESH) else 0)
print("DONE")
