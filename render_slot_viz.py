"""用 matplotlib 渲染方管插槽几何可视化 PNG（不依赖 cairo）"""
import json
import math
import os
import tempfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import rcParams
# Windows 上的中文字体
rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
rcParams['axes.unicode_minus'] = False
from matplotlib.patches import Polygon, Circle, Rectangle
from matplotlib.lines import Line2D

# 优先读 %TEMP%/slot_visualization.json（插件真实输出），找不到再用示例
temp_json = os.path.join(tempfile.gettempdir(), "slot_visualization.json")

def to_segs(items):
    """兼容旧格式（list of points），转成 segment dict 列表"""
    if not items:
        return []
    if isinstance(items[0], dict) and "p0" in items[0]:
        return items
    if isinstance(items[0], list):
        # 旧格式: list of [x,y,z] — 按 [c0→c1→c2→c3→c0] 连
        segs = []
        for i in range(len(items)):
            a, b = items[i], items[(i + 1) % len(items)]
            segs.append({"p0": a, "p1": b})
        return segs
    return items

if os.path.exists(temp_json):
    with open(temp_json, "r", encoding="utf-8-sig") as f:
        DATA = json.load(f)
    print(f"读取真实数据: {temp_json}")
    for key in ("patchFaceA", "patchFaceB", "slotRectA", "slotRectB", "topRegRect", "botRegRect"):
        if key in DATA:
            DATA[key] = to_segs(DATA[key])

    # 诊断格式：candidatePatchFaces = [{"index":1,"areaMm2":..,"segs":[...]}, ...]
    # 这是 TryCollectCoplanarSlotPatchFaces 找到的"所有"共面候选面（不管后面切槽
    # 成不成功都会 dump），用来确认共面识别本身对不对（尤其 >2 个插面的折弯件场景）。
    HAS_CANDIDATES = bool(DATA.get("candidatePatchFaces"))
    if HAS_CANDIDATES:
        for cand in DATA["candidatePatchFaces"]:
            cand["segs"] = to_segs(cand.get("segs"))
        print(f"发现 candidatePatchFaces 诊断数据: {len(DATA['candidatePatchFaces'])} 个共面候选面")

    # 检测投影面：patch face 法向 = X/Y 坐标范围最小的那个轴。
    # patch face 在法向轴上坐标恒定（如 X=-30），所以横轴必须选另一个轴，
    # 否则所有点会塌缩成一条竖线。纵轴始终为 Z（方管长向）。
    def _detect_axes(data):
        xs, ys = [], []
        for key in ("patchFaceA", "patchFaceB"):
            for s in (data.get(key) or []):
                for k in ("p0", "p1"):
                    xs.append(s[k][0]); ys.append(s[k][1])
        if not xs:
            # patchFaceA/B 不存在时（诊断-only 场景），退回用 candidatePatchFaces 判断
            for cand in (data.get("candidatePatchFaces") or []):
                for s in (cand.get("segs") or []):
                    for k in ("p0", "p1"):
                        xs.append(s[k][0]); ys.append(s[k][1])
        if not xs:
            return 0, 2
        rx, ry = max(xs) - min(xs), max(ys) - min(ys)
        HAX = 0 if rx >= ry else 1   # 范围大的作横轴
        return HAX, 2                 # 纵轴永远是 Z
    HAX, VAX = _detect_axes(DATA)
    print(f"投影面: 横轴={'XY'[HAX]} 纵轴=Z (法向={'YX'[HAX]})")

    # 计算 2 个 registration 矩形（b1+a1 顶部、a7+b7 底部）+ 中间插槽
    # 2mm 边 a1/b1 在 X=±5，2mm 边 a7/b7 也在 X=±5
    # 所以 registration 矩形 = 10mm 宽（X 跨过 gap）× 2mm 高
    def compute_registration_rects(segsA, segsB):
        # 找 patch A 和 patch B 的 2mm 边（按 Z 配对）
        def find_short_z(segs):
            pairs = []
            for s in segs:
                z0, z1 = s["p0"][2], s["p1"][2]
                length = math.hypot(s["p1"][0] - s["p0"][0], z1 - z0)
                if abs(length - 2.0) < 0.1:
                    pairs.append((min(z0, z1), max(z0, z1)))
            pairs.sort()
            return pairs
        zA = find_short_z(segsA)
        zB = find_short_z(segsB)
        if len(zA) < 2 or len(zB) < 2:
            return None
        # 顶部 registration 矩形 = a1+b1（Z=[top_lo, top_hi]），X 跨两个 patch 间隙
        top_lo = min(zA[0][0], zB[0][0])
        top_hi = max(zA[0][1], zB[0][1])
        # 底部 registration 矩形 = a7+b7（Z=[bot_lo, bot_hi]）
        bot_lo = min(zA[-1][0], zB[-1][0])
        bot_hi = max(zA[-1][1], zB[-1][1])
        # 中间 = 顶部 registration 底部到底部 registration 顶部
        # X 范围 = 两个 patch 的 X 间隙（a1 在 X=4.999, b1 在 X=-5.001）
        xmin = -5.001
        xmax = 4.999
        top = {"xmin": xmin, "xmax": xmax, "zmin": top_lo, "zmax": top_hi, "label": "顶reg"}
        bot = {"xmin": xmin, "xmax": xmax, "zmin": bot_lo, "zmax": bot_hi, "label": "底reg"}
        middle = {"xmin": xmin, "xmax": xmax, "zmin": top_hi, "zmax": bot_lo, "label": "slot中间"}
        return [top, middle, bot]
    if DATA.get("patchFaceA") and DATA.get("patchFaceB"):
        DATA["regRects"] = compute_registration_rects(DATA["patchFaceA"], DATA["patchFaceB"])
    else:
        DATA["regRects"] = None
