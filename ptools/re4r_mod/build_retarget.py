"""PMX 原权重按骨头位置对到里昂主骨架，出弯腰图。"""
import bpy, os, sys, json, collections, math
from mathutils import Matrix, Quaternion, Vector

DONOR, PMX, OUT, MANIFEST, PNG = sys.argv[sys.argv.index("--") + 1:]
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
    ("上半身", "Spine_0", False), ("首", "Neck_0", False),
    ("頭", "Head", False), ("下半身", "Hip", False),
    ("センター", "Hip", False), ("グルーブ", "Hip", False),
    ("腰", "Hip", False), ("足", "Thigh", True), ("髪", "Head", False),
]
IGNORE = {"mmd_edge_scale", "mmd_vertex_order"}

def side_of(name):
    if name.endswith(".L") or name.endswith("_L"):
        return "L_"
    if name.endswith(".R") or name.endswith("_R"):
        return "R_"
    return ""

def match_bone(name):
    low = name.lower()
    side = side_of(name)
    if "hair" in low or "髪" in name:
        return "Head"
    if "sleeve" in low:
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

def upright_torso():
    hip = arm.matrix_world @ arm.data.bones["Hip"].head_local
    head_b = arm.matrix_world @ arm.data.bones["Head"].head_local
    skull = [v.co.copy() for v in char.data.vertices if v.co.z > head_b.z - 0.1]
    if len(skull) < 40:
        print("UPRIGHT_SKIP", len(skull))
        return
    cent = sum(skull, Vector()) / len(skull)
    vdir = cent - hip
    bdir = head_b - hip
    # 正 X 旋转会把身体再往前送，所以用相反的角把头收回头骨上。
    delta = math.atan2(vdir.y, vdir.z) - math.atan2(bdir.y, bdir.z)
    print(f"UPRIGHT deg {delta*57.3:.1f} skull_y {cent.y:.3f} bone_y {head_b.y:.3f}")
    if abs(delta) < 0.02:
        return
    for vert in char.data.vertices:
        t = max(0.0, min(1.0, (vert.co.z - (hip.z - 0.02)) / 0.32))
        if t <= 0.0:
            continue
        rot = Matrix.Rotation(delta * t, 4, "X")
        vert.co = hip + rot @ (vert.co - hip)
    skull = [v.co for v in char.data.vertices if v.co.z > head_b.z - 0.15]
    if skull:
        cent = sum(skull, Vector()) / len(skull)
        print(f"UPRIGHT_AFTER skull {cent.x:.3f} {cent.y:.3f} {cent.z:.3f}")

def fit_to_skeleton():
    """骨架保持原大。把网格放大到头、脚贴住骨头，再把身体收到骨头的前后位置。"""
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

def tuck_chest():
    spines = []
    for name in ("Spine_0", "Spine_1", "Spine_2"):
        p = arm.matrix_world @ arm.data.bones[name].head_local
        spines.append((p.z, p.y))
    n = 0
    for vert in char.data.vertices:
        if dominant_name(vert) not in ("Spine_0", "Spine_1", "Spine_2"):
            continue
        target = min(spines, key=lambda s: abs(s[0] - vert.co.z))[1]
        vert.co.y += (target - vert.co.y) * 0.6
        n += 1
    print("TUCK", n)

def bone_pos(name, tail=False):
    b = arm.data.bones[name]
    return arm.matrix_world @ (b.tail_local if tail else b.head_local)

def dist_seg(p, a, b):
    ab = b - a
    denom = ab.length_squared
    t = 0.0 if denom < 1e-8 else max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length, t

def dominant_name(v):
    if not v.groups:
        return "Hip"
    g = max(v.groups, key=lambda x: x.weight)
    return char.vertex_groups[g.group].name

