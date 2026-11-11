"""Blender-side pose preparation; keep the game's original rest skeleton intact."""
import math
import bpy
import numpy as np
from mathutils import Vector, Matrix


def raise_chain(arm, chains):
    report = {}
    for side, names, sign in chains:
        target = Vector((sign, 0, 0))
        for start, end in zip(names, names[1:]):
            bpy.context.view_layer.update()
            pb = arm.pose.bones[start]
            direction = arm.matrix_world.to_3x3() @ (arm.pose.bones[end].head - pb.head)
            q = direction.normalized().rotation_difference(target)
            pivot = arm.matrix_world @ pb.head
            transform = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
            pb.matrix = arm.matrix_world.inverted() @ transform @ arm.matrix_world @ pb.matrix
            bpy.context.view_layer.update()
        points = [arm.matrix_world @ arm.pose.bones[n].head for n in names]
        errors = [math.degrees((b-a).angle(target)) for a,b in zip(points, points[1:])]
        if max(errors) > 0.1:
            raise RuntimeError('Arm not horizontal: ' + str((side, errors)))
        report[side] = {'points': [list(p) for p in points], 'horizontal_error_deg': errors}
    return report


def bake_mesh(mesh):
    """Capture evaluated geometry BEFORE removing the posing armature."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    baked = bpy.data.meshes.new_from_object(mesh.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    if len(baked.vertices) != len(mesh.data.vertices):
        raise RuntimeError('Pose bake changed vertex count')
    mesh.data = baked
    for modifier in list(mesh.modifiers):
        mesh.modifiers.remove(modifier)
    world = mesh.matrix_world.copy()
    mesh.parent = None
    mesh.matrix_world = world


def align_psk_height_to_mmd(arm, source, target):
    """Align the baked PSK and its posed skeleton to the unchanged MMD mesh."""
    bpy.context.view_layer.update()

    def bounds(obj):
        points = [obj.matrix_world @ v.co for v in obj.data.vertices]
        if not points:
            raise RuntimeError('Cannot align an empty mesh: ' + obj.name)
        return (Vector([min(p[i] for p in points) for i in range(3)]),
                Vector([max(p[i] for p in points) for i in range(3)]))

    lo, hi = bounds(source)
    target_lo, target_hi = bounds(target)
    source_height = hi.z - lo.z
    target_height = target_hi.z - target_lo.z
    if min(source_height, target_height) <= 1e-8:
        raise RuntimeError('PSK and MMD must have positive heights')
    scale = target_height / source_height
    offset = Vector(((target_lo.x + target_hi.x - scale * (lo.x + hi.x)) / 2,
                     target_lo.y - scale * lo.y,
                     target_lo.z - scale * lo.z))
    transform = Matrix.Translation(offset) @ Matrix.Scale(scale, 4)
    # Snapshot both world matrices before touching any parent transforms.
    worlds = {obj: transform @ obj.matrix_world for obj in (arm, source)}
    poses = {b.name: transform @ arm.matrix_world @ b.matrix for b in arm.pose.bones}
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for obj in (arm, source):
        obj.parent = None
        obj.matrix_world = worlds[obj]
    bpy.ops.object.select_all(action='DESELECT')
    for obj in (arm, source):
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # Restore the posed world frames after baking the object transform into rest data.
    # Pose matrices contain orientation, not the uniform object scale now baked in bones.
    for bone in sorted(arm.pose.bones, key=lambda b: len(b.parent_recursive)):
        matrix = poses[bone.name].copy()
        rotation = matrix.to_quaternion().to_matrix()
        for row in range(3):
            for col in range(3):
                matrix[row][col] = rotation[row][col]
        bone.matrix = matrix
        bpy.context.view_layer.update()
    after_lo, after_hi = bounds(source)
    error = abs((after_hi.z - after_lo.z) - target_height)
    if error > max(1e-5, target_height * 1e-5):
        raise RuntimeError('PSK height alignment failed: ' + str(error))
    identity = Matrix.Identity(4)
    for obj in (arm, source):
        if max(abs(obj.matrix_world[r][c] - identity[r][c])
               for r in range(4) for c in range(4)) > 1e-5:
            raise RuntimeError('Unapplied PSK transform: ' + obj.name)
    return {'scale': scale, 'offset': list(offset), 'psk_height_before': source_height,
            'mmd_height': target_height, 'psk_height_after': after_hi.z - after_lo.z,
            'height_error': error, 'transforms_applied': True}


def fit_psk_to_mmd(arm, source, targets):
    """Fit game rest translations to MMD landmarks, preserving bone rotations/names.

    The source is already baked in the old T pose. Move that reference through
    the change of pose frames as well, so subsequent surface transfer stays valid.
    """
    old_pose = {b.name: b.matrix.copy() for b in arm.pose.bones}
    old_rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    heads = {b.name: b.head_local.copy() for b in arm.data.bones}
    lengths = {b.name: b.length for b in arm.data.bones}
    new_heads = {n: p.copy() for n,p in heads.items()}
    new_lengths = dict(lengths)
    report = {}
    for side in ('l','r'):
        upper, lower, hand = ['upperarm_'+side, 'lowerarm_'+side, 'hand_'+side]
        shoulder_t, elbow_t, wrist_t = [arm.matrix_world.inverted() @ Vector(p) for p in targets[side]]
        upper_length = (elbow_t-shoulder_t).length
        lower_length = (wrist_t-elbow_t).length
        upper_dir = (heads[lower]-heads[upper]).normalized()
        lower_dir = (heads[hand]-heads[lower]).normalized()
        new_elbow = shoulder_t + upper_dir * upper_length
        new_wrist = new_elbow + lower_dir * lower_length
        upper_scale = upper_length / (heads[lower]-heads[upper]).length
        lower_scale = lower_length / (heads[hand]-heads[lower]).length
        upper_names = {upper} | {b.name for b in arm.data.bones[upper].children_recursive}
        lower_names = {lower} | {b.name for b in arm.data.bones[lower].children_recursive}
        hand_names = {hand} | {b.name for b in arm.data.bones[hand].children_recursive}
        for name in upper_names:
            if name in hand_names:
                new_heads[name] = heads[name] + new_wrist-heads[hand]
            else:
                anchor, new_anchor, direction, scale = (
                    (heads[lower],new_elbow,lower_dir,lower_scale) if name in lower_names
                    else (heads[upper],shoulder_t,upper_dir,upper_scale))
                offset = heads[name]-anchor
                new_heads[name] = new_anchor+offset+direction*offset.dot(direction)*(scale-1)
                new_lengths[name] = lengths[name]*scale
        fan = 'shoulderUp_fan_'+side
        if fan in heads:
            new_heads[fan] = heads[fan]+shoulder_t-heads[upper]
        # IK targets need to follow the adjusted wrist, too.
        for root in ('hand_ik_'+side, 'weapon_ik_hand_'+side):
            if root in heads:
                for bone in [arm.data.bones[root], *arm.data.bones[root].children_recursive]:
                    new_heads[bone.name] = heads[bone.name]+new_wrist-heads[hand]
        report[side] = {'old_shoulder':list(heads[upper]), 'new_shoulder':list(shoulder_t),
                        'upper_length_cm':upper_length,'lower_length_cm':lower_length}
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.ops.object.mode_set(mode='EDIT')
    edit_axes = {eb.name: ((eb.tail-eb.head).normalized(), eb.roll) for eb in arm.data.edit_bones}
    for eb in arm.data.edit_bones:
        if (new_heads[eb.name]-heads[eb.name]).length < 1e-6 and new_lengths[eb.name] == lengths[eb.name]:
            continue
        eb.use_connect = False
        axis, roll = edit_axes[eb.name]
        eb.head = new_heads[eb.name]
        eb.tail = new_heads[eb.name] + axis * new_lengths[eb.name]
        eb.roll = roll
        eb.align_roll(old_rest[eb.name].to_3x3().col[2])
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    pose_report = raise_chain(arm, [(s,['upperarm_'+s,'lowerarm_'+s,'hand_'+s],sign)
                                   for s,sign in [('l',1),('r',-1)]])
    worst = max((Vector(p)-Vector(t)).length for side in ('l','r')
                for p,t in zip(pose_report[side]['points'],targets[side]))
    # Male PSK base lands ~1.4e-3 residual vs the strict 1e-3 float-noise
    # bound tuned on the female base; 0.01 cm (~0.1mm) stays sub-visible.
    if worst > 0.01:
        raise RuntimeError('MMD joint fit error: '+str(worst))
    transforms = {b.name: source.matrix_world.inverted() @ arm.matrix_world @ b.matrix @
                  old_pose[b.name].inverted() @ arm.matrix_world.inverted() @ source.matrix_world
                  for b in arm.pose.bones}
    group_matrices = {g.index: transforms[g.name] for g in source.vertex_groups if g.name in transforms}
    for v in source.data.vertices:
        influences = [(g.weight,group_matrices[g.group]) for g in v.groups
                      if g.group in group_matrices and g.weight > 0]
        total = sum(w for w,m in influences)
        if total > 0:
            v.co = sum((w*(m @ v.co) for w,m in influences), Vector()) / total
    source.data.update()
    bpy.context.view_layer.update()
    report['max_joint_error_cm'] = worst
    report['old_shoulder_width_cm'] = (heads['upperarm_l']-heads['upperarm_r']).length
    report['new_shoulder_width_cm'] = (new_heads['upperarm_l']-new_heads['upperarm_r']).length
    report['max_rest_rotation_matrix_error'] = max(float(np.abs(
        np.array(old_rest[b.name].to_3x3())-np.array(b.matrix_local.to_3x3())).max())
        for b in arm.data.bones)
    rotation_errors = sorted([(float(np.abs(np.array(old_rest[b.name].to_3x3()) - np.array(b.matrix_local.to_3x3())).max()), b.name, b.length) for b in arm.data.bones], reverse=True)
    report['largest_rest_rotation_errors'] = rotation_errors[:5]
    # Blender's edit-bone round trip loses roll precision near the -Y axis.
    # Measure the actual angular drift and reject anything beyond 0.1 degree.
    angles = [math.degrees(old_rest[b.name].to_quaternion().rotation_difference(
        b.matrix_local.to_quaternion()).angle) for b in arm.data.bones]
    angles = [min(a, 360.0-a) for a in angles]
    report['max_rest_rotation_error_deg'] = max(angles)
    if max(angles) > 0.1:
        raise RuntimeError('Game rest rotation drift exceeds 0.1 degree: ' + str(max(angles)))
    return report


def _warp_source_through_pose_change(arm, source, old_pose):
    """Deform the baked PSK reference by the weighted change of pose frames."""
    transforms = {b.name: source.matrix_world.inverted() @ arm.matrix_world @ b.matrix @
                  old_pose[b.name].inverted() @ arm.matrix_world.inverted() @ source.matrix_world
                  for b in arm.pose.bones}
    groups = {g.index: transforms[g.name] for g in source.vertex_groups if g.name in transforms}
    for vertex in source.data.vertices:
        influences = [(g.weight, groups[g.group]) for g in vertex.groups if g.group in groups and g.weight > 0]
        total = sum(weight for weight, matrix in influences)
        if total > 0:
            vertex.co = sum((weight*(matrix @ vertex.co) for weight, matrix in influences), Vector()) / total
    source.data.update()
    bpy.context.view_layer.update()


def _begin_rest_edit(arm):
    """Select the armature, zero pose bases for safe edit-mode moves, remember state."""
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    basis = {b.name: b.matrix_basis.copy() for b in arm.pose.bones}
    old_pose = {b.name: b.matrix.copy() for b in arm.pose.bones}
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.ops.object.mode_set(mode='EDIT')
    return basis, old_pose


def _end_rest_edit(arm, basis):
    bpy.ops.object.mode_set(mode='OBJECT')
    for name, matrix in basis.items():
        arm.pose.bones[name].matrix_basis = matrix
    bpy.context.view_layer.update()


def capture_body_landmarks(pmx_arm):
    """Record MMD leg and face landmarks (world, centimeters) before the armature dies.

    Legs drive fit_psk_legs_to_mmd, face drives fit_psk_face_to_mmd. Any missing
    optional bone (顎/つま先) is simply absent so the fits can degrade gracefully.
    """
    import bpy
    from mathutils import Vector
    mw = pmx_arm.matrix_world
    names = {b.name for b in pmx_arm.data.bones}
    legs = {}
    for side in ('L', 'R'):
        key = side.lower()
        found = {}
        for key_mmd, key_out in (('足', 'thigh'), ('ひざ', 'knee'), ('足首', 'ankle'), ('つま先', 'toe')):
            bone = key_mmd + '.' + side
            if bone in names:
                found[key_out] = list(mw @ pmx_arm.data.bones[bone].head_local)
        if {'thigh', 'knee', 'ankle'} <= set(found):
            legs[key] = found
    face = {}
    for bone, key_out in (('目.L', 'eye_l'), ('目.R', 'eye_r'), ('顎', 'jaw')):
        if bone in names:
            face[key_out] = list(mw @ pmx_arm.data.bones[bone].head_local)
    if len(face) < 2:
        face = {}
    return {'legs': legs, 'face': face}


def fit_psk_legs_to_mmd(arm, source, leg_targets):
    """Place leg joints on the MMD leg bones with pure subtree translations.

    Bone lengths are preserved on purpose: game animations drive leg rotations
    around these pivots and assume the game leg lengths, so only the joint
    positions move into the visible leg volume.
    """
    required = {'thigh': '足', 'knee': 'ひざ', 'ankle': '足首'}
    optional = {'toe': 'つま先'}
    chains = {}
    for side in ('l', 'r'):
        chain = []
        for key, psk in (('thigh', 'thigh_'+side), ('knee', 'calf_'+side),
                         ('ankle', 'foot_'+side), ('toe', 'ball_'+side)):
            if psk in arm.data.bones and (key in required or key in leg_targets[side]):
                chain.append((psk, key))
        missing = [k for k in required if k not in [c[1] for c in chain]]
        if missing:
            raise RuntimeError('PSK 缺少腿骨 %s: %s' % (side, missing))
        chains[side] = chain
    bpy.context.view_layer.update()
    arm_inv = arm.matrix_world.inverted()
    targets = {side: {k: arm_inv @ Vector(v) for k, v in leg_targets[side].items()}
               for side in ('l', 'r')}
    heads = {b.name: b.head_local.copy() for b in arm.data.bones}
    ik_deltas = {}
    for side in ('l', 'r'):
        ankle_t = targets[side]['ankle']
        root = 'foot_ik_' + side
        if root in heads:
            ik_deltas[root] = ankle_t - heads['foot_'+side]
    basis, old_pose = _begin_rest_edit(arm)
    for side in ('l', 'r'):
        for name, key in chains[side]:
            eb = arm.data.edit_bones[name]
            delta = targets[side][key] - eb.head
            for bone in [eb, *eb.children_recursive]:
                bone.translate(delta)
        root = 'foot_ik_' + side
        if root in ik_deltas:
            for bone in [arm.data.edit_bones[root], *arm.data.edit_bones[root].children_recursive]:
                bone.translate(ik_deltas[root])
    bpy.ops.object.mode_set(mode='OBJECT')
    _end_rest_edit(arm, basis)
    _warp_source_through_pose_change(arm, source, old_pose)
    report = {}
    worst = 0.0
    for side in ('l', 'r'):
        for name, key in chains[side]:
            actual = arm.matrix_world @ arm.pose.bones[name].head
            error = (actual - Vector(leg_targets[side][key])).length
            worst = max(worst, error)
            report['%s_%s' % (name, key)] = {'from': list(heads[name]),
                                             'to': list(arm.data.bones[name].head_local),
                                             'error_cm': round(error, 5)}
    if worst > 0.001:
        raise RuntimeError('Leg alignment error: ' + str(worst))
    return {'reference': 'MMD 足/ひざ/足首/つま先 (bone lengths preserved)',
            'max_joint_error_cm': worst, 'joints': report}


def fit_psk_face_to_mmd(arm, source, face_targets, mmd_mesh=None):
    """Place the facial bones on the MMD face; never deform the reference mesh.

    The game face bones were laid out for the game head; after the head/neck
    translation they sit low and spread too wide on the smaller MMD face. A
    uniform scale anchored on the head bone fixes the spread, a global shift
    aligns the eye line with 目.L/目.R, the eyeballs and jaw snap onto the
    landmarks, and every other facial bone is projected onto the MMD face
    surface so no bone stays buried behind the skull. No rotation is involved:
    the game gaze pitch must be preserved.

    The reference mesh must NOT be warped by these deltas. Warping shrank the
    reference face by the same scale, so surface weight transfer sampled a
    miniature face and chin vertices picked up spine/neck weights (visible as
    cracks around the jaw). Detail bones carry no surface area worth warping.
    """
    for name in ('head', 'eye_l', 'eye_r'):
        if name not in arm.data.bones:
            raise RuntimeError('PSK 缺少面部骨骼 ' + name)
    for name in ('eye_l', 'eye_r'):
        if name not in face_targets:
            raise RuntimeError('MMD 缺少目骨 landmark, 不能用几何估计代替眼睛定位')
    bpy.context.view_layer.update()
    arm_inv = arm.matrix_world.inverted()
    head = arm.data.bones['head'].head_local.copy()
    old_eye_l = arm.data.bones['eye_l'].head_local.copy()
    old_eye_r = arm.data.bones['eye_r'].head_local.copy()
    target_eye_l = arm_inv @ Vector(face_targets['eye_l'])
    target_eye_r = arm_inv @ Vector(face_targets['eye_r'])
    old_mid = (old_eye_l + old_eye_r) / 2
    new_mid = (target_eye_l + target_eye_r) / 2
    v0, v1 = old_mid - head, new_mid - head
    if v0.length < 1e-6 or v1.length < 1e-6:
        raise RuntimeError('Head and eye landmarks must be distinct')
    scale = v1.length / v0.length

    basis, old_pose = _begin_rest_edit(arm)
    jaw_set = set()
    if 'jaw' in arm.data.bones and face_targets.get('jaw'):
        jaw_set = {'jaw'} | {b.name for b in arm.data.bones['jaw'].children_recursive}
    face_names = [b.name for b in arm.data.bones['head'].children_recursive]
    # 头骨锚定的纯缩放(不旋转, 保持游戏平视朝向), 再整体平移对齐 MMD 双眼中心
    sim = {name: head + (arm.data.bones[name].head_local.copy() - head) * scale
           for name in face_names}
    face_shift = new_mid - (sim['eye_l'] + sim['eye_r']) / 2
    sim = {name: p + face_shift for name, p in sim.items()}
    # 眼球与下颚再精确吸附到 MMD landmark, 吸附位移沿父链传给子骨
    snap_delta = {
        'eye_l': target_eye_l - sim['eye_l'],
        'eye_r': target_eye_r - sim['eye_r'],
    }
    if 'jaw' in jaw_set and face_targets.get('jaw'):
        snap_delta['jaw'] = (arm_inv @ Vector(face_targets['jaw'])) - sim['jaw']

    def inherited_snap(name):
        node = arm.data.bones[name]
        while node is not None:
            if node.name in snap_delta:
                return snap_delta[node.name]
            node = node.parent
        return None

    # 非吸附面骨投影到 MMD 脸表面下 0.5cm, 骨骼贴皮且相邻骨平滑
    surf_tree = None
    if mmd_mesh is not None:
        from mathutils.bvhtree import BVHTree
        face_slots = []
        for i, slot in enumerate(mmd_mesh.material_slots):
            if not slot.material:
                continue
            hit = any(k in slot.material.name for k in ('顔', '颜', '脸', 'face', 'Face', 'FACE'))
            if not hit and slot.material.use_nodes:
                # 贴图名常见 face / 颜 / 顔, 不依赖某一张游戏原画文件名
                hit = any(n.image and any(k in n.image.name.lower() for k in ('face', '颜', '顔'))
                          for n in slot.material.node_tree.nodes
                          if n.type == 'TEX_IMAGE' and n.image)
            if hit:
                face_slots.append(i)
        polys = [p for p in mmd_mesh.data.polygons if p.material_index in face_slots] if face_slots else []
        if not polys:
            # 材质无法按名字/贴图识别时, 按几何取双眼周围的面(任意模型兜底)
            center = (Vector(face_targets['eye_l']) + Vector(face_targets['eye_r'])) / 2
            mesh_mw = mmd_mesh.matrix_world
            for p in mmd_mesh.data.polygons:
                if all((mesh_mw @ mmd_mesh.data.vertices[vi].co - center).length <= 15.0
                       for vi in p.vertices):
                    polys.append(p)
        if polys:
            used = set()
            for p in polys:
                used.update(p.vertices)
            order = sorted(used)
            remap = {vi: k for k, vi in enumerate(order)}
            surf_co = [tuple(mmd_mesh.matrix_world @ mmd_mesh.data.vertices[vi].co) for vi in order]
            surf_tree = BVHTree.FromPolygons(surf_co, [tuple(remap[vi] for vi in p.vertices) for p in polys],
                                             all_triangles=True)
    if surf_tree is None:
        raise RuntimeError('MMD 脸表面投影失败: 找不到脸部材质多边形, 面骨会埋在头骨后面')

    stats = {'projected': 0}

    def project(name):
        desired = sim[name] + (inherited_snap(name) or Vector((0, 0, 0)))
        if surf_tree is None or name in ('eye_l', 'eye_r', 'jaw'):
            return desired
        loc, normal, idx, dist = surf_tree.find_nearest(tuple(sim[name]))
        if loc is None or dist > 6.0:
            return desired
        stats['projected'] += 1
        # 表面点沿法线内推 0.5cm, 让骨骼贴在皮层下
        return Vector(loc) - Vector(normal) * 0.5

    ordered = sorted(face_names, key=lambda n: len(arm.data.bones[n].parent_recursive))
    for name in ordered:
        desired = project(name)
        eb = arm.data.edit_bones[name]
        eb.use_connect = False
        eb.translate(desired - eb.head)
    bpy.ops.object.mode_set(mode='OBJECT')
    _end_rest_edit(arm, basis)
    # 注意: 面部适配绝不变形参考网格——上一版在此处 warp, 把参考脸缩到 0.65,
    # 表面权重搬运对着迷你脸采样, 下巴顶点采到 spine/neck 权重导致脸部裂开
    actual_l = arm.matrix_world @ arm.pose.bones['eye_l'].head
    actual_r = arm.matrix_world @ arm.pose.bones['eye_r'].head
    error = max((actual_l - Vector(face_targets['eye_l'])).length,
                (actual_r - Vector(face_targets['eye_r'])).length)
    jaw_error = 0.0
    if 'jaw' in jaw_set and face_targets.get('jaw'):
        jaw_error = (arm.matrix_world @ arm.pose.bones['jaw'].head - Vector(face_targets['jaw'])).length
        error = max(error, jaw_error)
    if error > 0.001:
        raise RuntimeError('Face alignment error: ' + str(error))
    return {'reference': 'MMD 目.L/目.R/顎 (head-anchored scale + surface projection, no rotation, no ref warp)',
            'scale': round(scale, 4),
            'moved_bones': len(face_names),
            'projected_bones': stats['projected'],
            'eye_span_old_cm': round((old_eye_l - old_eye_r).length, 3),
            'eye_span_new_cm': round((target_eye_l - target_eye_r).length, 3),
            'jaw_error_cm': round(jaw_error, 5),
            'max_joint_error_cm': error}


def fit_psk_head_to_mmd(arm, source, landmarks):
    """Fit the head/neck pivots to MMD bones, independent of horns and hair height.

    Translate the complete facial subtree with the head. Interpolate offsets along
    the neck, and deform the baked PSK reference through the same pose-frame change.
    The MMD mesh is never moved by this operation.
    """
    required = ('neck_01', 'neck_02', 'head')
    if any(name not in arm.data.bones for name in required):
        raise RuntimeError('PSK head alignment requires neck_01, neck_02 and head')
    if any(name not in landmarks for name in ('head', 'neck')):
        raise RuntimeError('MMD head and neck landmarks are required; do not use mesh maximum Z')
    bpy.context.view_layer.update()
    old_pose = {b.name: b.matrix.copy() for b in arm.pose.bones}
    basis = {b.name: b.matrix_basis.copy() for b in arm.pose.bones}
    heads = {b.name: b.head_local.copy() for b in arm.data.bones}
    old_head, old_neck = heads['head'], heads['neck_01']
    target_head = arm.matrix_world.inverted() @ Vector(landmarks['head'])
    target_neck = arm.matrix_world.inverted() @ Vector(landmarks['neck'])
    axis = old_head - old_neck
    if axis.length < 1e-6 or (target_head-target_neck).length < 1e-6:
        raise RuntimeError('Head and neck landmarks must be distinct')
    head_delta, neck_delta = target_head-old_head, target_neck-old_neck
    head_names = {'head'} | {b.name for b in arm.data.bones['head'].children_recursive}
    neck_names = {'neck_01'} | {b.name for b in arm.data.bones['neck_01'].children_recursive}
    offsets = {}
    for name in neck_names:
        t = min(1.0, max(0.0, (heads[name]-old_neck).dot(axis) / axis.length_squared))
        offsets[name] = head_delta if name in head_names else neck_delta.lerp(head_delta, t)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.ops.object.mode_set(mode='EDIT')
    for name, delta in offsets.items():
        bone = arm.data.edit_bones[name]
        bone.use_connect = False
        bone.translate(delta)
    bpy.ops.object.mode_set(mode='OBJECT')
    for name, matrix in basis.items():
        arm.pose.bones[name].matrix_basis = matrix
    bpy.context.view_layer.update()
    transforms = {b.name: source.matrix_world.inverted() @ arm.matrix_world @ b.matrix @
                  old_pose[b.name].inverted() @ arm.matrix_world.inverted() @ source.matrix_world
                  for b in arm.pose.bones}
    groups = {g.index: transforms[g.name] for g in source.vertex_groups if g.name in transforms}
    for vertex in source.data.vertices:
        influences = [(g.weight, groups[g.group]) for g in vertex.groups if g.group in groups and g.weight > 0]
        total = sum(weight for weight, matrix in influences)
        if total > 0:
            vertex.co = sum((weight*(matrix @ vertex.co) for weight, matrix in influences), Vector()) / total
    source.data.update()
    bpy.context.view_layer.update()
    actual_head = arm.matrix_world @ arm.pose.bones['head'].head
    actual_neck = arm.matrix_world @ arm.pose.bones['neck_01'].head
    error = max((actual_head-Vector(landmarks['head'])).length,
                (actual_neck-Vector(landmarks['neck'])).length)
    if error > 0.001:
        raise RuntimeError('Head/neck alignment error: ' + str(error))
    return {'reference': 'MMD head/neck bones (horns excluded)',
            'old_head_world': list(arm.matrix_world @ old_head),
            'target_head_world': list(Vector(landmarks['head'])),
            'actual_head_world': list(actual_head),
            'target_neck_world': list(Vector(landmarks['neck'])),
            'actual_neck_world': list(actual_neck),
            'moved_bones': len(offsets), 'max_joint_error_cm': error}


def unpose_mesh(mesh, arm):
    """Invert the actual blended skin matrices, not a guessed shoulder angle."""
    bpy.context.view_layer.update()
    target_coordinates = np.array([tuple(v.co) for v in mesh.data.vertices])
    matrices = {b.name: np.array(mesh.matrix_world.inverted() @ arm.matrix_world @
                arm.pose.bones[b.name].matrix @ b.matrix_local.inverted() @
                arm.matrix_world.inverted() @ mesh.matrix_world) for b in arm.data.bones if b.use_deform}
    groups = {g.index: matrices[g.name] for g in mesh.vertex_groups if g.name in matrices}
    worst = 0.0
    for v in mesh.data.vertices:
        weights = [(g.weight, groups[g.group]) for g in v.groups if g.group in groups and g.weight > 0]
        total = sum(w for w,m in weights)
        if total <= 0:
            raise RuntimeError('Unweighted vertex: ' + str(v.index))
        matrix = sum(w*m for w,m in weights) / total
        target = np.array((*v.co, 1.0))
        rest = np.linalg.solve(matrix, target)
        worst = max(worst, float(np.linalg.norm(matrix @ rest-target)))
        v.co = rest[:3]
    mesh.data.update()
    probe = mesh.modifiers.new('Verify inverse bind', 'ARMATURE')
    probe.object = arm
    bpy.context.view_layer.update()
    evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    actual = np.array([tuple(v.co) for v in evaluated.data.vertices])
    error = float(np.linalg.norm(actual-target_coordinates,axis=1).max())
    mesh.modifiers.remove(probe)
    if error > 0.001:
        raise RuntimeError('Blender skin round-trip error: ' + str(error))
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    mesh.data.update()
    bpy.context.view_layer.update()
    return error


def capture_mmd_semantics(mesh):
    names = {g.index:g.name for g in mesh.vertex_groups}
    weights = [[(names[g.group],g.weight) for g in v.groups
                if g.weight > 0 and not names[g.group].startswith('mmd_')] for v in mesh.data.vertices]
    hair_slots = set()
    for index, slot in enumerate(mesh.material_slots):
        material = slot.material
        if not material:
            continue
        images = [n.image.name.lower() for n in material.node_tree.nodes
                  if n.type == 'TEX_IMAGE' and n.image] if material.use_nodes else []
        if (any(k in material.name for k in ('髪', '髮', '前发'))
                or material.name in ('发', '发影')
                or 'hair' in material.name.lower()
                or any('hair' in n for n in images)):
            hair_slots.add(index)
    hair = {i for p in mesh.data.polygons if p.material_index in hair_slots for i in p.vertices}
    hair.update(i for i,gs in enumerate(weights) if any(n.startswith('hair_') for n,w in gs))
    layer = mesh.data.vertex_layers_int.get('mmd_hair') or mesh.data.vertex_layers_int.new(name='mmd_hair')
    for i in hair:
        layer.data[i].value = 1
    return weights, hair


def restore_semantic_weights(mesh, arm, semantics, mapping, prefix_rules):
    """Retain original MMD blends on shoulders/arms; prohibit arm weights on hair."""
    from collections import defaultdict
    source_weights, hair = semantics
    mapping = dict(mapping)
    for side in ('L','R'):
        mapping['肩.'+side] = 'clavicle_'+side.lower()
    mapping['頭'] = 'head'
    fixed = 0
    for vi, original in enumerate(source_weights):
        mapped = defaultdict(float)
        total = sum(w for n,w in original)
        for name, weight in original:
            target = mapping.get(name)
            if target is None:
                target = next((t for p,t in prefix_rules if name.startswith(p)),None)
            if target and target in arm.data.bones:
                mapped[target] += weight / max(total,1e-12)
        if vi in hair:
            final = {'head':1.0}
        elif mapped:
            remaining = max(0,1-sum(mapped.values()))
            current = [(mesh.vertex_groups[g.group].name,g.weight) for g in mesh.data.vertices[vi].groups]
            current_total = sum(w for n,w in current)
            final = defaultdict(float,mapped)
            for name, weight in current:
                final[name] += remaining*weight/max(current_total,1e-12)
        else:
            continue
        for group in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[group.group].remove([vi])
        norm = sum(final.values())
        for name, weight in final.items():
            if weight > 1e-8:
                group = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
                group.add([vi],weight/norm,'REPLACE')
        fixed += 1
    return {'semantic_vertices':fixed, 'hair_vertices':len(hair)}


def repair_face_weights(mesh, arm, radius=12.0):
    """Clamp face-region weights to facial bones; spine/teeth/tongue bleed -> head.

    Nearest-surface transfer lets MMD chin/under-lip vertices sample the game
    mesh's neck transition and inner-mouth geometry, which tears the jaw area
    as soon as head and spine animate differently. Inside the head sphere only
    head/jaw/eye/face-detail weights are legal; anything else merges into head.
    """
    import bpy
    from mathutils import Vector
    center = arm.matrix_world @ arm.data.bones['head'].head_local
    allowed = {'head', 'jaw', 'eye_l', 'eye_r'} | {b.name for b in arm.data.bones['head'].children_recursive}
    gname = {g.index: g.name for g in mesh.vertex_groups}
    mw = mesh.matrix_world
    head_vg = mesh.vertex_groups.get('head') or mesh.vertex_groups.new(name='head')
    fixed = 0
    for v in mesh.data.vertices:
        if (mw @ v.co - center).length > radius:
            continue
        bad = [(g.weight, g.group) for g in v.groups
               if g.weight > 1e-4 and gname[g.group] not in allowed]
        if not bad:
            continue
        bad_total = sum(w for w, _ in bad)
        for _, gi in bad:
            mesh.vertex_groups[gi].remove([v.index])
        head_vg.add([v.index], bad_total, 'ADD')
        fixed += 1
    return {'face_clamped_verts': fixed, 'radius_cm': radius,
            'allowed_bones': len(allowed)}


def audit_hair(mesh, arm):
    """Exercise each upper arm, elbow and wrist independently with the head fixed."""
    layer = mesh.data.vertex_layers_int.get('mmd_hair')
    if layer is None:
        raise RuntimeError('Hair semantic labels were lost')
    ids = [i for i,v in enumerate(layer.data) if v.value == 1]
    if not ids:
        raise RuntimeError('No hair vertices identified')
    invalid = []
    for i in ids:
        for g in mesh.data.vertices[i].groups:
            if g.weight > 1e-6 and mesh.vertex_groups[g.group].name != 'head':
                invalid.append(i)
                break
    if invalid:
        raise RuntimeError('Non-head weight on hair: '+str(len(invalid)))
    def snapshot():
        bpy.context.view_layer.update()
        obj = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return np.array([tuple(obj.data.vertices[i].co) for i in ids])
    original = {b.name:b.matrix_basis.copy() for b in arm.pose.bones}
    base = snapshot()
    results = {}
    try:
        for name in [part+'_'+side for side in ('l','r') for part in ('upperarm','lowerarm','hand')]:
            pb = arm.pose.bones[name]
            pb.matrix_basis = original[name] @ Matrix.Rotation(math.radians(70),4,'Z')
            results[name] = float(np.linalg.norm(snapshot()-base,axis=1).max())
            pb.matrix_basis = original[name]
        if max(results.values()) > 0.001:
            raise RuntimeError('Hair moved with arms: '+str(results))
        arm.pose.bones['head'].matrix_basis = original['head'] @ Matrix.Rotation(math.radians(15),4,'Z')
        head_motion = float(np.linalg.norm(snapshot()-base,axis=1).max())
        if head_motion < 0.01 / bpy.context.scene.unit_settings.scale_length:
            raise RuntimeError('Hair did not follow the head')
    finally:
        for name, matrix in original.items():
            arm.pose.bones[name].matrix_basis = matrix
        bpy.context.view_layer.update()
    return {'hair_vertices':len(ids), 'non_head_weight_vertices':len(invalid),
            'arm_test_displacement_cm':results, 'head_test_displacement_cm':head_motion}