else:
    print(f"未找到 {temp_json}，用占位示例")
    HAX, VAX = 0, 2   # 占位数据法向为 Y，横轴=X
    DATA = {
        "patchFaceA": [
            [17.300, -20.300, -456.200],
            [17.300, -20.300, -450.200],
            [23.300, -20.300, -450.200],
            [23.300, -20.300, -456.200]
        ],
        "patchFaceB": [
            [-23.300, -20.300, -462.500],
            [-23.300, -20.300, -456.500],
            [-17.300, -20.300, -456.500],
            [-17.300, -20.300, -462.500]
        ],
        "slotRectA": [
            [19.300, -20.000, -458.200],
            [21.300, -20.000, -458.200],
            [21.300, -20.000, -448.200],
            [19.300, -20.000, -448.200]
        ],
        "slotRectB": [
            [-21.300, -20.000, -464.500],
            [-19.300, -20.000, -464.500],
            [-19.300, -20.000, -454.500],
            [-21.300, -20.000, -454.500]
        ]
    }
    DATA["slotRegionA"] = {"xmin": 17.3, "xmax": 23.3, "zmin": -456.2, "zmax": -450.2}
    DATA["slotRegionB"] = {"xmin": -23.3, "xmax": -17.3, "zmin": -462.5, "zmax": -456.5}
    DATA["regRects"] = [
        {"xmin": -5.0, "xmax": 5.0, "zmin": -456.2, "zmax": -454.2, "label": "顶reg(占位)"},
        {"xmin": -5.0, "xmax": 5.0, "zmin": -454.2, "zmax": -452.2, "label": "slot中间(占位)"},
        {"xmin": -5.0, "xmax": 5.0, "zmin": -452.2, "zmax": -450.2, "label": "底reg(占位)"}
    ]
    # 转换为 segment 格式以兼容 draw_segments
    for key in ("patchFaceA", "patchFaceB", "slotRectA", "slotRectB"):
        DATA[key] = to_segs(DATA[key])

def project(pts):
    return [(p[HAX], p[VAX]) for p in pts]

def p2(s):
    """segment dict {p0:[x,y,z], p1:[x,y,z]} → (h0, v0, h1, v1)
    横轴 HAX / 纵轴 VAX 由 patch face 法向决定"""
    return (s["p0"][HAX], s["p0"][VAX], s["p1"][HAX], s["p1"][VAX])

def sort_ccw(pts2d):
    cx = sum(p[0] for p in pts2d) / len(pts2d)
    cz = sum(p[1] for p in pts2d) / len(pts2d)
    return sorted(pts2d, key=lambda p: math.atan2(p[1] - cz, p[0] - cx))

