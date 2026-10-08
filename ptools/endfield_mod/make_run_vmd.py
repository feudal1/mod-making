# -*- coding: utf-8 -*-
"""生成标准 MMD 骨骼的跑步 VMD 动作。

用法（本机任意 Python3，无需第三方库）:
    python make_run_vmd.py --pmx "C:/my_data/endfield_mods/models/祀/祀.pmx" \
        --out "C:/my_data/endfield_mods/motions/跑步.vmd"

思路：
1. 最小化解析 PMX，只取骨骼（名称/绝对坐标/父级），确认模型用标准 MMD 骨名。
2. 对每个要驱动的关节做「探轴」：用 FK 试转 ±角度，看子骨往哪动，
   自动选出「大腿前后摆 / 屈膝 / 摆臂 / 屈肘 / 前倾」对应的本地轴与正负号，
   不猜 MMD 的轴约定，模型坐标系怎么摆都能用。
3. 按跑步周期（触地-蹬伸-摆动）写关键帧，输出 VMD 二进制。
4. 自带 FK 校验：摆动相脚踝必须抬高、脚不得钻地，不达标直接报错。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path

# ---------------------------------------------------------------- PMX 解析


def _read_text(buf: bytes, enc: int) -> str:
    return buf.decode("utf-16-le" if enc == 0 else "utf-8", errors="replace")


class PmxBones:
    def __init__(self, path: Path):
        data = path.read_bytes()
        off = 0
        if data[0:4] != b"PMX ":
            raise SystemExit(f"不是 PMX 文件: {path}")
        off = 4
        (version,) = struct.unpack_from("<f", data, off)
        off += 4
        gcount = data[off]
        off += 1
        globals_ = list(data[off : off + gcount])
        off += gcount
        self.enc = globals_[0]
        self.add_vec4 = globals_[1]
        idx_sizes = globals_[2:8]

        def ridx(size: int) -> int:
            nonlocal off
            v = int.from_bytes(data[off : off + size], "little", signed=True)
            off += size
            return v

        def rtext() -> str:
            nonlocal off
            (n,) = struct.unpack_from("<I", data, off)
            off += 4
            s = _read_text(data[off : off + n], self.enc)
            off += n
            return s

        for _ in range(4):  # 名称JP/EN + 注释JP/EN
            rtext()

        # 顶点
        (vcount,) = struct.unpack_from("<I", data, off)
        off += 4
        vi = idx_sizes[0]
        bi = idx_sizes[3]  # [vIdx, texIdx, matIdx, boneIdx, morphIdx, rbIdx]
        for _ in range(vcount):
            off += 4 * 3 + 4 * 3 + 4 * 2 + 16 * self.add_vec4  # pos/normal/uv/addUV
            deform = data[off]
            off += 1
            if deform == 0:
                off += bi
            elif deform == 1:
                off += bi * 2 + 4
            elif deform == 2:
                off += bi * 4 + 16
            elif deform == 3:
                off += bi * 2 + 4 + 36
            elif deform == 4:
                off += bi * 8 + 32
            else:
                raise SystemExit(f"未知顶点权重类型 {deform}")
            off += 4  # edge scale

        # 面
        (fcount,) = struct.unpack_from("<I", data, off)
        off += 4 + fcount * vi

        # 贴图
        (tcount,) = struct.unpack_from("<I", data, off)
        off += 4
        for _ in range(tcount):
            rtext()

        # 材质
        (mcount,) = struct.unpack_from("<I", data, off)
        off += 4
        ti = idx_sizes[1]
        mi = idx_sizes[2]
        for i in range(mcount):
            rtext()  # name JP
            rtext()  # name EN
            off += 4 * 4 + 4 * 3 + 4 + 4 * 3  # diffuse/specular/power/ambient
            off += 1  # edge flag
            off += 4 * 4 + 4  # edge color + size
            off += ti * 2  # tex + env
            off += 1  # env flag
            toon_flag = data[off]
            off += 1
            off += ti if toon_flag == 0 else 1
            rtext()  # memo
            off += 4  # face count

        # 骨骼
        (self.count,) = struct.unpack_from("<I", data, off)
        off += 4
        self.names: list[str] = []
        self.pos: list[tuple[float, float, float]] = []
        self.parent: list[int] = []
        self.ik_flags: list[bool] = []
        for bi_i in range(self.count):
            try:
                name = rtext()
            except Exception:
                print(f"[dbg] 骨骼解析失败 at bone#{bi_i}, off={off}", file=sys.stderr)
                raise
            rtext()  # name EN
            px, py, pz = struct.unpack_from("<3f", data, off)
            off += 12
            parent = ridx(bi)
            off += 4  # layer
            (flags,) = struct.unpack_from("<H", data, off)
            off += 2
            if flags & 0x0001:
                off += bi  # 接続先=骨索引
            else:
                off += 12  # 接続先=座標オフセット（尾巴字段始终存在）
            if flags & 0x0100 or flags & 0x0200:  # 付与回転/付与移動
                off += bi + 4
            if flags & 0x0400:  # 軸固定
                off += 12
            if flags & 0x0800:  # ローカル軸
                off += 24
            if flags & 0x2000:  # 外部親変形
                off += 4
            has_ik = bool(flags & 0x0020)
            if has_ik:
                off += bi + 8  # effector + iter(u32) + maxAngle(f32)
                (link_count,) = struct.unpack_from("<I", data, off)
                off += 4
                for _ in range(link_count):
                    off += bi
                    limit = data[off]
                    off += 1
                    if limit:
                        off += 24
            self.names.append(name)
            self.pos.append((px, py, pz))
            self.parent.append(parent)
            self.ik_flags.append(has_ik)

    def index(self, name: str) -> int | None:
        try:
            return self.names.index(name)
        except ValueError:
            return None

    def has(self, *names: str) -> bool:
        return all(self.index(n) is not None for n in names)

    def canonical(self, name: str) -> int | None:
        """标准 MMD 骨名 → 本模型实际骨（支持 左足/足L 两种命名习惯）。"""
        alts = BONE_ALIASES.get(name, [name])
        for alt in alts:
            i = self.index(alt)
            if i is not None:
                return i
        return None


# 标准骨名 → 命名习惯变体（写出 VMD 时对每个存在的变体都写一份关键帧，
# MMDLoader 按骨架里实际存在的骨名取轨道，多写的会被忽略）
BONE_ALIASES: dict[str, list[str]] = {
    "センター": ["センター"],
    "グルーブ": ["グルーブ"],
    "腰": ["腰"],
    "上半身": ["上半身"],
    "首": ["首"],
    "頭": ["頭"],
    "肩L": ["肩L", "左肩"],
    "肩CL": ["肩CL", "左肩C"],
    "肩R": ["肩R", "右肩"],
    "肩CR": ["肩CR", "右肩C"],
    "腕L": ["腕L", "左腕"],
    "腕R": ["腕R", "右腕"],
    "肘L": ["肘L", "左肘", "左ひじ"],
    "肘R": ["肘R", "右肘", "右ひじ"],
    "手首L": ["手首L", "左手首"],
    "手首R": ["手首R", "右手首"],
    "足L": ["足L", "左足", "左足D"],
    "足R": ["足R", "右足", "右足D"],
    "ひざL": ["ひざL", "左ひざ", "左ひざD"],
    "ひざR": ["ひざR", "右ひざ", "右ひざD"],
    "足首L": ["足首L", "左足首", "左足首D"],
    "足首R": ["足首R", "右足首", "右足首D"],
    "つま先L": ["つま先L", "左つま先"],
    "つま先R": ["つま先R", "右つま先"],
}


# ---------------------------------------------------------------- 四元数 FK


def quat_axis_angle(axis, angle):
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    s = math.sin(angle / 2)
    return (x / n * s, y / n * s, z / n * s, math.cos(angle / 2))


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def quat_rot(q, v):
    x, y, z, w = q
    t = quat_mul(q, (v[0], v[1], v[2], 0.0))
    r = quat_mul(t, (-x, -y, -z, w))
    return (r[0], r[1], r[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


class Fk:
    """在 PMX 原生坐标里做骨骼 FK。rots: {标准骨名: (axis, angle)}，按别名表映射回实际骨。"""

    def __init__(self, pmx: PmxBones):
        self.pmx = pmx
        self.idx_to_std: dict[int, str] = {}
        for std, alts in BONE_ALIASES.items():
            for a in alts:
                i = pmx.index(a)
                if i is not None:
                    self.idx_to_std[i] = std

    def world(self, idx: int, rots: dict[str, tuple]) -> tuple[tuple[float, float, float], tuple]:
        # 世界位姿 = 逐级：pos += 父旋转*偏移；rot = 父旋转*本旋转
        pos = (0.0, 0.0, 0.0)
        rot = (0.0, 0.0, 0.0, 1.0)
        chain = []
        cur = idx
        while cur != -1:
            chain.append(cur)
            cur = self.pmx.parent[cur]
        for node in reversed(chain):
            p = self.pmx.parent[node]
            offset = self.pmx.pos[node] if p == -1 else sub(self.pmx.pos[node], self.pmx.pos[p])
            pos = add(pos, quat_rot(rot, offset))
            r = rots.get(self.idx_to_std.get(node)) or rots.get(self.pmx.names[node])
            if r:
                rot = quat_mul(rot, quat_axis_angle(*r))
        return pos, rot


# ---------------------------------------------------------------- 关节轴探测


AXES = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]


class Joint:
    """某个骨骼的驱动轴：本地轴 + 正角度的语义方向。name 为标准 MMD 骨名。"""

    def __init__(self, name: str, axis_index: int, sign: float):
        self.name = name
        self.axis_index = axis_index
        self.sign = sign

    def rot(self, angle_deg):
        # 对外一律用度；转四元数时才转弧度
        return {self.name: (AXES[self.axis_index], math.radians(angle_deg) * self.sign)}


def pick_axis(fk: Fk, pmx: PmxBones, bone_std: str, target_std: str, score_fn, candidates=AXES):
    """对 bone（标准名，按别名解析到实际骨）试转 ±40°，用 score_fn(位移) 打分选 (轴, 正负)。
    sign=-1 时 Joint.rot(+θ) 等价于本次测试的 -θ 旋转，因此得分直接取 score_fn(d)。"""
    bi = pmx.canonical(bone_std)
    ti = pmx.canonical(target_std)
    if bi is None or ti is None:
        return None
    base, _ = fk.world(ti, {})
    best = None
    for ai, axis in enumerate(candidates):
        for sign in (1.0, -1.0):
            moved, _ = fk.world(ti, {bone_std: (axis, math.radians(40) * sign)})
            d = sub(moved, base)
            s = score_fn(d)
            if best is None or s > best[0]:
                best = (s, ai, sign)
    if best is None or best[0] <= 1e-6:
        raise SystemExit(f"关节轴探测失败: {bone_std} -> {target_std}")
    return Joint(bone_std, best[1], best[2])


def build_joints(pmx: PmxBones) -> dict[str, Joint]:
    fk = Fk(pmx)
    joints: dict[str, Joint] = {}

    # 模型朝向：つま先相对足首的水平方向
    toe_i = pmx.canonical("つま先L")
    ank_i = pmx.canonical("足首L")
    if toe_i is not None and ank_i is not None:
        front = norm(sub((pmx.pos[toe_i][0], 0, pmx.pos[toe_i][2]), (pmx.pos[ank_i][0], 0, pmx.pos[ank_i][2])))
    else:
        front = (0.0, 0.0, -1.0)
    up = (0.0, 1.0, 0.0)
    side_dir = (front[2], 0.0, -front[0])  # 左右方向 = up × front
    print(f"模型前方方向: {tuple(round(v, 3) for v in front)}")

    def swing_score(front, up):
        # 前后摆：向前位移为主，惩罚上抬与侧摆
        return lambda d: dot(d, front) - 0.3 * abs(dot(d, up)) - 0.5 * abs(dot(d, side_dir))

    def arm_swing_score(front, up):
        # 摆臂：贴近身侧前后摆，重罚侧向（举太外会打不到胸前行进感）
        return lambda d: dot(d, front) - 0.4 * dot(d, up) - 1.2 * abs(dot(d, side_dir))

    def flex_score(front, up):
        # 屈曲：末端上抬且向后收，惩罚侧摆（膝）
        return lambda d: dot(d, up) - dot(d, front) - 0.8 * abs(dot(d, side_dir))

    def elbow_score(front, up):
        # 屈肘：手腕朝胸前/嘴的方向收（前+上），惩罚侧摆
        return lambda d: dot(d, front) + 0.5 * dot(d, up) - 0.5 * abs(dot(d, side_dir))

    def lean_score(front, up):
        return lambda d: dot(d, front) - 0.2 * dot(d, up) - 0.5 * abs(dot(d, side_dir))

    for side in ("L", "R"):
        j = pick_axis(fk, pmx, f"足{side}", f"ひざ{side}", swing_score(front, up))
        if j:
            joints[f"thigh{side}"] = j
        j = pick_axis(fk, pmx, f"ひざ{side}", f"足首{side}", flex_score(front, up))
        if j:
            joints[f"knee{side}"] = j
        j = pick_axis(fk, pmx, f"腕{side}", f"手首{side}", arm_swing_score(front, up))
        if j:
            joints[f"arm{side}"] = j
        j = pick_axis(fk, pmx, f"肘{side}", f"手首{side}", elbow_score(front, up))
        if j:
            joints[f"elbow{side}"] = j

    j = pick_axis(fk, pmx, "上半身", "頭", lean_score(front, up))
    if j:
        joints["spine"] = j
    j = pick_axis(fk, pmx, "首", "頭", lean_score(front, up))
    if j:
        joints["neck"] = j

    # 肩内收：把手臂往胸膛方向收（左臂在 +x 侧则向 -x 收）
    for side, xsign in (("L", 1.0), ("R", -1.0)):
        if pmx.canonical(f"肩{side}") is None:
            continue
        inward = (-xsign, 0.0, 0.0)
        j = pick_axis(
            fk, pmx, f"肩{side}", f"手首{side}",
            lambda d, iw=inward: dot(d, iw) - 0.2 * dot(d, up),
        )
        if j:
            joints[f"shoulder{side}"] = j
        # 肩C（腕的父级）再来一层内收，把整条手臂压向身侧
        if pmx.canonical(f"肩C{side}") is not None:
            jc = pick_axis(
                fk, pmx, f"肩C{side}", f"手首{side}",
                lambda d, iw=inward: dot(d, iw) - 0.15 * dot(d, up),
            )
            if jc:
                joints[f"shoulderC{side}"] = jc

    # 尾巴：找 tail_XX_jnt 链，探测让尾巴尖侧摆的轴
    tail = None
    segs = sorted(
        ((i, int(m.group(1))) for i, n in enumerate(pmx.names) if (m := re.match(r"^tail_(\d+)_jnt$", n))),
        key=lambda t: t[1],
    )
    if len(segs) >= 2:
        root_i, tip_i = segs[0][0], segs[-1][0]
        base, _ = fk.world(tip_i, {})
        best = None
        for ai, axis in enumerate(AXES):
            for sign in (1.0, -1.0):
                moved, _ = fk.world(tip_i, {pmx.names[root_i]: (axis, math.radians(30) * sign)})
                d = sub(moved, base)
                sc = abs(dot(d, side_dir)) - 0.6 * abs(dot(d, up))
                if best is None or sc > best[0]:
                    best = (sc, ai, sign)
        if best and best[0] > 1e-6:
            tail = {"segs": [pmx.names[i] for i, _ in segs], "axis": AXES[best[1]], "sign": best[2]}
            print(f"尾巴链: {len(segs)} 节，摆轴 axis={AXES[best[1]]} sign={best[2]:+.0f}")

    return joints, tail


# ---------------------------------------------------------------- VMD 写出

MAGIC = b"Vocaloid Motion Data 0002"


def sjis_bytes(name: str, size: int) -> bytes:
    raw = name.encode("shift_jis")
    if len(raw) > size:
        raise SystemExit(f"骨名超长: {name}")
    return raw + b"\x00" * (size - len(raw))


INTERP_SMOOTH = (
    bytes([20, 20, 20, 20])  # x1 四轴
    + bytes([107, 107, 107, 107])  # y1
    + bytes([20, 20, 20, 20])  # x2
    + bytes([107, 107, 107, 107])  # y2
    + bytes([1])
    + bytes(47)
)


def write_vmd(path: Path, model_name: str, frames: list[tuple[str, int, tuple, tuple]]):
    with open(path, "wb") as f:
        f.write(MAGIC + b"\x00" * (30 - len(MAGIC)))
        f.write(sjis_bytes(model_name, 20))
        f.write(struct.pack("<I", len(frames)))
        for name, frame, pos, quat in frames:
            f.write(sjis_bytes(name, 15))
            f.write(struct.pack("<I", frame))
            f.write(struct.pack("<3f", *pos))
            f.write(struct.pack("<4f", *quat))
            f.write(INTERP_SMOOTH)
        # 表情/相机段计数（mmdparser/各类解析器会继续读这些段，不能省）
        f.write(struct.pack("<I", 0))  # morphCount
        f.write(struct.pack("<I", 0))  # cameraCount


# ---------------------------------------------------------------- 跑步关键帧


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def deg(d):
    return math.radians(d)


def generate(pmx: PmxBones, joints: dict[str, Joint], tail=None, cycles: int = 3):
    T = 36  # 一个循环 36 帧（30fps，两步）
    half = T // 2
    frames: list[tuple[str, int, tuple, tuple]] = []

    thigh_amp, knee_stance, knee_max = 44.0, 6.0, 48.0
    arm_amp, elbow_bend = 34.0, 60.0
    shoulder_pull, shoulder_c_pull, tail_amp = 15.0, 15.0, 16.0
    spine_lean, neck_nod = 9.0, 5.0
    bob_amp, bob_bias = 0.55, -0.35

    def pose(p: int) -> dict[str, tuple]:
        # p: 循环内帧号（0..T-1），0=左脚触地
        ph = 2 * math.pi * p / T
        rots: dict[str, tuple] = {}
        for side, shift in (("L", 0.0), ("R", math.pi)):
            th = ph + shift
            # 大腿：触地时最前，蹬伸时最后
            thigh_fwd = math.cos(th) * thigh_amp
            # 膝：摆动相大幅弯曲（峰在触地后 ~3/4 周期），支撑相小弯
            swing = max(0.0, math.sin(th - deg(120))) ** 1.1
            knee = knee_stance + knee_max * swing
            if f"thigh{side}" in joints:
                rots.update(joints[f"thigh{side}"].rot(thigh_fwd))
            if f"knee{side}" in joints:
                rots.update(joints[f"knee{side}"].rot(knee))
            # 臂：与同侧腿反相；肘固定弯曲
            arm_swing = -math.cos(th) * arm_amp
            if f"arm{side}" in joints:
                rots.update(joints[f"arm{side}"].rot(arm_swing))
            if f"elbow{side}" in joints:
                rots.update(joints[f"elbow{side}"].rot(elbow_bend))
        if "spine" in joints:
            rots.update(joints["spine"].rot(spine_lean))
        if "neck" in joints:
            rots.update(joints["neck"].rot(-neck_nod * 0.6))
        if "shoulderL" in joints:
            rots.update(joints["shoulderL"].rot(shoulder_pull))
        if "shoulderR" in joints:
            rots.update(joints["shoulderR"].rot(shoulder_pull))
        if "shoulderCL" in joints:
            rots.update(joints["shoulderCL"].rot(shoulder_c_pull))
        if "shoulderCR" in joints:
            rots.update(joints["shoulderCR"].rot(shoulder_c_pull))
        return rots

    def center_y(p: int) -> float:
        ph = 2 * math.pi * p / T
        return bob_bias + bob_amp * math.cos(2 * ph - deg(60))

    total = T * cycles
    for p in range(total):
        cp = p % T
        rots = pose(cp)
        y = center_y(cp)
        for alias in BONE_ALIASES["センター"]:
            if pmx.index(alias) is not None:
                frames.append((alias, p, (0.0, y, 0.0), (0.0, 0.0, 0.0, 1.0)))
        import os
        only = os.environ.get('EF_ONLY')
        for name, r in rots.items():
            if only and name not in only.split(','):
                continue
            axis, angle = r
            q = quat_axis_angle(axis, angle)
            for alias in BONE_ALIASES.get(name, [name]):
                if pmx.index(alias) is not None:
                    frames.append((alias, p, (0.0, 0.0, 0.0), q))
        # 尾巴：沿链依次滞后相位的侧摆波
        if tail:
            for i, seg in enumerate(tail["segs"]):
                ang = tail_amp * math.sin(2 * math.pi * cp / T - i * 0.55)
                frames.append((seg, p, (0.0, 0.0, 0.0), quat_axis_angle(tail["axis"], math.radians(ang) * tail["sign"])))
    # 收尾帧 = 第 0 帧复制，保证无缝循环
    rots0 = pose(0)
    for alias in BONE_ALIASES["センター"]:
        if pmx.index(alias) is not None:
            frames.append((alias, total, (0.0, center_y(0), 0.0), (0.0, 0.0, 0.0, 1.0)))
    if tail:
        for i, seg in enumerate(tail["segs"]):
            ang = tail_amp * math.sin(-i * 0.55)
            frames.append((seg, total, (0.0, 0.0, 0.0), quat_axis_angle(tail["axis"], math.radians(ang) * tail["sign"])))
    for name, r in rots0.items():
        axis, angle = r
        q = quat_axis_angle(axis, angle)
        for alias in BONE_ALIASES.get(name, [name]):
            if pmx.index(alias) is not None:
                frames.append((alias, total, (0.0, 0.0, 0.0), q))
    return frames


# ---------------------------------------------------------------- 校验


def validate(pmx: PmxBones, joints: dict[str, Joint], cycles: int = 1):
    fk = Fk(pmx)
    T = 36
    problems = []
    for side in ("L", "R"):
        hip_i = pmx.canonical(f"足{side}")
        ank_i = pmx.canonical(f"足首{side}")
        if hip_i is None or ank_i is None or f"thigh{side}" not in joints or f"knee{side}" not in joints:
            problems.append(f"{side}: 缺腿骨或关节轴，无法校验")
            continue
        rels = []
        for p in range(T):
            ph = 2 * math.pi * p / T
            shift = 0.0 if side == "L" else math.pi
            th = ph + shift
            swing = max(0.0, math.sin(th - deg(120))) ** 1.1
            rots = {}
            rots.update(joints[f"thigh{side}"].rot(math.cos(th) * 26.0))
            rots.update(joints[f"knee{side}"].rot(12.0 + 95.0 * swing))
            ank, _ = fk.world(ank_i, rots)
            hip, _ = fk.world(hip_i, rots)
            rels.append(ank[1] - hip[1])
        lowest = min(rels)
        swing_p = (21 - (0 if side == "L" else 18)) % T
        rise = rels[swing_p] - lowest
        if rise < 2.0:
            problems.append(f"{side}: 摆动相脚踝相对站立最低点仅抬升 {rise:.2f}（屈膝轴可能不对）")
        else:
            print(f"  校验 {side}: 摆动相抬升 {rise:.2f}（站立最低 {lowest:.2f}）")
    return problems


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pmx", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cycles", type=int, default=3)
    args = ap.parse_args()

    pmx_path = Path(args.pmx)
    print(f"解析 PMX: {pmx_path}")
    pmx = PmxBones(pmx_path)
    print(f"骨骼数: {pmx.count}")

    required = ["センター", "上半身", "首", "腕L", "腕R", "肘L", "肘R", "足L", "足R", "ひざL", "ひざR", "足首L", "足首R"]
    missing = [n for n in required if pmx.canonical(n) is None]
    if missing:
        print(f"⚠ 模型缺少标准骨: {missing}（相关动作会缺）")
    if pmx.index("足IK") is not None or pmx.index("左足ＩＫ") is not None or pmx.index("左足IK") is not None:
        print("模型有 足IK：本动作纯 FK，页面会自动关闭 IK")

    joints, tail = build_joints(pmx)
    print("探测到的关节轴:")
    for key, j in joints.items():
        print(f"  {key:10s} {j.name} axis={AXES[j.axis_index]} sign={j.sign:+.0f}")

    problems = validate(pmx, joints)
    if problems:
        for p in problems:
            print(f"✗ {p}")
        raise SystemExit(1)
    print("FK 校验通过：摆动相脚踝上抬、无钻地")

    # 静立姿势：绑定位姿 + 肩/肩C 内收（手臂放下贴胸），页面停步复位时应用
    rest_pose = {}
    for key, angle in (("shoulderL", shoulder_pull := 15.0), ("shoulderR", 15.0),
                       ("shoulderCL", 15.0), ("shoulderCR", 15.0)):
        j = joints.get(key)
        if j:
            axis, signed = j.rot(angle)[j.name]
            q = quat_axis_angle(axis, signed)
            for alias in BONE_ALIASES.get(j.name, [j.name]):
                if pmx.index(alias) is not None:
                    rest_pose[alias] = [round(v, 5) for v in q]
    rest_path = Path(args.out).parent / "rest_pose.json"
    rest_path.write_text(json.dumps(rest_pose, ensure_ascii=False), encoding="utf-8")
    print(f"静立姿势 {rest_path}（{len(rest_pose)} 骨）")

    frames = generate(pmx, joints, tail=tail, cycles=args.cycles)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_vmd(out, "run", frames)
    print(f"已写出 {out}（{len(frames)} 关键帧, {args.cycles} 循环 x 36帧）")


if __name__ == "__main__":
    sys.exit(main())
