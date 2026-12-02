# -*- coding: utf-8 -*-
# 渲染无物理版网格的绑骨分区图 → ts-assistant/public/modref/aha_zone_*.png
import bpy, sys, os, io, collections, math, json
from mathutils import Vector
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

MESH = r"E:\mod_make\RE4_Aha\run\out_nophys\cha000_00.mesh.221108797"
OUTDIR = r"E:\code\ts-assistant\public\modref"
os.makedirs(OUTDIR, exist_ok=True)

# 绑骨分区配色
ZONES = [
    ("Head",      "#e03333", "头/发根部", lambda n: n == "Head"),
    ("Neck_1",    "#ff8c1a", "颈后发",   lambda n: n == "Neck_1"),
    ("Hip",       "#3380e0", "髋·裙后",  lambda n: n == "Hip"),
    ("Spine_0",   "#8a33e0", "腰·裙摆",  lambda n: n == "Spine_0"),
    ("Spine_1",   "#c133e0", "腰上",    lambda n: n == "Spine_1"),
    ("Spine_2",   "#33c2e0", "胸",      lambda n: n == "Spine_2"),
    ("L_Arm",     "#1ad933", "左臂/左袖", lambda n: n.startswith("L_") and ("Arm" in n or "Shoulder" in n or "Hand" in n)),
    ("R_Arm",     "#99ff33", "右臂/右袖", lambda n: n.startswith("R_") and ("Arm" in n or "Shoulder" in n or "Hand" in n)),
    ("L_Leg",     "#595959", "左腿",    lambda n: n.startswith("L_") and ("Thigh" in n or "Shin" in n or "Foot" in n or "Toe" in n)),
    ("R_Leg",     "#8c8c8c", "右腿",    lambda n: n.startswith("R_") and ("Thigh" in n or "Shin" in n or "Foot" in n or "Toe" in n)),
]
def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4)) + (1.0,)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.re_mesh.importfile(filepath=MESH, directory=os.path.dirname(MESH),
                           files=[{"name": os.path.basename(MESH)}], loadMaterials=False)

zone_stat = collections.Counter()
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    idx2name = {vg.index: vg.name for vg in o.vertex_groups}
    domz = []
    for v in o.data.vertices:
        if v.groups:
            g = max(v.groups, key=lambda x: x.weight)
            nm = idx2name.get(g.group, "")
        else:
            nm = ""
        zname = "other"
        for zn, _, _, fn in ZONES:
            if fn(nm):
                zname = zn
                break
        domz.append(zname)
        zone_stat[(o.name, zname)] += 1
    # 顶点色(直接/loop 色属性)
    if "zone" in o.data.color_attributes:
        o.data.color_attributes.remove(o.data.color_attributes["zone"])
    ca = o.data.color_attributes.new("zone", "BYTE_COLOR", "CORNER")
    colors = {zn: hex2rgb(hx) for zn, hx, _, _ in ZONES}
    colors["other"] = (1.0, 0.0, 1.0, 1.0)
    # loop vertex_index
    lv = [l.vertex_index for l in o.data.loops]
    flat = []
    for li in range(len(o.data.loops)):
        flat.extend(colors.get(domz[lv[li]], colors["other"]))
    ca.data.foreach_set("color", flat)

# 渲染设置: workbench 顶点色
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"
sc.display.shading.color_type = "VERTEX"
sc.display.shading.show_shadows = False
sc.display.shading.show_cavity = False
sc.render.resolution_x = 720
sc.render.resolution_y = 960
sc.render.film_transparent = False
world = bpy.data.worlds.new("w") if not bpy.data.worlds else bpy.data.worlds[0]
sc.world = world
world.color = (0.05, 0.05, 0.06)

# 相机环绕: 角色高约1.75, 中心z0.9
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
cam_data.type = "ORTHO"
cam_data.ortho_scale = 2.0
cam_data.clip_end = 100

def look_at(c, target):
    d = target - c.location
    c.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

# 判朝向: 采样脚跟/脚尖顶点avg x/z 忽略, 直接渲三视角
views = {
    "front": Vector((0, -4, 0.9)),
    "back":  Vector((0, 4, 0.9)),
    "side":  Vector((4, 0, 0.9)),
}
target = Vector((0, 0, 0.9))
for vn, pos in views.items():
    cam.location = pos
    look_at(cam, target)
    sc.render.filepath = os.path.join(OUTDIR, "aha_zone_%s.png" % vn)
    bpy.ops.render.render(write_still=True)
    print("RENDER", vn, os.path.getsize(sc.render.filepath))

# 统计输出
agg = collections.Counter()
for (slot, z), n in zone_stat.items():
    agg[z] += n
json.dump({"zone_verts": agg.most_common(),
           "slots": {f"{s}|{z}": n for (s, z), n in zone_stat.items()}},
          open(r"E:\mod_make\RE4_Aha\run\zone_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ZONES", agg.most_common())
print("DONE")
