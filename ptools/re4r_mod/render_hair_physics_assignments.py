# -*- coding: utf-8 -*-
"""渲染阿哈 hei 网格当前真实物理权重分配，输出到 ts-assistant mod 监控页。"""
import bpy
import collections
import json
import os
import sys
from mathutils import Vector

MESH = r"E:\mod_make\RE4_Aha\run\out\cha000_00.mesh.221108797"
OUTDIR = r"E:\code\ts-assistant\public\modref"
OUTBLEND = r"E:\mod_make\RE4_Aha\run\hair_physics_assignments.blend"

CATS = {
    "head": {"color": (0.72, 0.75, 0.78, 1), "label": "Head 刚性", "note": "直接绑 Head，不做 chain 物理"},
    "pc07": {"color": (0.92, 0.12, 0.12, 1), "label": "Pc07 主长发", "note": "活跃 chain，5 节点"},
    "pc33": {"color": (0.10, 0.36, 1.00, 1), "label": "Pc33 主长发", "note": "活跃 chain，5 节点"},
    "pc12": {"color": (1.00, 0.52, 0.04, 1), "label": "Pc12 侧发", "note": "活跃 chain；用户选中的大侧发之一"},
    "pc37": {"color": (0.02, 0.78, 0.72, 1), "label": "Pc37 侧发", "note": "活跃 chain；用户选中的大侧发之一"},
    "tip_r": {"color": (0.62, 0.24, 1.00, 1), "label": "Pc08~11 末端分支", "note": "chain group 已关闭，作为子骨继承 Pc07"},
    "tip_l": {"color": (0.24, 0.88, 0.20, 1), "label": "Pc35~36 末端分支", "note": "chain group 已关闭，作为子骨继承 Pc33"},
    "front": {"color": (1.00, 0.22, 0.68, 1), "label": "前发/侧顶发", "note": "Pc04/05/28/29/30，直接挂 Head 的活跃 chain"},
    "otherpc": {"color": (0.95, 0.88, 0.20, 1), "label": "其他 Pc", "note": "其他物理骨"},
    "mixed": {"color": (1.00, 0.00, 1.00, 1), "label": "混合过渡", "note": "无任一骨组超过 45%，上下/bone 过渡区"},
    "other": {"color": (0.22, 0.22, 0.24, 1), "label": "其他/未识别", "note": "Neck/身体骨或无有效权重"},
}
ORDER = list(CATS)


def cat_of_group(name):
    if name == "Head":
        return "head"
    if name.startswith("Pc07_"):
        return "pc07"
    if name.startswith("Pc33_"):
        return "pc33"
    if name.startswith("Pc12_"):
        return "pc12"
    if name.startswith("Pc37_"):
        return "pc37"
    if any(name.startswith(p + "_") for p in ("Pc08", "Pc09", "Pc10", "Pc11")):
        return "tip_r"
    if any(name.startswith(p + "_") for p in ("Pc35", "Pc36")):
        return "tip_l"
    if any(name.startswith(p + "_") for p in ("Pc04", "Pc05", "Pc28", "Pc29", "Pc30")):
        return "front"
    if name.startswith("Pc"):
        return "otherpc"
    return "other"


def hex_color(rgba):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c * 255))) for c in rgba[:3])


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.re_mesh.importfile(filepath=MESH, directory=os.path.dirname(MESH), files=[{"name": os.path.basename(MESH)}])
hei = bpy.data.objects.get("Group_0_Sub_2__hei")
if hei is None:
    raise RuntimeError("Group_0_Sub_2__hei not found")
for obj in list(bpy.data.objects):
    if obj != hei:
        bpy.data.objects.remove(obj, do_unlink=True)

# 清掉原材质，按面 predominant category 上色。
hei.data.materials.clear()
mat_index = {}
for key in ORDER:
    mat = bpy.data.materials.new("PHYS_" + key)
    mat.diffuse_color = CATS[key]["color"]
    mat.use_nodes = False
    hei.data.materials.append(mat)
    mat_index[key] = len(mat_index)

