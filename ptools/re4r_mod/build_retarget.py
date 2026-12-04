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
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else DEFAULTS
DONOR, PMX, OUT, MANIFEST, PNG = ARGS[:5]
PROP = ARGS[5] if len(ARGS) > 5 else ""
SKEL_SRC = r"E:\mod_make\RE4_Fischl\guide_run\DuskJianghu\natives\STM\_Chainsaw\Character\ch\cha0\cha000.skeleton.5"
GAME_CHA = r"G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\natives\STM\_Chainsaw\Character\ch\cha0"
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

#@STAGE 1 导入donor骨架+PMX网格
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
#@STAGE 1.1 位置微抖(0.02mm级,肉眼/游戏不可见): 阿哈嘴部327顶点塌陷根因=
# MMD口腔/morph用大量同位重叠顶点,导出/拆分环节的合并逻辑把它们焊进2个质心点。
# 微抖打破精确同位,任何merge-by-distance/去重都再也焊不动,位置保持原样。动画不需要.
import random as _rjitter
_rjitter.seed(42)
for _oj in bpy.data.objects:
    if _oj.type == "MESH" and not _oj.name.startswith("Group_"):
        for _v in _oj.data.vertices:
            _v.co.x += _rjitter.uniform(-2e-5, 2e-5)
            _v.co.y += _rjitter.uniform(-2e-5, 2e-5)
            _v.co.z += _rjitter.uniform(-2e-5, 2e-5)
        print("JITTER", _oj.name, len(_oj.data.vertices))
pmx_arm = max((o for o in bpy.data.objects if o.type == "ARMATURE" and o != arm), key=lambda o: len(o.data.bones))
if PROP:
    # 可选手持小道具 PMX（如阿哈的假面桿）：原点当握把，贴到左手腕，全部刚绑手骨。
    # 道具骨不并入人骨架；网格随后跟主体一起 join，臂部 A→T 旋转时会自动带走。
    before_prop = set(bpy.data.objects)
    bpy.ops.mmd_tools.import_model(filepath=PROP, scale=0.08)
    prop_new = [o for o in bpy.data.objects if o not in before_prop]
    for o in prop_new:
        if o.name in scene_coll.objects:
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        scene_coll.objects.link(o)
        o.hide_set(False)
    hand = pmx_arm.data.bones.get("手首.L") or pmx_arm.data.bones.get("手首.R")
    grip = (pmx_arm.matrix_world @ hand.head_local) + Vector((0.0, -0.025, -0.015)) if hand else Vector((0, 0, 0))
    prop_meshes = [o for o in prop_new if o.type == "MESH" and o.vertex_groups]
    for pm in prop_meshes:
        mat = Matrix.Translation(grip) @ pm.matrix_world
        pm.parent = None
        pm.matrix_basis = Matrix.Identity(4)
        pm.data.transform(mat)
        for vg in list(pm.vertex_groups):
            pm.vertex_groups.remove(vg)
        vg = pm.vertex_groups.new(name="手首.L" if hand and hand.name.endswith(".L") else "手首.R")
        vg.add(list(range(len(pm.data.vertices))), 1.0, "REPLACE")
    for o in prop_new:
        if o.type == "ARMATURE" or (o.type == "MESH" and not o.vertex_groups):
            bpy.data.objects.remove(o, do_unlink=True)
    print("PROP_MERGE", os.path.basename(PROP), [(o.name, len(o.data.vertices)) for o in prop_meshes], "grip", tuple(round(x, 3) for x in grip))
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
# 阿哈嘴部塌陷根因(2026-12-03实锤): Blender删shape keys会把非零morph状态烘进basis,
# 嘴部327顶点塌成2个点(米字皱嘴)。先快照basis位置,删完原样写回——MMD基底唇形才是正确几何。
if char.data.shape_keys:
    _skpos = [v.co.copy() for v in char.data.vertices]
    while char.data.shape_keys:
        char.shape_key_remove(char.data.shape_keys.key_blocks[0])
    for _vi, _v in enumerate(char.data.vertices):
        if _vi < len(_skpos):
            _v.co = _skpos[_vi]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

#@STAGE 1.5 PMX物理骨解析(链分组+Pc命名,权重/骨位沿用原作者设计)
from mmd_tools.core.pmx import Header as _PH, Model as _PM, FileReadStream as _PF
_fs = _PF(PMX); _hd = _PH(); _hd.load(_fs); _fs.setHeader(_hd)
_pmx = _PM(); _pmx.load(_fs)
_pbn = [b.name for b in _pmx.bones]
_bmode, _bmass, _bvatt, _brad = {}, {}, {}, {}
for _r in _pmx.rigids:
    if _r.bone is None:
        continue
    _nm = _pbn[_r.bone]
    _bmode[_nm] = _r.mode; _bmass[_nm] = _r.mass
    _bvatt[_nm] = _r.velocity_attenuation; _brad[_nm] = _r.size[0]
_dynpmx = {n for n, m in _bmode.items() if m in (1, 2)}
_jlim = collections.Counter()
for _j in _pmx.joints:
    if _j.src_rigid is None or _j.dest_rigid is None:
        continue
    _lm = max(abs(x) for x in list(_j.minimum_rotation) + list(_j.maximum_rotation))
    for _ri in (_j.dest_rigid, _j.src_rigid):
        _rb = _pmx.rigids[_ri]
        if _rb.bone is not None and _pbn[_rb.bone] in _dynpmx:
            _jlim[_pbn[_rb.bone]] = max(_jlim[_pbn[_rb.bone]], _lm)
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
print("PHYS_DYN mapped", len(_dynbl), "of", len(_dynpmx))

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
PC = {}     # pmx骨名 -> Pc名
PCB = {}    # blender骨名 -> Pc名
PCPMX = {}  # Pc名 -> pmx骨名
for _k in sorted(_groups):
    _items = sorted(_groups[_k])
    _ci = len(CHAINS)
    ch = {"key": _k, "pmx": [x[1] for x in _items], "pc": []}
    for _ni, (_s, _pmxn, _bl) in enumerate(_items):
        _pc = "Pc%02d_%02d" % (_ci, _ni)
        ch["pc"].append(_pc)
        PC[_pmxn] = _pc
        PCB[_bl] = _pc
        PCPMX[_pc] = _pmxn
    CHAINS.append(ch)
print("PHYS_CHAINS", len(CHAINS), "bones", len(PCB), "lendist", sorted(collections.Counter(len(c["pc"]) for c in CHAINS).items()))

#@STAGE 1.6 物理骨预算裁剪(RE mesh 上限256加权骨,核心骨占~60→物理预算~190)
# 网格列隔列保留+长链节点抽稀+单骨链裁掉;被裁骨权重映射到最近幸存骨,不断层
MAXLEN = 5
GRID_STRIDE = 3
def _thin_idxs(n, maxlen):
    if n <= maxlen:
        return list(range(n))
    return sorted({round(i * (n - 1) / (maxlen - 1)) for i in range(maxlen)})
_p2b = {}
for _bl, _pmxn in _dynbl.items():
    _p2b[_pmxn] = _bl
_drop_to = {}   # pmx骨名(被裁) -> 幸存pmx骨名
_gridcols = collections.defaultdict(dict)
for ch in CHAINS:
    _m = re.match(r"^(.+?)col(\d+)$", ch["key"])
    if _m:
        _gridcols[_m.group(1)][int(_m.group(2))] = ch
for _prefix, _cols in _gridcols.items():
    _cnums = sorted(_cols)
    _kept = [_cnums[0]] + [c for c in _cnums if (c - _cnums[0]) % GRID_STRIDE == 0]
    if _cnums[-1] not in _kept:
        _kept.append(_cnums[-1])
    for _c in _cnums:
        ch = _cols[_c]
        if _c in _kept:
            continue
        _near = min(_kept, key=lambda k: abs(k - _c))
        _surv = _cols[_near]
        for _ni, _pmxn in enumerate(ch["pmx"]):
            if _ni < len(_surv["pmx"]):
                _drop_to[_pmxn] = _surv["pmx"][_ni]
        ch["dropped"] = True
    print("PHYS_GRID", _prefix, "cols", len(_cnums), "->", len(_kept))
