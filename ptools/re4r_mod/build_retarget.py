"""用 PMX 替换里昂身体。在 Blender 里跑这一个文件：绑骨架、缩身高、转肘、摆指骨、把手送向枪，并写出网格和 cha000.skeleton.5。

不传参数时用下面的菲谢尔默认路径。传参仍是：
blender --background --python build_retarget.py -- donor.mesh pmx out.mesh manifest.json rest.png
"""
import bpy, os, sys, json, collections, math, shutil, subprocess, re
from mathutils import Matrix, Quaternion, Vector

DEFAULTS = [
    r"E:\mod_make\RE4_Fischl\guide_run\DuskJianghu\natives\STM\_Chainsaw\Character\ch\cha0\cha000\00\cha000_00.mesh.221108797",
    r"E:\edge下载\【菲谢尔皮肤】_by_原神_66d10db47c0a7ba5b3c4109f23999b9f\菲谢尔.pmx",
    r"E:\mod_make\RE4_Fischl\guide_run\out\cha000_00.mesh.221108797",
    r"E:\mod_make\RE4_Fischl\guide_run\manifest.json",
    r"E:\mod_make\RE4_Fischl\guide_run\out\rest.png",
]
DONOR, PMX, OUT, MANIFEST, PNG = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else DEFAULTS
SKEL_SRC = r"E:\mod_make\RE4_Fischl\guide_run\DuskJianghu\natives\STM\_Chainsaw\Character\ch\cha0\cha000.skeleton.5"
GAME_CHA = r"G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\natives\STM\_Chainsaw\Character\ch\cha0"
TARGET_H = 1.55
CORE = {
    "Hip", "Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1", "Head",
    "L_Shoulder", "L_UpperArm", "L_Forearm", "L_Hand",
    "L_Thumb1", "L_Thumb2", "L_Thumb3",
    "L_IndexF1", "L_IndexF2", "L_IndexF3",
    "L_MiddleF1", "L_MiddleF2", "L_MiddleF3",
    "L_RingF1", "L_RingF2", "L_RingF3",
    "L_PinkyF1", "L_PinkyF2", "L_PinkyF3",
    "R_Shoulder", "R_UpperArm", "R_Forearm", "R_Hand",
    "R_Thumb1", "R_Thumb2", "R_Thumb3",
    "R_IndexF1", "R_IndexF2", "R_IndexF3",
    "R_MiddleF1", "R_MiddleF2", "R_MiddleF3",
    "R_RingF1", "R_RingF2", "R_RingF3",
    "R_PinkyF1", "R_PinkyF2", "R_PinkyF3",
    "L_Thigh", "L_Shin", "L_Foot", "L_Toe",
    "R_Thigh", "R_Shin", "R_Foot", "R_Toe",
}
RULES = [
    ("つま先", "Toe", True), ("足首", "Foot", True), ("ひざ", "Shin", True),
    ("親指２", "Thumb3", True), ("親指2", "Thumb3", True),
    ("親指１", "Thumb2", True), ("親指1", "Thumb2", True),
    ("親指０", "Thumb1", True), ("親指0", "Thumb1", True),
    ("人指３", "IndexF3", True), ("人指3", "IndexF3", True),
    ("人指２", "IndexF2", True), ("人指2", "IndexF2", True),
    ("人指１", "IndexF1", True), ("人指1", "IndexF1", True),
    ("中指３", "MiddleF3", True), ("中指3", "MiddleF3", True),
    ("中指２", "MiddleF2", True), ("中指2", "MiddleF2", True),
    ("中指１", "MiddleF1", True), ("中指1", "MiddleF1", True),
    ("薬指３", "RingF3", True), ("薬指3", "RingF3", True),
    ("薬指２", "RingF2", True), ("薬指2", "RingF2", True),
    ("薬指１", "RingF1", True), ("薬指1", "RingF1", True),
    ("小指３", "PinkyF3", True), ("小指3", "PinkyF3", True),
    ("小指２", "PinkyF2", True), ("小指2", "PinkyF2", True),
    ("小指１", "PinkyF1", True), ("小指1", "PinkyF1", True),
    ("手首", "Hand", True), ("ひじ", "Forearm", True),
    ("腕捩", None, True), ("手捩", None, True), ("腕", "UpperArm", True),
    ("肩", "Shoulder", True),
    ("上半身2", "Spine_2", False), ("上半身２", "Spine_2", False),
    ("上半身1", "Spine_1", False), ("上半身１", "Spine_1", False),
    ("上半身", "Spine_0", False), ("首", "Neck_1", False),
    ("頭", "Neck_1", False), ("下半身", "Hip", False),
    ("センター", "Hip", False), ("グルーブ", "Hip", False),
    ("腰", "Hip", False), ("足", "Thigh", True), ("髪", "Neck_1", False),
]
IGNORE = {"mmd_edge_scale", "mmd_vertex_order"}

def side_of(name):
    if name.endswith(".L") or name.endswith("_L"):
        return "L_"
    if name.endswith(".R") or name.endswith("_R"):
        return "R_"
    return ""

SLV_RE = re.compile(r"袖AA_(\d+)_(\d+)\.([LR])$")


def match_bone(name):
    low = name.lower()
    side = side_of(name)
    m = SLV_RE.match(name)
    if m:
        # 挂袖骨阵不压扁：保留为 Slv{L,R}_r_c 附加骨，靠 chain 物理驱动
        return f"Slv{m.group(3)}_{int(m.group(1))}_{m.group(2)}"
    if "hair" in low or "髪" in name:
        return "Neck_1"
    if "sleeve" in low or "肩C" in name or "肩Ｃ" in name:
        return (side or "L_") + "UpperArm"
    if "wing" in low:
        return "Spine_2"
    for key, suffix, sided in RULES:
        if key not in name:
            continue
        if suffix is None:
            return None
        cand = (side + suffix) if sided else suffix
        return cand if cand in CORE else suffix
    return None

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.preferences.addon_enable(module="mmd_tools")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.re_mesh.importfile(
    filepath=DONOR, directory=os.path.dirname(DONOR),
    files=[{"name": os.path.basename(DONOR)}], loadMaterials=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    bpy.data.objects.remove(o, do_unlink=True)
core = []
for b in arm.data.bones:
    if b.name not in CORE:
        continue
    core.append((b.name, arm.matrix_world @ b.head_local))

bpy.ops.mmd_tools.import_model(filepath=PMX, scale=0.08)
scene_coll = bpy.context.scene.collection
for o in list(bpy.data.objects):
    if o.name in scene_coll.objects:
        continue
    for c in list(o.users_collection):
        c.objects.unlink(o)
    scene_coll.objects.link(o)
    o.hide_set(False)
pmx_arm = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o != arm)
meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups]
caps = [o for o in bpy.data.objects if o.type == "MESH" and not o.vertex_groups]
print("KEEP", [(o.name, len(o.data.vertices)) for o in meshes], "DROP_CAPS", len(caps), sum(len(o.data.vertices) for o in caps))
for o in caps:
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = max(meshes, key=lambda o: len(o.data.vertices))
if len(meshes) > 1:
    bpy.ops.object.join()