def draw_segments(ax, segs, color, label_prefix, lw=1.6, ms=5):
    """按 segment 列表的原始顺序画线（不排序不猜测），每条线带编号 + 长度"""
    for i, s in enumerate(segs):
        x0, z0, x1, z1 = p2(s)
        # 画线
        ax.plot([x0, x1], [z0, z1], color=color, linewidth=lw, zorder=3)
        # 头尾圆点
        ax.plot(x0, z0, 'o', color=color, markerfacecolor='white',
                markeredgewidth=1.2, markersize=ms, zorder=4)
        ax.plot(x1, z1, 'o', color=color, markerfacecolor='white',
                markeredgewidth=1.2, markersize=ms, zorder=4)
        # 边长度 + 编号
        dx, dz = x1 - x0, z1 - z0
        length = math.hypot(dx, dz)
        # 中点 + 垂直偏移
        mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        # 边法向（逆时针旋转 90°）
        nx, nz = -dz, dx
        nl = math.hypot(nx, nz) or 1
        nx, nz = nx / nl, nz / nl
        ox, oz = mx + nx * 1.0, mz + nz * 1.0
        ax.annotate(f"{label_prefix}{i+1} L={length:.2f}mm",
                    (ox, oz), textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=8, fontweight='bold',
                    color=color, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor='white',
                              edgecolor='none', alpha=0.85))

def draw_polygon(ax, pts2d, color, label_prefix, lw=2.0, ms=7, with_center=True):
    pts2d = sort_ccw(pts2d)
    closed = pts2d + [pts2d[0]]
    xs, zs = zip(*closed)
    ax.plot(xs, zs, color=color, linewidth=lw, zorder=3)
    for i, (x, z) in enumerate(pts2d):
        ax.plot(x, z, 'o', color=color, markerfacecolor='white',
                markeredgewidth=1.5, markersize=ms, zorder=4)
        ax.annotate(f"{label_prefix}{i+1}", (x, z),
                    textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=10, fontweight='bold',
                    color=color, zorder=5)
    # 4 条边长度标签
    cx = sum(p[0] for p in pts2d) / len(pts2d)
    cz = sum(p[1] for p in pts2d) / len(pts2d)
    n = len(pts2d)
    for i in range(n):
        a, b = pts2d[i], pts2d[(i + 1) % n]
        mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dz = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dz)
        # 边法向外（背离重心）
        nx, nz = -dz, dx
        nl = math.hypot(nx, nz) or 1
        nx, nz = nx / nl, nz / nl
        if (a[0] - cx) * nx + (a[1] - cz) * nz > 0:
            nx, nz = -nx, -nz
        ox, oz = mx + nx * 1.2, mz + nz * 1.2
        ax.annotate(f"L={length:.2f}mm", (ox, oz),
                    textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=8, fontweight='bold',
                    color=color, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor='white',
                              edgecolor='none', alpha=0.85))
    return cx, cz

def draw_slot(ax, pts2d, color, label_prefix, lw=2.0, ms=6):
    closed = pts2d + [pts2d[0]]
    xs, zs = zip(*closed)
    ax.plot(xs, zs, color=color, linewidth=lw, zorder=3)
    for i, (x, z) in enumerate(pts2d):
        ax.plot(x, z, 'o', color=color, markerfacecolor='white',
                markeredgewidth=1.5, markersize=ms, zorder=4)
        ax.annotate(f"{label_prefix}{i+1}", (x, z),
                    textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=10, fontweight='bold',
                    color=color, zorder=5)
    # 4 条边长度标签
    cx = sum(p[0] for p in pts2d) / len(pts2d)
    cz = sum(p[1] for p in pts2d) / len(pts2d)
    n = len(pts2d)
    for i in range(n):
        a, b = pts2d[i], pts2d[(i + 1) % n]
        mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dz = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dz)
        nx, nz = -dz, dx
        nl = math.hypot(nx, nz) or 1
        nx, nz = nx / nl, nz / nl
        if (a[0] - cx) * nx + (a[1] - cz) * nz > 0:
            nx, nz = -nx, -nz
        ox, oz = mx + nx * 1.0, mz + nz * 1.0
        ax.annotate(f"L={length:.2f}mm", (ox, oz),
                    textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=8, fontweight='bold',
                    color=color, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor='white',
                              edgecolor='none', alpha=0.85))

# 创建图
fig, ax = plt.subplots(figsize=(11, 8.5), dpi=130)
fig.patch.set_facecolor('#fafafa')
ax.set_facecolor('white')

