# -*- coding: utf-8 -*-
"""渲染原始 PMX 头发物理权重范围，输出到 ts-assistant mod 监控页。"""
import bpy
import collections
import json
import os
import re
import runpy
from mathutils import Vector

CFG = runpy.run_path(r"E:\mod_make\RE4_Aha\run\rebuild_v8.py")
PMX = CFG["PMX"]
OUTDIR = r"E:\code\ts-assistant\public\modref"
OUTBLEND = r"E:\mod_make\RE4_Aha\run\hair_physics_original.blend"

CATS = {
    "rigid": {"color": (0.72, 0.75, 0.78, 1), "label": "原版刚性/头骨", "note": "无显著物理骨权重，主要绑頭/身体骨"},
    "pc07": {"color": (0.92, 0.12, 0.12, 1), "label": "Pc07 主长发", "note": "原始后髪链"},
    "pc33": {"color": (0.10, 0.36, 1.00, 1), "label": "Pc33 主长发", "note": "原始后髪链"},
    "pc12": {"color": (1.00, 0.52, 0.04, 1), "label": "Pc12 侧发", "note": "原始侧长髪链"},
    "pc37": {"color": (0.02, 0.78, 0.72, 1), "label": "Pc37 侧发", "note": "原始侧长髪链"},
    "tip_r": {"color": (0.62, 0.24, 1.00, 1), "label": "Pc08~11 末端分支", "note": "原始分支物理"},
    "tip_l": {"color": (0.24, 0.88, 0.20, 1), "label": "Pc35~36 末端分支", "note": "原始分支物理"},
    "front": {"color": (1.00, 0.22, 0.68, 1), "label": "前发/侧顶", "note": "Pc04/05/28/29/30 对应原始链"},
    "otherpc": {"color": (0.95, 0.88, 0.20, 1), "label": "其他物理", "note": "其他原始物理骨"},
    "mixed": {"color": (1.00, 0.00, 1.00, 1), "label": "混合过渡", "note": "多条物理链混合，无任一链超过 45%"},
}
ORDER = list(CATS)


def cat_of_pcgroup(pcgroup):
    if pcgroup == "Pc07":
        return "pc07"
    if pcgroup == "Pc33":
        return "pc33"
    if pcgroup == "Pc12":
        return "pc12"
    if pcgroup == "Pc37":
        return "pc37"
    if pcgroup in ("Pc08", "Pc09", "Pc10", "Pc11"):
        return "tip_r"
    if pcgroup in ("Pc35", "Pc36"):
        return "tip_l"
    if pcgroup in ("Pc04", "Pc05", "Pc28", "Pc29", "Pc30"):
        return "front"
    return "otherpc"


def hex_color(rgba):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c * 255))) for c in rgba[:3])


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.preferences.addon_enable(module="mmd_tools")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.mmd_tools.import_model(filepath=PMX, scale=0.08)

pmx_arm = max((o for o in bpy.data.objects if o.type == "ARMATURE"), key=lambda o: len(o.data.bones))
mesh = max((o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups), key=lambda o: len(o.data.vertices))
mesh_name = mesh.name

from mmd_tools.core.pmx import Header as _PH, Model as _PM, FileReadStream as _PF
_fs = _PF(PMX)
_hd = _PH()
_hd.load(_fs)
_fs.setHeader(_hd)
_pmx = _PM()
_pmx.load(_fs)
_pbn = [b.name for b in _pmx.bones]
_bmode = {}
for _r in _pmx.rigids:
    if _r.bone is not None:
        _bmode[_pbn[_r.bone]] = _r.mode
_dynpmx = {n for n, m in _bmode.items() if m in (1, 2)}
_bnames = {b.name for b in pmx_arm.data.bones}


def _conv(n):
    if n in _bnames:
        return n
    if n.startswith("右") and n[1:] + ".R" in _bnames:
        return n[1:] + ".R"
    if n.startswith("左") and n[1:] + ".L" in _bnames:
        return n[1:] + ".L"
    return None


_dynbl = {}
for _n in sorted(_dynpmx):
    _c = _conv(_n)
    if _c:
        _dynbl[_c] = _n