char = bpy.context.view_layer.objects.active
char.name = "CHAR"
char.data = char.data.copy()
bpy.context.view_layer.objects.active = char
while char.data.shape_keys:
    char.shape_key_remove(char.data.shape_keys.key_blocks[0])
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

zs = sorted((char.matrix_world @ v.co).z for v in char.data.vertices)
n = max(1, int(len(zs) * 0.002))
factor = TARGET_H / max(1e-4, zs[-n] - zs[n])
char.scale *= factor
pmx_arm.scale *= factor
bpy.context.view_layer.objects.update()
zs = [(char.matrix_world @ v.co).z for v in char.data.vertices]
xs = [(char.matrix_world @ v.co).x for v in char.data.vertices]
ys = [(char.matrix_world @ v.co).y for v in char.data.vertices]
dx = -((min(xs) + max(xs)) / 2)
dy = -((min(ys) + max(ys)) / 2)
dz = -min(zs)
for o in (char, pmx_arm):
    o.location.x += dx
    o.location.y += dy
    o.location.z += dz
bpy.context.view_layer.objects.update()
bpy.ops.object.select_all(action="DESELECT")
char.select_set(True)
pmx_arm.select_set(True)
bpy.context.view_layer.objects.active = char
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
print("HEIGHT", max(v.co.z for v in char.data.vertices) - min(v.co.z for v in char.data.vertices))

cache = {}
def resolve(bone):
    if bone is None:
        return "Hip"
    if bone.name in cache:
        return cache[bone.name]
    hit = match_bone(bone.name)
    if hit:
        cache[bone.name] = hit
        return hit
    if bone.parent:
        parent_hit = resolve(bone.parent)
        cache[bone.name] = parent_hit
        return parent_hit
    cache[bone.name] = "Hip"
    return "Hip"

bone_map = {}
for b in pmx_arm.data.bones:
    bone_map[b.name] = resolve(b)
used = collections.Counter(bone_map.values())
print("BONE_MAP", used.most_common(10))

# 袖骨阵：PMX 的 袖AA_r_c.[LR]（16行×7列/侧）原样收进 RE4 骨架。
# 行0挂腕骨（resolve→UpperArm，锚点在肘旁），行间父子成链——游戏 chain
# 物理沿父链解算，挂袖才有裙摆同款垂摆，不再整片死绑上臂。
_arm_winv = arm.matrix_world.inverted()
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
_eb = arm.data.edit_bones
_slv_new = 0
for _s in "LR":
    for _r in range(16):
        for _c in range(7):
            _pb = pmx_arm.data.bones.get(f"袖AA_{_r}_{_c}.{_s}")
            _name = f"Slv{_s}_{_r}_{_c}"
            if _pb is None or _name in _eb:
                continue
            _nb = _eb.new(_name)
            _nb.head = _arm_winv @ (pmx_arm.matrix_world @ _pb.head_local)
            _nb.tail = _arm_winv @ (pmx_arm.matrix_world @ _pb.tail_local)
            if _r > 0:
                _nb.parent = _eb[f"Slv{_s}_{_r - 1}_{_c}"]
            else:
                _pn = resolve(_pb.parent) if _pb.parent else None
                _nb.parent = _eb.get(_pn) or _eb[f"{_s}_UpperArm"]
            _slv_new += 1
bpy.ops.object.mode_set(mode="OBJECT")
print("SLV_BONES", _slv_new)

IGNORE = {"mmd_edge_scale", "mmd_vertex_order"}
vg_names = [g.name for g in char.vertex_groups]
vg_to = []
for name in vg_names:
    if name in IGNORE or name not in bone_map:
        vg_to.append(None)
    else:
        vg_to.append(bone_map[name])
acc = [collections.Counter() for _ in range(len(char.data.vertices))]
for v in char.data.vertices:
    if not v.groups:
        acc[v.index]["Hip"] = 1.0
        continue
    for g in v.groups:
        if g.weight <= 1e-5 or g.group >= len(vg_to) or vg_to[g.group] is None:
            continue
        acc[v.index][vg_to[g.group]] += g.weight
for vg in list(char.vertex_groups):
    char.vertex_groups.remove(vg)
need = set()
for bucket in acc:
    for name, _ in (bucket.most_common(8) or [("Hip", 1)]):
        need.add(name)
groups = {name: char.vertex_groups.new(name=name) for name in need}
dom = collections.Counter()
for v in char.data.vertices:
    bucket = acc[v.index] or collections.Counter({"Hip": 1.0})
    top = bucket.most_common(8)
    tot = sum(w for _, w in top) or 1
    for name, w in top:
        groups[name].add([v.index], w / tot, "REPLACE")
    dom[top[0][0]] += 1
print("DOMINANT", dom.most_common(12))
for mat in char.data.materials:
    if not mat or not mat.use_nodes:
        continue
    for n in mat.node_tree.nodes:
        if n.type != "TEX_IMAGE" or not n.image:
            continue
        link = n.inputs.get("Vector")
        src = link.links[0].from_node if link and link.is_linked else None
        uvname = getattr(src, "uv_map", "") if src else ""
        print("TEXNODE", mat.name, os.path.basename(n.image.filepath or n.image.name), getattr(src, "type", None), uvname)
bpy.data.objects.remove(pmx_arm, do_unlink=True)