# 画 patch face A（按实际边段，原始顺序）
if DATA.get("patchFaceA"):
    draw_segments(ax, DATA["patchFaceA"], "#d62728", "A")

# 画 patch face B
if DATA.get("patchFaceB"):
    draw_segments(ax, DATA["patchFaceB"], "#d62728", "B")

# 画诊断用的 candidatePatchFaces（TryCollectCoplanarSlotPatchFaces 找到的所有共面
# 候选面，不管后面切槽成不成功都会有）。每个候选面用不同颜色区分，标号 P{i}-{j}。
_CANDIDATE_COLORS = ["#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#e377c2"]
for cand in (DATA.get("candidatePatchFaces") or []):
    idx = cand.get("index", "?")
    area = cand.get("areaMm2")
    segs = cand.get("segs") or []
    if not segs:
        continue
    color = _CANDIDATE_COLORS[(idx - 1) % len(_CANDIDATE_COLORS)] if isinstance(idx, int) else "#333333"
    draw_segments(ax, segs, color, f"P{idx}-", lw=1.6, ms=5)
    # 在候选面的第一个点旁标注面积，方便核对
    p0 = segs[0]["p0"]
    ax.annotate(f"候选面{idx} 面积≈{area:.1f}mm²" if area is not None else f"候选面{idx}",
                (p0[HAX], p0[VAX]), textcoords="offset points", xytext=(10, 10),
                fontsize=9, fontweight='bold', color=color,
                bbox=dict(boxstyle="round,pad=0.2", facecolor='white', edgecolor=color, alpha=0.9))

# 画 slot A / B（可能不存在，旧格式才有）
for slot_key, slot_label, slot_color in [
    ("slotRectA", "a", "#1f77b4"),
    ("slotRectB", "b", "#1f77b4"),
]:
    if slot_key in DATA and DATA[slot_key]:
        draw_segments(ax, DATA[slot_key], slot_color, slot_label)

# 画 topRegRect / botRegRect（新格式，C# 插件直接输出）
for reg_key, reg_label, reg_color in [
    ("topRegRect", "顶reg", "#9467bd"),
    ("botRegRect", "底reg", "#9467bd"),
]:
    if reg_key in DATA and DATA[reg_key]:
        draw_segments(ax, DATA[reg_key], reg_color, reg_label, lw=1.4, ms=4)

# 画"中间矩形"（实际插槽位置 = patch face 主矩形）— 绿色虚线
def draw_region(ax, region, color, label):
    if not region:
        return
    x0, x1 = region["xmin"], region["xmax"]
    z0, z1 = region["zmin"], region["zmax"]
    rx = [x0, x1, x1, x0, x0]
    rz = [z0, z0, z1, z1, z0]
    ax.plot(rx, rz, color=color, linewidth=1.5, linestyle='--',
            alpha=0.85, zorder=2)
    # 中心标
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    w, h = x1 - x0, z1 - z0
    ax.annotate(f"{label} {w:.1f}×{h:.1f}mm\n({cx:.1f},{cz:.1f})", (cx, cz),
                textcoords="offset points", xytext=(0, 0),
                ha='center', va='center', fontsize=10, fontweight='bold',
                color=color, zorder=6,
                bbox=dict(boxstyle="round,pad=0.3", facecolor='#eaffea',
                          edgecolor=color, alpha=0.9))

draw_region(ax, DATA.get("slotRegionA"), "#2ca02c", "中间A")
draw_region(ax, DATA.get("slotRegionB"), "#2ca02c", "中间B")

# 画 2 个 registration 矩形（紫，不要中间）
def draw_reg_rects(ax, rects):
    if not rects:
        return
    for region in rects:
        # 跳过中间
        if "slot" in region.get("label", "").lower() or "中间" in region.get("label", ""):
            continue
        x0, x1 = region["xmin"], region["xmax"]
        z0, z1 = region["zmin"], region["zmax"]
        rx = [x0, x1, x1, x0, x0]
        rz = [z0, z0, z1, z1, z0]
        color = "#9467bd"
        ax.plot(rx, rz, color=color, linewidth=1.6, linestyle='--', alpha=0.9, zorder=2)
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        w, h = x1 - x0, z1 - z0
        ax.annotate(f"{region.get('label', '')}\n{w:.1f}×{h:.1f}", (cx, cz),
                    textcoords="offset points", xytext=(0, 0),
                    ha='center', va='center', fontsize=8, fontweight='bold',
                    color=color, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor='white',
                              edgecolor=color, alpha=0.9))