def _pkey(n):
    m = re.match(r"^(.+?)_(\d+)_(\d+)$", n)
    if m:
        return (m.group(1) + "col" + m.group(3), int(m.group(2)))
    m = re.match(r"^(.*?)(\d+)-(\d+)$", n)
    if m:
        return (m.group(1) + m.group(2), int(m.group(3)))
    m = re.match(r"^(.*?)(\d+)$", n)
    if m:
        return (m.group(1), int(m.group(2)))
    return (n, 0)


_groups = collections.defaultdict(list)
for _bl, _pmxn in _dynbl.items():
    _k, _s = _pkey(_pmxn)
    _groups[_k].append((_s, _pmxn, _bl))

CHAINS = []
for _k in sorted(_groups):
    _items = sorted(_groups[_k])
    _ci = len(CHAINS)
    ch = {"key": _k, "pmx": [x[1] for x in _items], "pc": []}
    for _ni, (_s, _pmxn, _bl) in enumerate(_items):
        _pc = "Pc%02d_%02d" % (_ci, _ni)
        ch["pc"].append(_pc)
    CHAINS.append(ch)

pcgroup_by_bone = {}
pcnode_by_bone = {}
pmx_by_pcnode = {}
chain_info = {}
for ch in CHAINS:
    group = ch["pc"][0].split("_")[0] if ch["pc"] else ""
    chain_info[group] = {"key": ch["key"], "length": len(ch["pc"]), "bones": ch["pmx"], "positions": []}
    for _pc, _pmxn in zip(ch["pc"], ch["pmx"]):
        _bl = next((bl for bl, pmxn in _dynbl.items() if pmxn == _pmxn), None)
        if _bl:
            pcgroup_by_bone[_bl] = group
            pcnode_by_bone[_bl] = _pc
            pmx_by_pcnode[_pc] = _pmxn
            _bone = pmx_arm.data.bones.get(_bl)
            if _bone:
                chain_info[group]["positions"].append([round(x, 4) for x in (pmx_arm.matrix_world @ _bone.head_local)])

# 只保留材质「髪」的面，复制一份避免破坏导入场景。
hair = mesh.copy()
hair.data = mesh.data.copy()
bpy.context.scene.collection.objects.link(hair)
hair.name = "OriginalPMX_HairPhysics"
hair_data = hair.data
hair_slots = {i for i, m in enumerate(hair_data.materials) if m and m.name.split(".")[0] == "髪"}
if not hair_slots:
    raise RuntimeError("material 髪 not found: " + repr([m.name if m else None for m in hair_data.materials]))

import bmesh
bm = bmesh.new()
bm.from_mesh(hair_data)
dead = [f for f in bm.faces if f.material_index not in hair_slots]
bmesh.ops.delete(bm, geom=dead, context="FACES")
bm.to_mesh(hair_data)
bm.free()
hair_data.update()

vg_names = [g.name for g in hair.vertex_groups]
# 物理影响范围：不是单纯取全部权重的 dominant；只要物理骨总权重 >=15%，
# 就按最强物理链上色，这样「頭 70% + 侧发链 30%」的过渡段也能看见。
vert_cat = []
vert_group = []
vert_phys_total = []
for v in hair_data.vertices:
    scores = collections.Counter()
    group_scores = collections.Counter()
    phys_total = 0.0
    rigid_total = 0.0
    for g in v.groups:
        if g.weight <= 1e-5 or g.group >= len(vg_names):
            continue
        bname = vg_names[g.group]
        group = pcgroup_by_bone.get(bname)
        if group:
            cat = cat_of_pcgroup(group)
            scores[cat] += g.weight
            group_scores[group] += g.weight
            phys_total += g.weight
        else:
            rigid_total += g.weight
    if phys_total >= 0.15 and scores:
        cat, best = max(scores.items(), key=lambda kv: kv[1])
        if best / max(phys_total, 1e-6) < 0.45:
            cat = "mixed"
        best_group = group_scores.most_common(1)[0][0] if group_scores else ""
    else:
        cat = "rigid"
        best_group = ""
    vert_cat.append(cat)
    vert_group.append(best_group)
    vert_phys_total.append(phys_total)