# 只留材质节点真正采样的那一层 UV。
wanted = None
for mat in char.data.materials:
    if not mat or not mat.use_nodes:
        continue
    for n in mat.node_tree.nodes:
        if n.type != "TEX_IMAGE":
            continue
        link = n.inputs.get("Vector")
        if not link or not link.is_linked:
            continue
        src = link.links[0].from_node
        if getattr(src, "uv_map", ""):
            wanted = src.uv_map
            break
    if wanted:
        break
if wanted and wanted in char.data.uv_layers:
    char.data.uv_layers.active = char.data.uv_layers[wanted]
print("UV_KEEP", wanted or char.data.uv_layers[0].name)
while len(char.data.uv_layers) > 1:
    victim = char.data.uv_layers[-1] if char.data.uv_layers[-1] != char.data.uv_layers.active else char.data.uv_layers[0]
    char.data.uv_layers.remove(victim)
print("UVS", [uv.name for uv in char.data.uv_layers])

def align_arm(side):
    keys = ("UpperArm", "Forearm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky")
    idxs = []
    for v in char.data.vertices:
        if not v.groups:
            continue
        best = max(v.groups, key=lambda g: g.weight)
        if best.group >= len(char.vertex_groups):
            continue
        n = char.vertex_groups[best.group].name
        if n.startswith(side) and any(k in n for k in keys):
            idxs.append(v.index)
    if len(idxs) < 80:
        print("ARM_SKIP", side, len(idxs))
        return
    pivot = arm.matrix_world @ arm.data.bones[f"{side}UpperArm"].head_local
    target = arm.matrix_world @ arm.data.bones[f"{side}Hand"].head_local
    hands = [i for i in idxs if "Hand" in dominant_name(char.data.vertices[i])]
    if len(hands) < 10:
        hands = idxs
    cur = sum((char.data.vertices[i].co for i in hands), Vector()) / len(hands) - pivot
    dst = target - pivot
    if cur.length < 1e-4 or dst.length < 1e-4:
        return
    # 只绕前后轴，在身体侧面把胳膊抬到和手骨同一高度，避免从胸前绕过去。
    delta = math.atan2(dst.x, dst.z) - math.atan2(cur.x, cur.z)
    while delta > math.pi:
        delta -= math.tau
    while delta < -math.pi:
        delta += math.tau
    print(f"ARM {side} verts {len(idxs)} deg {delta*57.3:.1f}")
    rot = Matrix.Rotation(delta, 4, "Y")
    for i in idxs:
        co = char.data.vertices[i].co
        char.data.vertices[i].co = pivot + rot @ (co - pivot)
    cur = sum((char.data.vertices[i].co for i in hands), Vector()) / len(hands) - pivot
    reach = dst.length / max(1e-4, cur.length)
    print(f"ARM {side} reach {reach:.3f}")
    if abs(reach - 1.0) < 0.02:
        return
    for i in idxs:
        co = char.data.vertices[i].co
        char.data.vertices[i].co = pivot + (co - pivot) * reach

FIT_K = 1.0

def fit_to_skeleton():
    """先把头脚贴到骨头上，记下拉长倍数。后面网格和外部骨架按同一个倍数缩回去。"""
    global FIT_K
    def cent(pred):
        pts = [v.co.copy() for v in char.data.vertices if pred(dominant_name(v))]
        if len(pts) < 30:
            return None
        return sum(pts, Vector()) / len(pts)

    head_c = cent(lambda n: n in ("Head", "Neck_0", "Neck_1"))
    hip_c = cent(lambda n: n == "Hip")
    foot_c = cent(lambda n: n in ("L_Foot", "R_Foot", "L_Toe", "R_Toe"))
    if head_c is None or hip_c is None:
        print("FIT_SKIP")
        return
    head_b = bone_pos("Head")
    hip_b = bone_pos("Hip")
    foot_b = (bone_pos("L_Foot") + bone_pos("R_Foot")) * 0.5
    foot_z = foot_c.z if foot_c is not None else min(v.co.z for v in char.data.vertices)
    mesh_span = max(0.2, head_c.z - foot_z)
    bone_span = max(0.2, head_b.z - foot_b.z)
    scale = bone_span / mesh_span
    FIT_K = scale
    for v in char.data.vertices:
        v.co.x *= scale
        v.co.y *= scale
        v.co.z = foot_b.z + (v.co.z - foot_z) * scale
    bpy.context.view_layer.update()
    head_c = cent(lambda n: n in ("Head", "Neck_0", "Neck_1"))
    hip_c = cent(lambda n: n == "Hip")
    foot_c = cent(lambda n: n in ("L_Foot", "R_Foot", "L_Toe", "R_Toe"))
    z0, z1 = hip_c.z, head_c.z
    dy0 = hip_b.y - hip_c.y
    dy1 = head_b.y - head_c.y
    span = z1 - z0 if abs(z1 - z0) > 1e-4 else 1.0
    foot_y = foot_b.y
    dy_foot = (foot_y - foot_c.y) if foot_c is not None else dy0
    z_foot = foot_c.z if foot_c is not None else foot_b.z
    span_leg = z0 - z_foot if abs(z0 - z_foot) > 1e-4 else 1.0
    for v in char.data.vertices:
        if v.co.z <= z0:
            t = max(0.0, min(1.0, (v.co.z - z_foot) / span_leg))
            v.co.y += dy_foot * (1.0 - t) + dy0 * t
        else:
            t = max(0.0, min(1.0, (v.co.z - z0) / span))
            v.co.y += dy0 * (1.0 - t) + dy1 * t
    head_c = cent(lambda n: n in ("Head", "Neck_0", "Neck_1"))
    hip_c = cent(lambda n: n == "Hip")
    print(f"FIT scale {scale:.3f} arm {tuple(round(x, 3) for x in arm.scale)} head {head_c.y:.3f},{head_c.z:.3f} bone {head_b.y:.3f},{head_b.z:.3f} hip {hip_c.y:.3f},{hip_c.z:.3f} bone {hip_b.y:.3f},{hip_b.z:.3f}")

def bone_pos(name, tail=False):
    b = arm.data.bones[name]
    return arm.matrix_world @ (b.tail_local if tail else b.head_local)

def dominant_name(v):
    if not v.groups:
        return "Hip"
    g = max(v.groups, key=lambda x: x.weight)
    return char.vertex_groups[g.group].name