draw_reg_rects(ax, DATA.get("regRects"))

# 画 patchA 中心到 slotA 中心的连线（说明两者位置关系）
# 旧代码遗留，已用 draw_segments 替代 — 删除无用引用

# 轴标签（用检测出来的 HAX/VAX 投影轴，不能写死 0/2——否则法向轴上坐标恒定时
# 算出来的横轴范围会塌缩成几乎一个点，导致真正的数据被挤到显示范围外面）
all_x, all_z = [], []
for key in ("patchFaceA", "patchFaceB", "slotRectA", "slotRectB", "topRegRect", "botRegRect"):
    if key not in DATA or not DATA[key]:
        continue
    for s in DATA[key]:
        for k in ("p0", "p1"):
            all_x.append(s[k][HAX]); all_z.append(s[k][VAX])
for cand in (DATA.get("candidatePatchFaces") or []):
    for s in (cand.get("segs") or []):
        for k in ("p0", "p1"):
            all_x.append(s[k][HAX]); all_z.append(s[k][VAX])
if not all_x:
    all_x, all_z = [0.0], [0.0]
ax.set_xlim(min(all_x) - 4, max(all_x) + 4)
ax.set_ylim(min(all_z) - 4, max(all_z) + 4)

# 原点
ax.axhline(y=0, color='gray', linestyle=':', linewidth=0.4, alpha=0.3)
ax.axvline(x=0, color='gray', linestyle=':', linewidth=0.4, alpha=0.3)

# 网格
ax.grid(True, which='major', linestyle='-', linewidth=0.3, color='#ddd', alpha=0.7)
ax.set_axisbelow(True)

# 轴标签
ax.set_xlabel("X (mm) — 方管长向", fontsize=11)
ax.set_ylabel("Z (mm) — 截面短边", fontsize=11)

# 图例（根据实际数据动态生成，diagnostic-only 时不显示不存在的 patch face A/B）
legend_elements = []
if DATA.get("patchFaceA") or DATA.get("patchFaceB"):
    legend_elements += [
        Line2D([0], [0], color='#d62728', lw=2, label='patch face A/B 原始切口 (工具)'),
        Line2D([0], [0], marker='o', color='w', markerfacecolor='white',
               markeredgecolor='#d62728', markersize=8, label='A/B patch 顶点'),
    ]
if any(DATA.get(k) for k in ("slotRectA", "slotRectB")):
    legend_elements += [
        Line2D([0], [0], color='#1f77b4', lw=2, label='slot 矩形 A/B (宿主)'),
        Line2D([0], [0], marker='o', color='w', markerfacecolor='white',
               markeredgecolor='#1f77b4', markersize=8, label='slot 顶点'),
    ]
if any(DATA.get(k) for k in ("topRegRect", "botRegRect")):
    legend_elements += [
        Line2D([0], [0], color='#9467bd', lw=1.5, label='顶/底 reg 矩形'),
    ]
if DATA.get("candidatePatchFaces"):
    legend_elements += [
        Line2D([0], [0], color='#333333', lw=2,
               label=f'诊断: {len(DATA["candidatePatchFaces"])} 个共面候选面（P1/P2/...，色轮区分）'),
    ]
ax.legend(handles=legend_elements, loc='lower right', fontsize=9, framealpha=0.95)

# 标题（diagnostic-only 模式下换成候选面诊断标题，避免误导）
if DATA.get("patchFaceA") or DATA.get("patchFaceB"):
    ax.set_title("方管插槽几何可视化\n红=工具原切口 patch face (6×6mm), 蓝=我画的 slot 矩形 (10×2mm), 标号按绘制顺序",
                 fontsize=12, fontweight='bold', pad=12)
else:
    n_cand = len(DATA.get("candidatePatchFaces") or [])
    ax.set_title(f"方管插槽 · 共面候选面诊断（未走到正式切槽逻辑）\n"
                 f"找到 {n_cand} 个共面候选面（P1/P2/.../ 不同颜色），标号按绘制顺序",
                 fontsize=12, fontweight='bold', pad=12)

# 比例 1:1
ax.set_aspect('equal')