hair_data.materials.clear()
mat_index = {}
for key in ORDER:
    mat = bpy.data.materials.new("ORIG_PHYS_" + key)
    mat.diffuse_color = CATS[key]["color"]
    mat.use_nodes = False
    hair_data.materials.append(mat)
    mat_index[key] = len(mat_index)

face_counts = collections.Counter()
for poly in hair_data.polygons:
    scores = collections.Counter()
    for vi in poly.vertices:
        scores[vert_cat[vi]] += 1
    cat = scores.most_common(1)[0][0]
    poly.material_index = mat_index[cat]
    face_counts[cat] += 1
vert_counts = collections.Counter(vert_cat)
group_counts = collections.Counter(g for g in vert_group if g)
group_bounds = {}
for group in sorted(group_counts):
    pts = [hair.matrix_world @ hair_data.vertices[i].co for i, g in enumerate(vert_group) if g == group]
    if pts:
        group_bounds[group] = {
            "min": [round(min(p[i] for p in pts), 4) for i in range(3)],
            "max": [round(max(p[i] for p in pts), 4) for i in range(3)],
            "center": [round(sum(p[i] for p in pts) / len(pts), 4) for i in range(3)],
        }
phys_rows = collections.defaultdict(list)
for i, cat in enumerate(vert_cat):
    if vert_phys_total[i] > 0:
        phys_rows[cat].append(vert_phys_total[i])

for obj in list(bpy.data.objects):
    if obj != hair:
        bpy.data.objects.remove(obj, do_unlink=True)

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

coords = [hair.matrix_world @ v.co for v in hair_data.vertices]
minx, maxx = min(p.x for p in coords), max(p.x for p in coords)
miny, maxy = min(p.y for p in coords), max(p.y for p in coords)
minz, maxz = min(p.z for p in coords), max(p.z for p in coords)
center = ((minx + maxx) / 2, (miny + maxy) / 2, (minz + maxz) / 2)
ortho = max(maxz - minz, maxx - minx) * 1.18

cam_data = bpy.data.cameras.new("OriginalHairPhysCam")
cam = bpy.data.objects.new("OriginalHairPhysCam", cam_data)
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
    sc.render.filepath = os.path.join(OUTDIR, f"hair_physics_original_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, sc.render.filepath)

legend = []
for key in ORDER:
    vals = phys_rows.get(key, [])
    legend.append({
        "key": key,
        "label": CATS[key]["label"],
        "note": CATS[key]["note"],
        "color": hex_color(CATS[key]["color"]),
        "vertices": vert_counts.get(key, 0),
        "faces": face_counts.get(key, 0),
        "avgPhysicsWeight": round(sum(vals) / len(vals), 3) if vals else 0,
    })
interesting_keys = set(group_counts) | {"Pc04", "Pc05", "Pc07", "Pc08", "Pc09", "Pc10", "Pc11", "Pc12", "Pc28", "Pc29", "Pc30", "Pc33", "Pc35", "Pc36", "Pc37"}
interesting = {k: chain_info[k] for k in sorted(interesting_keys) if k in chain_info}
meta = {
    "pmx": os.path.basename(PMX),
    "object": mesh_name,
    "vertexCount": len(hair_data.vertices),
    "faceCount": len(hair_data.polygons),
    "legend": legend,
    "views": ["front", "back", "side", "iso"],
    "chainInfo": interesting,
    "groupCounts": dict(sorted(group_counts.items())),
    "groupBounds": group_bounds,
    "notes": [
        "原版范围按 PMX 原始物理骨权重计算；物理骨总权重 >=15% 即按最强物理链上色。",
        "因此頭骨占主导但仍带 15%~45% 侧发链权重的过渡段也会显示为彩色。",
        "颜色分组刻意对应当前 RE 版 Pc 编号，方便和当前 mesh 权重图直接比较。",
    ],
}
with open(os.path.join(OUTDIR, "hair_physics_original.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

bpy.ops.wm.save_as_mainfile(filepath=OUTBLEND)
print("SAVED", OUTBLEND)
print("COUNTS", dict(vert_counts))
print("CHAININFO", json.dumps(interesting, ensure_ascii=False))