for ch in CHAINS:
    if ch.get("dropped"):
        continue
    if len(ch["pc"]) <= 2 and "胸" not in ch["key"]:
        ch["dropped"] = True   # 短链(耳环/领带/肩带等)摆动收益低,预算让给裙发袖
        continue
    _idxs = _thin_idxs(len(ch["pc"]), MAXLEN)
    if len(_idxs) < len(ch["pc"]):
        for _ni, _pmxn in enumerate(ch["pmx"]):
            if _ni not in _idxs:
                _near = min(_idxs, key=lambda k: abs(k - _ni))
                _drop_to[_pmxn] = ch["pmx"][_near]
        ch["pmx"] = [ch["pmx"][i] for i in _idxs]
        ch["pc"] = [ch["pc"][i] for i in _idxs]
ALL_CHAINS = list(CHAINS)
CHAINS = [ch for ch in CHAINS if not ch.get("dropped")]

def _pmx_bone_pos(_pmxn):
    _bl = _p2b.get(_pmxn)
    _b = pmx_arm.data.bones.get(_bl) if _bl else None
    return (pmx_arm.matrix_world @ _b.head_local) if _b else None

_side_targets = []
for ch in CHAINS:
    if ch["key"] in ("右後髪1", "右後髪6", "左後髪1", "左後髪6"):
        for _pmxn in ch["pmx"]:
            _pos = _pmx_bone_pos(_pmxn)
            if _pos is not None:
                _side_targets.append((ch["key"][0], _pmxn, _pos))
for ch in ALL_CHAINS:
    if ch["key"] not in ("右後髪7", "右後髪8", "左後髪7", "左後髪8"):
        continue
    _candidates = [x for x in _side_targets if x[0] == ch["key"][0]]
    for _pmxn in ch["pmx"]:
        _pos = _pmx_bone_pos(_pmxn)
        if _pos is not None and _candidates:
            _drop_to[_pmxn] = min(_candidates, key=lambda x: (x[2] - _pos).length)[1]
# 级联解析:被裁骨的映射目标本身也可能被抽稀(裙列→幸存列的被裁行),沿链追到最终幸存骨
_survset = set()
for ch in CHAINS:
    _survset.update(ch["pmx"])
for _pmxn in list(_drop_to):
    for _guard in range(12):
        _tgt = _drop_to.get(_pmxn)
        if _tgt in _survset or _tgt not in _drop_to:
            break
        _drop_to[_pmxn] = _drop_to[_tgt]
    if _drop_to.get(_pmxn) not in _survset:
        del _drop_to[_pmxn]   # 找不到幸存目标→回落核心父骨
# 重建 PCB/PCPMX:只含幸存骨;被裁 blender 骨 -> 幸存Pc名
DROPMAP_BL = {}
for _pmxn, _surv in _drop_to.items():
    _bl = _p2b.get(_pmxn)
    if _bl and _surv in PC:
        DROPMAP_BL[_bl] = PC[_surv]
PCB = {}
PCPMX = {}
for ch in CHAINS:
    for _pmxn, _pc in zip(ch["pmx"], ch["pc"]):
        _bl = _p2b.get(_pmxn)
        if _bl:
            PCB[_bl] = _pc
            PCPMX[_pc] = _pmxn
print("PHYS_PRUNE kept", len(PCB), "remapped", len(DROPMAP_BL), "chains", len(CHAINS),
      "lendist", sorted(collections.Counter(len(c["pc"]) for c in CHAINS).items()))

#@STAGE 2 骨名映射(建映射)
cache = {}
def resolve(bone):
    if bone is None:
        return "Hip"
    if bone.name in PCB:
        cache[bone.name] = PCB[bone.name]
        return PCB[bone.name]
    if bone.name in DROPMAP_BL:
        cache[bone.name] = DROPMAP_BL[bone.name]
        return DROPMAP_BL[bone.name]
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

#@STAGE 2.5 物理骨父级解析(沿PMX骨层级,頭→Head跟眼神;核心祖先供臂链A→T判定)
PC_PARENT, PC_CORE = {}, {}
for _b in pmx_arm.data.bones:
    if _b.name not in PCB:
        continue
    _pc = PCB[_b.name]
    _p = _b.parent
    while _p is not None and _p.name.startswith(("_dummy_", "_shadow_")):
        _p = _p.parent
    if _p is not None and _p.name in PCB:
        PC_PARENT[_pc] = ("pc", PCB[_p.name])
    elif _p is not None and _p.name.split(".")[0] == "頭":
        PC_PARENT[_pc] = ("core", "Head")
        PC_CORE[_pc] = "Head"
    else:
        _core = resolve(_p) if _p is not None else "Hip"
        PC_PARENT[_pc] = ("core", _core)
        PC_CORE[_pc] = _core
for _pass in range(8):
    for _pc, _pp in PC_PARENT.items():
        if PC_CORE.get(_pc):
            continue
        if _pp[0] == "pc" and PC_CORE.get(_pp[1]):
            PC_CORE[_pc] = PC_CORE[_pp[1]]
        elif _pp[0] == "core":
            PC_CORE[_pc] = _pp[1]
    else:
        continue
    break
for _pc in PC_PARENT:
    if not PC_CORE.get(_pc):
        PC_CORE[_pc] = "Hip"
ARM_PC = {"L_": set(), "R_": set()}
for _pc, _core in PC_CORE.items():
    for _s in ("L_", "R_"):
        if _core.startswith(_s) and any(k in _core for k in ("UpperArm", "Forearm", "Hand", "Shoulder", "Thumb", "Index", "Middle", "Ring", "Pinky", "Palm")):
            ARM_PC[_s].add(_pc)
print("PHYS_PARENT core-roots", sum(1 for v in PC_PARENT.values() if v[0] == "core"), "arm-attached", {k: len(v) for k, v in ARM_PC.items()})

# 关节位底表：直接命中的 PMX 骨世界位（父级兜底 resolve 不算——继承的 Hip 位不能当关节）。
# stage5 骨骼适配把每根映射骨的 head 直接 snap 到这里,比按顶点质心推准。
PMX_JOINTS = {}
for pb in pmx_arm.data.bones:
    rn = match_bone(pb.name)
    if rn and rn not in PMX_JOINTS:
        PMX_JOINTS[rn] = (pmx_arm.matrix_world @ pb.head_local).copy()
# 没有规则命中 Head(頭→Neck_1)：头骨关节位单独取"頭"骨(排除頭紗等)
if "Head" not in PMX_JOINTS:
    for pb in pmx_arm.data.bones:
        if pb.name.split(".")[0] == "頭":
            PMX_JOINTS["Head"] = (pmx_arm.matrix_world @ pb.head_local).copy()
            break
print("PMX_JOINTS", len(PMX_JOINTS), {k: tuple(round(c, 3) for c in v) for k, v in
      list(PMX_JOINTS.items()) if k in ("Hip", "Head", "L_Foot", "R_Foot", "L_Toe", "L_Shin", "L_UpperArm", "L_Hand")})

#@STAGE 3 袖骨阵入骨架(加骨)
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
# Pc物理骨入骨架:位置取PMX骨世界位。父级两遍赋值——链内强制线性父级(chain沿父链解算,
# 链顺序=物理顺序,PMX原层级若与链分组冲突以链为准),链根按PC_PARENT挂核心/宿主物理骨
_pc_new = 0
for _b in pmx_arm.data.bones:
    if _b.name not in PCB:
        continue
    _pc = PCB[_b.name]
    if _pc in _eb:
        continue
    _nb = _eb.new(_pc)
    _nb.head = _arm_winv @ (pmx_arm.matrix_world @ _b.head_local)
    _nb.tail = _arm_winv @ (pmx_arm.matrix_world @ _b.tail_local)
    if (_nb.tail - _nb.head).length < 1e-6:
        _nb.tail = _nb.head + Vector((0, 0, 0.005))
    _nb.use_connect = False
    _pc_new += 1
for ch in CHAINS:
    for _i, _pc in enumerate(ch["pc"]):
        _nb = _eb.get(_pc)
        if _nb is None:
            continue
        if _i == 0:
            _kind, _pn = PC_PARENT.get(_pc, ("core", "Hip"))
            _nb.parent = _eb.get(_pn)
        else:
            _nb.parent = _eb.get(ch["pc"][_i - 1])