fit_to_skeleton()
align_arm("L_")
align_arm("R_")

def shrink_applied(target_h=1.62):
    """网格和骨架一起缩到目标身高，再把缩放应用进骨骼，导出时物体缩放仍是 1。"""
    zs = [v.co.z for v in char.data.vertices]
    current = max(zs) - min(zs)
    k = target_h / max(0.2, current)
    for v in char.data.vertices:
        v.co *= k
    arm.scale = tuple(x * k for x in arm.scale)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    if arm.data.users > 1:
        arm.data = arm.data.copy()
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.context.view_layer.update()
    head = bone_pos("Head")
    top = max(v.co.z for v in char.data.vertices) - min(v.co.z for v in char.data.vertices)
    print(f"SHRINK k {k:.4f} arm {tuple(round(x, 3) for x in arm.scale)} head {head.z:.3f} mesh_h {top:.3f}")
    return k

SHRINK_K = 1.0
SEATED_BONES = []

def rotate_elbow(side):
    """绕肘关节转动前臂骨，让手掌骨落到模型手掌上。不改手部顶点。"""
    elbow_name = f"{side}Forearm"
    hand_name = f"{side}Hand"
    ids = [v.index for v in char.data.vertices if dominant_name(v) == hand_name]
    if len(ids) < 20 or elbow_name not in arm.data.bones:
        print("ELBOW_SKIP", side, len(ids))
        return
    elbow = bone_pos(elbow_name)
    hand = bone_pos(hand_name)
    palm = sum((char.data.vertices[i].co for i in ids), Vector()) / len(ids)
    cur = hand - elbow
    dst = palm - elbow
    if cur.length < 1e-4 or dst.length < 1e-4:
        return
    quat = cur.rotation_difference(dst)
    deg = quat.angle * 57.2958
    print(f"ELBOW {side} deg {deg:.2f} gap {(hand - palm).length:.4f}")
    if deg < 0.4:
        return
    rot = quat.to_matrix().to_4x4()
    world = Matrix.Translation(elbow) @ rot @ Matrix.Translation(-elbow)
    local = arm.matrix_world.inverted() @ world @ arm.matrix_world
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    bones = [eb[elbow_name]]
    stack = list(eb[elbow_name].children)
    while stack:
        bone = stack.pop()
        bones.append(bone)
        stack.extend(list(bone.children))
    for bone in bones:
        bone.use_connect = False
    for bone in bones:
        bone.transform(local, scale=False, roll=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    print(f"ELBOW {side} after {(bone_pos(hand_name) - palm).length:.4f}")

# 手枪挂在 Hand_end → Wep 上，跟着前臂一起转。先把掌骨转到掌心，枪才会落进手里。

def finger_centroid(name):
    """丢掉离中位太远的权重，避免手套把指骨拉走。"""
    pts = [v.co.copy() for v in char.data.vertices if dominant_name(v) == name]
    if len(pts) < 8:
        return None
    xs = sorted(p.x for p in pts)
    ys = sorted(p.y for p in pts)
    zs = sorted(p.z for p in pts)
    mid = len(pts) // 2
    center = Vector((xs[mid], ys[mid], zs[mid]))
    near = [p for p in pts if (p - center).length < 0.04]
    use = near if len(near) >= 8 else pts
    return sum(use, Vector()) / len(use)

def seat_finger(names):
    """不挪顶点，也不改指骨朝向。只把骨节平移到模型上，弯曲轴仍是游戏原来的。"""
    cents = []
    for name in names:
        if name not in arm.data.bones:
            print("FINGER_MISSING", name)
            return
        cen = finger_centroid(name)
        if cen is None:
            print("FINGER_SKIP", name)
            return
        cents.append(arm.matrix_world.inverted() @ char.matrix_world @ cen)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for name in names:
        eb[name].use_connect = False
    orig = [eb[n].head.copy() for n in names]
    dirs = []
    for i in range(len(names) - 1):
        step = orig[i + 1] - orig[i]
        dirs.append(step.normalized() if step.length > 1e-5 else Vector((1.0, 0.0, 0.0)))
    dirs.append(dirs[-1])
    old_tip = orig[-1].copy()
    for i, name in enumerate(names):
        bone = eb[name]
        if i + 1 < len(cents):
            mesh_step = cents[i + 1] - cents[i]
        else:
            mesh_step = cents[i] - cents[i - 1]
        along = dirs[i]
        if mesh_step.length > 1e-5 and along.angle(mesh_step) < 0.6:
            target = cents[i] - along * (mesh_step.length * 0.5)
        else:
            target = cents[i]
        delta = target - bone.head
        bone.head += delta
        bone.tail += delta
    delta = eb[names[-1]].head - old_tip
    stack = list(eb[names[-1]].children)
    while stack:
        bone = stack.pop()
        if bone.name in names:
            continue
        bone.use_connect = False
        bone.head += delta
        bone.tail += delta
        stack.extend(list(bone.children))
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    SEATED_BONES.extend(names)
    gap = (bone_pos(names[0]) - (char.matrix_world @ finger_centroid(names[0]))).length
    print(f"FINGER {names[0]} root_gap {gap:.4f}")

def seat_hands():
    for side in ("L_", "R_"):
        chains = [
            [f"{side}Thumb{i}" for i in (1, 2, 3)],
            [f"{side}IndexF{i}" for i in (1, 2, 3)],
            [f"{side}MiddleF{i}" for i in (1, 2, 3)],
            [f"{side}RingF{i}" for i in (1, 2, 3)],
            [f"{side}PinkyF{i}" for i in (1, 2, 3)],
        ]
        for names in chains:
            seat_finger(names)

rotate_elbow("L_")
rotate_elbow("R_")
seat_hands()
SEATED_BONES.extend(["L_Forearm", "R_Forearm"])
# 网格已被拉到里昂身高。顶点、网格骨架、外部骨架用同一个倍数缩回，游戏才不会再拉长。
if FIT_K > 1.01:
    zs_now = [v.co.z for v in char.data.vertices]
    current_h = max(zs_now) - min(zs_now)
    SHRINK_K = shrink_applied(current_h / FIT_K)
else:
    print("SHRINK skipped fit", round(FIT_K, 4))

# 握枪动作会写死 Wep 的位移，改武器骨游戏里不动。把手和手指沿枪的方向送出 5cm。
GUN_REACH = {
    "L_": Vector((0.0445, -0.0051, -0.0223)),
    "R_": Vector((-0.0440, -0.0050, -0.0231)),
}

def reach_for_gun():
    held = ("Hand", "Thumb", "Index", "Middle", "Ring", "Pinky")
    for side, delta in GUN_REACH.items():
        elbow = bone_pos(side + "Forearm")
        wrist = bone_pos(side + "Hand")
        axis = wrist - elbow
        denom = axis.length_squared or 1.0
        n_hand = n_arm = 0
        for v in char.data.vertices:
            name = dominant_name(v)
            if not name.startswith(side):
                continue
            if any(k in name for k in held):
                v.co += delta
                n_hand += 1
            elif "Forearm" in name:
                t = max(0.0, min(1.0, (v.co - elbow).dot(axis) / denom))
                v.co += delta * t
                n_arm += 1
        bpy.context.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        local_delta = arm.matrix_world.inverted().to_3x3() @ delta
        for bone in arm.data.edit_bones:
            if not bone.name.startswith(side):
                continue
            if not any(k in bone.name for k in ("Thumb", "Index", "Middle", "Ring", "Pinky")):
                continue
            bone.head += local_delta
            bone.tail += local_delta
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()
        print(f"GUN_REACH {side} hand {n_hand} forearm {n_arm}")

reach_for_gun()

def set_only(v, name):
    set_blend(v, [(name, 1.0)])

def set_blend(v, pairs):
    for g in list(v.groups):
        char.vertex_groups[g.group].remove([v.index])
    tot = sum(w for _, w in pairs) or 1.0
    for name, w in pairs:
        vg = char.vertex_groups.get(name) or char.vertex_groups.new(name=name)
        vg.add([v.index], w / tot, "REPLACE")

moved_boot = 0
for v in char.data.vertices:
    p = v.co
    if p.z > 0.16:
        continue
    domn = dominant_name(v)
    side = "L_" if domn.startswith("L_") else "R_" if domn.startswith("R_") else ""
    if not side:
        continue
    is_leg = "Thigh" in domn or "Shin" in domn
    # 鞋底前掌（y<0）主导是 Foot/Toe 但仍挂小腿混合权重的顶点也要收干净
    is_sole = p.y < 0.0 and ("Foot" in domn or "Toe" in domn)
    if not is_leg and not is_sole:
        continue
    foot, toe = side + "Foot", side + "Toe"
    set_only(v, foot)
    moved_boot += 1
print("BOOT_FIX", moved_boot)
dom2 = collections.Counter(dominant_name(v) for v in char.data.vertices)
print("DOMINANT2", dom2.most_common(14))
arm_w = {n: c for n, c in sorted(dom2.items()) if n[:2] in ("L_", "R_") and any(k in n for k in ("Shoulder", "Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky"))}
print("ARM_WEIGHTS", arm_w)

def render_pose(path, poses, view="front"):
    probe = char.copy()
    probe.data = char.data.copy()
    scene_coll.objects.link(probe)
    m = probe.modifiers.new("arm", "ARMATURE")
    m.object = arm
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
    for name, eul in poses:
        arm.pose.bones[name].rotation_euler = eul
    bpy.context.view_layer.update()
    ev = probe.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = bpy.data.meshes.new_from_object(ev)
    vis = bpy.data.objects.new("vis", me)
    scene_coll.objects.link(vis)
    mat = bpy.data.materials.new("s" + os.path.basename(path))
    mat.diffuse_color = (0.9, 0.66, 0.7, 1)
    vis.data.materials.append(mat)
    dots = []
    if view == "side":
        for name in ("Hip", "Spine_2", "Head", "L_UpperArm", "L_Hand", "L_Thigh", "L_Foot"):
            p = arm.matrix_world @ arm.data.bones[name].head_local
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=p)
            dot = bpy.context.view_layer.objects.active
            dot.name = "dot_" + name
            dots.append(dot)
    xs = [v.co.x for v in vis.data.vertices]
    ys = [v.co.y for v in vis.data.vertices]
    zs = [v.co.z for v in vis.data.vertices]
    for dot in dots:
        xs.append(dot.location.x)
        ys.append(dot.location.y)
        zs.append(dot.location.z)
    print(f"SPAN {os.path.basename(path)} {max(xs)-min(xs):.2f} {max(ys)-min(ys):.2f} {max(zs)-min(zs):.2f}")
    light = bpy.data.objects.new("L"+os.path.basename(path), bpy.data.lights.new("L"+os.path.basename(path), "SUN"))
    light.data.energy = 6
    light.rotation_euler = (0.8, 0.15, 0.4)
    scene_coll.objects.link(light)
    cam_data = bpy.data.cameras.new("C"+os.path.basename(path))
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("C"+os.path.basename(path), cam_data)
    scene_coll.objects.link(cam)
    if view == "side":
        cam.location = (max(xs) + 3, (min(ys)+max(ys))/2, (min(zs)+max(zs))/2)
        cam.rotation_euler = (1.5708, 0, 1.5708)
    else:
        cam.location = ((min(xs)+max(xs))/2, min(ys)-3, (min(zs)+max(zs))/2)
        cam.rotation_euler = (1.5708, 0, 0)
    cam_data.ortho_scale = max(max(zs)-min(zs), max(xs)-min(xs), 1.2) * 1.25
    scene = bpy.context.scene
    scene.camera = cam
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 480
    scene.render.resolution_y = 800
    scene.render.filepath = path
    scene.render.image_settings.file_format = "PNG"
    for o in list(scene_coll.objects):
        o.hide_render = True
    vis.hide_render = False
    light.hide_render = False
    for dot in dots:
        dot.hide_render = False
    bpy.ops.render.render(write_still=True)
    for o in scene_coll.objects:
        o.hide_render = False
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.data.objects.remove(probe, do_unlink=True)
    bpy.data.objects.remove(vis, do_unlink=True)
    print("RENDERED", path)