def bring_level():
    chest = [v.co.y for v in char.data.vertices if dominant_name(v) in ("Spine_0", "Spine_1", "Spine_2")]
    if len(chest) < 40:
        print("LEVEL_SKIP")
        return
    chest.sort()
    target = chest[len(chest) // 2]

    def is_arm(name):
        return any(k in name for k in ("Shoulder", "UpperArm", "Forearm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky"))

    def is_head(name):
        return name in ("Head", "Neck_0", "Neck_1")

    for label, pred in (("HEAD", is_head),):
        idxs = [v.index for v in char.data.vertices if pred(dominant_name(v))]
        if len(idxs) < 30:
            continue
        py = sum(char.data.vertices[i].co.y for i in idxs) / len(idxs)
        if py <= target + 0.012:
            print(f"LEVEL {label} y {py:.3f} chest {target:.3f}")
            continue
        dy = target - py
        for i in idxs:
            char.data.vertices[i].co.y += dy
        print(f"LEVEL {label} dy {dy:.3f} from {py:.3f} chest {target:.3f}")
    # 肩膀留在原处，只把手臂外侧收到胸口这一层，避免肩窝断开。
    for side in ("L_", "R_"):
        pivot = arm.matrix_world @ arm.data.bones[f"{side}UpperArm"].head_local
        idxs = [v.index for v in char.data.vertices if is_arm(dominant_name(v)) and dominant_name(v).startswith(side)]
        if len(idxs) < 30:
            continue
        py = sum(char.data.vertices[i].co.y for i in idxs) / len(idxs)
        if py <= target + 0.012:
            print(f"LEVEL {side} y {py:.3f}")
            continue
        dy = target - py
        for i in idxs:
            co = char.data.vertices[i].co
            reach = min(1.0, max(0.0, (co - pivot).length / 0.25))
            co.y += dy * reach
        print(f"LEVEL {side} dy {dy:.3f} from {py:.3f}")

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

# 不要再把骨架缩到 1.62。网格已经贴在原骨架上，再缩会和外部 cha000.skeleton.5 对不上，游戏里整个人被拉长。
SHRINK_K = 1.0
print("SHRINK skipped k 1.0 arm", tuple(round(x, 3) for x in arm.scale))
HAND_SCALES = {}
ELBOW_DEG = {}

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
    ELBOW_DEG[side] = deg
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

# 前臂旋转必须同时写进外部骨架。上次换算和编辑角对不上，脚本会跳过写入，所以这里不再改骨骼。
# rotate_elbow("L_")
# rotate_elbow("R_")

def fit_hand_bones(side):
    """不移动手部顶点。手腕骨留在前臂末端，整条手指骨从手腕一起缩短到模型指尖。"""
    tip_name = f"{side}MiddleF3"
    if tip_name not in arm.data.bones:
        print("HAND_NOTIP", side)
        HAND_SCALES[side] = 1.0
        return
    origin = bone_pos(f"{side}Hand")
    bone_tip = bone_pos(tip_name)
    tip_ids = [v.index for v in char.data.vertices if dominant_name(v) == tip_name]
    if len(tip_ids) < 8:
        print("HAND_SKIP", side, len(tip_ids))
        HAND_SCALES[side] = 1.0
        return
    tip = sum((char.data.vertices[i].co for i in tip_ids), Vector()) / len(tip_ids)
    bone_len = (bone_tip - origin).length
    mesh_len = (tip - origin).length
    s = min(1.0, mesh_len / max(1e-4, bone_len))
    HAND_SCALES[side] = s
    print(f"HAND {side} bone {bone_len:.3f} mesh {mesh_len:.3f} scale {s:.3f}")
    if s > 0.98:
        return
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    hand = arm.data.edit_bones[f"{side}Hand"]
    origin_e = hand.head.copy()
    stack = list(hand.children)
    while stack:
        bone = stack.pop()
        bone.use_connect = False
        bone.head = origin_e + (bone.head - origin_e) * s
        bone.tail = origin_e + (bone.tail - origin_e) * s
        stack.extend(list(bone.children))
    hand.tail = origin_e + (hand.tail - origin_e) * s
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    print(f"HAND {side} tip {bone_pos(tip_name).length:.3f} from_hand {(bone_pos(tip_name) - bone_pos(side + 'Hand')).length:.3f}")

# 手指缩短同样要写进外部骨架。上面的前臂写入不可靠，这里也不改骨骼。
# fit_hand_bones("L_")
# fit_hand_bones("R_")

def exported_local_rotation(name):
    data = arm.data.copy()
    data.transform(Matrix.Rotation(math.radians(-90.0), 4, "X") @ arm.matrix_world)
    bone = data.bones[name]
    parent = data.bones[bone.parent.name]
    mat = parent.matrix_local.inverted() @ bone.matrix_local
    rot = mat.decompose()[1]
    bpy.data.armatures.remove(data)
    return (rot.x, rot.y, rot.z, rot.w)

FOREARM_ROT = {name: exported_local_rotation(name) for name in ("L_Forearm", "R_Forearm")}

def set_only(v, name):
    set_blend(v, [(name, 1.0)])

def set_blend(v, pairs):
    for g in list(v.groups):
        char.vertex_groups[g.group].remove([v.index])
    tot = sum(w for _, w in pairs) or 1.0
    for name, w in pairs:
        vg = char.vertex_groups.get(name) or char.vertex_groups.new(name=name)
        vg.add([v.index], w / tot, "REPLACE")

n0 = bone_pos("Neck_0")
n1 = bone_pos("Neck_1")
hd = bone_pos("Head")
sp2 = bone_pos("Spine_2")
hip_p = bone_pos("Hip")
moved_neck = collections.Counter()
for v in char.data.vertices:
    domn = dominant_name(v)
    if True or domn not in ("Head", "Neck_0", "Neck_1"):
        continue
    p = v.co
    d, t = dist_seg(p, sp2, hd)
    axis = sp2.lerp(hd, t)
    # 脑后头发留在头上。脖子和喉部收到胸椎，避免绕着贴在下颌的颈骨甩出去。
    if p.y - axis.y > 0.06:
        continue
    if d > 0.045 or p.z > hd.z - 0.15:
        continue
    set_only(v, "Spine_2")
    moved_neck["Spine_2"] += 1
print("NECK_FIX", dict(moved_neck), "sp2", tuple(round(x, 3) for x in sp2), "n0", tuple(round(x, 3) for x in n0), "head", tuple(round(x, 3) for x in hd))

legs = []
for side in ("L_", "R_"):
    chain = [
        bone_pos(side + "Thigh"), bone_pos(side + "Shin"),
        bone_pos(side + "Foot"), bone_pos(side + "Toe"), bone_pos(side + "Toe", tail=True),
    ]
    names = [side + "Thigh", side + "Shin", side + "Foot", side + "Toe"]
    legs.append((chain, names))
moved_leg = 0
for v in char.data.vertices:
    p = v.co
    if True:
        continue
    domn = dominant_name(v)
    if domn not in ("Hip", "Spine_0", "Spine_1"):
        continue
    best = None
    for chain, names in legs:
        for i, name in enumerate(names):
            d, _t = dist_seg(p, chain[i], chain[i + 1])
            if p.z < 0.2 and (name.endswith("Foot") or name.endswith("Toe")):
                rad = 0.12
            elif name.endswith("Foot") or name.endswith("Toe"):
                rad = 0.09
            else:
                rad = 0.045
            if best is None or d < best[0]:
                best = (d, name, rad)
    if best and best[0] < best[2]:
        set_only(v, best[1])
        moved_leg += 1
print("LEG_FIX", moved_leg, "hip", tuple(round(x, 3) for x in hip_p))
moved_boot = 0
for v in char.data.vertices:
    p = v.co
    if p.z > 0.16:
        continue
    domn = dominant_name(v)
    if "Thigh" not in domn and "Shin" not in domn:
        continue
    side = "L_" if domn.startswith("L_") else "R_" if domn.startswith("R_") else ""
    if not side:
        continue
    foot, toe = side + "Foot", side + "Toe"
    set_only(v, foot)
    moved_boot += 1
print("BOOT_FIX", moved_boot)
dom2 = collections.Counter(dominant_name(v) for v in char.data.vertices)
print("DOMINANT2", dom2.most_common(14))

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
png_to_name = {e["png"]: e["name"] for e in manifest if e.get("png")}
none_names = [e["name"] for e in manifest if not e.get("png")]
none_i = 0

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
    if is_helper_map(png) and base.lower() not in EYE_TILE:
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
    if src_name.startswith("裙"):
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
if "metal2" not in by_name:
    hip = bone_pos("Hip")
    stub = bpy.data.meshes.new("metal2_stub")
    stub.from_pydata(
        [(hip.x, hip.y, hip.z), (hip.x + 0.001, hip.y, hip.z), (hip.x, hip.y + 0.001, hip.z)],
        [],
        [(0, 1, 2)],
    )
    stub.uv_layers.new(name="UVMap")
    stub_obj = bpy.data.objects.new("metal2_stub", stub)
    bpy.context.scene.collection.objects.link(stub_obj)
    stub_obj.vertex_groups.new(name="Hip").add([0, 1, 2], 1.0, "REPLACE")
    stub_mat = bpy.data.materials.new("metal2")
    stub_obj.data.materials.append(stub_mat)
    by_name["metal2"] = [stub_obj]
    print("STUB metal2")
if "dress2" not in by_name:
    hip = bone_pos("Hip")
    stub = bpy.data.meshes.new("dress2_stub")
    stub.from_pydata(
        [(hip.x, hip.y, hip.z + 0.002), (hip.x + 0.001, hip.y, hip.z + 0.002), (hip.x, hip.y + 0.001, hip.z + 0.002)],
        [],
        [(0, 1, 2)],
    )
    stub.uv_layers.new(name="UVMap")
    stub_obj = bpy.data.objects.new("dress2_stub", stub)
    bpy.context.scene.collection.objects.link(stub_obj)
    stub_obj.vertex_groups.new(name="Hip").add([0, 1, 2], 1.0, "REPLACE")
    stub_mat = bpy.data.materials.new("dress2")
    stub_obj.data.materials.append(stub_mat)
    by_name["dress2"] = [stub_obj]
    print("STUB dress2")
order = ["body", "metal2", "hei", "dress2", "jin", "yifu"]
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

import shutil
skel_src = r"E:\mod_make\RE4_Fischl\extract\RE4_EXTRACT\re_chunk_000\natives\STM\_Chainsaw\Character\ch\cha0\cha000.skeleton.5"
skel_orig = os.path.join(os.path.dirname(OUT), "cha000.skeleton.5.original")
skel_out = os.path.join(os.path.dirname(OUT), "cha000.skeleton.5")
if not os.path.isfile(skel_orig):
    shutil.copy2(skel_src, skel_orig)
sys.path.append(r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.5\scripts\addons\RE-Mesh-Editor-main")
from modules.fbxskel.file_re_fbxskel import readFBXSkel, writeFBXSkel
skel = readFBXSkel(skel_orig)
for bone in skel.boneEntryList:
    bone.translation = tuple(c * SHRINK_K for c in bone.translation)

def hand_side(bone):
    idx = bone.parentIndex
    seen = set()
    while 0 <= idx < len(skel.boneEntryList) and idx not in seen:
        seen.add(idx)
        name = skel.boneEntryList[idx].boneName
        if name in ("L_Hand", "R_Hand"):
            return name[:2]
        idx = skel.boneEntryList[idx].parentIndex
    return ""

for bone in skel.boneEntryList:
    side = hand_side(bone)
    scale = HAND_SCALES.get(side, 1.0)
    if side and scale < 0.999:
        bone.translation = tuple(c * scale for c in bone.translation)
for bone in skel.boneEntryList:
    if bone.boneName not in FOREARM_ROT:
        continue
    old = Quaternion((bone.rotation[3], bone.rotation[0], bone.rotation[1], bone.rotation[2]))
    new = FOREARM_ROT[bone.boneName]
    nxt = Quaternion((new[3], new[0], new[1], new[2]))
    delta = old.rotation_difference(nxt).angle * 57.2958
    expect = ELBOW_DEG.get(bone.boneName[:2], 0.0)
    print(f"ELBOW_ROT {bone.boneName} delta {delta:.2f} expect {expect:.2f}")
    if abs(delta - expect) > 12.0 and abs((180.0 - delta) - expect) > 12.0:
        print("ELBOW_ROT_SKIP", bone.boneName)
        continue
    bone.rotation = new
writeFBXSkel(skel, skel_out)
hip = next(b for b in skel.boneEntryList if b.boneName == "Hip")
print("SKEL", os.path.getsize(skel_out), "k", round(SHRINK_K, 4), "Hip", tuple(round(c, 4) for c in hip.translation))