bpy.ops.object.mode_set(mode="OBJECT")
print("SLV_BONES", _slv_new, "PC_BONES", _pc_new)

#@STAGE 4 权重转移到RE4骨(只改权重)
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
_pcw = collections.Counter()
_idx2name = {vg.index: nm for nm, vg in groups.items()}
for v in char.data.vertices:
    for g in v.groups:
        if g.weight > 1e-4 and _idx2name.get(g.group, "").startswith("Pc"):
            _pcw[_idx2name[g.group]] += 1
print("PC_WEIGHTED", len(_pcw), "of", sum(1 for n in groups if n.startswith("Pc")), "sample", _pcw.most_common(6))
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

#@STAGE 5 躯干骨骼适配(平移缩放+躯干snap,手脚单独步骤)
FIT_K = 1.0

def bone_pos(name, tail=False):
    b = arm.data.bones[name]
    return arm.matrix_world @ (b.tail_local if tail else b.head_local)

def dominant_name(v):
    if not v.groups:
        return "Hip"
    g = max(v.groups, key=lambda x: x.weight)
    return char.vertex_groups[g.group].name

def _edit_bones():
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for b in eb:
        if not b.name.startswith("Slv"):
            b.use_connect = False
    return eb

def _end_edit():
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

def _move_bones(eb, fn):
    """对每根非Slv骨的 head/tail 应用世界坐标变换 fn(w)->w'。"""
    mw = arm.matrix_world
    winv = mw.inverted()
    for b in eb:
        if b.name.startswith(("Slv", "Pc")):
            continue  # 物理骨位就是PMX网格原位,不做平移/缩放
        for attr in ("head", "tail"):
            setattr(b, attr, winv @ fn(mw @ getattr(b, attr)))

def _bone_subtree(eb, root):
    out, stack = [], [eb[root]]
    while stack:
        b = stack.pop()
        if b.name.startswith(("Slv", "Pc")):
            continue  # 袖骨阵/物理骨钉在网格原位，不跟臂骨变换
        out.append(b)
        stack.extend(b.children)
    return out

SNAP_DELTAS = {}   # 骨名 -> 局部空间平移量(snap 到 PMX 关节位)
SNAP_APPLIED = set()

def _bone_group(name):
    """按父链归类: 臂(L_/R_UpperArm 子树,含手) / 脚(L_/R_Foot 子树) / 其余躯干。"""
    b = arm.data.bones.get(name)
    while b is not None:
        if b.name in ("L_UpperArm", "R_UpperArm"):
            return "arm"
        if b.name in ("L_Foot", "R_Foot", "L_Toe", "R_Toe"):
            return "foot"
        b = b.parent
    if "Foot" in name or "Toe" in name:
        return "foot"
    if any(k in name for k in ("Hand", "Palm", "Thumb", "IndexF", "MiddleF", "RingF", "PinkyF")):
        return "arm"
    return "torso"

def apply_snap(group):
    """应用一组 SNAP_DELTAS(整骨平移,保方向/长度/roll,动画局部轴不变),网格不动。"""
    eb = _edit_bones()
    n = 0
    for b in eb:
        if b.name in SNAP_APPLIED or b.name not in SNAP_DELTAS:
            continue
        if _bone_group(b.name) != group:
            continue
        b.head += SNAP_DELTAS[b.name]
        b.tail += SNAP_DELTAS[b.name]
        SNAP_APPLIED.add(b.name)
        n += 1
    _end_edit()
    return n

def fit_bones_to_mesh():
    """骨骼版：关节位全部直接取 PMX 骨位(PMX_JOINTS,PMX骨架本来就长在网格上),
    未映射骨(辅助骨)只做平移+身高缩放兜底。网格保持PMX原样。
    这里只算 SNAP_DELTAS + 应用躯干组;脚/手在各自阶段应用,方便分步检查。"""
    global FIT_K
    if "L_Foot" not in PMX_JOINTS or "R_Foot" not in PMX_JOINTS:
        print("FIT_SKIP no pmx foot joints")
        return
    pmx_ankle = (PMX_JOINTS["L_Foot"] + PMX_JOINTS["R_Foot"]) * 0.5
    pmx_top = PMX_JOINTS.get("Head") or PMX_JOINTS.get("Neck_1") or pmx_ankle + Vector((0, 0, 1.3))
    foot_b = (bone_pos("L_Foot") + bone_pos("R_Foot")) * 0.5
    head_b = bone_pos("Head")
    # 平移: Leon踝点 -> PMX踝点(整骨架)
    shift = pmx_ankle - foot_b
    print(f"FIT_SHIFT {tuple(round(c, 4) for c in shift)}")
    eb = _edit_bones()
    _move_bones(eb, lambda w, s=shift: w + s)
    _end_edit()
    # 身高缩放: 绕踝点,骨高/PMX高(只兜底未映射骨,映射骨随后各自snap)
    FIT_K = max(0.2, (pmx_top.z - pmx_ankle.z) / max(0.2, head_b.z - foot_b.z))
    eb = _edit_bones()
    _move_bones(eb, lambda w: Vector((
        pmx_ankle.x + (w.x - pmx_ankle.x) * FIT_K,
        pmx_ankle.y + (w.y - pmx_ankle.y) * FIT_K,
        pmx_ankle.z + (w.z - pmx_ankle.z) * FIT_K)))
    _end_edit()
    # 算映射骨 snap 位移:映射骨->PMX关节位;未映射骨继承父位移(Palm挂点随手走)。
    winv = arm.matrix_world.inverted()
    eb = _edit_bones()
    for b in eb:  # edit_bones按层级序遍历,父先于子
        if b.name.startswith(("Slv", "Pc")):
            continue  # 物理骨不snap,位置保持PMX网格原位
        if b.name in PMX_JOINTS:
            SNAP_DELTAS[b.name] = (winv @ PMX_JOINTS[b.name]) - b.head
        elif b.parent and b.parent.name in SNAP_DELTAS:
            SNAP_DELTAS[b.name] = SNAP_DELTAS[b.parent.name]
    _end_edit()
    n = apply_snap("torso")
    print(f"FIT_BONES k {FIT_K:.3f} snapped torso {n} pending {len(SNAP_DELTAS) - n}")

fit_bones_to_mesh()

# 骨骼版：骨架在 stage5 已按 FIT_K 缩进骨数据（绕足点世界缩放≈局部平移同倍缩），
# 外部 skeleton.5 的平移按同倍缩即可。网格从头到尾不动。
SHRINK_K = FIT_K
print("SHRINK_K bones", round(FIT_K, 4))

dom2 = collections.Counter(dominant_name(v) for v in char.data.vertices)
print("DOMINANT2", dom2.most_common(14))
arm_w = {n: c for n, c in sorted(dom2.items()) if n[:2] in ("L_", "R_") and any(k in n for k in ("Shoulder", "Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky"))}
print("ARM_WEIGHTS", arm_w)

#@STAGE 6 脚部骨骼绑定(Foot/Toe snap+鞋底权重收尾)
print("FOOT_SNAP", apply_snap("foot"))

# 鞋底修复（历史 commit 3e44b6b）：鞋底/鞋帮顶点上挂着的 Thigh/Shin 混合权重
# 收干净到 Foot——只改权重不动几何，修 Leon 腿型比例下脚掌向前拉长变形。
def set_only(v, name):
    for g in list(v.groups):
        char.vertex_groups[g.group].remove([v.index])
    vg = char.vertex_groups.get(name) or char.vertex_groups.new(name=name)
    vg.add([v.index], 1.0, "REPLACE")

moved_boot = 0
mw_char = char.matrix_world
for v in char.data.vertices:
    p = mw_char @ v.co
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
    set_only(v, side + "Foot")
    moved_boot += 1
print("BOOT_FIX", moved_boot)