render_pose(PNG, [])
render_pose(PNG.replace(".png", "_side.png"), [], "side")
render_pose(PNG.replace(".png", "_head.png"), [
    ("Spine_2", (0.15, 0.0, 0.0)),
    ("Neck_0", (0.45, 0.0, 0.2)),
    ("Neck_1", (0.35, 0.0, 0.15)),
    ("Head", (0.4, 0.2, 0.3)),
])
render_pose(PNG.replace(".png", "_foot.png"), [
    ("L_Thigh", (1.2, 0.0, 0.15)),
    ("L_Shin", (-1.1, 0.0, 0.0)),
    ("L_Foot", (0.7, 0.0, 0.0)),
    ("R_Thigh", (-0.4, 0.0, -0.1)),
])

with open(MANIFEST, encoding="utf-8") as f:
    manifest = json.load(f)
png_to_name = {e["png"]: e["name"] for e in manifest if e.get("png") and e.get("name")}
none_names = [e["name"] for e in manifest if not e.get("png") and e.get("name")]
none_i = 0
# manifest 里带 mat/slot/tile 条目时走按材质名映射：mat -> (槽名, 图集 tile[x,y,w,h])。
MAT_SLOT = {}
for e in manifest:
    if e.get("mat") and e.get("slot"):
        MAT_SLOT[e["mat"]] = (e["slot"], e.get("tile"))