# 在角点旁加坐标（便于对比）
def annotate_coord(ax, x, z, color, offset=(5, 5)):
    ax.annotate(f"({x:.1f},{z:.1f})", (x, z),
                textcoords="offset points", xytext=offset,
                fontsize=7, color=color, alpha=0.7)

# 角点坐标（从 segment 抽 p0/p1，跳过重复点；用 HAX/VAX 投影轴，不写死 0/2）
def collect_unique_pts(segs):
    seen = set()
    out = []
    for s in (segs or []):
        for k in ("p0", "p1"):
            x, z = round(s[k][HAX], 3), round(s[k][VAX], 3)
            if (x, z) not in seen:
                seen.add((x, z))
                out.append((x, z))
    return out

for x, z in collect_unique_pts(DATA.get("patchFaceA")):
    annotate_coord(ax, x, z, "#d62728", offset=(8, -8))
for x, z in collect_unique_pts(DATA.get("patchFaceB")):
    annotate_coord(ax, x, z, "#d62728", offset=(-30, -10))
for slot_key in ("slotRectA", "slotRectB"):
    if slot_key in DATA and DATA[slot_key]:
        for x, z in collect_unique_pts(DATA[slot_key]):
            annotate_coord(ax, x, z, "#1f77b4", offset=(8, 5))

plt.tight_layout()
out_png = r"E:\code\code\slot_visualization.png"
plt.savefig(out_png, dpi=130, bbox_inches='tight', facecolor='#fafafa')
print(f"PNG 写入: {out_png}")

# --- 同时更新 slot_visualization.html 嵌入最新几何数据 ---
def segs_to_vertex_list(segs):
    """从 segment 列表提取去重且按包围顺序排列的顶点 [x,y,z] 列表"""
    if not segs:
        return []
    # 收集所有唯一点 (按 3D 坐标)
    seen = {}
    for s in segs:
        for k in ("p0", "p1"):
            pt = tuple(round(v, 3) for v in s[k])
            if pt not in seen:
                seen[pt] = list(s[k])
    pts = list(seen.values())
    if len(pts) <= 1:
        return pts
    # 按角度排序（相对于质心，投影平面由 HAX/VAX 决定，避免塌缩）
    ch = sum(p[HAX] for p in pts) / len(pts)
    cv = sum(p[VAX] for p in pts) / len(pts)
    pts.sort(key=lambda p: math.atan2(p[VAX] - cv, p[HAX] - ch))
    return pts

def json_dumps_compact(obj, indent=2):
    """紧凑JSON，每个顶点一行"""
    return json.dumps(obj, indent=indent, ensure_ascii=False)

html_data = {}
for src_key, dst_key in [
    ("patchFaceA", "patchFaceA"),
    ("patchFaceB", "patchFaceB"),
]:
    if src_key in DATA and DATA[src_key]:
        html_data[dst_key] = segs_to_vertex_list(DATA[src_key])
    else:
        html_data[dst_key] = []

# topRegRect → slotRectA, botRegRect → slotRectB（用于HTML渲染）
for src_key, dst_key in [
    ("topRegRect", "slotRectA"),
    ("botRegRect", "slotRectB"),
]:
    if src_key in DATA and DATA[src_key]:
        html_data[dst_key] = segs_to_vertex_list(DATA[src_key])
    elif dst_key not in html_data:
        html_data[dst_key] = []

# 对于旧格式 slotRectA/slotRectB（已有 segment 格式）
for key in ("slotRectA", "slotRectB"):
    if key in DATA and DATA[key] and key not in html_data:
        html_data[key] = segs_to_vertex_list(DATA[key])
# 投影轴信息（JS 据此选 p[HAX]/p[VAX] 避免塌缩）
html_data["_axes"] = {"h": HAX, "v": VAX, "hName": "XYZ"[HAX], "vName": "XYZ"[VAX]}

data_json = json_dumps_compact(html_data)
html_path = r"E:\code\code\slot_visualization.html"
with open(html_path, "r", encoding="utf-8") as f:
    html_template = f.read()

# 替换 DATA 常量
import re
html_out = re.sub(
    r"const DATA = \{[\s\S]*?\};",
    f"const DATA = {data_json};",
    html_template,
    count=1,
)

with open(html_path, "w", encoding="utf-8") as f:
    f.write(html_out)
print(f"HTML 更新: {html_path}")