#@STAGE 7 手臂骨骼绑定(臂区网格A→T+臂链snap,唯一动网格的步骤)
def _arm_side_fit(s):
    """s='L_'/'R_'。Lili 是 A-pose(臂下垂~37°),Leon 骨架/动画是 T-pose。
    把臂区顶点(臂链+袖阵权重)绕 PMX 肩点转到 Leon 臂向(T),权重比例 slerp 做过渡;
    Slv 袖骨阵同转(钉在袖网上);臂链骨 snap 到旋转后的 PMX 关节位。"""
    side1 = s[0]
    if f"{s}UpperArm" in SNAP_APPLIED:
        print("ARM_T_SKIP 已应用", s)
        return
    pivot = PMX_JOINTS.get(f"{s}UpperArm")
    if pivot is None or f"{s}Hand" not in PMX_JOINTS:
        print("ARM_T_SKIP", s)
        return
    pmx_dir = (PMX_JOINTS[f"{s}Hand"] - PMX_JOINTS[f"{s}UpperArm"]).normalized()
    # 臂骨此刻还没 snap,仍是 Leon 缩放后的 T 位 —— 目标方向取 Leon 臂向
    leon_dir = (bone_pos(f"{s}Hand") - bone_pos(f"{s}UpperArm")).normalized()
    R = pmx_dir.rotation_difference(leon_dir).to_matrix()
    Rq = R.to_quaternion()
    print(f"ARM_T {s} deg {Rq.angle * 57.3:.1f}")
    mw_c, winv_c = char.matrix_world, char.matrix_world.inverted()
    mw_a, winv_a = arm.matrix_world, arm.matrix_world.inverted()
    # 1) 顶点:臂链/手指/Palm/袖阵的权重和做 slerp 比例,肩腋处自动平滑过渡
    arm_vg = {i for i, g in enumerate(char.vertex_groups)
              if (g.name.startswith(s) and any(k in g.name for k in
                  ("UpperArm", "Forearm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky", "Palm")))
              or g.name.startswith(f"Slv{side1}") or g.name in ARM_PC[s]}
    moved = 0
    for v in char.data.vertices:
        w = sum(g.weight for g in v.groups if g.group in arm_vg)
        if w < 1e-4:
            continue
        q = Quaternion((1, 0, 0, 0)).slerp(Rq, min(1.0, w))
        vw = mw_c @ v.co
        v.co = winv_c @ (pivot + q.to_matrix() @ (vw - pivot))
        moved += 1
    print(f"ARM_T {s} verts {moved}")
    # 2) Slv 袖骨阵整组绕肩点转(保持在旋转后的袖网原位)
    eb = _edit_bones()
    for b in eb:
        if b.name.startswith(f"Slv{side1}") or b.name in ARM_PC[s]:
            for attr in ("head", "tail"):
                setattr(b, attr, winv_a @ (pivot + R @ (mw_a @ getattr(b, attr) - pivot)))
    _end_edit()
    # 3) 臂链 snap 到"旋转后的"PMX 关节位(整骨平移,朝向/roll 保 Leon)
    # 侧前缀+组双过滤:只 _bone_group 不分左右(L pass 挪坏 R 臂);只 startswith 会
    # 把同前缀的 L_Foot 等腿骨也拽去绕肩转。
    eb = _edit_bones()
    ad = {}
    for b in eb:
        if (b.name.startswith(("Slv", "Pc")) or not b.name.startswith(s)
                or _bone_group(b.name) != "arm"):
            continue
        if b.name in PMX_JOINTS:
            tgt = pivot + R @ (PMX_JOINTS[b.name] - pivot)
            ad[b.name] = (winv_a @ tgt) - b.head
        elif b.parent and b.parent.name in ad:
            ad[b.name] = ad[b.parent.name]
    for b in eb:
        d = ad.get(b.name)
        if d is not None:
            b.head += d
            b.tail += d
            SNAP_APPLIED.add(b.name)
    _end_edit()
    print(f"ARM_T {s} bones snapped {len(ad)}")

# 防重入在 _arm_side_fit 内:臂骨进 SNAP_APPLIED 即跳过(重跑管线时 SNAP 表重置自动放开)
_arm_side_fit("L_")
_arm_side_fit("R_")
# 兜底:分组漏网的骨(理论没有)补 snap,保证导出骨架一致
_rest = len(SNAP_DELTAS) - len(SNAP_APPLIED)
if _rest:
    print("SNAP_REST", _rest, apply_snap("torso"), apply_snap("foot"))

#@STAGE 8 预览渲染+材质拆分图集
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
        bpy.data.objects.remove(obj, do_unlink=True)
        continue
    vs = obj.data.vertices
    n = len(vs)
    pick = [0, n // 5, n // 3, n // 2, (2 * n) // 3, (4 * n) // 5, n - 1]
    sig = (base.lower(), n, tuple((round(vs[j].co.x, 3), round(vs[j].co.y, 3), round(vs[j].co.z, 3)) for j in pick))
    if sig in seen_sig:
        print("SKIP_DUP", n)
        bpy.data.objects.remove(obj, do_unlink=True)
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
        bpy.data.objects.remove(obj, do_unlink=True)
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
    if _name == "metal2" and PROP:
        continue  # 并入手持道具时 metal2=道具槽,必须保持手部绑定,不能跟 Head(阿哈面具飘头bug)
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
        _groups = [(g.group, g.weight) for g in _v.groups if g.weight > 1e-4]
        _groups.sort(key=lambda t: t[1], reverse=True)
        _vg.add([_v.index], _w, "REPLACE")
        if _w >= 0.999:
            for _gi, _gw in _groups:
                if _gi != _vg.index:
                    _o.vertex_groups[_gi].add([_v.index], 0.0, "REPLACE")
        elif _groups and _groups[0][0] != _vg.index:
            _o.vertex_groups[_groups[0][0]].add([_v.index], 1.0 - _w, "REPLACE")
            for _gi, _gw in _groups[1:]:
                if _gi != _vg.index:
                    _o.vertex_groups[_gi].add([_v.index], 0.0, "REPLACE")
        _moved += 1
    print("HEAD_REBIND", _name, _moved)

# 阿哈发/头皮肤权重修复：PMX「頭」在重定向时落到 Neck_1，低头动画里
# 脸跟 Head 走、头皮/发帽却留 Neck_1，出现“脸下去了头发还在原位”。
# hei 不应吃 Neck_1：高位发根/发帽转 Head；低位长发上残留的 Neck_1
# 转移到该点主导的 Pc 发链，避免把发梢重新绑死。body 只迁移头高区，颈皮留 Neck_1。
def _vg_weight(_v, _idx):
    for _g in _v.groups:
        if _g.group == _idx:
            return _g.weight
    return 0.0

def _move_neck_weight(_name, _head_only_fn=None, _hei_pc_fallback=False):
    _o = by_name.get(_name)
    _o = _o[0] if isinstance(_o, list) and _o else None
    if _o is None or "Neck_1" not in _o.vertex_groups:
        return
    _nk = _o.vertex_groups["Neck_1"]
    _hg = _o.vertex_groups.get("Head") or _o.vertex_groups.new(name="Head")
    _moved = 0
    for _v in _o.data.vertices:
        _nw = _vg_weight(_v, _nk.index)
        if _nw <= 1e-4:
            continue
        _factor = 1.0
        if _head_only_fn is not None:
            _factor = _head_only_fn(_v.co.z)
        if _factor <= 0:
            continue
        _target = _hg
        if _hei_pc_fallback and _v.co.z < 1.20:
            _pcs = [(_g.weight, _g.group) for _g in _v.groups
                    if _g.weight > 0.01 and _o.vertex_groups[_g.group].name.startswith("Pc")]
            if _pcs:
                _target = _o.vertex_groups[max(_pcs)[1]]
        _amount = _nw * _factor
        _target.add([_v.index], _vg_weight(_v, _target.index) + _amount, "REPLACE")
        _nk.add([_v.index], _nw - _amount, "REPLACE")
        _moved += 1
    print("NECK_HEAD_FIX", _name, _moved)

_move_neck_weight("body", lambda z: 1.0 if z > HEAD_CUT else (0.5 if z > HEAD_CUT - HEAD_BAND else 0.0))
_move_neck_weight("hei", None, True)
# 袖权重不动：挂袖布料在 Slv 骨阵上走链物理，紧袖是 PMX 原绑（ひじ→Forearm）。
# 之前的袖口重绑补丁已撤——网格/权重保持 PMX 原样，修正全部走骨骼。
#@STAGE 8.5 头罩岛删除+头颈渲染(_20头巾复制品,Neck_1主绑岛z>1.40)
def _hood_drop():
    """删 dress2 里 Neck_1 主绑定(>50%)、岛顶 z>1.40 的连通岛:
    700x2+264x2=1928v 恰为 _20 face 头巾的复制品(重复会盖成两层)。
    z<1.40 的颈圈/领基岛(198v/192v)保留——全删会把脖子下缘啃成锯齿。"""
    import bmesh
    dress = by_name.get("dress2")
    dress = dress[0] if isinstance(dress, list) and dress else None
    if dress is None or dress.type != "MESH":
        print("HOOD_SKIP no dress2"); return
    vgn = [g.name for g in dress.vertex_groups]
    nk = vgn.index("Neck_1") if "Neck_1" in vgn else None
    adj = collections.defaultdict(set)
    for p in dress.data.polygons:
        for vi in p.vertices:
            adj[vi].update(p.vertices)
    seen, kill_v = set(), set()
    for v0 in range(len(dress.data.vertices)):
        if v0 in seen or v0 not in adj:
            continue
        stack, comp = [v0], set()
        while stack:
            x = stack.pop()
            if x in comp: continue
            comp.add(x); seen.add(x); stack.extend(adj[x] - comp)
        zmax = max(dress.data.vertices[v].co.z for v in comp)
        if zmax <= 1.40:
            continue
        n1 = sum(1 for v in comp for g in dress.data.vertices[v].groups
                 if g.group == nk and g.weight > 0.3) if nk is not None else 0
        if n1 / len(comp) > 0.5:
            print("HOOD_KILL island", len(comp), "zmax", round(zmax, 3))
            kill_v |= comp
    kill_f = {p.index for p in dress.data.polygons if set(p.vertices) <= kill_v}
    print("HOOD verts", len(kill_v), "faces", len(kill_f))
    if kill_f:
        bm = bmesh.new(); bm.from_mesh(dress.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sorted(kill_f)], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(dress.data); bm.free()

def _neck_shot(path):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("hoodcam"); co = bpy.data.objects.new("hoodcam", cam)
    sc.collection.objects.link(co); sc.camera = co
    co.location = (0, -0.55, 1.38); co.rotation_euler = (math.radians(90), 0, 0)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"
    sc.render.resolution_x, sc.render.resolution_y = 480, 800
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)

