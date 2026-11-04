"""Tail handling, mirroring the hair trio in sifu_pose: capture, restore, audit.

The game skeleton has no tail bones, and surface weight transfer assigns tail
vertices to thigh/pelvis groups found on the reference body. That explodes as
soon as legs move. The fix records the MMD tail chain before the PMX armature
is deleted, rebuilds the chain on the game armature, and reweights tail
vertices onto it with a graded falloff plus an anchor blend at the root.
"""
import re

TAIL_BONE_PATTERN = re.compile(r'尻尾|しっぽ|尾巴|^尾(?:_|\d|$)|tail|テール', re.I)
TAIL_LAYER_NAME = 'mmd_tail'
# 尾链根的宿主骨：MMD 里挂在"上半身1"，游戏骨架按此顺序找第一个存在的
ANCHOR_CANDIDATES = ('spine_01', 'spine_02', 'pelvis')
# 距链根弧长小于该值的顶点向 anchor 过渡，避免尾根与身体断开
BASE_BLEND_ARC_CM = 8.0
# 视为尾巴顶点的最小原权重
TAIL_CAPTURE_MIN_WEIGHT = 0.05
# 顶点上允许残留的非尾链权重上限（审计用）
FOREIGN_WEIGHT_LIMIT = 0.05


def capture_tail_landmarks(pmx_arm):
    """Record the MMD tail chain (world, centimeters) before the armature dies.

    Returns None when the model has no tail bones, so callers can skip.
    """
    import bpy
    from mathutils import Vector

    matched = [b for b in pmx_arm.data.bones if TAIL_BONE_PATTERN.search(b.name)]
    if not matched:
        return None
    matched_names = {b.name for b in matched}
    roots = [b for b in matched if b.parent is None or b.parent.name not in matched_names]
    if len(roots) != 1:
        raise RuntimeError('尾巴骨链必须恰好一个根, 实际: ' + str([b.name for b in roots]))
    order = []
    node = roots[0]
    while True:
        order.append(node)
        # Blender 每次访问 bones 返回新的包装对象, 必须按名字比较, 不能用 is
        children = [b for b in matched if b.parent and b.parent.name == node.name]
        if not children:
            break
        if len(children) > 1:
            raise RuntimeError('尾巴骨链出现分叉: ' + node.name + ' -> ' + str([c.name for c in children]))
        node = children[0]
    if len(order) != len(matched):
        missing = sorted(matched_names - {b.name for b in order})
        raise RuntimeError('尾巴骨链不连通, 未串起的骨: ' + str(missing))
    mw = pmx_arm.matrix_world
    points = [list(mw @ b.head_local) for b in order]
    points.append(list(mw @ order[-1].tail_local))
    return {
        'bones': [b.name for b in order],
        'points': points,
        'anchor': roots[0].parent.name if roots[0].parent else '',
    }


def capture_tail_semantics(mesh):
    """Mark tail vertices (by original MMD tail groups) before groups are wiped."""
    import bpy
    tail_groups = {g.name for g in mesh.vertex_groups if TAIL_BONE_PATTERN.search(g.name)}
    ids = []
    if tail_groups:
        for v in mesh.data.vertices:
            for g in v.groups:
                if g.weight > TAIL_CAPTURE_MIN_WEIGHT and mesh.vertex_groups[g.group].name in tail_groups:
                    ids.append(v.index)
                    break
    layer = mesh.data.vertex_layers_int.get(TAIL_LAYER_NAME) or mesh.data.vertex_layers_int.new(name=TAIL_LAYER_NAME)
    for i in ids:
        layer.data[i].value = 1
    return ids


def ensure_tail_chain(arm, landmarks):
    """Rebuild the MMD tail chain on the game armature as tail_01..tail_NN."""
    import bpy
    if not landmarks or not landmarks.get('bones'):
        return {'status': 'skipped', 'reason': 'no tail landmarks'}
    if len(landmarks['bones']) + 1 != len(landmarks['points']):
        raise RuntimeError('tail landmarks 数据不完整')
    existing = [b.name for b in arm.data.bones if TAIL_BONE_PATTERN.search(b.name) and b.name.startswith('tail_')]
    width = max(2, len(str(len(landmarks['bones']))))
    names = ['tail_%0*d' % (width, i + 1) for i in range(len(landmarks['bones']))]
    if set(names) <= set(existing):
        return {'status': 'success', 'mode': 'existing', 'bones': names}
    if existing:
        raise RuntimeError('骨架已有不完整的尾骨 ' + str(existing) + ', 与目标 ' + str(names) + ' 冲突')

    anchor = next((n for n in ANCHOR_CANDIDATES if n in arm.data.bones), None)
    if anchor is None:
        raise RuntimeError('找不到尾链宿主骨: ' + str(ANCHOR_CANDIDATES))

    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    parent = anchor
    for i, name in enumerate(names):
        eb = arm.data.edit_bones.new(name)
        eb.head = landmarks['points'][i]
        eb.tail = landmarks['points'][i + 1]
        eb.roll = 0.0
        eb.use_connect = False
        eb.parent = arm.data.edit_bones[parent]
        parent = name
    bpy.ops.object.mode_set(mode='OBJECT')
    return {'status': 'success', 'mode': 'created', 'bones': names, 'anchor': anchor}