vg_names = [g.name for g in hei.vertex_groups]
vert_cat = []
vert_scores = []
for v in hei.data.vertices:
    scores = collections.Counter()
    total = 0.0
    for g in v.groups:
        if g.weight <= 1e-5 or g.group >= len(vg_names):
            continue
        cat = cat_of_group(vg_names[g.group])
        scores[cat] += g.weight
        total += g.weight
    if total <= 1e-5:
        cat = "other"
    else:
        cat, best = max(scores.items(), key=lambda kv: kv[1])
        if best / total < 0.45:
            cat = "mixed"
    vert_cat.append(cat)
    vert_scores.append(scores)

face_counts = collections.Counter()
for poly in hei.data.polygons:
    scores = collections.Counter()
    for vi in poly.vertices:
        scores[vert_cat[vi]] += 1
    cat = scores.most_common(1)[0][0]
    poly.material_index = mat_index[cat]
    face_counts[cat] += 1
vert_counts = collections.Counter(vert_cat)

# 相机和 workbench 渲染。
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "MATERIAL"
sc.display.shading.show_shadows = True
sc.display.shading.show_cavity = True
sc.display.shading.cavity_type = "BOTH"
sc.display.shading.curvature_ridge_factor = 1.4
sc.display.shading.curvature_valley_factor = 0.9
sc.render.resolution_x = 720
sc.render.resolution_y = 900
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.render.film_transparent = False
sc.world = bpy.data.worlds.new("DarkWorld")
sc.world.color = (0.012, 0.012, 0.018)

coords = [hei.matrix_world @ v.co for v in hei.data.vertices]
minx, maxx = min(p.x for p in coords), max(p.x for p in coords)
miny, maxy = min(p.y for p in coords), max(p.y for p in coords)
minz, maxz = min(p.z for p in coords), max(p.z for p in coords)
center = ((minx + maxx) / 2, (miny + maxy) / 2, (minz + maxz) / 2)
ortho = max(maxz - minz, maxx - minx) * 1.18

cam_data = bpy.data.cameras.new("HairPhysCam")
cam = bpy.data.objects.new("HairPhysCam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
cam_data.type = "ORTHO"
cam_data.ortho_scale = ortho
cam_data.clip_start = 0.01
cam_data.clip_end = 20

views = {
    "front": ((center[0], miny - 3.0, center[2]), center),
    "back": ((center[0], maxy + 3.0, center[2]), center),
    "side": ((maxx + 3.0, center[1], center[2]), center),
    "iso": ((maxx + 2.1, miny - 2.7, maxz + 0.5), center),
}
os.makedirs(OUTDIR, exist_ok=True)
for name, (loc, target) in views.items():
    cam.location = loc
    look_at(cam, target)
    sc.render.filepath = os.path.join(OUTDIR, f"hair_physics_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, sc.render.filepath)

# 输出图例/统计，页面直接读。
legend = []
for key in ORDER:
    legend.append({
        "key": key,
        "label": CATS[key]["label"],
        "note": CATS[key]["note"],
        "color": hex_color(CATS[key]["color"]),
        "vertices": vert_counts.get(key, 0),
        "faces": face_counts.get(key, 0),
    })
meta = {
    "mesh": os.path.basename(MESH),
    "object": hei.name,
    "vertexCount": len(hei.data.vertices),
    "faceCount": len(hei.data.polygons),
    "legend": legend,
    "views": ["front", "back", "side", "iso"],
    "notes": [
        "颜色按导出 mesh 当前真实主导权重计算，不是 chain 文件推测。",
        "Pc08~11/Pc35~36 虽然没有独立 chain group，但骨骼仍继承主链运动。",
        "灰白色 Head 区越大，代表越刚性；品红是权重混合过渡区。",
    ],
}
with open(os.path.join(OUTDIR, "hair_physics_assignments.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

bpy.ops.wm.save_as_mainfile(filepath=OUTBLEND)
print("SAVED", OUTBLEND)
print("COUNTS", dict(vert_counts))