_neck_shot(os.path.join(os.path.dirname(OUT), "_hoodcheck_pre.png"))
_hood_drop()
_neck_shot(os.path.join(os.path.dirname(OUT), "_hoodcheck_post.png"))

#@STAGE 9 槽位合并+导出骨架+部署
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

#@STAGE 8.9 阿哈:袖口飘带+浮空月牙饰片整片删除(用户在大对比场景圈定)
# body网格内权重主要落在袖链Pc23/Pc47与月饰链Pc49上的顶点=双层袖口长飘带+浮空月牙碎片,
# 渲染核对过红(用户选区)蓝(规则补抓)完全同族,两层飘带都含。链骨保留空转(yifu先例无害)。
if "RE4_Aha" in OUT:
    import bmesh as _bm9
    _body9 = next((o for o in slots if o.name.endswith("__body")), None)
    if _body9 is not None:
        _tg9 = {g.index for g in _body9.vertex_groups
                if g.name.startswith(("Pc23_", "Pc47_", "Pc49_"))}
        _kv9 = {v.index for v in _body9.data.vertices
                if sum(g.weight for g in v.groups if g.group in _tg9) >= 0.5}
        _kf9 = {p.index for p in _body9.data.polygons if len(set(p.vertices) & _kv9) >= 2}
        # 嘴唇皱缩修复: 阿哈唇骨(唇L系)被物理预算裁剪后权重乱并到Pc81颈链/脊柱,
        # 和Head权重两头扯把嘴扯成皱团。脸部高度(z>1.35)的body顶点带任何Pc权重的一律强制纯Head。
        _hg = _body9.vertex_groups.get("Head")
        if _hg is None:
            _hg = _body9.vertex_groups.new(name="Head")
        if True:
            # 只限脸/下巴小区(|x|<0.15): 之前全z>1.35扫,把肩袖物理件(袖口披布z达1.4+)也绑死头骨,
            # 变成横戳的"机翼"(2026-12-03实战: FACEPC误伤1897顶点里大半是袖子)
            _facefix = [v.index for v in _body9.data.vertices
                        if v.co.z > 1.35 and abs(v.co.x) < 0.15
                        and any(g.weight > 0.01 and _body9.vertex_groups[g.group].name.startswith("Pc") for g in v.groups)]
            for _vi in _facefix:
                _v = _body9.data.vertices[_vi]
                for _g in list(_v.groups):
                    _body9.vertex_groups[_g.group].add([_vi], 0.0, "REPLACE")
                _hg.add([_vi], 1.0, "REPLACE")
            print("FACEPC_FIX verts", len(_facefix))
        print("SLVMOON_KILL verts", len(_kv9), "faces", len(_kf9), "vgs", len(_tg9))
        if _kf9:
            bm9 = _bm9.new(); bm9.from_mesh(_body9.data)
            bm9.faces.ensure_lookup_table()
            _bm9.ops.delete(bm9, geom=[bm9.faces[i] for i in sorted(_kf9) if i < len(bm9.faces)], context="FACES")
            _bm9.ops.delete(bm9, geom=[v for v in bm9.verts if not v.link_faces], context="VERTS")
            bm9.to_mesh(_body9.data); bm9.free()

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
# 对象矩阵烘平：纯坐标重定基，几何零变化（PMX导入残留的对象变换归一，导出写局部坐标才不错位）
bpy.ops.object.select_all(action="DESELECT")
for _o in coll.objects:
    _o.select_set(True)