def albedo_of(mat):
    if not mat or not mat.use_nodes:
        return ""
    eye_names = {"瞳.png", "目光.png", "目光3.png", "目2.png", "eye_s.png", "sp2_6.png"}
    best, best_sz = "", -1
    eye = ""
    for n in mat.node_tree.nodes:
        if n.type != "TEX_IMAGE" or not n.image or not n.image.filepath:
            continue
        fp = bpy.path.abspath(n.image.filepath)
        base = os.path.basename(fp).lower()
        if base in eye_names and os.path.isfile(fp):
            eye = fp
            continue
        if "toon" in base or not os.path.isfile(fp):
            continue
        sz = os.path.getsize(fp)
        if sz > best_sz:
            best, best_sz = fp, sz
    return eye or best

orig = list(char.data.materials)
face_idx = [min(p.material_index, max(0, len(orig)-1)) for p in char.data.polygons]
char.data.materials.clear()
for i, src in enumerate(orig):
    m = src.copy()
    m.name = f"HOLD{i:02d}"
    m["src_name"] = src.name
    char.data.materials.append(m)
for p, idx in zip(char.data.polygons, face_idx):
    p.material_index = idx
bpy.context.view_layer.objects.active = char
char.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.separate(type="MATERIAL")
bpy.ops.object.mode_set(mode="OBJECT")
def is_helper_map(png):
    if not png:
        return False
    norm = png.replace("/", "\\").lower()
    base = os.path.basename(norm)
    if "\\spa\\" in norm or "\\sph\\" in norm or base.endswith(".bmp"):
        return True
    return base.startswith("体s") or base.startswith("spa") or base in ("sp.png", "裙sp.png")