def restore_tail_weights(mesh, arm, ids, chain_names):
    """Reweight tail vertices onto the chain: tent falloff along arc, anchor at root."""
    import bpy
    from mathutils import Vector

    anchor = next(n for n in ANCHOR_CANDIDATES if n in arm.data.bones)
    mw = arm.matrix_world
    pts = []
    for name in chain_names:
        pts.append(mw @ arm.data.bones[name].head_local)
    pts.append(mw @ arm.data.bones[chain_names[-1]].tail_local)
    seg_len = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg_len)

    vg_map = {g.index: g.name for g in mesh.vertex_groups}
    mw_mesh = mesh.matrix_world
    verts = mesh.data.vertices
    for vi in ids:
        # 尾链折线是世界坐标, 顶点统一换算到世界 (T-pose 阶段两者同空间)
        p = mw_mesh @ verts[vi].co
        best = None
        walked = 0.0
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]
            ab = b - a
            denom = ab.length_squared if ab.length_squared > 1e-12 else 1e-12
            t = max(0.0, min(1.0, ((p - a).dot(ab)) / denom))
            d = (p - (a + ab * t)).length
            if best is None or d < best[0]:
                best = (d, walked + t * seg_len[k])
            walked += seg_len[k]
        s = best[1]
        u = s / total * (len(chain_names) - 1)
        i = max(0, min(len(chain_names) - 1, int(u)))
        tail_w = {}
        for j, name in enumerate(chain_names):
            w = max(0.0, 1.0 - abs(u - j))
            if w > 1e-4:
                tail_w[name] = w
        norm = sum(tail_w.values()) or 1.0
        root = max(0.0, min(1.0, s / BASE_BLEND_ARC_CM))
        final = {n: w / norm * root for n, w in tail_w.items()}
        final[anchor] = final.get(anchor, 0.0) + (1.0 - root)
        for group in list(verts[vi].groups):
            mesh.vertex_groups[group.group].remove([vi])
        for name, w in final.items():
            if w > 1e-4:
                vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
                vg.add([vi], w, 'REPLACE')
    return {'tail_vertices': len(ids), 'chain': chain_names, 'anchor': anchor,
            'chain_length_cm': round(total, 2)}


def fix_tail(mesh, arm, landmarks, ids):
    """Full tail pass: build chain when landmarks exist, then reweight tail vertices."""
    chain_report = ensure_tail_chain(arm, landmarks)
    if chain_report.get('status') != 'success':
        return {'tail': chain_report, 'restored': False}
    if not ids:
        return {'tail': {**chain_report, 'reason': 'no tail vertices found'}, 'restored': False}
    restore = restore_tail_weights(mesh, arm, ids, chain_report['bones'])
    return {'tail': {**chain_report, **restore}, 'restored': True}


def audit_tail(mesh, arm):
    """Verify tail isolation and drive, like audit_hair does for hair."""
    import bpy
    import math
    import numpy as np
    from mathutils import Matrix

    layer = mesh.data.vertex_layers_int.get(TAIL_LAYER_NAME)
    if layer is None:
        return {'status': 'skipped', 'reason': 'no tail layer (legacy run)'}
    ids = [i for i, v in enumerate(layer.data) if v.value == 1]
    if not ids:
        return {'status': 'skipped', 'reason': 'no tail vertices marked'}

    chain = sorted([b.name for b in arm.data.bones
                    if TAIL_BONE_PATTERN.search(b.name) and b.name.startswith('tail_')])
    anchors = [n for n in ANCHOR_CANDIDATES if n in arm.data.bones]
    allowed = set(chain) | set(anchors)
    gname = {g.index: g.name for g in mesh.vertex_groups}
    foreign = 0
    for i in ids:
        for g in mesh.data.vertices[i].groups:
            if g.weight > FOREIGN_WEIGHT_LIMIT and gname[g.group] not in allowed:
                foreign += 1
                break
    if foreign:
        raise RuntimeError('尾巴顶点带非尾链权重: ' + str(foreign))
    if not chain:
        raise RuntimeError('网格标记了尾巴顶点但骨架没有尾骨')

    def snapshot():
        bpy.context.view_layer.update()
        obj = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return np.array([tuple(obj.data.vertices[i].co) for i in ids])

    original = {b.name: b.matrix_basis.copy() for b in arm.pose.bones}
    base = snapshot()
    results = {}
    try:
        def turn(name, degrees):
            pb = arm.pose.bones[name]
            pb.matrix_basis = original[name] @ Matrix.Rotation(math.radians(degrees), 4, 'Z')
            bpy.context.view_layer.update()
            results[name] = float(np.linalg.norm(snapshot() - base, axis=1).max())
            pb.matrix_basis = original[name]

        for name in ('thigh_l', 'thigh_r', 'thigh_twist_01_l'):
            if name in arm.pose.bones:
                turn(name, 25.0)
        for name, disp in results.items():
            if disp > 0.5:
                raise RuntimeError('腿骨 ' + name + ' 带动了尾巴: ' + str(round(disp, 3)) + 'cm')
        turn(chain[0], 30.0)
        if results[chain[0]] < 1.0:
            raise RuntimeError('尾根骨转动没有带动尾巴: ' + str(results[chain[0]]))
        if 'pelvis' in arm.pose.bones:
            turn('pelvis', 20.0)
            if results['pelvis'] < 0.5:
                raise RuntimeError('骨盆转动没有带动尾巴根部: ' + str(results['pelvis']))
    finally:
        for name, matrix in original.items():
            arm.pose.bones[name].matrix_basis = matrix
        bpy.context.view_layer.update()
    return {'status': 'success', 'tail_vertices': len(ids), 'chain_bones': len(chain),
            'foreign_weight_vertices': foreign, 'displacement_cm': {k: round(v, 3) for k, v in results.items()}}