bpy.context.view_layer.objects.active = slots[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
# 导出前堆叠诊断: 每个槽位同位顶点(>3个堆在同一坐标)的数量——对比重导入后的,锁定塌陷发生在导出内还是导出前
for _o in slots:
    _seen = {}
    for _v in _o.data.vertices:
        _k = (round(_v.co.x, 4), round(_v.co.y, 4), round(_v.co.z, 4))
        _seen[_k] = _seen.get(_k, 0) + 1
    _stk = sorted(((k, n) for k, n in _seen.items() if n > 3), key=lambda x: -x[1])[:3]
    print("PREEXPORT_STACK", _o.name, "verts", len(_o.data.vertices), "uniq", len(_seen), "worst", _stk)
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
    try:
        tool = bpy.context.scene.tex_convert_tool
    except AttributeError:
        print("EYE_TEX_SKIP tex_convert_tool unavailable")
        tool = None
    tex_out = os.path.join(os.path.dirname(OUT), "metal2_ALBD.tex.143221013")
    if tool is not None:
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

# stage6 已把全部非 Slv 骨重定位/旋转，skeleton.5 必须写每根骨的实际局部变换，
# 否则游戏骨架仍是 Leon 原姿态而网格绑定的是转过的骨 → 手臂变形。
seated = seated_locals([b.name for b in arm.data.bones if not b.name.startswith(("Slv", "Pc"))])
for bone in skel.boneEntryList:
    if bone.boneName not in seated:
        continue
    loc, rot = seated[bone.boneName]
    bone.translation = loc
    bone.rotation = rot
    print(f"SEAT_SKEL {bone.boneName} {tuple(round(c, 4) for c in loc)}")
# Slv 袖骨阵【不写进】skeleton.5(2026-11-20 实测):
# 链模拟按名解析骨，命中骨架里的隐形关节就不驱动网格同名关节→袖子死。
# 能动的链骨(Hair_/sleeveD/chest/tail)全是只存在于网格的关节。
# Slv 骨+权重留在网格 armature 里即可,骨架必须没有它们。
print("SLV_SKEL skipped(mesh-only physics joints)")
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

#@STAGE 9.5 袖子物理链落盘(v35模板克隆14组Slv)+链部署
def build_slv_chain():
    """以 v35 chain 为底(自带 tail/sleeveD/chest 组+settingID=3),
    克隆 sleeveD 组为 14 条 Slv 袖链(每侧7列×16节,终止 Slv*_15_c),
    写到 pipe 目录并装四槽。骨架无 Slv 时,链才会驱动网格里的袖骨。"""
    sys.path.append(r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.5\scripts\addons\RE-Chain-Editor-main")
    import copy as _copy
    from modules.file_re_chain import readREChain, writeREChain
    from modules.pymmh3 import hash_wide
    V35 = r"E:\mod_make\RE4_Lili\tmp\v35\cha000_00.chain.53"
    if not os.path.isfile(V35):
        print("CHAIN_SKIP template missing", V35); return
    c = readREChain(V35)
    src_grp = next(g for g in c.ChainGroupList if "sleeveD" in g.terminateNodeName)
    for s in "LR":
        for col in range(7):
            ng = _copy.deepcopy(src_grp)
            term = f"Slv{s}_15_{col}"
            ng.terminateNodeName = term
            ng.terminateNodeNameHash = hash_wide(term)
            while len(ng.nodeList) < 16:
                ng.nodeList.append(_copy.deepcopy(ng.nodeList[-1]))
            ng.nodeCount = 16
            ng.windID = 0
            c.ChainGroupList.append(ng)
    # Pc物理链:terminate=末骨,nodeCount=链长;mass→gravityCoef,PMX关节限位×7→angleLimitRad,
    # 方向四元数按指南公式:骨段方向表达在父骨rest系,+X为基准(fix_quats验证版)
    amw = arm.matrix_world
    LILI20_FOR_HAIR = r"E:\mod_make\RE4_Lili\pkg\natives\STM\_Chainsaw\Character\ch\cha0\cha000_20.chain.53"
    native_hair_grp = None
    native_hair_set = None
    if os.path.isfile(LILI20_FOR_HAIR):
        hc20 = readREChain(LILI20_FOR_HAIR)
        native_hair_grp = next((g for g in hc20.ChainGroupList if g.terminateNodeName == "Hair_B_end"), None)
        if native_hair_grp is not None:
            native_hair_set = next((s for s in hc20.ChainSettingsList if s.id == native_hair_grp.settingID), None)
    NATIVE_SKIRT_CHAIN = r"E:\mod_make\RE4_Fischl\extract\RE4_EXTRACT\re_chunk_000\natives\STM\_Chainsaw\Character\ch\chc0\chc001\30\00\chc001_30_00.chain.53"
    native_skirt_grp = None
    native_skirt_set = None
    if os.path.isfile(NATIVE_SKIRT_CHAIN):
        sc = readREChain(NATIVE_SKIRT_CHAIN)
        native_skirt_grp = next((g for g in sc.ChainGroupList if g.terminateNodeName == "Skirt02_chain00_end"), None)
        if native_skirt_grp is not None:
            native_skirt_set = next((s for s in sc.ChainSettingsList if s.id == native_skirt_grp.settingID), None)
    src_set = next((s for s in c.ChainSettingsList if s.id == src_grp.settingID), c.ChainSettingsList[0])
    pc_set = _copy.deepcopy(src_set)
    pc_set.id = max(s.id for s in c.ChainSettingsList) + 1
    pc_set.damping = 0.30; pc_set.minDamping = 0.26
    pc_set.secondDamping = 0.05; pc_set.secondMinDamping = 0.05
    pc_set.hardness = 0.3
    pc_set.gravityY = -12.0   # 非头发 Pc 共用 setting；头发另用官方 Hair 参数的独立 setting(-15)，不要把裙摆/袖子也拉成 -15。
    pc_set.reduceSelfDistanceRate = 0.15
    pc_set.springForce = 0.0
    pc_set.springLimitRate = 0.0; pc_set.springMaxVelocity = 0.0
    pc_set.windEffectCoef = 0.05; pc_set.envWindEffectCoef = 0.10
    c.ChainSettingsList.append(pc_set)
    pc_hair_set = None
    if native_hair_set is not None:
        pc_hair_set = _copy.deepcopy(pc_set)
        pc_hair_set.id = max(s.id for s in c.ChainSettingsList) + 1
        for _sk, _sv in native_hair_set.__dict__.items():
            if _sk in ("id", "jointList", "padding", "padding2") or isinstance(_sv, list):
                continue
            if hasattr(pc_hair_set, _sk):
                setattr(pc_hair_set, _sk, _sv)
        c.ChainSettingsList.append(pc_hair_set)
    pc_skirt_set = None
    if native_skirt_set is not None:
        pc_skirt_set = _copy.deepcopy(pc_set)
        pc_skirt_set.id = max(s.id for s in c.ChainSettingsList) + 1
        for _sk, _sv in native_skirt_set.__dict__.items():
            if _sk in ("id", "jointList", "padding", "padding2") or isinstance(_sv, list):
                continue
            if hasattr(pc_skirt_set, _sk):
                setattr(pc_skirt_set, _sk, _sv)
        c.ChainSettingsList.append(pc_skirt_set)
    # 胸链专用 setting：照抄提弗洛斯(cha200)实测乳摇有效的 SET4。
    # 核心机理是 springForce=0.1 弱弹簧回位与重力下垂形成对抗平衡，外加 75° 锥限位；
    # 独立 id，不要和发/裙共用(setting 弹簧会硬化头发)。
    pc_chest_set = _copy.deepcopy(pc_set)
    pc_chest_set.id = max(s.id for s in c.ChainSettingsList) + 1
    pc_chest_set.damping = 0.12; pc_chest_set.minDamping = 0.12
    pc_chest_set.secondDamping = 0.08; pc_chest_set.secondMinDamping = 0.08
    pc_chest_set.dampingPow = 1.0; pc_chest_set.secondDampingPow = 1.0
    pc_chest_set.hardness = 0.2
    pc_chest_set.gravityX = 0.0; pc_chest_set.gravityY = -9.8; pc_chest_set.gravityZ = 0.0
    pc_chest_set.springForce = 0.1
    pc_chest_set.springLimitRate = 0.0; pc_chest_set.springMaxVelocity = 0.0
    pc_chest_set.reduceSelfDistanceRate = 0.3
    pc_chest_set.angleLimitInteractionRatio = 0.3
    pc_chest_set.stretchInteractionRatio = 0.3
    pc_chest_set.coefOfElasticity = 0.0
    pc_chest_set.motionForce = 0.0
    pc_chest_set.windEffectCoef = 0.0; pc_chest_set.envWindEffectCoef = 0.1
    if hasattr(pc_chest_set, "settingsAttrFlags"):
        pc_chest_set.settingsAttrFlags = 1
    if hasattr(pc_chest_set, "groupDefaultAttr"):
        pc_chest_set.groupDefaultAttr = 16
    c.ChainSettingsList.append(pc_chest_set)
    # 提弗洛斯胸链限位锥方向四元数(x,y,z,w)，按侧套用；胸是斜向下外的锥，
    # 程序按骨段方向算出的限位锥会把胸拧坏，必须用实测值。
    CHEST_DIRQ = {
        "R": (-1.5904728e-08, -0.8015550375, -0.0073104175, 0.5978763103),
        "L": (1.0732418e-08, -0.6161811352, -0.0056205504, 0.7875844240),
    }
    terms = {g.terminateNodeName for g in c.ChainGroupList}
    pc_groups = 0
    enable_shoulder_phys_trim = False  # 用户确认 5 节整条发链形态正常；分离根因是 Neck_1/Head 蒙皮，不再裁根节
    for chn in CHAINS:
        if len(chn["pc"]) < 2:
            continue  # 单骨链无摆动意义,骨头保留在网格里刚随父级
        # 胸链不再刚性化(2026-12-04 终案): 塌陷根因不是 RE chain 托不住,而是权重解剖发现
        # 胸皮肤大半在 Pc21/Pc46 链骨上、chest_R/L 胸骨上一个顶点都没有——之前调错对象。
        # 提弗洛斯参数(独立 setting + 75°锥 + springForce=0.1)套到这两条链上即乳摇成功。

        term = chn["pc"][-1]
        if term in terms:
            continue
        seq = list(chn["pc"])
        root_bone = arm.data.bones.get(seq[0])
        root_parent = root_bone.parent if root_bone else None
        root_parent_name = root_parent.name if root_parent else ""
        head_rooted = False
        while root_parent:
            if root_parent.name == "Head":
                head_rooted = True
                break
            root_parent = root_parent.parent
        if enable_shoulder_phys_trim and head_rooted and len(seq) > 3:
            zvals = [(amw @ arm.data.bones[x].head_local).z for x in seq]
            if zvals[0] > 1.45 and zvals[-1] < 1.32:
                start_idx = next((i for i, z in enumerate(zvals) if z <= 1.32), 0)
                if 0 < start_idx <= len(seq) - 2:
                    print("SHOULDER_PHYS_START", chn["key"], seq[0], "->", seq[start_idx])
                    seq = seq[start_idx:]
        is_hair_chain = pc_hair_set is not None and any(w in chn["key"] for w in ("髪", "髮", "劉海"))
        is_skirt_chain = pc_skirt_set is not None and "裙" in chn["key"]
        is_chest_chain = "胸" in chn["key"]
        parent_step = -1
        if root_parent_name.startswith("Pc") and "_" in root_parent_name:
            try:
                parent_step = int(root_parent_name.rsplit("_", 1)[1])
            except Exception:
                parent_step = -1
        if "RE4_Aha" in OUT and is_hair_chain and root_parent_name.startswith("Pc") and parent_step > 4:
            # 阿哈末端二级发链(Pc08~11/Pc35~36)挂在主长发链下段；再独立跑 chain
            # 会和主链双重驱动，发梢碎散。挂在 Pc*_04 的较大侧发链(Pc12/Pc37)
            # 仍保留物理，否则上半面会僵住像断掉。
            print("UNIFY_HAIR skip tip chain", chn["key"], seq[0], "parent", root_parent_name)
            continue
        ng = _copy.deepcopy(src_grp)
        ng.terminateNodeName = term
        ng.terminateNodeNameHash = hash_wide(term)
        ng.nodeCount = len(seq)
        ng.settingID = pc_hair_set.id if is_hair_chain else (pc_skirt_set.id if is_skirt_chain else (pc_chest_set.id if is_chest_chain else pc_set.id))
        if is_hair_chain:
            ng.attrFlags = native_hair_grp.attrFlags
            ng.endRotConstMax = native_hair_grp.endRotConstMax
            ng.collisionFilterFlags = native_hair_grp.collisionFilterFlags
        elif is_skirt_chain:
            ng.attrFlags = native_skirt_grp.attrFlags
            ng.endRotConstMax = native_skirt_grp.endRotConstMax
            ng.collisionFilterFlags = native_skirt_grp.collisionFilterFlags
        elif is_chest_chain:
            ng.attrFlags = 33971   # 提弗洛斯 breast 组实测值
            ng.endRotConstMax = 12.5
            ng.collisionFilterFlags = 0
        ng.windID = 0
        ng.nodeList = []
        for i, pcn in enumerate(seq):
            nd = _copy.deepcopy(src_grp.nodeList[min(i, len(src_grp.nodeList) - 1)])
            pmxn = PCPMX[pcn]
            nd.gravityCoef = min(1.0, max(0.25, _bmass.get(pmxn, 1.0)))
            # 分部位限位: ×7是为裙摆调的,胸/发直接套用会甩飞塌陷(阿哈实战:胸94°乱甩塌进躯干,侧发糊脸)
            _k = chn["key"]
            if "胸" in _k:
                lim = _jlim.get(pmxn, 0) * 1.2
                if lim <= 0.01:
                    lim = 0.1
                nd.angleLimitRad = 3.14   # 胸:莉莉实证限位π=不限,形状靠弹簧回位+正常重力维持,限位反而拧坏方向
                # gravityCoef 保持全额(莉莉Breast链grav=1.0)
            elif any(w in _k for w in ("髪", "髮", "劉海", "袖", "帶", "帯", "背鏈", "月", "領結", "领带", "耳環")):
                lim = _jlim.get(pmxn, 0) * 3.0
                if lim <= 0.01:
                    lim = 0.2 + 0.03 * i
                nd.angleLimitRad = min(0.7, max(0.12, lim))
            else:
                lim = _jlim.get(pmxn, 0) * 7.0
                if lim <= 0.01:
                    lim = 0.3 + 0.04 * i
                nd.angleLimitRad = min(1.65, max(0.18, lim))
            nd.collisionRadius = min(0.05, max(0.008, _brad.get(pmxn, 0.25) * 0.08))
            nd.collisionFilterFlags = 2
            nd.angleLimitRestitution = 0.0
            nd.windCoef = 1.0
            if is_hair_chain:
                hn = native_hair_grp.nodeList[min(i, len(native_hair_grp.nodeList) - 1)]
                nd.gravityCoef = 1.0
                nd.windCoef = 1.0
                nd.collisionRadius = 0.0
                nd.collisionFilterFlags = hn.collisionFilterFlags
                nd.collisionShape = hn.collisionShape
                nd.angleMode = hn.angleMode
                nd.attachType = hn.attachType
                nd.rotationType = hn.rotationType
                nd.angleLimitRad = (0.2617993878, 0.5235987756, 0.7853981634, 1.0471975512)[min(i, 3)]
                nd.angleLimitDistance = hn.angleLimitDistance
                nd.angleLimitRestitution = hn.angleLimitRestitution
                nd.angleLimitRestituteStopSpeed = hn.angleLimitRestituteStopSpeed
            elif is_skirt_chain:
                sn = native_skirt_grp.nodeList[min(i, len(native_skirt_grp.nodeList) - 1)]
                nd.gravityCoef = sn.gravityCoef
                nd.windCoef = sn.windCoef
                nd.collisionRadius = sn.collisionRadius
                nd.collisionFilterFlags = sn.collisionFilterFlags
                nd.collisionShape = sn.collisionShape
                nd.angleMode = sn.angleMode
                nd.attachType = sn.attachType
                nd.rotationType = sn.rotationType
                nd.angleLimitRad = sn.angleLimitRad
                nd.angleLimitDistance = sn.angleLimitDistance
                nd.angleLimitRestitution = sn.angleLimitRestitution
                nd.angleLimitRestituteStopSpeed = sn.angleLimitRestituteStopSpeed
            elif is_chest_chain:
                # 提弗洛斯 breast 节点实测值：75°锥限位+弱弹簧回位才有"摇"。
                nd.gravityCoef = 1.0
                nd.windCoef = 1.0
                nd.collisionRadius = 0.01
                nd.collisionShape = 0
                nd.collisionFilterFlags = -1
                nd.angleMode = 1
                nd.attachType = 0
                nd.rotationType = 0
                nd.angleLimitRad = 1.3089969158172607
                nd.angleLimitDistance = 0.0
                nd.angleLimitRestitution = 0.0
                nd.angleLimitRestituteStopSpeed = 0.1
            sb = arm.data.bones[pcn]
            if is_chest_chain:
                # 胸锥方向必须用提弗洛斯实测四元数；按骨段程序化计算会把胸拧坏。
                _cdq = CHEST_DIRQ["R" if "右" in chn["key"] else "L"]
                nd.angleLimitDirectionX = _cdq[0]; nd.angleLimitDirectionY = _cdq[1]
                nd.angleLimitDirectionZ = _cdq[2]; nd.angleLimitDirectionW = _cdq[3]
            else:
                if i < len(seq) - 1:
                    nb = arm.data.bones[seq[i + 1]]
                    dirw = ((amw @ nb.head_local) - (amw @ sb.head_local)).normalized()
                else:
                    pb = arm.data.bones[seq[i - 1]]
                    dirw = ((amw @ sb.head_local) - (amw @ pb.head_local)).normalized()
                pr = (amw @ sb.parent.matrix_local).to_quaternion() if sb.parent else Quaternion()
                dirp = (pr.inverted() @ dirw).normalized()
                q = Vector((1, 0, 0)).rotation_difference(dirp)
                nd.angleLimitDirectionX = q.x; nd.angleLimitDirectionY = q.y
                nd.angleLimitDirectionZ = q.z; nd.angleLimitDirectionW = q.w
            ng.nodeList.append(nd)
        c.ChainGroupList.append(ng)
        pc_groups += 1
    c.Header.chainSettingsCount = len(c.ChainSettingsList)
    print("PC_CHAIN groups", pc_groups)
    for st in c.ChainSettingsList:
        for attr in ("padding", "padding2", "shockAbsorptionRate"):
            v = getattr(st, attr, None)
            if isinstance(v, float):
                setattr(st, attr, int(v))
    c.Header.chainGroupCount = len(c.ChainGroupList)
    #@STAGE 9.6 碰撞体移植(2026-12-03): 莉莉pkg chain有4个手臂胶囊(形状2胶囊,joint→pairJoint骨段+半径)
    # 全部照搬 + 自造大腿胶囊(裙穿腿用)。自动管线把发链也放进 _00, 所以还必须把 _20 的头/躯干碰撞复制过来;
    # chain 的碰撞表随各自 chain 文件走, _20 里的 Head 球保护不到 _00 内的发链。
    if not c.ChainCollisionList:
        LILI_CHAIN = r"E:\mod_make\RE4_Lili\pkg\natives\STM\_Chainsaw\Character\ch\cha0\cha000_00.chain.53"
        if os.path.isfile(LILI_CHAIN):
            lc = readREChain(LILI_CHAIN)
            for col in lc.ChainCollisionList:
                c.ChainCollisionList.append(_copy.deepcopy(col))
            LILI20_CHAIN = r"E:\mod_make\RE4_Lili\pkg\natives\STM\_Chainsaw\Character\ch\cha0\cha000_20.chain.53"
            if os.path.isfile(LILI20_CHAIN):
                hc = readREChain(LILI20_CHAIN)
                existing = {(col.jointNameHash, col.pairJointNameHash, col.chainCollisionShape) for col in c.ChainCollisionList}
                skip_pairs = {
                    (hash_wide("L_Thigh"), hash_wide("L_Shin")),
                    (hash_wide("R_Thigh"), hash_wide("R_Shin")),
                }
                copied20 = 0
                for col in hc.ChainCollisionList:
                    key = (col.jointNameHash, col.pairJointNameHash, col.chainCollisionShape)
                    if (col.jointNameHash, col.pairJointNameHash) in skip_pairs or key in existing:
                        continue  # 大腿用下面自造的锥形胶囊, 其余照抄头/肩/躯干
                    c.ChainCollisionList.append(_copy.deepcopy(col))
                    existing.add(key)
                    copied20 += 1
                print("HEAD_TORSO_COLLIDERS", copied20)
            else:
                print("HEAD_TORSO_COLLIDERS_SKIP lili20 chain missing")
            # 大腿锥形胶囊: 照胶囊模板造 L/R Thigh→Shin, 半径0.085→0.06(她腿细,先保守)。
            # 形状必须是5(TaperedCapsule); 形状2普通胶囊只看radius,endRadius无效(RE4R官方chain有形状5实例)。
            if lc.ChainCollisionList:
                for side in ("L", "R"):
                    cap = _copy.deepcopy(lc.ChainCollisionList[0])
                    cap.jointNameHash = hash_wide(f"{side}_Thigh")
                    cap.pairJointNameHash = hash_wide(f"{side}_Shin")
                    cap.chainCollisionShape = 5
                    cap.radius = 0.085
                    cap.endRadius = 0.06
                    c.ChainCollisionList.append(cap)
            # Head球不能照抄莉莉中心：阿哈/动漫头实际包围中心相对Head骨约 localY+0.056(向上)；
            # 2026-12-04 按 Blender 面网格/发根距离重算：localY+0.030,localZ+0.015,r0.082 可盖住 95% 脸部顶点且不把发根中心吞进球里；ChainViewer 球显示偏小，不能按蓝球视觉直接放大。
            # Spine_0→Spine_2 胸胶囊按阿哈瘦削胸廓从莉莉 0.12 缩到 0.095；Spine_2→Neck_1 颈胶囊缩到 0.05。
            for col in c.ChainCollisionList:
                if col.jointNameHash == hash_wide("Head") and col.chainCollisionShape == 1:
                    col.radius = 0.082
                    col.posY = 0.030
                    col.posZ = 0.015
                if col.jointNameHash == hash_wide("Spine_0") and col.pairJointNameHash == hash_wide("Spine_2") and col.chainCollisionShape == 2:
                    col.radius = 0.095
                    col.endRadius = 0.095
                if col.jointNameHash == hash_wide("Spine_2") and col.pairJointNameHash == hash_wide("Neck_1") and col.chainCollisionShape == 2:
                    col.radius = 0.050
                    col.endRadius = 0.050
            print("CAPSULES", len(c.ChainCollisionList))
        else:
            print("CAPSULES_SKIP lili chain missing")
    c.Header.chainModelCollisionCount = len(c.ChainCollisionList)
    if c.ChainCollisionList:
        # RE4R 官方 v53 chain 全部 modelCollisionSearch=1；模板链是0，会导致碰撞表虽被读取但不参与检索。
        c.Header.modelCollisionSearch = 1
        # 官方碰撞链用 Quality + stepTime 1；模板的 Performance/2 太粗，且 33971 不是 RE4R 官方组合。
        c.Header.calculateMode = 3
        c.Header.calculateStepTime = 1.0
        for st in c.ChainSettingsList:
            if st.groupDefaultAttr == 0 and (pc_hair_set is None or st.id != pc_hair_set.id):
                st.groupDefaultAttr = 32
        for grp in c.ChainGroupList:
            if pc_hair_set is not None and grp.settingID == pc_hair_set.id:
                continue
            if grp.settingID == pc_chest_set.id:
                continue  # 提弗洛斯实测乳摇 breast 组就是 33971，不要被统一成 33803
            grp.attrFlags = 33803
        for col in c.ChainCollisionList:
            # 碰撞体旋转偏移必须是合法四元数；莉莉模板是(0,0,0,0)，这里统一改成单位旋转。
            if abs(col.rotOffsetX) + abs(col.rotOffsetY) + abs(col.rotOffsetZ) + abs(col.rotOffsetW) < 1e-6:
                col.rotOffsetX = 0.0; col.rotOffsetY = 0.0; col.rotOffsetZ = 0.0; col.rotOffsetW = 1.0
    out = os.path.join(os.path.dirname(OUT), "cha000_00.chain.53")
    writeREChain(c, out)
    probe = subprocess.run(["tasklist", "/FI", "IMAGENAME eq re4.exe"], capture_output=True, text=True)
    if "re4.exe" in (probe.stdout or "").lower():
        print("CHAIN_SKIP re4 running, wrote", out); return
    # 2026-12-05 破案: 游戏从 cha0 根级/cha00N 根级加载 chain, 不是 00 子目录!
    # 清理残留时误删根级 chain 导致物理全灭, 00 子目录里的 chain 游戏从不读取(网格才走 00 子目录)。
    # 三个候选位置全铺保险, 多余路径游戏不引用则无害。
    dests = []
    for n in range(4):
        dests.append(os.path.join(GAME_CHA, f"cha00{n}", "00", f"cha00{n}_00.chain.53"))
        dests.append(os.path.join(GAME_CHA, f"cha00{n}", f"cha00{n}_00.chain.53"))
        dests.append(os.path.join(GAME_CHA, f"cha00{n}_00.chain.53"))
    for d in dests:
        shutil.copy2(out, d)
    print("CHAIN groups", len(c.ChainGroupList), "->", len(dests) + 1, "files")

build_slv_chain()

#@STAGE 10 导入游戏_20头发网格查看(不改文件)
def import_20():
    p = os.path.join(GAME_CHA, "cha000", "20", "cha000_20.mesh.221108797")
    if not os.path.isfile(p):
        print("VIEW20_SKIP missing", p); return
    before = set(bpy.data.objects)
    bpy.ops.re_mesh.importfile(filepath=p, directory=os.path.dirname(p),
                               files=[{"name": os.path.basename(p)}], loadMaterials=False)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type == "MESH":
            print("VIEW20", o.name, len(o.data.vertices), "verts")
    print("VIEW20 done, objects:", len(new))

import_20()