EYE_TILE = {
    "瞳.png": (0.0, 0.5),
    "目光.png": (0.5, 0.5),
    "目光3.png": (0.5, 0.0),
    "eye_s.png": (0.0, 0.0),
    "sp2_6.png": (0.5, 0.0),
}
eye_srcs = {}
parts = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 0 and o.vertex_groups]
# 游戏蒙皮用 cha000.skeleton.5，不吃网格对象上的缩放。导出前把骨架还原，避免再拉长。
arm.scale = (1.0, 1.0, 1.0)
arm.location = (0.0, 0.0, 0.0)
bpy.context.view_layer.update()
print("ARM_EXPORT", tuple(round(x, 3) for x in arm.scale))
parts.sort(key=lambda o: -len(o.data.vertices))
slots = []
seen_sig = set()
for i, obj in enumerate(parts):
    src_mat = obj.data.materials[0] if obj.data.materials else None
    png = albedo_of(src_mat)
    base = os.path.basename(png)
    src_name = src_mat["src_name"] if src_mat and "src_name" in src_mat.keys() else ""
    mapped = src_name in MAT_SLOT
    if not mapped and src_name:
        base_name = __import__("re").sub(r"\.\d+$", "", src_name)
        if base_name in MAT_SLOT:
            src_name = base_name
            mapped = True
    if not mapped and is_helper_map(png) and base.lower() not in EYE_TILE:
        print("SKIP_MAP", os.path.basename(png), len(obj.data.vertices))
        continue
    vs = obj.data.vertices
    n = len(vs)
    pick = [0, n // 5, n // 3, n // 2, (2 * n) // 3, (4 * n) // 5, n - 1]
    sig = (base.lower(), n, tuple((round(vs[j].co.x, 3), round(vs[j].co.y, 3), round(vs[j].co.z, 3)) for j in pick))
    if sig in seen_sig:
        print("SKIP_DUP", n)
        continue
    seen_sig.add(sig)
    if mapped:
        name, tile = MAT_SLOT[src_name]
        uv = obj.data.uv_layers.active
        if uv and tile:
            u0, v0, tw, th = tile
            for el in uv.data:
                el.uv.x = u0 + el.uv.x * tw
                el.uv.y = v0 + el.uv.y * th
    elif src_name.startswith("裙"):
        name = "dress2"
    elif base == "体.png":
        name = "body"
    elif base == "裙.png":
        name = "dress2"
    elif base == "肌.png":
        name = "yifu"
    elif base == "髮.png":
        name = "hei"
    elif base in ("颜.png", "顏.png", "照れ.png"):
        name = "jin"
    elif base.lower() in EYE_TILE:
        name = "metal2"
        ox, oy = EYE_TILE[base.lower()]
        uv = obj.data.uv_layers.active
        if uv:
            for el in uv.data:
                el.uv.x = min(1.0, max(0.0, el.uv.x)) * 0.5 + ox
                el.uv.y = min(1.0, max(0.0, el.uv.y)) * 0.5 + oy
        eye_srcs[base.lower()] = png
    else:
        name = "metal2"
        print("UNMAPPED", src_name, base)
    if name == "DROP":
        print("DROP", src_name, len(obj.data.vertices))
        continue
    mat = bpy.data.materials.new(name)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    obj.name = f"Group_0_Sub_{i}__{name}"
    slots.append(obj)
    print("SLOT", name, os.path.basename(png), len(obj.data.vertices))
joined = []
by_name = {}
for obj in slots:
    by_name.setdefault(obj.name.split("__", 1)[1], []).append(obj)
for name, objs in by_name.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    by_name[name] = [obj]
    print("JOINED", name, len(obj.data.vertices))
# 头部几何改绑 Head：游戏转头/视线动画驱动 Head 骨，Neck_1 只管颈姿——
# 脸/眼全绑 Head，yifu/dress2 的头巾头饰区(z>1.44)绑 Head、1.40~1.44 半混过渡
HEAD_CUT, HEAD_BAND = 1.44, 0.04
for _name, _objs in by_name.items():
    _o = _objs[0]
    if _name in ("jin", "metal2"):
        _rule = lambda z: 1.0
    elif _name in ("dress2", "yifu"):
        _rule = lambda z: 1.0 if z > HEAD_CUT else (0.5 if z > HEAD_CUT - HEAD_BAND else 0.0)
    else:
        continue
    _vg = _o.vertex_groups.get("Head") or _o.vertex_groups.new(name="Head")
    _moved = 0
    for _v in _o.data.vertices:
        _w = _rule(_v.co.z)
        if _w <= 0:
            continue
        _groups = [g for g in _v.groups if g.weight > 1e-4]
        _groups.sort(key=lambda g: g.weight, reverse=True)
        _vg.add([_v.index], _w, "REPLACE")
        if _w >= 0.999:
            for _g in _groups:
                if _g.group != _vg.index:
                    _o.vertex_groups[_g.group].add([_v.index], 0.0, "REPLACE")
        elif _groups and _groups[0].group != _vg.index:
            _o.vertex_groups[_groups[0].group].add([_v.index], 1.0 - _w, "REPLACE")
            for _g in _groups[1:]:
                if _g.group != _vg.index:
                    _o.vertex_groups[_g.group].add([_v.index], 0.0, "REPLACE")
        _moved += 1
    print("HEAD_REBIND", _name, _moved)
# 袖口改绑前臂：body 袖顶点在肘下游（沿前臂轴投影）原绑死 UpperArm，
# 折肘时袖子不跟前臂、前臂穿袖。t≥-3cm 全量 Forearm（含肘后挂袖上沿白边），
# -3~-14cm 线性衰减到 0——渐变铺满整个挂袖深度，近肘摆动多深处摆动少，
# 不能像陡坡一样整片刚转（会把肩部白布撕扯变形）；REPLACE
# （负值 ADD 在 Blender 不减权重——会导出成 UA/FA 各半）。
_body = by_name.get("body", [None])[0]
if _body is not None:
    for _side in ("L", "R"):
        _elbow = arm.matrix_world @ arm.data.bones[_side + "_Forearm"].head_local
        _axis = (arm.matrix_world @ arm.data.bones[_side + "_Hand"].head_local - _elbow).normalized()
        _fa = _body.vertex_groups.get(_side + "_Forearm") or _body.vertex_groups.new(name=_side + "_Forearm")
        _ua = _body.vertex_groups.get(_side + "_UpperArm")
        if _ua is None:
            continue
        _moved = 0
        for _v in _body.data.vertices:
            _t = ((_body.matrix_world @ _v.co) - _elbow).dot(_axis)
            _w = 1.0 if _t >= -0.03 else max(0.0, (_t + 0.14) / 0.11)
            if _w <= 0:
                continue
            _uaw = sum(g.weight for g in _v.groups if g.group == _ua.index)
            _faw = sum(g.weight for g in _v.groups if g.group == _fa.index)
            if _uaw < 1e-4:
                continue
            _take = _uaw * _w
            _fa.add([_v.index], _faw + _take, "REPLACE")
            _ua.add([_v.index], max(0.0, _uaw - _take), "REPLACE")
            _moved += 1
        print("SLEEVE_ELBOW", _side, _moved)
order = ["body", "metal2", "hei", "dress2", "jin", "yifu"]
# 缺的槽补一个藏在 Hip 里的退化三角——材质表必须恒为 6 项，
# 少于 mdf 的材质数会导致整个 mdf 不绑定、全模型黑（v3 实测）
def make_slot_stub(name, dz):
    hip = bone_pos("Hip")
    stub = bpy.data.meshes.new(name + "_stub")
    stub.from_pydata(
        [(hip.x, hip.y, hip.z + dz), (hip.x + 0.001, hip.y, hip.z + dz), (hip.x, hip.y + 0.001, hip.z + dz)],
        [],
        [(0, 1, 2)],
    )
    stub.uv_layers.new(name="UVMap")
    stub_obj = bpy.data.objects.new(name + "_stub", stub)
    bpy.context.scene.collection.objects.link(stub_obj)
    stub_obj.vertex_groups.new(name="Hip").add([0, 1, 2], 1.0, "REPLACE")
    stub_mat = bpy.data.materials.new(name)
    stub_obj.data.materials.append(stub_mat)
    by_name[name] = [stub_obj]
    print("STUB", name)
for _si, _name in enumerate(order):
    if _name not in by_name:
        make_slot_stub(_name, _si * 0.002)
slots = []
for i, name in enumerate(order):
    objs = by_name.get(name)
    if not objs:
        print("MISSING", name)
        continue
    obj = objs[0]
    obj.name = f"Group_0_Sub_{i}__{name}"
    slots.append(obj)
    print("ORDER", i, name, len(obj.data.vertices))
coll = next(c for c in bpy.data.collections if c.name.endswith(".mesh"))
for o in slots:
    for c in list(o.users_collection):
        c.objects.unlink(o)
    coll.objects.link(o)
if arm.name not in coll.objects:
    coll.objects.link(arm)

def ensure_uv2(obj):
    layers = obj.data.uv_layers
    if len(layers) == 0:
        layers.new(name="UVMap")
    if len(layers) >= 2:
        return
    src = [0.0] * (len(layers[0].data) * 2)
    layers[0].data.foreach_get("uv", src)
    dst = layers.new(name="UV2")
    dst.data.foreach_set("uv", src)

# 指南：和能显示贴图的网格一样，只留一套 UV，不加顶点色。
print("UVS_EXPORT", [(o.name, len(o.data.uv_layers)) for o in slots])
os.makedirs(os.path.dirname(OUT), exist_ok=True)
res = bpy.ops.re_mesh.exportfile(filepath=OUT, targetCollection=coll.name, exportAllLODs=False, useBlenderMaterialName=False)
print("EXPORT", res, os.path.getsize(OUT) if os.path.isfile(OUT) else 0)

def write_eye_atlas(srcs, path):
    import numpy as np
    size = 1024
    half = size // 2
    atlas = np.zeros((size, size, 4), dtype=np.float32)
    for base, png in srcs.items():
        ox, oy = EYE_TILE[base]
        img = bpy.data.images.load(png, check_existing=True)
        w, h = img.size
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        ys = np.linspace(0, h - 1, half).astype(np.int32)
        xs = np.linspace(0, w - 1, half).astype(np.int32)
        tile = px[np.ix_(ys, xs)]
        x0 = int(round(ox * size))
        y0 = int(round(oy * size))
        atlas[y0:y0 + half, x0:x0 + half] = tile
        print("EYE_TILE", base, ox, oy)
    out_img = bpy.data.images.new("eye_atlas", size, size, alpha=True)
    out_img.pixels.foreach_set(atlas.reshape(-1))
    out_img.filepath_raw = path
    out_img.file_format = "PNG"
    out_img.save()
    print("EYE_ATLAS", path)

if eye_srcs:
    atlas_png = os.path.join(os.path.dirname(OUT), "eye_atlas.png")
    write_eye_atlas(eye_srcs, atlas_png)
    tool = bpy.context.scene.tex_convert_tool
    tex_out = os.path.join(os.path.dirname(OUT), "metal2_ALBD.tex.143221013")
    tool.target = "RE4"
    tool.preset = "COLOR"
    tool.format = "BC7_UNORM_SRGB"
    tool.generate_mipmaps = True
    tool.channel_mode = "SINGLE"
    tool.src_a = atlas_png
    tool.output_path = tex_out
    tool.resize_enabled = False
    tool.detail_enabled = False
    tool.color_adjust_enabled = False
    print("EYE_TEX", bpy.ops.mt.tex_convert_dialog("EXEC_DEFAULT"), os.path.getsize(tex_out) if os.path.isfile(tex_out) else 0)

skel_src = SKEL_SRC
skel_orig = os.path.join(os.path.dirname(OUT), "cha000.skeleton.5.original")
skel_out = os.path.join(os.path.dirname(OUT), "cha000.skeleton.5")
if (not os.path.isfile(skel_orig)) or os.path.getsize(skel_orig) != os.path.getsize(skel_src):
    shutil.copy2(skel_src, skel_orig)
sys.path.append(r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.5\scripts\addons\RE-Mesh-Editor-main")
from modules.fbxskel.file_re_fbxskel import readFBXSkel, writeFBXSkel, BoneEntry
skel = readFBXSkel(skel_orig)
for bone in skel.boneEntryList:
    bone.translation = tuple(c * SHRINK_K for c in bone.translation)

def seated_locals(names):
    """网格骨架已经是缩过身、指骨也坐进模型之后的姿态，换回游戏骨架的局部平移和旋转。"""
    data = arm.data.copy()
    data.transform(Matrix.Rotation(math.radians(-90.0), 4, "X") @ arm.matrix_world)
    out = {}
    for name in names:
        if name not in data.bones:
            continue
        bone = data.bones[name]
        parent = data.bones[bone.parent.name] if bone.parent else None
        mat = (parent.matrix_local.inverted() @ bone.matrix_local) if parent else bone.matrix_local
        loc, rot, _scale = mat.decompose()
        out[name] = (tuple(loc), (rot.x, rot.y, rot.z, rot.w))
    bpy.data.armatures.remove(data)
    return out

seated = seated_locals(SEATED_BONES)
for bone in skel.boneEntryList:
    if bone.boneName not in seated:
        continue
    loc, rot = seated[bone.boneName]
    bone.translation = loc
    bone.rotation = rot
    print(f"SEAT_SKEL {bone.boneName} {tuple(round(c, 4) for c in loc)}")
# 袖骨阵 BoneEntry：父先子后，局部变换同 seated_locals 的 -90°X 骨架空间
_slv_data = arm.data.copy()
_slv_data.transform(Matrix.Rotation(math.radians(-90.0), 4, "X") @ arm.matrix_world)
_sidx = {e.boneName: i for i, e in enumerate(skel.boneEntryList)}
_slv_added = 0
for _s in "LR":
    for _r in range(16):
        for _c in range(7):
            _n = f"Slv{_s}_{_r}_{_c}"
            if _n in _sidx or _n not in _slv_data.bones:
                continue
            _b = _slv_data.bones[_n]
            _p = _b.parent
            _e = BoneEntry()
            _e.boneName = _n
            _e.parentIndex = _sidx[_p.name]
            _m2 = (_p.matrix_local.inverted() @ _b.matrix_local) if _p else _b.matrix_local
            _l, _q, _ = _m2.decompose()
            _e.translation = tuple(_l)
            _e.rotation = (_q.x, _q.y, _q.z, _q.w)
            skel.boneEntryList.append(_e)
            _sidx[_n] = len(skel.boneEntryList) - 1
            _slv_added += 1
bpy.data.armatures.remove(_slv_data)
print("SLV_SKEL", _slv_added)
writeFBXSkel(skel, skel_out)
hip = next(b for b in skel.boneEntryList if b.boneName == "Hip")
print("SKEL", os.path.getsize(skel_out), "k", round(SHRINK_K, 4), "Hip", tuple(round(c, 4) for c in hip.translation))

def install_loose():
    """游戏没开时，把身体网格装进四套默认服装，并换上这份骨架。不改 mdf。"""
    probe = subprocess.run(["tasklist", "/FI", "IMAGENAME eq re4.exe"], capture_output=True, text=True)
    if "re4.exe" in (probe.stdout or "").lower():
        print("INSTALL_SKIP re4 is running")
        return
    for n in range(4):
        slot = os.path.join(GAME_CHA, f"cha00{n}", "00", f"cha00{n}_00.mesh.221108797")
        os.makedirs(os.path.dirname(slot), exist_ok=True)
        shutil.copy2(OUT, slot)
    skel_dest = os.path.join(GAME_CHA, "cha000.skeleton.5")
    shutil.copy2(skel_out, skel_dest)
    print("INSTALL", os.path.getsize(OUT), os.path.getsize(skel_dest))

install_loose()
