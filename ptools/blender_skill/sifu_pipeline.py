"""Blender-side Sifu stages. Called by sifu_migrate through the command bridge.

Unit conversion belongs to model_units; pose and alignment belong to sifu_pose.
"""
import os
from sifu_config import ARM_NAME, REF_MESH_NAME, MESH_NAME


def import_psk(psk_path):
    import bpy, traceback, math
    from mathutils import Vector, Matrix
    import sifu_pose
    import importlib
    importlib.reload(sifu_pose)

    try:
        pref = bpy.context.preferences.addons
        if 'io_scene_psk_psa' not in pref:
            bpy.ops.preferences.addon_enable(module='io_scene_psk_psa')

        for o in list(bpy.context.scene.objects):
            bpy.data.objects.remove(o, do_unlink=True)

        bpy.data.orphans_purge(do_recursive=True)
        err = ''
        try:
            if hasattr(bpy.ops.import_scene, 'psk'):
                bpy.ops.import_scene.psk(filepath=psk_path)
            else:
                raise RuntimeError('no ops.import_scene.psk')
        except Exception as e:
            err = repr(e)[:200]
            from io_scene_psk_psa.psk.reader import read_psk
            from io_scene_psk_psa.psk.importer import import_psk, PskImportOptions
            opts = PskImportOptions()
            opts.should_import_mesh = True
            opts.should_import_skeleton = True
            psk = read_psk(psk_path)
            import_psk(psk, bpy.context, opts)

        arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        if not (arms and meshes):
            raise RuntimeError('PSK 导入结果缺骨架或网格: ' + str([(o.name, o.type) for o in bpy.context.scene.objects]))
        arm, ref_mesh = arms[0], meshes[0]
        arm.name = ARM_NAME
        arm.data.name = ARM_NAME
        ref_mesh.name = REF_MESH_NAME
        ref_mesh.data.name = REF_MESH_NAME

        # 场景单位 0.01: 1BU=1cm, PSK 的厘米数字原样保留,FBX 导出按 cm 直出
        bpy.context.scene.unit_settings.scale_length = 0.01

        # 复用导入器绑定,仅在缺失时补建;重复修改器会使网格举臂两次
        import numpy as _np

        def _adir(sn, en):
            sb = arm.data.bones.get(sn)
            eb = arm.data.bones.get(en)
            d = (arm.matrix_world @ eb.head_local) - (arm.matrix_world @ sb.head_local)
            d.normalize()
            return d

        ref_mesh.parent = arm
        ref_mesh.matrix_parent_inverse = arm.matrix_world.inverted()
        _am = next((m for m in ref_mesh.modifiers if m.type == 'ARMATURE' and m.object == arm), None)
        if _am is None:
            _am = ref_mesh.modifiers.new('Armature', 'ARMATURE')
        _am.object = arm
        _am.use_vertex_groups = True
        _am.use_bone_envelopes = False

        def _psk_snap():
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            me = ref_mesh.evaluated_get(dg)
            arr = _np.empty(len(ref_mesh.data.vertices) * 3)
            me.data.vertices.foreach_get('co', arr)
            return arr.reshape(-1, 3)

        _before = _psk_snap()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        psk_pose = sifu_pose.raise_chain(arm, [(s, ['upperarm_'+s, 'lowerarm_'+s, 'hand_'+s], sign) for s,sign in [('l',1),('r',-1)]])
        _after = _psk_snap()
        psk_mesh_disp = float(_np.abs(_after - _before).max())
        if psk_mesh_disp < 1:
            raise RuntimeError('PSK skin did not follow bones')
        bpy.ops.object.mode_set(mode='OBJECT')
        sifu_pose.bake_mesh(ref_mesh)
        arm.show_in_front = True
        arm.data.pose_position = 'POSE'
        bpy.context.view_layer.update()

        def bw(name):
            b = arm.data.bones.get(name)
            return arm.matrix_world @ b.head_local if b else None

        bb = [ref_mesh.matrix_world @ Vector(c) for c in ref_mesh.bound_box]
        lo = [min(p[i] for p in bb) for i in range(3)]
        hi = [max(p[i] for p in bb) for i in range(3)]
        s = bw('upperarm_l'); e = bw('lowerarm_l')
        d = e - s

        result = {
            'status': 'success',
            'op_err': err,
            'bones': len(arm.data.bones),
            'vgroups': len(ref_mesh.vertex_groups),
            'verts': len(ref_mesh.data.vertices),
            'psk_mesh_disp': round(psk_mesh_disp, 2),
            'pose_measurements': psk_pose,
            'head_z': round(bw('head').z, 2),
            'pelvis_z': round(bw('pelvis').z, 2),
            'rest_arm_angle_deg': round(math.degrees(math.atan2(d.x, -d.z)), 1),
            'arm_angle_deg': 90.0,
            'mesh_bbox': [lo, hi],
            'x_center': round((lo[0] + hi[0]) / 2, 2),
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}

    return result


def prepare_mmd(pmx_path):
    import bpy, traceback, math
    from mathutils import Vector, Matrix
    import sifu_pose, sifu_tail
    import importlib
    importlib.reload(sifu_pose)
    importlib.reload(sifu_tail)

    try:
        arm_ref = bpy.data.objects[ARM_NAME]

        # 1) CATS 导入 PMX，沿用 import_pmx 的顶层放大 100 倍单位转换
        before = {o.name for o in bpy.context.scene.objects}
        importer = getattr(getattr(bpy.ops, 'cats_importer', None), 'import_any_model', None)
        if importer is None:
            raise RuntimeError('未找到 CATS 导入操作,请启用 CATS 插件')
        importer(filepath=pmx_path)
        bpy.context.view_layer.update()
        imported_names = [o.name for o in bpy.context.scene.objects if o.name not in before]
        from model_units import convert_mmd_to_centimeters
        unit_conversion = convert_mmd_to_centimeters(bpy.data.objects[name] for name in imported_names)
        arm_name = next(n for n in imported_names
                        if bpy.data.objects[n].type == 'ARMATURE' and n != ARM_NAME)
        mesh_name = next(n for n in imported_names if bpy.data.objects[n].type == 'MESH')

        # 2) 先按名字重取对象并量 landmark(避免 CATS 导入后引用失效)
        pmx_arm = bpy.data.objects[arm_name]
        mesh = bpy.data.objects[mesh_name]
        bpy.context.scene.unit_settings.scale_length = 0.01

        def bw(name):
            obj = bpy.data.objects.get(arm_name)
            b = obj.data.bones.get(name)
            return obj.matrix_world @ b.head_local if b else None

        head_w = bw('頭')
        neck_w = bw('首')
        if head_w is None or neck_w is None:
            raise RuntimeError('MMD 缺少頭/首骨，不能用角或头饰的最高点代替头颈定位')
        head_landmarks = {'head': list(head_w), 'neck': list(neck_w)}
        bb = [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]
        lo = [min(p[i] for p in bb) for i in range(3)]
        hi = [max(p[i] for p in bb) for i in range(3)]

        # 3) 清付与约束
        for pb in pmx_arm.pose.bones:
            for c in list(pb.constraints):
                pb.constraints.remove(c)

        # 4) 量 MMD 手臂角并旋转对齐
        def angle(sh, el):
            d = el - sh
            return math.degrees(math.atan2(d.x, -d.z))

        a_now = angle(bw('腕.L'), bw('ひじ.L'))

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        pmx_arm = bpy.data.objects[arm_name]
        mesh = bpy.data.objects[mesh_name]
        pmx_arm.select_set(True)
        bpy.context.view_layer.objects.active = pmx_arm
        bpy.ops.object.mode_set(mode='POSE')
        # 向量法:把肘方向转到水平朝外(L:+X, R:-X),无符号陷阱
        pmx_pose = sifu_pose.raise_chain(pmx_arm, [(s, ['腕.'+s, 'ひじ.'+s, '手首.'+s], sign) for s,sign in [('L',1),('R',-1)]])
        bpy.ops.object.mode_set(mode='OBJECT')
        sifu_pose.bake_mesh(mesh)
        a_raised = 90.0

        # 5) 删辅助骨,删 PMX 骨架(权重在顶点组)
        removed = 0
        bpy.ops.object.select_all(action='DESELECT')
        pmx_arm = bpy.data.objects[arm_name]
        mesh = bpy.data.objects[mesh_name]
        bpy.context.view_layer.objects.active = pmx_arm
        bpy.ops.object.mode_set(mode='EDIT')
        for b in list(pmx_arm.data.edit_bones):
            if b.name.startswith(('_dummy_', '_shadow_')):
                pmx_arm.data.edit_bones.remove(b)
                removed += 1
        # 尾巴链 landmark 必须在 PMX 骨架删除前记录
        tail_landmarks = sifu_tail.capture_tail_landmarks(pmx_arm)
        # 腿部/面部 landmark 同样要在骨架删除前记录
        body_landmarks = sifu_pose.capture_body_landmarks(pmx_arm)
        bpy.ops.object.mode_set(mode='OBJECT')

        for m in list(mesh.modifiers):
            if m.type == 'ARMATURE':
                mesh.modifiers.remove(m)
        bpy.data.objects.remove(pmx_arm, do_unlink=True)

        result = {
            'status': 'success',
            'mesh': mesh_name,
            'unit_conversion': unit_conversion,
            'arm_angle_before': round(a_now, 1),
            'arm_raised_to': round(a_raised, 1),
            'pose_measurements': pmx_pose,
            'removed_helper_bones': removed,
            'tail_landmarks': tail_landmarks,
            'body_landmarks': body_landmarks,
            'head_z': round(head_w.z, 3),
            'head_landmarks': head_landmarks,
            'head_y': round(head_w.y, 3),
            'bbox_lo': lo,
            'bbox_hi': hi,
            'verts': len(mesh.data.vertices),
            'vgroups': len(mesh.vertex_groups),
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}

    return result


VALVE_ARM_CHAINS = (
    ('l', ('ValveBiped.Bip01_L_UpperArm', 'ValveBiped.Bip01_L_Forearm', 'ValveBiped.Bip01_L_Hand'), 1),
    ('r', ('ValveBiped.Bip01_R_UpperArm', 'ValveBiped.Bip01_R_Forearm', 'ValveBiped.Bip01_R_Hand'), -1),
)

def _valve_finger_remap_entries():
    """ValveBiped Finger0–4 → Sifu thumb/index/middle/ring/pinky (_01/_02/_03)."""
    names = ('thumb', 'index', 'middle', 'ring', 'pinky')
    out = {}
    for vside, sside in (('L', 'l'), ('R', 'r')):
        for digit, fname in enumerate(names):
            # Thumb: Finger0 / Finger01 / Finger02; others: FingerN / FingerN1 / FingerN2
            seg_suffixes = ('', '01', '02') if digit == 0 else ('', '1', '2')
            for vsuff, bone_idx in zip(seg_suffixes, ('01', '02', '03')):
                src = f'ValveBiped.Bip01_{vside}_Finger{digit}{vsuff}'
                dst = f'{fname}_{bone_idx}_{sside}'
                out[src] = dst
                out[f'{src}_end'] = dst
    return out


VALVE_TO_SIFU = {
    'ValveBiped.Bip01_Pelvis': 'pelvis',
    'ValveBiped.Bip01_Spine': 'spine_01',
    'ValveBiped.Bip01_Spine1': 'spine_02',
    'ValveBiped.Bip01_Spine2': 'spine_03',
    'ValveBiped.Bip01_Spine4': 'spine_03',
    'ValveBiped.Bip01_Neck1': 'neck_01',
    'ValveBiped.Bip01_Head1': 'head',
    'ValveBiped.Bip01_L_Clavicle': 'clavicle_l',
    'ValveBiped.Bip01_R_Clavicle': 'clavicle_r',
    'ValveBiped.Bip01_L_UpperArm': 'upperarm_l',
    'ValveBiped.Bip01_R_UpperArm': 'upperarm_r',
    'ValveBiped.Bip01_L_Forearm': 'lowerarm_l',
    'ValveBiped.Bip01_R_Forearm': 'lowerarm_r',
    'ValveBiped.Bip01_L_Hand': 'hand_l',
    'ValveBiped.Bip01_R_Hand': 'hand_r',
    'ValveBiped.Bip01_L_Thigh': 'thigh_l',
    'ValveBiped.Bip01_R_Thigh': 'thigh_r',
    'ValveBiped.Bip01_L_Calf': 'calf_l',
    'ValveBiped.Bip01_R_Calf': 'calf_r',
    'ValveBiped.Bip01_L_Foot': 'foot_l',
    'ValveBiped.Bip01_R_Foot': 'foot_r',
    'ValveBiped.Bip01_L_Toe0': 'ball_l',
    'ValveBiped.Bip01_R_Toe0': 'ball_r',
}
VALVE_TO_SIFU.update(_valve_finger_remap_entries())


def capture_valve_clavicle_landmarks(arm):
    """World positions of Valve clavicles after T-pose bake (shoulder line reference)."""
    import bpy
    mw = arm.matrix_world
    out = {}
    for side, suffix in (('l', 'L'), ('r', 'R')):
        name = 'ValveBiped.Bip01_%s_Clavicle' % suffix
        if name in arm.data.bones:
            out[side] = list(mw @ arm.data.bones[name].head_local)
    return out


def fit_valve_clavicles(arm, source, landmarks):
    """Move Sifu clavicles onto Valve shoulder line (fixes static shrug in bone_only)."""
    import sifu_pose
    from mathutils import Vector

    if not landmarks:
        return {'status': 'skipped', 'reason': 'no clavicle landmarks'}
    basis, old_pose = sifu_pose._begin_rest_edit(arm)
    arm_inv = arm.matrix_world.inverted()
    moved = {}
    for side in ('l', 'r'):
        if side not in landmarks:
            continue
        eb = arm.data.edit_bones.get('clavicle_' + side)
        if not eb:
            continue
        target = arm_inv @ Vector(landmarks[side])
        delta = target - eb.head
        eb.translate(delta)
        moved[side] = {'delta_cm': list(delta)}
    sifu_pose._end_rest_edit(arm, basis)
    if source is not None:
        sifu_pose._warp_source_through_pose_change(arm, source, old_pose)
    return {'status': 'success', 'clavicles': moved}


def capture_valve_body_landmarks(arm):
    """Leg landmarks on a ValveBiped armature (world, centimeters)."""
    import bpy
    from mathutils import Vector

    mw = arm.matrix_world
    names = {b.name for b in arm.data.bones}
    legs = {}
    for side, prefix in (('l', 'L'), ('r', 'R')):
        mapping = {
            'thigh': f'ValveBiped.Bip01_{prefix}_Thigh',
            'knee': f'ValveBiped.Bip01_{prefix}_Calf',
            'ankle': f'ValveBiped.Bip01_{prefix}_Foot',
            'toe': f'ValveBiped.Bip01_{prefix}_Toe0',
        }
        found = {}
        for key, bone in mapping.items():
            if bone in names:
                found[key] = list(mw @ arm.data.bones[bone].head_local)
        if {'thigh', 'knee', 'ankle'} <= set(found):
            legs[side] = found
    return {'legs': legs, 'face': {}}


def _fbm_dir_for_fbx(fbx_path):
    import os
    stem = os.path.splitext(fbx_path)[0]
    parent = os.path.dirname(fbx_path)
    for candidate in (stem + '.fbm', os.path.join(parent, os.path.basename(stem) + '.fbm')):
        if os.path.isdir(candidate):
            return candidate
    return None


def pack_valve_fbx_images(fbx_path):
    """Relink heise3.fbm (etc.) and pack images so rebuild/export does not drop Face."""
    import bpy, os
    fbm = _fbm_dir_for_fbx(fbx_path)
    packed = relinked = 0
    for img in list(bpy.data.images):
        path = bpy.path.abspath(img.filepath) if img.filepath else ''
        if fbm and (not path or not os.path.isfile(path)):
            for name in (os.path.basename(path) if path else '', img.name, img.name.split('.')[0]):
                if not name:
                    continue
                alt = os.path.join(fbm, name)
                if os.path.isfile(alt):
                    img.filepath = alt
                    relinked += 1
                    break
        try:
            if not img.has_data and path and os.path.isfile(path):
                img.reload()
        except Exception:
            pass
        if img.has_data and img.packed_file is None:
            try:
                # 嵌入贴图常指向不存在的 .fbm；pack 前清掉坏路径，否则 Blender 会清空像素
                if img.filepath and not os.path.isfile(bpy.path.abspath(img.filepath)):
                    img.filepath = ''
                img.pack()
                packed += 1
            except Exception:
                pass
    return {'fbm': fbm, 'relinked': relinked, 'packed': packed}


def _cache_valve_textures(mesh, fbx_path, names=None):
    """Write embedded albedos beside FBX so background runs survive missing .fbm."""
    import bpy, os
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(fbx_path)), '_valve_tex_cache')
    os.makedirs(cache_dir, exist_ok=True)
    saved = []
    for img in bpy.data.images:
        if not img.has_data:
            continue
        stem = img.name.split('.')[0]
        if names and not any(img.name == n or img.name.startswith(n + '.') or stem == n for n in names):
            continue
        # 11_main 与 11_main.001 不能共写 stem.png，否则手套贴图被盖掉
        safe = img.name.replace('.', '_')
        dest = os.path.join(cache_dir, safe + '.png')
        if os.path.isfile(dest):
            saved.append(safe)
            continue
        try:
            img.save_render(dest)
            saved.append(safe)
        except Exception:
            pass
    mesh['valve_texture_cache'] = cache_dir
    mesh['valve_fbx_path'] = os.path.abspath(fbx_path)
    return {'dir': cache_dir, 'saved': saved}


def materialize_valve_fbm_from_scene(fbx_path, cache_dir):
    """Rebuild {fbx}.fbm extensionless files — same paths Steam/Blender FBX importer expects."""
    import bpy, os, shutil
    fbx_path = os.path.abspath(fbx_path)
    fbm = os.path.splitext(fbx_path)[0] + '.fbm'
    if not cache_dir or not os.path.isdir(cache_dir):
        return {'status': 'skipped', 'reason': 'no cache'}
    os.makedirs(fbm, exist_ok=True)
    written = []

    def _cache_src(img, base):
        for cand in (img.name.replace('.', '_'), img.name.split('.')[0], base):
            p = os.path.join(cache_dir, cand + '.png')
            if os.path.isfile(p):
                return p
        return None

    for img in list(bpy.data.images):
        rel = ''
        if img.filepath:
            rel = os.path.basename(bpy.path.abspath(img.filepath))
        if not rel:
            continue
        dest = os.path.join(fbm, rel)
        if os.path.isfile(dest):
            written.append(rel)
            continue
        src = _cache_src(img, rel)
        if not src:
            continue
        try:
            shutil.copy2(src, dest)
            written.append(rel)
        except Exception:
            pass
    return {'status': 'success', 'fbm': fbm, 'written': written}


def valve_hydrate_textures(mesh, fbx_path=None):
    """Reload packed PNGs from _valve_tex_cache (background FBX import loses .fbm paths)."""
    import bpy, os
    cache = mesh.get('valve_texture_cache')
    if not cache or not os.path.isdir(cache):
        if fbx_path:
            cache = os.path.join(os.path.dirname(os.path.abspath(fbx_path)), '_valve_tex_cache')
        if not cache or not os.path.isdir(cache):
            return {'status': 'skipped'}
    loaded = []
    for fname in os.listdir(cache):
        if not fname.lower().endswith('.png'):
            continue
        stem = os.path.splitext(fname)[0]
        path = os.path.join(cache, fname)
        img = None
        for im in bpy.data.images:
            if im.name.split('.')[0] == stem:
                img = im
                break
        if img is None:
            try:
                bpy.data.images.load(path, check_existing=True)
                loaded.append(stem)
                continue
            except Exception:
                continue
        try:
            img.filepath = path
            img.reload()
            if img.has_data:
                loaded.append(stem)
        except Exception:
            pass
    return {'status': 'success', 'cache': cache, 'loaded': loaded}


def valve_viewport_force_opaque(mesh_objects):
    """Compare / inspect: disable BLEND & alpha-cutout holes in Material Preview."""
    import bpy
    mats = set()
    for ob in mesh_objects:
        if getattr(ob, 'type', None) != 'MESH':
            continue
        for slot in ob.material_slots:
            if slot.material:
                mats.add(slot.material)
    changed = []
    for mat in mats:
        mat.blend_method = 'OPAQUE'
        if hasattr(mat, 'shadow_method'):
            mat.shadow_method = 'OPAQUE'
        if not mat.use_nodes:
            changed.append(mat.name)
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            for link in list(mat.node_tree.links):
                if link.to_node == bsdf and link.to_socket.name == 'Alpha':
                    mat.node_tree.links.remove(link)
            if 'Alpha' in bsdf.inputs:
                bsdf.inputs['Alpha'].default_value = 1.0
        changed.append(mat.name)
    return {'materials': changed, 'count': len(changed)}


def valve_relink_object_textures(mesh_objects, cache_dir=None, fbx_path=None):
    """Only relink images on given meshes — keeps FBX importer materials (compare / original heise)."""
    import bpy, os
    fbm = _fbm_dir_for_fbx(fbx_path) if fbx_path else None
    relinked = []

    def _try_path(img, path):
        if not path or not os.path.isfile(path):
            return False
        try:
            img.filepath = path
            img.filepath_raw = path
            img.reload()
            if img.has_data:
                relinked.append(os.path.basename(path))
                return True
        except Exception:
            pass
        return False

    meshes = [o for o in mesh_objects if getattr(o, 'type', None) == 'MESH']
    for ob in meshes:
        for slot in ob.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type != 'TEX_IMAGE' or not node.image:
                    continue
                img = node.image
                stem = img.name.split('.')[0]
                cache_stems = [stem]
                if stem.startswith('11_main'):
                    cache_stems.extend(['11_main', '11_main_001'])
                if stem.lower() == 'face':
                    cache_stems.append('Face')
                done = False
                if cache_dir:
                    for cs in cache_stems:
                        if _try_path(img, os.path.join(cache_dir, cs + '.png')):
                            done = True
                            break
                if not done and fbm:
                    for fname in (stem + '.png', stem + '.tga', stem + '.jpg'):
                        if _try_path(img, os.path.join(fbm, fname)):
                            break
    return {'relinked': relinked}


def _load_cached_face_image(mesh):
    import bpy, os
    cache = mesh.get('valve_texture_cache')
    if cache and os.path.isdir(cache):
        for name in ('Face', 'face'):
            path = os.path.join(cache, name + '.png')
            if os.path.isfile(path):
                img = bpy.data.images.load(path, check_existing=True)
                return img
    return None


def _capture_face_polygon_indices(mesh):
    import json
    face = []
    for i, poly in enumerate(mesh.data.polygons):
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if not mat:
            continue
        low = mat.name.lower()
        if low == 'face' or low.startswith('face_') or low.startswith('face.'):
            face.append(i)
    mesh['valve_face_polygon_indices'] = json.dumps(face)
    return len(face)


VALVE_CLOTH_MATERIALS = frozenset({
    'Costume', 'GLEIPNIR_II_Base_Color', 'xpx2', 'Body', 'StockTexBlack', 'StockTexWhite',
    'Shoes_black', 'pantyhose_black3', 'pantyhose_white', 'under_pantyhose_B', 'under_pantyhose_w',
    'under_pantyhose_b', 'under_pantyhose_w', 'cloth1_Metal', 'Hair', 'neko_hair',
    'color_bronze', 'color_black', 'black', 'glasses',
})


def _capture_valve_cloth_polygon_indices(mesh):
    import json
    by_mat = {}
    for i, poly in enumerate(mesh.data.polygons):
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name not in VALVE_CLOTH_MATERIALS:
            continue
        by_mat.setdefault(mat.name, []).append(i)
    mesh['valve_cloth_polygon_indices'] = json.dumps(by_mat)
    return {k: len(v) for k, v in by_mat.items()}


def _capture_valve_polygon_material_map(mesh):
    """Per-polygon Valve material names — restore 1:1 after Sifu steps that touch slots."""
    import json
    table = []
    idx_of = {}
    indices = []
    for poly in mesh.data.polygons:
        mat = mesh.material_slots[poly.material_index].material
        name = mat.name if mat else ''
        if name not in idx_of:
            idx_of[name] = len(table)
            table.append(name)
        indices.append(idx_of[name])
    mesh['valve_poly_mat_table'] = json.dumps(table)
    mesh['valve_poly_mat_idx'] = json.dumps(indices)
    return {'materials': len(table), 'polygons': len(indices)}


def restore_valve_polygon_material_map(mesh):
    import bpy, json
    t_raw = mesh.get('valve_poly_mat_table')
    i_raw = mesh.get('valve_poly_mat_idx')
    if not t_raw or not i_raw:
        return {'status': 'skipped', 'reason': 'no polygon material map'}
    table = json.loads(t_raw) if isinstance(t_raw, str) else t_raw
    indices = json.loads(i_raw) if isinstance(i_raw, str) else i_raw
    slot_of = {}
    for i, slot in enumerate(mesh.material_slots):
        if slot.material:
            slot_of[slot.material.name] = i
    restored = 0
    polys = mesh.data.polygons
    for i, mi in enumerate(indices):
        if i >= len(polys):
            break
        name = table[mi]
        idx = slot_of.get(name)
        if idx is None:
            base = name.split('.')[0]
            for key, sid in slot_of.items():
                if key.split('.')[0] == base:
                    idx = sid
                    break
        if idx is None:
            continue
        polys[i].material_index = idx
        restored += 1
    mesh.data.update()
    return {'status': 'success', 'polygons': restored, 'materials': len(table)}


def valve_preserve_original_textures(mesh, fbx_path=None):
    """Keep FBX importer materials; only relink PNG paths from cache."""
    cache = mesh.get('valve_texture_cache')
    hydrate = valve_hydrate_textures(mesh, fbx_path) if cache or fbx_path else {'status': 'skipped'}
    relink = valve_relink_object_textures(
        [mesh], cache_dir=cache if cache else None, fbx_path=fbx_path or None)
  # Fix only truly empty normal shells — assign albedo from cache by material name stem
    fixed = _valve_fix_missing_dev_slots(mesh, cache)
    return {'hydrate': hydrate, 'relink': relink, 'missing_dev': fixed}


def _valve_fix_missing_dev_slots(mesh, cache_dir):
    """missing_dev_normal has no color — point at same stem PNG in cache if present."""
    import bpy, os
    if not cache_dir or not os.path.isdir(cache_dir):
        return {'status': 'skipped'}
    slot = next((sl for sl in mesh.material_slots if sl.material and sl.material.name == 'missing_dev_normal'), None)
    if not slot or not slot.material.use_nodes:
        return {'status': 'skipped'}
    path = os.path.join(cache_dir, 'missing_dev_normal.png')
    if not os.path.isfile(path):
        return {'status': 'skipped', 'reason': 'no png'}
    img = bpy.data.images.load(path, check_existing=True)
    img.filepath = path
    try:
        img.reload()
    except Exception:
        pass
    mat = slot.material
    mat.use_nodes = True
    nt = mat.node_tree
    tex = next((n for n in nt.nodes if n.type == 'TEX_IMAGE'), None)
    if tex is None:
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if not bsdf:
            bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
            out = out or nt.nodes.new('ShaderNodeOutputMaterial')
            nt.links.new(bsdf.outputs[0], out.inputs[0])
        tex = nt.nodes.new('ShaderNodeTexImage')
        nt.links.new(tex.outputs[0], bsdf.inputs['Base Color'])
    tex.image = img
    mat.blend_method = 'OPAQUE'
    return {'status': 'success', 'image': img.name}


def restore_valve_cloth_material_polygons(mesh):
    """Restore Costume / skirt / socks after skin passes overwrote them."""
    import bpy, json
    raw = mesh.get('valve_cloth_polygon_indices')
    if not raw:
        return {'status': 'skipped'}
    data = json.loads(raw) if isinstance(raw, str) else raw
    slot_of = {sl.material.name: i for i, sl in enumerate(mesh.material_slots) if sl.material}
    restored = 0
    n_poly = len(mesh.data.polygons)
    for mat_name, pids in data.items():
        idx = slot_of.get(mat_name)
        if idx is None:
            base = mat_name.split('.')[0]
            for key, sid in slot_of.items():
                if key.split('.')[0] == base:
                    idx = sid
                    break
        if idx is None:
            continue
        for pid in pids:
            if pid < n_poly:
                mesh.data.polygons[pid].material_index = idx
                restored += 1
    mesh.data.update()
    return {'status': 'success', 'polygons': restored}


def _valve_above_waist(aw, arm, world_pt, margin=8.0):
    from mathutils import Vector
    if 'spine_01' not in arm.data.bones:
        return True
    waist_z = (aw @ arm.data.bones['spine_01'].head_local).z
    return Vector(world_pt).z > waist_z - margin


def _valve_load_cache_image(stem, cache_dir, image_name=None):
    """Load PNG from valve_tex_cache and pack so .blend viewport works without external paths."""
    import bpy, os
    path = os.path.join(cache_dir, stem + '.png')
    if not os.path.isfile(path):
        return None
    for old in tuple(bpy.data.images):
        if old.name.split('.')[0] == stem or old.name == (image_name or stem):
            try:
                bpy.data.images.remove(old, do_unlink=True)
            except Exception:
                pass
    try:
        image = bpy.data.images.load(path, check_existing=False)
    except Exception:
        return None
    image.name = image_name or stem
    image.source = 'FILE'
    image.filepath = path
    image.filepath_raw = path
    try:
        image.reload()
    except Exception:
        pass
    if not image.has_data:
        try:
            image.scale(1, 1)  # force GPU load from filepath
        except Exception:
            pass
    if image.packed_file and not image.has_data:
        try:
            image.unpack(method='REMOVE')
            image.filepath = path
            image.reload()
        except Exception:
            pass
    try:
        if image.has_data and image.packed_file is None:
            image.pack()
    except Exception:
        pass
    return image


def _valve_load_glove_image(cache_dir):
    """Original heise gloves use material 1_main + image 11_main.001 (not plain 11_main)."""
    import os
    for stem, iname in (
        ('11_main_001', '11_main.001'),
        ('11_main', '11_main'),
    ):
        img = _valve_load_cache_image(stem, cache_dir, image_name=iname)
        if img and (img.has_data or os.path.isfile(os.path.join(cache_dir, stem + '.png'))):
            return img, stem + '.png'
    return None, None


def _valve_near_hand(aw, arm, world_pt, radius=14.0):
    from mathutils import Vector
    p = Vector(world_pt)
    for side in ('l', 'r'):
        if 'hand_' + side in arm.data.bones:
            if (p - (aw @ arm.data.bones['hand_' + side].head_local)).length < radius:
                return True
    finger_prefix = ('thumb_', 'index_', 'middle_', 'ring_', 'pinky_')
    for bone in arm.data.bones:
        if bone.name.startswith(finger_prefix):
            if (p - (aw @ bone.head_local)).length < 12.0:
                return True
    return False


def _valve_principled_albedo_material(name, image, roughness=0.75, alpha_clip=False):
    import bpy
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    if alpha_clip:
        mat.blend_method = 'CLIP'
        mat.shadow_method = 'CLIP'
        mat.alpha_threshold = 0.5
    else:
        mat.blend_method = 'OPAQUE'
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Roughness'].default_value = roughness
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.interpolation = 'Cubic'
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    nt.links.new(tex.outputs[0], bsdf.inputs['Base Color'])
    if alpha_clip and len(tex.outputs) > 1 and 'Alpha' in bsdf.inputs:
        nt.links.new(tex.outputs[1], bsdf.inputs['Alpha'])
    return mat


def valve_remap_missing_dev_albedo(mesh, arm, face_slot, body_slot, glove_slot=None):
    """missing_dev_normal / 1_main have no albedo — Valve leaves skin shells on these slots."""
    import bpy, json
    raw = mesh.get('valve_face_polygon_indices')
    face_pids = set(json.loads(raw) if isinstance(raw, str) else (raw or []))
    mw, aw = mesh.matrix_world, arm.matrix_world
    head_w = None
    if 'head' in arm.data.bones:
        head_w = aw @ arm.data.bones['head'].head_local
    torso = [aw @ arm.data.bones[n].head_local
             for n in ('spine_01', 'spine_02', 'spine_03', 'pelvis', 'neck_01')
             if n in arm.data.bones]
    arm_skin_prefix = ('upperarm_', 'lowerarm_', 'clavicle_')
    g_slot = glove_slot if glove_slot is not None else body_slot
    to_face = to_skin = to_glove = 0
    for i, poly in enumerate(mesh.data.polygons):
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name not in ('missing_dev_normal', '1_main'):
            continue
        c = mw @ poly.center
        if i in face_pids or (head_w and (c - head_w).length < 13.5):
            poly.material_index = face_slot
            to_face += 1
            continue
        if _valve_near_hand(aw, arm, c):
            poly.material_index = g_slot
            to_glove += 1
            continue
        near = any((c - p).length < 20.0 for p in torso)
        if not near:
            for bn in arm.data.bones:
                if bn.name.startswith(arm_skin_prefix):
                    if (c - (aw @ bn.head_local)).length < 18.0:
                        near = True
                        break
        if near and _valve_above_waist(aw, arm, c):
            poly.material_index = body_slot
            to_skin += 1
    mesh.data.update()
    return {'missing_dev_to_face': to_face, 'missing_dev_to_skin': to_skin, 'missing_dev_to_glove': to_glove}


def valve_fix_hand_glove_slots(mesh, arm, glove_idx):
    """Hands must stay on 1_main / glove albedo — not body skin."""
    import bpy
    mw, aw = mesh.matrix_world, arm.matrix_world
    fixed = 0
    for poly in mesh.data.polygons:
        mat = mesh.material_slots[poly.material_index].material
        if not mat:
            continue
        c = mw @ poly.center
        if not _valve_near_hand(aw, arm, c):
            continue
        if poly.material_index == glove_idx:
            continue
        if mat.name in ('body', 'missing_dev_normal', '11_main', '1_main', 'Face'):
            poly.material_index = glove_idx
            fixed += 1
    mesh.data.update()
    return fixed


def valve_prepare_albedos_for_blend_save(mesh):
    """Unpack + filepath relink so reopening .blend loads pixels (packed blobs often break on save)."""
    import bpy, os
    cache = mesh.get('valve_texture_cache')

    def relink(img):
        if not img:
            return
        if img.packed_file:
            try:
                img.unpack(method='REMOVE')
            except Exception:
                pass
        path = bpy.path.abspath(img.filepath) if img.filepath else ''
        if (not img.has_data) and cache:
            stem = img.name.replace('.', '_')
            for cand in (stem, img.name.split('.')[0], '11_main_001' if '11_main' in img.name else stem):
                alt = os.path.join(cache, cand + '.png')
                if os.path.isfile(alt):
                    img.filepath = alt
                    path = alt
                    break
        if path and os.path.isfile(path):
            try:
                img.reload()
            except Exception:
                pass

    for slot in mesh.material_slots:
        mat = slot.material
        if not mat or not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                relink(node.image)
    return {'status': 'ok'}


def valve_pack_albedo_images(mesh, names=('Face', '11_main', '1_main', 'body')):
    import bpy, os
    packed = []
    cache = mesh.get('valve_texture_cache')
    want = {n.lower() for n in names}
    for slot in mesh.material_slots:
        mat = slot.material
        if not mat or mat.name.lower() not in want:
            continue
        if not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type != 'TEX_IMAGE' or not node.image:
                continue
            img = node.image
            if not img.has_data and cache:
                stem = img.name.split('.')[0]
                path = os.path.join(cache, stem + '.png')
                if os.path.isfile(path):
                    img.filepath = path
                    try:
                        img.reload()
                    except Exception:
                        pass
            if img.packed_file and not img.has_data and img.filepath:
                try:
                    img.unpack(method='REMOVE')
                    img.reload()
                except Exception:
                    pass
            if img.has_data and img.packed_file is None:
                try:
                    img.pack()
                    packed.append(img.name)
                except Exception:
                    pass
    return {'packed': packed}


def restore_valve_viewport_albedos(mesh, arm):
    face_r = restore_face_material(mesh, arm)
    skin_r = restore_valve_skin_albedo(mesh, arm)
    cloth_r = restore_valve_cloth_material_polygons(mesh)
    cache = mesh.get('valve_texture_cache')
    fbx = mesh.get('valve_fbx_path') or ''
    relink = valve_relink_object_textures(
        [mesh], cache_dir=cache if cache else None, fbx_path=fbx or None)
    pack_r = valve_pack_albedo_images(mesh)
    return {'face': face_r, 'skin': skin_r, 'cloth': cloth_r, 'relink': relink, 'pack': pack_r}


def restore_face_material(mesh, arm=None):
    """Re-bind Face.smd polygons to a Principled + Face albedo after slot consolidation."""
    import bpy, json
    raw = mesh.get('valve_face_polygon_indices')
    if not raw:
        return {'status': 'skipped', 'reason': 'no face polygon tags'}
    pids = json.loads(raw) if isinstance(raw, str) else list(raw)
    import os
    cache = mesh.get('valve_texture_cache')
    if not cache or not os.path.isdir(cache):
        return {'status': 'skipped', 'reason': 'no texture cache on mesh', 'cache': cache}
    image = _valve_load_cache_image('Face', cache)
    if image is None:
        return {'status': 'skipped', 'reason': 'Face.png not in cache', 'cache': cache}
    mat = _valve_principled_albedo_material('Face', image, roughness=0.65, alpha_clip=False)
    slot_idx = None
    for i, slot in enumerate(mesh.material_slots):
        if slot.material and slot.material.name == 'Face':
            slot.material = mat
            slot_idx = i
            break
    if slot_idx is None:
        mesh.data.materials.append(mat)
        slot_idx = len(mesh.material_slots) - 1
    assigned = 0
    for pid in pids:
        if pid < len(mesh.data.polygons):
            mesh.data.polygons[pid].material_index = slot_idx
            assigned += 1
    mesh.data.update()
    return {
        'status': 'success',
        'polygons': assigned,
        'slot': slot_idx,
        'has_data': bool(image.has_data),
        'packed': image.packed_file is not None,
    }


def _interp_ref_face_weights(ref_mesh, face_idx, loc, W_src):
    import numpy as np
    V = ref_mesh.data.vertices
    face = ref_mesh.data.polygons[face_idx]
    vs = list(face.vertices)
    a = np.array(V[vs[0]].co)
    b = np.array(V[vs[1]].co)
    c = np.array(V[vs[2]].co)
    p = np.array(loc)
    v0 = b - a
    v1 = c - a
    v2 = p - a
    d00 = v0.dot(v0)
    d01 = v0.dot(v1)
    d11 = v1.dot(v1)
    d20 = v2.dot(v0)
    d21 = v2.dot(v1)
    denom = d00 * d11 - d01 * d01
    if abs(denom) < 1e-12:
        return W_src[vs[0], :]
    w1 = (d11 * d20 - d01 * d21) / denom
    w2 = (d00 * d21 - d01 * d20) / denom
    w0 = 1.0 - w1 - w2
    return w0 * W_src[vs[0], :] + w1 * W_src[vs[1], :] + w2 * W_src[vs[2], :]


VALVE_HEIGHT_SKIRT_MATERIALS = frozenset({
    'Costume', 'GLEIPNIR_II_Base_Color', 'xpx2',
})
VALVE_CLOTH_WEIGHT_MATERIALS = VALVE_HEIGHT_SKIRT_MATERIALS | {'1_main'}


def _valve_is_glove_vert(mesh, arm, vi):
    """True only for palm/finger neighbourhoods — not skirt 1_main beside the hip."""
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    mw, aw = mesh.matrix_world, arm.matrix_world
    c = mw @ mesh.data.vertices[vi].co
    for b in arm.data.bones:
        if b.name in ('hand_l', 'hand_r') or b.name.startswith(
                ('thumb_', 'index_', 'middle_', 'ring_', 'pinky_')):
            if (c - (aw @ b.head_local)).length < 9.0:
                return True
    limb_w = sum(
        g.weight for g in mesh.data.vertices[vi].groups
        if vgn[g.group] in ('hand_l', 'hand_r')
        or vgn[g.group].startswith(('thumb_', 'index_', 'middle_', 'ring_', 'pinky_')))
    return limb_w > 0.52


def _valve_is_1main_cuff_vert(mesh, arm, vi):
    """Outermost 1_main sleeve (~|x| 40+) — not side skirt pleats at the waist (|x| 26–34)."""
    if _valve_is_glove_vert(mesh, arm, vi):
        return False
    mw, aw = mesh.matrix_world, arm.matrix_world
    c = mw @ mesh.data.vertices[vi].co
    if 'spine_03' not in arm.data.bones:
        return False
    s3z = (aw @ arm.data.bones['spine_03'].head_local).z
    if abs(c.x) < 36.0:
        return False
    if c.z < s3z + 4.0 or c.z > s3z + 16.0:
        return False
    return True


def _valve_is_uniform_skirt_vert(mesh, arm, vi):
    """1_main on skirt pleats — exclude sleeves, gloves, upper torso panels."""
    if _valve_is_glove_vert(mesh, arm, vi):
        return False
    mw, aw = mesh.matrix_world, arm.matrix_world
    c = mw @ mesh.data.vertices[vi].co
    if 'spine_03' in arm.data.bones:
        s3 = (aw @ arm.data.bones['spine_03'].head_local).z
        if c.z > s3 + 14.0:
            return False
    for bn in arm.data.bones:
        if bn.name.startswith(('upperarm_', 'lowerarm_', 'clavicle_')):
            if (c - (aw @ bn.head_local)).length < 17.0:
                return False
    return True


def _valve_height_skirt_vert_indices(mesh):
    verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if mat and mat.name in VALVE_HEIGHT_SKIRT_MATERIALS:
            verts.update(poly.vertices)
    return verts


def _valve_waist_down_skirt_vert_indices(mesh, arm):
    """Skirt hem/waist on Costume/GLEIPNIR/xpx2 — upper bodice may use clavicle/arm from shoulder repair."""
    if arm is None or 'spine_03' not in arm.data.bones:
        return _valve_height_skirt_vert_indices(mesh)
    mw, aw = mesh.matrix_world, arm.matrix_world
    cutoff = (aw @ arm.data.bones['spine_03'].head_local).z + 4.0
    verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name not in VALVE_HEIGHT_SKIRT_MATERIALS:
            continue
        for vi in poly.vertices:
            if (mw @ mesh.data.vertices[vi].co).z <= cutoff:
                verts.add(vi)
    return verts


def _valve_1main_skirt_vert_indices(mesh, arm):
    verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if mat and mat.name == '1_main':
            for vi in poly.vertices:
                if _valve_is_uniform_skirt_vert(mesh, arm, vi):
                    verts.add(vi)
    return verts


def _valve_cloth_skirt_vert_indices(mesh, arm):
    return _valve_height_skirt_vert_indices(mesh) | _valve_1main_skirt_vert_indices(mesh, arm)


def _valve_near_arm_chain(arm, world_pt, radius=22.0):
    from mathutils import Vector
    aw = arm.matrix_world
    p = Vector(world_pt)
    arm_prefix = (
        'upperarm_', 'lowerarm_', 'clavicle_', 'hand_', 'thumb_', 'index_',
        'middle_', 'ring_', 'pinky_', 'elbow_', 'upperarm_twist_', 'lowerarm_twist_',
        'clavicule', 'shoulder_',
    )
    for bone in arm.data.bones:
        if bone.name.startswith(arm_prefix):
            if (p - (aw @ bone.head_local)).length < radius:
                return True
    return False


def _valve_arm_surface_bone_names(arm):
    names = set()
    for b in arm.data.bones:
        n = b.name
        if n.startswith((
                'upperarm_', 'lowerarm_', 'clavicle_', 'hand_', 'thumb_', 'index_',
                'middle_', 'ring_', 'pinky_', 'elbow_', 'upperarm_twist_', 'lowerarm_twist_',
        )) or n.startswith('clavicule'):
            names.add(n)
    return names


def _valve_side_from_world_x(x):
    """Heise on Sifu: +X body frame = clavicle_l / upperarm_l."""
    return 'l' if x > 0.0 else 'r'


def _valve_arm_chain_fallback_weights(arm, world_co):
    """When PSK BVH has no arm surface under a lateral sleeve vertex."""
    from mathutils import Vector

    co = Vector(world_co)
    side = _valve_side_from_world_x(co.x)
    aw = arm.matrix_world
    chain_tpl = (
        f'clavicle_{side}', f'upperarm_{side}', f'upperarm_twist_01_{side}',
        f'lowerarm_{side}', f'lowerarm_twist_01_{side}', f'hand_{side}',
    )
    bones = [b for b in chain_tpl if b in arm.data.bones]
    if not bones:
        return {}
    scores = []
    for bn in bones:
        d = (co - (aw @ arm.data.bones[bn].head_local)).length + 2.0
        scores.append((bn, 1.0 / (d * d)))
    total = sum(s for _, s in scores) or 1.0
    out = {bn: s / total for bn, s in scores}
    if 'spine_03' in arm.data.bones and co.z > (aw @ arm.data.bones['spine_03'].head_local).z:
        out['spine_03'] = 0.12
        norm = sum(out.values())
        out = {k: v / norm for k, v in out.items()}
    return out


def _valve_apply_vertex_weights(mesh, vi, weight_map):
    if not weight_map:
        return False
    for g in list(mesh.data.vertices[vi].groups):
        mesh.vertex_groups[g.group].remove([vi])
    norm = float(sum(weight_map.values())) or 1.0
    for name, weight in weight_map.items():
        if weight < 1e-5:
            continue
        vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
        vg.add([vi], weight / norm, 'REPLACE')
    return True


def valve_fix_1main_arm_spine_bleed(mesh, ref_mesh, arm):
    """1_main sleeves: cloth_patch spine weights on shoulders — restore PSK arm skinning."""
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    mw = mesh.matrix_world
    allow = _valve_arm_surface_bone_names(arm) | {'spine_03', 'neck_01', 'neck_02'}
    torso_dom = {'pelvis', 'spine_01', 'spine_02', 'spine_03', 'head', 'neck_01', 'neck_02'}
    thigh_dom = {'thigh_l', 'thigh_r', 'thigh_twist_01_l', 'thigh_twist_01_r'}
    patch_set = set()
    for poly in mesh.data.polygons:
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name != '1_main':
            continue
        for vi in poly.vertices:
            c = mw @ mesh.data.vertices[vi].co
            near_arm = _valve_near_arm_chain(arm, c)
            cuff = _valve_is_1main_cuff_vert(mesh, arm, vi)
            if not near_arm and not cuff:
                continue
            best, bw = None, 0.0
            for g in mesh.data.vertices[vi].groups:
                if g.weight > bw:
                    bw = g.weight
                    best = vgn.get(g.group)
            if not mesh.data.vertices[vi].groups or best is None:
                patch_set.add(vi)
                continue
            if best in torso_dom or (best and best.startswith('spine_')):
                patch_set.add(vi)
                continue
            if cuff and best in thigh_dom:
                patch_set.add(vi)
    patch_ids = sorted(patch_set)
    if not patch_ids:
        return {'status': 'skipped', 'patched_verts': 0}
    r = _copy_ref_surface_weights(mesh, ref_mesh, patch_ids, allowed_bones=allow)
    fallback = 0
    for vi in patch_ids:
        best, bw = None, 0.0
        for g in mesh.data.vertices[vi].groups:
            if g.weight > bw:
                bw = g.weight
                best = vgn.get(g.group)
        bad = (
            not mesh.data.vertices[vi].groups
            or best is None
            or best in torso_dom
            or (best and best.startswith('spine_'))
            or best in thigh_dom
        )
        if not bad:
            continue
        acc = _valve_arm_chain_fallback_weights(arm, mw @ mesh.data.vertices[vi].co)
        if _valve_apply_vertex_weights(mesh, vi, acc):
            fallback += 1
    r['arm_fallback_verts'] = fallback
    return {'status': 'success', **r}


def _valve_cloth_skirt_protect_indices(mesh, arm):
    """Waist-down skirt + 1_main pleats: keep height weights; upper bodice gets shoulder repair."""
    protected = set(_valve_waist_down_skirt_vert_indices(mesh, arm))
    for vi in _valve_1main_skirt_vert_indices(mesh, arm):
        if not _valve_is_1main_cuff_vert(mesh, arm, vi):
            protected.add(vi)
    return protected


def valve_fix_1main_skirt_arm_bleed(mesh, arm):
    """After sleeve repair, put side 1_main pleats back on pelvis/spine/thigh height weights."""
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    arm_bad = _valve_arm_surface_bone_names(arm)

    def dominant(vi):
        best, bw = None, 0.0
        for g in mesh.data.vertices[vi].groups:
            if g.weight > bw:
                bw = g.weight
                best = vgn.get(g.group)
        return best

    fixed = 0
    for vi in _valve_1main_skirt_vert_indices(mesh, arm):
        if _valve_is_1main_cuff_vert(mesh, arm, vi):
            continue
        dom = dominant(vi)
        if dom is None or dom not in arm_bad:
            continue
        final = _skirt_height_weight_fallback(mesh, arm, vi)
        if not final:
            continue
        for g in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[g.group].remove([vi])
        for name, weight in final.items():
            vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            vg.add([vi], weight, 'REPLACE')
        fixed += 1
    return {'status': 'success', 'fixed_verts': fixed}


VALVE_SKIRT_WEIGHT_BONES = frozenset({
    'pelvis', 'spine_01', 'spine_02', 'spine_03',
    'thigh_l', 'thigh_r', 'thigh_twist_01_l', 'thigh_twist_01_r',
})


def _skirt_height_weight_fallback(mesh, arm, vi):
    """Waist/hem weights from pelvis→spine chain (+ thighs low) — Valve Breast bones have no Sifu twin."""
    from collections import defaultdict

    mw, aw = mesh.matrix_world, arm.matrix_world
    co = mw @ mesh.data.vertices[vi].co
    z, x = co.z, co.x
    chain = [k for k in ('pelvis', 'spine_01', 'spine_02', 'spine_03') if k in arm.data.bones]
    if not chain:
        return {}
    zs = [(aw @ arm.data.bones[k].head_local).z for k in chain]
    w = defaultdict(float)
    if z <= zs[0]:
        w[chain[0]] = 1.0
    elif z >= zs[-1]:
        t = min(1.0, (z - zs[-1]) / 16.0)
        w[chain[-1]] = max(0.25, 1.0 - t * 0.7)
        for side, frac in (('l', 0.5), ('r', 0.5)):
            tb = f'thigh_{side}'
            if tb in arm.data.bones:
                w[tb] = t * 0.35 * frac
    else:
        for i in range(len(zs) - 1):
            if zs[i] <= z <= zs[i + 1]:
                t = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
                w[chain[i]] = 1.0 - t
                w[chain[i + 1]] = t
                break
    # 裙摆高于胸骨时仍给一点骨盆，否则踢腿/扭胯裙子不跟
    if len(zs) >= 3 and z >= zs[1]:
        span = max(zs[-1] - zs[1] + 10.0, 1e-6)
        pinch = 0.28 * max(0.0, 1.0 - (z - zs[1]) / span)
        if pinch > 1e-4:
            w['pelvis'] += pinch
    total = sum(w.values()) or 1.0
    return {k: v / total for k, v in w.items()}


def _copy_ref_surface_weights(mesh, ref_mesh, vert_indices, allowed_bones=None, arm=None):
    """Nearest-point on PSK body -> Sifu vertex groups (keeps pelvis/spine skirt blend)."""
    import bpy
    import numpy as np
    from mathutils.bvhtree import BVHTree
    from collections import defaultdict

    vert_indices = [vi for vi in vert_indices if 0 <= vi < len(mesh.data.vertices)]
    if not vert_indices:
        return {'patched_verts': 0, 'candidates': 0}

    deps = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(ref_mesh, deps)
    src_groups = [vg.name for vg in ref_mesh.vertex_groups]
    W_src = np.zeros((len(ref_mesh.data.vertices), len(src_groups)), dtype=np.float32)
    for rv in ref_mesh.data.vertices:
        for g in rv.groups:
            W_src[rv.index, g.group] = g.weight
    t2s = ref_mesh.matrix_world.inverted() @ mesh.matrix_world
    col = {name: i for i, name in enumerate(src_groups)}
    allow = set(allowed_bones) if allowed_bones else None
    patched = 0
    for vi in vert_indices:
        loc, _n, face_idx, _dist = tree.find_nearest(t2s @ mesh.data.vertices[vi].co)
        final = defaultdict(float)
        if loc is not None:
            wrow = _interp_ref_face_weights(ref_mesh, face_idx, loc, W_src)
            for name, gi in col.items():
                if allow and name not in allow:
                    continue
                w = float(wrow[gi])
                if w > 1e-5:
                    final[name] += w
        if sum(final.values()) < 1e-4 and arm is not None:
            final = defaultdict(float, _skirt_height_weight_fallback(mesh, arm, vi))
        if not final:
            continue
        for g in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[g.group].remove([vi])
        norm = float(sum(final.values())) or 1.0
        for name, weight in final.items():
            vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            vg.add([vi], weight / norm, 'REPLACE')
        patched += 1
    return {'patched_verts': patched, 'candidates': len(vert_indices)}


def valve_fix_cloth_limb_bleed(mesh, arm):
    """1_main / Costume with hand|foot|head dominant but not on the actual glove — skirt chain."""
    from collections import defaultdict

    vgn = {g.index: g.name for g in mesh.vertex_groups}

    def dominant(vi):
        best, bw = None, 0.0
        for g in mesh.data.vertices[vi].groups:
            if g.weight > bw:
                bw = g.weight
                best = vgn[g.group]
        return best

    bad_prefix = ('hand_', 'foot_', 'calf_', 'thumb_', 'index_', 'middle_', 'ring_', 'pinky_')
    fixed = 0
    for vi in _valve_cloth_skirt_vert_indices(mesh, arm):
        if _valve_is_glove_vert(mesh, arm, vi):
            continue
        dom = dominant(vi)
        if dom is None:
            continue
        if dom != 'head' and not dom.startswith(bad_prefix):
            continue
        final = _skirt_height_weight_fallback(mesh, arm, vi)
        if not final:
            continue
        for g in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[g.group].remove([vi])
        for name, weight in final.items():
            vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            vg.add([vi], weight, 'REPLACE')
        fixed += 1
    return {'status': 'success', 'fixed_verts': fixed}


def valve_patch_cloth_weights_from_ref(mesh, ref_mesh, arm=None, material_names=None, waist_down_only=False):
    """Skirt uses Valve Breast/Spine4 — remap alone sticks on spine_03; assign pelvis/spine/thigh by height."""
    import bpy
    from collections import defaultdict

    if arm is None:
        arm = bpy.data.objects.get(ARM_NAME)
    if arm is None:
        return {'status': 'skipped', 'reason': 'no armature'}
    if waist_down_only:
        verts = _valve_waist_down_skirt_vert_indices(mesh, arm)
    else:
        verts = _valve_height_skirt_vert_indices(mesh)
    if not verts:
        return {'status': 'skipped', 'reason': 'no skirt verts'}
    patched = 0
    for vi in verts:
        final = defaultdict(float, _skirt_height_weight_fallback(mesh, arm, vi))
        if not final:
            continue
        for g in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[g.group].remove([vi])
        for name, weight in final.items():
            if weight < 1e-5:
                continue
            vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            vg.add([vi], weight, 'REPLACE')
        patched += 1
    return {
        'status': 'success',
        'patched_verts': patched,
        'candidates': len(verts),
        'materials': sorted(VALVE_HEIGHT_SKIRT_MATERIALS),
        'method': 'skirt_height',
        'waist_down_only': bool(waist_down_only),
    }


def valve_patch_weights_from_ref(mesh, ref_mesh, hair):
    """Fix valve remap fallbacks (hand/head/pelvis on skirt & face) via PSK surface weights."""
    import bpy
    import json
    import numpy as np
    from mathutils.bvhtree import BVHTree

    hair = set(hair or ())
    vgn = {g.index: g.name for g in mesh.vertex_groups}

    def dominant(vi):
        best, bw = None, 0.0
        for g in mesh.data.vertices[vi].groups:
            if g.weight > bw:
                bw = g.weight
                best = vgn.get(g.group)
        return best

    face_verts = set()
    raw = mesh.get('valve_face_polygon_indices')
    if raw:
        for pid in json.loads(raw) if isinstance(raw, str) else raw:
            if pid < len(mesh.data.polygons):
                face_verts.update(mesh.data.polygons[pid].vertices)

    patch_ids = []
    allowed_face = {'head', 'jaw', 'eye_l', 'eye_r', 'neck_01', 'neck_02'}
    limb_ok_prefix = ('thumb_', 'index_', 'middle_', 'ring_', 'pinky_', 'calf_', 'thigh_', 'foot_', 'ball_')
    for v in mesh.data.vertices:
        vi = v.index
        if vi in hair:
            continue
        dom = dominant(vi)
        if vi in face_verts:
            if dom not in allowed_face:
                patch_ids.append(vi)
            continue
        if dom is None:
            patch_ids.append(vi)
            continue
        if dom.startswith(limb_ok_prefix):
            continue
        if dom.startswith(('hand_',)) and not dom.startswith('hand_ik'):
            patch_ids.append(vi)
            continue
        if dom == 'head' and vi not in hair:
            patch_ids.append(vi)
            continue
        names = {vgn[g.group] for g in v.groups if g.weight > 0.08}
        if names & {'hand_l', 'hand_r', 'head'} and not any(
                n.startswith(('calf_', 'thigh_', 'foot_', 'ball_')) for n in names):
            if not any(n.startswith(limb_ok_prefix) for n in names):
                patch_ids.append(vi)

    if not patch_ids:
        return {'patched_verts': 0}
    r = _copy_ref_surface_weights(mesh, ref_mesh, patch_ids)
    return {'patched_verts': r['patched_verts'], 'candidates': r['candidates']}


def valve_repair_face_weights(mesh, arm):
    """Clamp facial weights only on tagged Face polygons — not an 11cm head sphere (eats shoulders)."""
    import bpy
    import json

    raw = mesh.get('valve_face_polygon_indices')
    face_verts = set()
    if raw:
        for pid in json.loads(raw) if isinstance(raw, str) else raw:
            if pid < len(mesh.data.polygons):
                face_verts.update(mesh.data.polygons[pid].vertices)
    if not face_verts:
        import sifu_pose
        return sifu_pose.repair_face_weights(mesh, arm, radius=6.0)

    allowed = {'head', 'jaw', 'eye_l', 'eye_r'} | {
        b.name for b in arm.data.bones['head'].children_recursive}
    if 'neck_01' in arm.data.bones:
        allowed.add('neck_01')
    gname = {g.index: g.name for g in mesh.vertex_groups}
    head_vg = mesh.vertex_groups.get('head') or mesh.vertex_groups.new(name='head')
    fixed = 0
    mw = mesh.matrix_world
    head_c = mw @ arm.data.bones['head'].head_local
    for vi in face_verts:
        if vi >= len(mesh.data.vertices):
            continue
        if (mw @ mesh.data.vertices[vi].co - head_c).length > 8.5:
            continue
        v = mesh.data.vertices[vi]
        bad = [(g.weight, g.group) for g in v.groups
               if g.weight > 1e-4 and gname[g.group] not in allowed]
        if not bad:
            continue
        bad_total = sum(w for w, _ in bad)
        for _, gi in bad:
            mesh.vertex_groups[gi].remove([vi])
        head_vg.add([vi], bad_total, 'ADD')
        fixed += 1
    return {
        'face_clamped_verts': fixed,
        'face_tag_verts': len(face_verts),
        'method': 'valve_face_polygons',
    }


def valve_repair_shoulders(mesh, ref_mesh, arm, hair):
    """Re-skin shoulder/collar verts that face_repair or head fallbacks pulled onto head/pelvis."""
    import bpy
    import json
    import numpy as np
    from mathutils.bvhtree import BVHTree

    hair = set(hair or ())
    skirt_protect = _valve_cloth_skirt_protect_indices(mesh, arm)
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    mw = mesh.matrix_world
    face_verts = set()
    raw = mesh.get('valve_face_polygon_indices')
    if raw:
        for pid in json.loads(raw) if isinstance(raw, str) else raw:
            if pid < len(mesh.data.polygons):
                face_verts.update(mesh.data.polygons[pid].vertices)
    head_w = mw @ arm.data.bones['head'].head_local

    def dominant(vi):
        best, bw = None, 0.0
        for g in mesh.data.vertices[vi].groups:
            if g.weight > bw:
                bw = g.weight
                best = vgn.get(g.group)
        return best

    bad_dom = {'head', 'pelvis', 'spine_01', 'jaw', 'neck_01'}
    shoulder_vi = set()
    for v in mesh.data.vertices:
        vi = v.index
        if vi in hair or vi in face_verts:
            continue
        if vi in skirt_protect:
            continue
        if dominant(vi) != 'head':
            continue
        co = mw @ v.co
        if (co - head_w).length < 30.0 and co.z < head_w.z + 10.0:
            shoulder_vi.add(vi)
    for side in ('l', 'r'):
        clav = mw @ arm.data.bones['clavicle_' + side].head_local
        upper = mw @ arm.data.bones['upperarm_' + side].head_local
        axis = upper - clav
        length = axis.length or 1.0
        axis /= length
        for v in mesh.data.vertices:
            vi = v.index
            if vi in hair:
                continue
            if vi in skirt_protect:
                continue
            co = mw @ v.co
            rel = co - clav
            t = rel.dot(axis)
            hand_w = mw @ arm.data.bones['hand_' + side].head_local
            if (co - hand_w).length < 14.0:
                continue
            if t < -2.0 or t > length + 2.5:
                continue
            perp = (rel - axis * t).length
            if perp > 12.0:
                continue
            dom = dominant(vi)
            if dom is None or dom in bad_dom or (dom and dom.startswith('spine_') and 'twist' not in dom):
                shoulder_vi.add(vi)

    if not shoulder_vi:
        return {'shoulder_patched': 0}

    deps = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(ref_mesh, deps)
    src_groups = [vg.name for vg in ref_mesh.vertex_groups]
    W_src = np.zeros((len(ref_mesh.data.vertices), len(src_groups)), dtype=np.float32)
    for rv in ref_mesh.data.vertices:
        for g in rv.groups:
            W_src[rv.index, g.group] = g.weight
    t2s = ref_mesh.matrix_world.inverted() @ mesh.matrix_world
    col = {name: i for i, name in enumerate(src_groups)}
    allow = _valve_arm_surface_bone_names(arm) | {
        'neck_01', 'neck_02', 'spine_01', 'spine_02', 'spine_03', 'pelvis',
    }
    for b in arm.data.bones:
        n = b.name
        if n.startswith(('clavicule', 'pec_jiggle', 'neck', 'shoulder_')):
            allow.add(n)
    patched = 0
    for vi in shoulder_vi:
        loc, _n, face_idx, _dist = tree.find_nearest(t2s @ mesh.data.vertices[vi].co)
        if loc is None:
            continue
        wrow = _interp_ref_face_weights(ref_mesh, face_idx, loc, W_src)
        acc = {}
        for name, gi in col.items():
            if name not in allow:
                continue
            if name == 'head' and vi not in face_verts:
                continue
            w = float(wrow[gi])
            if w > 1e-5:
                acc[name] = acc.get(name, 0.0) + w
        for g in list(mesh.data.vertices[vi].groups):
            mesh.vertex_groups[g.group].remove([vi])
        if not acc:
            side = 'l' if (mw @ mesh.data.vertices[vi].co).x > 0.0 else 'r'
            fallbacks = [f'clavicle_{side}', f'upperarm_{side}', 'neck_01', 'spine_03']
            present = [b for b in fallbacks if b in arm.data.bones]
            if not present:
                continue
            w = 1.0 / len(present)
            for bn in present:
                vg = mesh.vertex_groups.get(bn) or mesh.vertex_groups.new(name=bn)
                vg.add([vi], w, 'REPLACE')
            patched += 1
            continue
        norm = sum(acc.values()) or 1.0
        for name, weight in acc.items():
            vg = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            vg.add([vi], weight / norm, 'REPLACE')
        patched += 1
    return {'shoulder_patched': patched, 'candidates': len(shoulder_vi)}


def _valve_hair_vert_indices(mesh):
    verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if not mat:
            continue
        low = mat.name.lower()
        if 'hair' in low or low == 'neko_hair':
            verts.update(poly.vertices)
    return verts


def valve_strip_head_outside_face(mesh, arm):
    """Drop mistaken head-dominant weights off torso/shoulders (not Face/Hair tags)."""
    import json

    raw = mesh.get('valve_face_polygon_indices')
    face_verts = set()
    if raw:
        for pid in json.loads(raw) if isinstance(raw, str) else raw:
            if pid < len(mesh.data.polygons):
                face_verts.update(mesh.data.polygons[pid].vertices)
    hair_verts = _valve_hair_vert_indices(mesh)
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    head_g = mesh.vertex_groups.get('head')
    neck_g = mesh.vertex_groups.get('neck_01')
    mw = mesh.matrix_world
    aw = arm.matrix_world
    head_c = mw @ arm.data.bones['head'].head_local
    stripped = 0
    for v in mesh.data.vertices:
        vi = v.index
        if vi in hair_verts or head_g is None:
            continue
        co = mw @ v.co
        if vi in face_verts and (co - head_c).length <= 8.5:
            continue
        head_w = 0.0
        for g in v.groups:
            if vgn.get(g.group) == 'head':
                head_w += g.weight
        if head_w < 0.12:
            continue
        head_g.remove([vi])
        shoulder_band = False
        if 'spine_03' in arm.data.bones:
            s3z = (aw @ arm.data.bones['spine_03'].head_local).z
            shoulder_band = (s3z + 1.0) <= co.z <= (s3z + 16.0) and abs(co.x) >= 7.0
        if shoulder_band:
            side = _valve_side_from_world_x(co.x)
            shares = []
            for bn in (f'clavicle_{side}', f'upperarm_{side}', 'neck_01', 'spine_03'):
                if bn in arm.data.bones:
                    shares.append(bn)
            if shares:
                part = head_w / len(shares)
                for bn in shares:
                    vg = mesh.vertex_groups.get(bn) or mesh.vertex_groups.new(name=bn)
                    vg.add([vi], part, 'ADD')
            elif neck_g is not None:
                neck_g.add([vi], head_w, 'ADD')
        elif neck_g is not None:
            neck_g.add([vi], head_w, 'ADD')
        total = sum(g.weight for g in mesh.data.vertices[vi].groups) or 1.0
        if abs(total - 1.0) > 1e-3:
            for g in mesh.data.vertices[vi].groups:
                mesh.vertex_groups[g.group].add([vi], g.weight / total, 'REPLACE')
        stripped += 1
    return {
        'stripped_verts': stripped,
        'face_tag_verts': len(face_verts),
        'hair_tag_verts': len(hair_verts),
    }


def valve_fixup_palm_weights(mesh, arm):
    """Move erroneous forearm weights on the palm to hand_* without wiping finger chains."""
    import bpy
    mw = mesh.matrix_world
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    fixed = 0

    def _bad_arm_weight(bone_name, side):
        if 'twist' in bone_name or 'fan' in bone_name:
            return False
        if bone_name.startswith(('lowerarm_', 'upperarm_')) and bone_name.endswith('_' + side):
            return True
        return bone_name in ('clavicle_' + side,)

    for side in ('l', 'r'):
        hand_bone = 'hand_' + side
        if hand_bone not in arm.data.bones or hand_bone not in mesh.vertex_groups:
            continue
        hand_g = mesh.vertex_groups[hand_bone]
        center = mw @ arm.data.bones[hand_bone].head_local
        for v in mesh.data.vertices:
            if (mw @ v.co - center).length > 12.0:
                continue
            moved = 0.0
            for g in list(v.groups):
                name = vgn[g.group]
                if _bad_arm_weight(name, side):
                    moved += g.weight
                    mesh.vertex_groups[g.group].remove([v.index])
            if moved < 1e-4:
                continue
            hand_g.add([v.index], moved, 'ADD')
            total = sum(g.weight for g in v.groups) or 1.0
            if abs(total - 1.0) > 1e-3:
                for g in v.groups:
                    mesh.vertex_groups[g.group].add([v.index], g.weight / total, 'REPLACE')
            fixed += 1
    return {'palm_fixup_verts': fixed}


def valve_clamp_face_shell_weights(mesh):
    """Face shells must not keep clavicle or spine weights — attacks pull the cheeks in."""
    allowed = {'head', 'jaw', 'eye_l', 'eye_r'}
    vgn = {g.index: g.name for g in mesh.vertex_groups}
    face_verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if mat and mat.name.split('.')[0] in ('Face', 'Face_transparent'):
            face_verts.update(poly.vertices)
    head = mesh.vertex_groups.get('head') or mesh.vertex_groups.new(name='head')
    fixed = 0
    for vi in face_verts:
        vert = mesh.data.vertices[vi]
        bad = [(g.group, g.weight) for g in vert.groups
               if g.weight > 1e-6 and vgn.get(g.group) not in allowed]
        if not bad:
            continue
        moved = sum(w for _, w in bad)
        for gi, _w in bad:
            mesh.vertex_groups[gi].remove([vi])
        head.add([vi], moved, 'ADD')
        total = sum(g.weight for g in mesh.data.vertices[vi].groups) or 1.0
        if abs(total - 1.0) > 1e-3:
            for g in list(mesh.data.vertices[vi].groups):
                mesh.vertex_groups[g.group].add([vi], g.weight / total, 'REPLACE')
        fixed += 1
    return {'status': 'success', 'face_shell_verts': len(face_verts), 'stripped': fixed}


def _valve_slot_index(mesh, material_name, create_mat=None):
    import bpy
    for i, slot in enumerate(mesh.material_slots):
        if slot.material and slot.material.name == material_name:
            if create_mat is not None:
                slot.material = create_mat
            return i
    if create_mat is not None:
        mesh.data.materials.append(create_mat)
        return len(mesh.material_slots) - 1
    return None


def valve_promote_head_skin_to_face(mesh, arm, face_idx, body_idx):
    """Neck/cheek shells still tagged body should use Face.png + alpha clip."""
    import bpy
    if 'head' not in arm.data.bones:
        return 0
    mw, aw = mesh.matrix_world, arm.matrix_world
    head_w = aw @ arm.data.bones['head'].head_local
    moved = 0
    for poly in mesh.data.polygons:
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name not in ('body', '11_main', '1_main'):
            continue
        if (mw @ poly.center - head_w).length > 12.0:
            continue
        poly.material_index = face_idx
        moved += 1
    mesh.data.update()
    return moved


def valve_promote_torso_skin_to_body(mesh, arm, body_idx, glove_idx):
    """11_main.png is dark gloves; exposed chest/neck uses body.png."""
    import bpy
    mw, aw = mesh.matrix_world, arm.matrix_world
    torso = [aw @ arm.data.bones[n].head_local
             for n in ('spine_01', 'spine_02', 'spine_03', 'pelvis', 'neck_01')
             if n in arm.data.bones]
    promoted = 0
    for poly in mesh.data.polygons:
        mat = mesh.material_slots[poly.material_index].material
        if not mat or mat.name != '11_main':
            continue
        c = mw @ poly.center
        near_hand = False
        for side in ('l', 'r'):
            bn = 'hand_' + side
            if bn in arm.data.bones and (c - (aw @ arm.data.bones[bn].head_local)).length < 14.0:
                near_hand = True
                break
        if near_hand:
            poly.material_index = glove_idx
            continue
        if not _valve_above_waist(aw, arm, c):
            continue
        if any((c - p).length < 22.0 for p in torso):
            poly.material_index = body_idx
            promoted += 1
    mesh.data.update()
    return promoted


def restore_valve_skin_albedo(mesh, arm):
    """body.png = skin; 11_main.png = gloves; missing_dev_normal -> Face/body."""
    import bpy, os
    cache = mesh.get('valve_texture_cache')
    if not cache or not os.path.isdir(cache):
        return {'status': 'skipped', 'reason': 'no texture cache'}
    body_path = os.path.join(cache, 'body.png')
    glove_path = os.path.join(cache, '11_main.png')
    if not os.path.isfile(body_path):
        return {'status': 'skipped', 'reason': 'body.png not in cache'}

    body_img = _valve_load_cache_image('body', cache)
    body_mat = _valve_principled_albedo_material('body', body_img, roughness=0.75)
    body_idx = _valve_slot_index(mesh, 'body', body_mat)
    if body_idx is None:
        mesh.data.materials.append(body_mat)
        body_idx = len(mesh.material_slots) - 1

    glove_idx = body_idx
    glove_img, glove_png_used = _valve_load_glove_image(cache)
    if glove_img:
        glove_mat = _valve_principled_albedo_material('1_main', glove_img, roughness=0.75)
        glove_idx = _valve_slot_index(mesh, '1_main', glove_mat)
        if glove_idx is None:
            glove_idx = _valve_slot_index(mesh, '11_main', glove_mat)
        if glove_idx is None:
            mesh.data.materials.append(glove_mat)
            glove_idx = len(mesh.material_slots) - 1

    face_idx = next(
        (i for i, sl in enumerate(mesh.material_slots) if sl.material and sl.material.name == 'Face'),
        0,
    )
    remap = valve_remap_missing_dev_albedo(mesh, arm, face_idx, body_idx, glove_idx)
    torso_promoted = valve_promote_torso_skin_to_body(mesh, arm, body_idx, glove_idx)
    head_to_face = valve_promote_head_skin_to_face(mesh, arm, face_idx, body_idx)
    hand_glove_fixed = valve_fix_hand_glove_slots(mesh, arm, glove_idx)
    return {
        'status': 'success',
        'body_slot': body_idx,
        'glove_slot': glove_idx,
        'body_png': body_path,
        'glove_png': glove_png_used or (glove_path if os.path.isfile(glove_path) else None),
        'torso_faces_to_body': torso_promoted,
        'head_faces_to_face': head_to_face,
        'hand_glove_faces_fixed': hand_glove_fixed,
        **remap,
    }


def prepare_valve_fbx(fbx_path, drop_objects=None, bone_only=False):
    """Import a ValveBiped multi-mesh FBX, drop parts, join, T-pose, delete source armature.

    bone_only: keep Valve mesh/materials; later only remap weights onto the Sifu PSK armature
    (no PSK shape fitting, no material rebuild / leg-debris / skin painting).
    """
    import bpy, traceback
    from mathutils import Vector
    import sifu_pose
    import importlib
    importlib.reload(sifu_pose)

    drop_objects = set(drop_objects or (
        'Tail', 'glasses', 'stocking_l_white', 'stocking_r_white',
        'pantyhose_b_p', 'pantyhose_w_p',
    ))

    try:
        if ARM_NAME not in bpy.data.objects:
            raise RuntimeError('先运行 stage1 导入目标 PSK，再导入 Valve FBX 源')

        before = {o.name for o in bpy.context.scene.objects}
        bpy.ops.import_scene.fbx(filepath=fbx_path)
        bpy.context.view_layer.update()
        imported = [o for o in bpy.context.scene.objects if o.name not in before]

        for obj in list(imported):
            if obj.name in drop_objects or obj.type == 'EMPTY':
                bpy.data.objects.remove(obj, do_unlink=True)
        bpy.context.view_layer.update()

        remaining = [o for o in bpy.context.scene.objects if o.name not in before and o.name != ARM_NAME]
        # import_psk 已把 unit_scale 设为 0.01，FBX 导入器会给骨架 object.scale≈100，
        # 不要再 ×100（否则 10000 倍）。
        unit_conversion = {'status': 'skipped', 'reason': 'FBX under PSK cm scene; no extra ×100'}

        arms = [o for o in remaining if o.type == 'ARMATURE']
        meshes = [o for o in remaining if o.type == 'MESH']
        if not arms or not meshes:
            raise RuntimeError('FBX 导入后缺骨架或网格: ' +
                               str([(o.name, o.type) for o in bpy.context.scene.objects]))
        pmx_arm = arms[0]

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        for mesh_obj in meshes:
            mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
        mesh = bpy.context.view_layer.objects.active
        mesh_name = 'valve_src_mesh'
        mesh.name = mesh_name
        mesh.data.name = mesh_name
        tex_report = pack_valve_fbx_images(fbx_path)
        cache_report = _cache_valve_textures(mesh, fbx_path)
        fbm_report = materialize_valve_fbm_from_scene(
            fbx_path, mesh.get('valve_texture_cache') or cache_report.get('dir'))
        mesh['valve_bone_only'] = bool(bone_only)
        face_poly_count = _capture_face_polygon_indices(mesh)
        cloth_poly_tags = _capture_valve_cloth_polygon_indices(mesh)

        def bw(name):
            b = pmx_arm.data.bones.get(name)
            return pmx_arm.matrix_world @ b.head_local if b else None

        head_bone = 'ValveBiped.Bip01_Head1'
        neck_bone = 'ValveBiped.Bip01_Neck1'
        head_w = bw(head_bone)
        neck_w = bw(neck_bone)
        if head_w is None or neck_w is None:
            raise RuntimeError('Valve FBX 缺少 Head1/Neck1，无法定位头颈')
        head_landmarks = {'head': list(head_w), 'neck': list(neck_w)}
        bb = [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]
        lo = [min(p[i] for p in bb) for i in range(3)]
        hi = [max(p[i] for p in bb) for i in range(3)]

        for pb in pmx_arm.pose.bones:
            for c in list(pb.constraints):
                pb.constraints.remove(c)

        bpy.ops.object.select_all(action='DESELECT')
        pmx_arm.select_set(True)
        bpy.context.view_layer.objects.active = pmx_arm
        bpy.ops.object.mode_set(mode='POSE')
        for side, names, sign in VALVE_ARM_CHAINS:
            for name in names:
                if name not in pmx_arm.pose.bones:
                    raise RuntimeError('Valve 骨架缺臂骨: ' + name)
        pmx_pose = sifu_pose.raise_chain(pmx_arm, list(VALVE_ARM_CHAINS))
        bpy.ops.object.mode_set(mode='OBJECT')
        sifu_pose.bake_mesh(mesh)

        body_landmarks = capture_valve_body_landmarks(pmx_arm)
        clavicle_landmarks = capture_valve_clavicle_landmarks(pmx_arm)
        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = pmx_arm
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.object.mode_set(mode='OBJECT')
        for m in list(mesh.modifiers):
            if m.type == 'ARMATURE':
                mesh.modifiers.remove(m)
        bpy.data.objects.remove(pmx_arm, do_unlink=True)

        result = {
            'status': 'success',
            'mesh': mesh_name,
            'dropped_objects': sorted(drop_objects),
            'texture_pack': tex_report,
            'texture_cache': cache_report,
            'texture_fbm': fbm_report,
            'bone_only': bool(bone_only),
            'face_polygon_tags': face_poly_count,
            'cloth_polygon_tags': cloth_poly_tags,
            'unit_conversion': unit_conversion,
            'pose_measurements': pmx_pose,
            'tail_landmarks': None,
            'body_landmarks': body_landmarks,
            'clavicle_landmarks': clavicle_landmarks,
            'head_landmarks': head_landmarks,
            'bbox_lo': lo,
            'bbox_hi': hi,
            'verts': len(mesh.data.vertices),
            'vgroups': len(mesh.vertex_groups),
            'weight_source': 'valve',
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}

    return result


def transfer_valve_vertex_weights(mesh, arm):
    """Remap Source/ValveBiped vertex groups onto the Sifu skeleton (no PSK surface代算)."""
    import bpy
    from collections import defaultdict

    target = {b.name for b in arm.data.bones}
    bone_map = {src: dst for src, dst in VALVE_TO_SIFU.items() if dst in target}
    for g in mesh.vertex_groups:
        if g.name in target:
            bone_map[g.name] = g.name
    vg_names = {g.index: g.name for g in mesh.vertex_groups}
    per_vtx = []
    for v in mesh.data.vertices:
        acc = defaultdict(float)
        for g in v.groups:
            src = vg_names[g.group]
            dst = bone_map.get(src)
            if not dst and any(k in src for k in ('_neko', 'Bangs', 'Hair', 'Side.', 'Aho')):
                dst = 'head' if 'head' in target else None
            if not dst and src.startswith('Breast'):
                if '.L' in src and 'pec_jiggle_l' in target:
                    dst = 'pec_jiggle_l'
                elif '.R' in src and 'pec_jiggle_r' in target:
                    dst = 'pec_jiggle_r'
                else:
                    dst = 'spine_03' if 'spine_03' in target else 'spine_02'
            if dst:
                acc[dst] += g.weight
        per_vtx.append(acc)

    for g in list(mesh.vertex_groups):
        mesh.vertex_groups.remove(g)
    for name in {dst for acc in per_vtx for dst in acc}:
        mesh.vertex_groups.new(name=name)

    miss_verts = 0
    for v in mesh.data.vertices:
        acc = per_vtx[v.index]
        if not acc:
            miss_verts += 1
            continue
        norm = sum(acc.values()) or 1.0
        for dst, w in acc.items():
            mesh.vertex_groups[dst].add([v.index], w / norm, 'REPLACE')

    mw = mesh.matrix_world

    def _fallback_bone(v):
        x = (mw @ v.co).x
        if x > 2.0 and 'hand_l' in mesh.vertex_groups:
            return 'hand_l'
        if x < -2.0 and 'hand_r' in mesh.vertex_groups:
            return 'hand_r'
        for bone in ('pelvis', 'spine_01', 'head'):
            if bone in mesh.vertex_groups:
                return bone
        return None

    for v in mesh.data.vertices:
        if not v.groups:
            bone = _fallback_bone(v)
            if bone:
                mesh.vertex_groups[bone].add([v.index], 1.0, 'REPLACE')

    finger_groups = sum(
        1 for g in mesh.vertex_groups
        if any(g.name.startswith(p) for p in ('thumb_', 'index_', 'middle_', 'ring_', 'pinky_')))
    return {
        'method': 'valve_remap',
        'mapped_bones': len(bone_map),
        'miss_verts': miss_verts,
        'finger_vertex_groups': finger_groups,
    }


def _posed_bone_world(arm, name):
    pb = arm.pose.bones[name]
    return arm.matrix_world @ pb.head, arm.matrix_world @ pb.tail


def _dist_to_segment(point, head, tail):
    ab = tail - head
    denom = ab.length_squared
    t = 0.0 if denom < 1e-8 else max(0.0, min(1.0, (point - head).dot(ab) / denom))
    return (point - (head + ab * t)).length, t


def _bone_pose_swing(arm, name, radius=15.0):
    """How far a point beside the bone moves under the current pose (cm)."""
    from mathutils import Vector
    pb = arm.pose.bones[name]
    bone = arm.data.bones[name]
    delta = (arm.matrix_world @ pb.matrix @ bone.matrix_local.inverted()
             @ arm.matrix_world.inverted())
    origin = arm.matrix_world @ pb.head
    sample = origin + Vector((radius, 0.0, 0.0))
    moved = delta @ sample
    head_moved = delta @ origin
    return ((moved - head_moved) - (sample - origin)).length


def _cloth_material_verts(mesh, names):
    verts = set()
    for poly in mesh.data.polygons:
        if poly.material_index >= len(mesh.material_slots):
            continue
        mat = mesh.material_slots[poly.material_index].material
        if not mat:
            continue
        if mat.name.split('.')[0] in names:
            verts.update(poly.vertices)
    return verts


def valve_rigidify_loose_cloth(mesh, arm):
    """Bind loose cloth to one bone before unpose.

    1_main skirt/sleeves were a blend of clavicle (unmoved) and arm bones
    (posed ~60°). Inverse skinning shears that blend into the rest-pose fan.
    A single bone keeps the posed shape rigid in that bone's space.
    """
    cloth = _cloth_material_verts(mesh, {'1_main'})
    if not cloth:
        return {'status': 'skipped', 'reason': 'no 1_main'}
    arm_names = ('upperarm_l', 'upperarm_r', 'lowerarm_l', 'lowerarm_r', 'hand_l', 'hand_r')
    stable_names = (
        'pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01',
        'clavicle_l', 'clavicle_r', 'thigh_l', 'thigh_r',
    )
    arm_names = tuple(n for n in arm_names if n in arm.pose.bones)
    stable_names = tuple(n for n in stable_names if n in arm.pose.bones)
    if not arm_names or not stable_names:
        return {'status': 'skipped', 'reason': 'missing bones'}

    swings = {n: _bone_pose_swing(arm, n) for n in arm_names + stable_names}
    segs = {n: _posed_bone_world(arm, n) for n in arm_names + stable_names}
    upper_z = min(_posed_bone_world(arm, n)[0].z for n in ('upperarm_l', 'upperarm_r') if n in segs)
    mw = mesh.matrix_world
    layer = mesh.data.vertex_layers_int.get('valve_cloth_kind')
    if layer is None:
        layer = mesh.data.vertex_layers_int.new(name='valve_cloth_kind')
    for item in layer.data:
        item.value = 0

    counts = {'sleeve': 0, 'skirt': 0, 'torso': 0}
    for vi in cloth:
        point = mw @ mesh.data.vertices[vi].co
        d_arm, arm_bone = 1e9, None
        for name in arm_names:
            dist, _t = _dist_to_segment(point, *segs[name])
            if dist < d_arm:
                d_arm, arm_bone = dist, name
        d_stable, stable_bone = 1e9, None
        for name in stable_names:
            dist, _t = _dist_to_segment(point, *segs[name])
            if dist < d_stable:
                d_stable, stable_bone = dist, name
        # Shoulder cap sits on the clavicle (unmoved) while the sleeve follows the
        # upper arm, so the cap stays stuck out in the T-pose. Outer cap tracks upperarm.
        d_joint, joint_side = 1e9, None
        for side in ('l', 'r'):
            name = f'upperarm_{side}'
            if name not in segs:
                continue
            dist = (point - segs[name][0]).length
            if dist < d_joint:
                d_joint, joint_side = dist, side
        joint = segs[f'upperarm_{joint_side}'][0] if joint_side else None
        outer_cap = (
            joint is not None and d_joint < 18.0 and point.z > upper_z - 18.0
            and abs(point.x) >= abs(joint.x) - 2.0)
        # Armpit edge left on the spine stays put while the sleeve lifts, and the
        # shared faces stretch into spikes. Keep that band on the upper arm.
        side_panel = False
        if joint_side:
            d_upper, _along = _dist_to_segment(point, *segs[f'upperarm_{joint_side}'])
            side_panel = d_upper < 12.0 and point.z > upper_z - 14.0 and abs(point.x) > 6.0
        # Below the shoulder line, only cloth that hugs the arm is a sleeve.
        # Flared skirt sits near the same height once the arms are out.
        low = point.z < upper_z - 16.0
        sleeve = outer_cap or side_panel or (not low and d_arm < 22.0 and d_arm + 4.0 < d_stable) or (
            low and d_arm < 11.0 and abs(point.x) > 14.0 and d_arm + 3.0 < d_stable)
        if outer_cap or side_panel:
            arm_bone = f'upperarm_{joint_side}'
        if sleeve and arm_bone:
            weights = {arm_bone: 1.0}
            kind = 1
            counts['sleeve'] += 1
        elif stable_bone:
            weights = {stable_bone: 1.0}
            kind = 2 if point.z < upper_z - 8.0 else 3
            counts['skirt' if kind == 2 else 'torso'] += 1
        else:
            continue
        _valve_apply_vertex_weights(mesh, vi, weights)
        layer.data[vi].value = kind
    return {'status': 'success', 'counts': counts, 'swings_cm': {k: round(v, 2) for k, v in swings.items()}}


def _sleeve_anim_weights(arm, point, side):
    """Elbow/wrist blend. Call only after unpose, while the pose is identity."""
    names = [f'upperarm_{side}', f'lowerarm_{side}', f'hand_{side}']
    if any(n not in arm.pose.bones for n in names):
        return {names[0]: 1.0} if names[0] in arm.pose.bones else {}
    pts = [_posed_bone_world(arm, n)[0] for n in names]
    pts.append(_posed_bone_world(arm, names[-1])[1])
    best = None
    for i in range(len(pts) - 1):
        dist, t = _dist_to_segment(point, pts[i], pts[i + 1])
        if best is None or dist < best[0]:
            best = (dist, i, t)
    _dist, i, t = best
    upper, lower, hand = names
    # Blend only near the elbow and wrist. A clavicle share shears the sleeve
    # cap when the arm lifts, because the clavicle stays put.
    if i == 0:
        elbow = max(0.0, (t - 0.55) / 0.45)
        weights = {upper: 1.0 - 0.45 * elbow, lower: 0.45 * elbow}
    elif i == 1:
        upper_w = 0.45 * (1.0 - t)
        hand_w = 0.2 * t
        weights = {upper: upper_w, lower: 1.0 - upper_w - hand_w, hand: hand_w}
    else:
        weights = {lower: 0.8, hand: 0.2}
    return {k: v for k, v in weights.items() if v > 1e-5}


def _skirt_anim_weights(arm, point):
    """Pelvis plus a little spine/thigh so the hem can follow. Pose must be identity."""
    pelvis_h, _t = _posed_bone_world(arm, 'pelvis')
    weights = {'pelvis': 1.0}
    if 'spine_01' in arm.pose.bones:
        spine_z = _posed_bone_world(arm, 'spine_01')[0].z
        if point.z > pelvis_h.z and spine_z > pelvis_h.z:
            t = min(1.0, (point.z - pelvis_h.z) / (spine_z - pelvis_h.z))
            weights['spine_01'] = 0.4 * t
    if point.z < pelvis_h.z + 6.0 and abs(point.x) > 5.0:
        side = 'l' if point.x > 0.0 else 'r'
        thigh = f'thigh_{side}'
        if thigh in arm.pose.bones:
            drop = min(1.0, max(0.0, (pelvis_h.z + 6.0 - point.z) / 24.0))
            lateral = min(1.0, max(0.0, (abs(point.x) - 5.0) / 16.0))
            weights[thigh] = 0.45 * drop * lateral
    return weights


def valve_restore_cloth_anim_weights(mesh, arm):
    """After unpose (identity pose), put bend blends back. Identity skinning does not move verts."""
    layer = mesh.data.vertex_layers_int.get('valve_cloth_kind')
    if layer is None:
        return {'status': 'skipped', 'reason': 'no cloth kind layer'}
    mw = mesh.matrix_world
    sleeve = skirt = 0
    for v in mesh.data.vertices:
        kind = layer.data[v.index].value
        if kind == 1:
            point = mw @ v.co
            side = 'l' if point.x >= 0.0 else 'r'
            if _valve_apply_vertex_weights(mesh, v.index, _sleeve_anim_weights(arm, point, side)):
                sleeve += 1
        elif kind == 2:
            point = mw @ v.co
            if _valve_apply_vertex_weights(mesh, v.index, _skirt_anim_weights(arm, point)):
                skirt += 1
    seam = _blend_cloth_arm_seam(mesh, layer)
    return {'status': 'success', 'sleeve_anim': sleeve, 'skirt_anim': skirt, 'seam': seam}


def _blend_cloth_arm_seam(mesh, layer):
    """Soften the hard cut between the shirt and the sleeve so raised arms don't spike."""
    from collections import defaultdict

    neighbors = defaultdict(set)
    for edge in mesh.data.edges:
        a, b = edge.vertices
        neighbors[a].add(b)
        neighbors[b].add(a)
    mw = mesh.matrix_world

    def kind_of(vi):
        return layer.data[vi].value

    def rings(seed, other, steps):
        current = {
            vi for vi, nbrs in neighbors.items()
            if kind_of(vi) == seed and any(kind_of(n) == other for n in nbrs)
        }
        found = []
        seen = set()
        for _step in range(steps):
            ring = current - seen
            if not ring:
                break
            found.append(ring)
            seen |= ring
            nxt = set()
            for vi in ring:
                for n in neighbors[vi]:
                    if kind_of(n) == seed and n not in seen:
                        nxt.add(n)
            current = nxt
        return found

    vgn = {g.index: g.name for g in mesh.vertex_groups}

    def mix(vi, extra, frac):
        cur = {}
        for g in mesh.data.vertices[vi].groups:
            name = vgn.get(g.group)
            if name and g.weight > 0:
                cur[name] = cur.get(name, 0.0) + g.weight
        if not cur:
            return
        out = {k: v * (1.0 - frac) for k, v in cur.items()}
        out[extra] = out.get(extra, 0.0) + frac
        _valve_apply_vertex_weights(mesh, vi, out)

    mixed = 0
    for frac, ring in zip((0.4, 0.22, 0.1), rings(3, 1, 3)):
        for vi in ring:
            side = 'l' if (mw @ mesh.data.vertices[vi].co).x >= 0.0 else 'r'
            mix(vi, f'upperarm_{side}', frac)
            mixed += 1
    if any(g.name == 'spine_03' for g in mesh.vertex_groups):
        for frac, ring in zip((0.28, 0.12), rings(1, 3, 2)):
            for vi in ring:
                mix(vi, 'spine_03', frac)
                mixed += 1
    return mixed


def transfer_weights(pmx_info, export_dir):
    import bpy, traceback
    import numpy as np
    from mathutils import Vector, Matrix
    from mathutils.bvhtree import BVHTree
    from collections import defaultdict
    import sifu_pose, sifu_tail, importlib
    importlib.reload(sifu_pose)
    importlib.reload(sifu_tail)

    try:
        ref_mesh = bpy.data.objects[REF_MESH_NAME]
        mesh = bpy.data.objects[pmx_info['mesh']]
        arm = bpy.data.objects[ARM_NAME]

        os.makedirs(export_dir, exist_ok=True)
        import shutil
        src_cache = mesh.get('valve_texture_cache')
        if src_cache and os.path.isdir(src_cache):
            dst_cache = os.path.join(export_dir, 'valve_tex_cache')
            shutil.copytree(src_cache, dst_cache, dirs_exist_ok=True)
            mesh['valve_texture_cache'] = dst_cache
        # ===== 1) 保持 MMD 世界尺寸，PSK 网格和骨架一起适配 =====
        alignment = sifu_pose.align_psk_height_to_mmd(arm, ref_mesh, mesh)
        s = alignment['scale']
        dx, dy, dz = alignment['offset']
        bpy.ops.object.select_all(action='DESELECT')
        mesh.select_set(True)
        bpy.context.view_layer.objects.active = mesh
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        # MMD is the shape reference: fit PSK joint locations, never widen MMD shoulders.
        pmx_landmarks = pmx_info['pose_measurements']
        targets = {side.lower(): values['points']
                   for side,values in pmx_landmarks.items()}
        use_valve = pmx_info.get('weight_source') == 'valve' or any(
            g.name.startswith('ValveBiped') for g in mesh.vertex_groups)
        bone_only = bool(mesh.get('valve_bone_only')) and use_valve
        body = pmx_info.get('body_landmarks') or {}
        clavicle_landmarks = pmx_info.get('clavicle_landmarks') or {}
        if bone_only:
            fit_report = sifu_pose.fit_psk_to_mmd(arm, ref_mesh, targets)
            head_fit = sifu_pose.fit_psk_head_to_mmd(arm, ref_mesh, pmx_info['head_landmarks'])
            clavicle_fit = fit_valve_clavicles(arm, ref_mesh, clavicle_landmarks)
            leg_fit = {'status': 'skipped', 'reason': 'bone_only'}
            face_fit = {'status': 'skipped', 'reason': 'bone_only'}
        else:
            fit_report = sifu_pose.fit_psk_to_mmd(arm, ref_mesh, targets)
            head_fit = sifu_pose.fit_psk_head_to_mmd(arm, ref_mesh, pmx_info['head_landmarks'])
            clavicle_fit = fit_valve_clavicles(arm, ref_mesh, clavicle_landmarks)
            leg_fit = (sifu_pose.fit_psk_legs_to_mmd(arm, ref_mesh, body['legs'])
                       if body.get('legs') else {'status': 'skipped', 'reason': 'no leg landmarks'})
            face_fit = (sifu_pose.fit_psk_face_to_mmd(arm, ref_mesh, body['face'], mmd_mesh=mesh)
                        if body.get('face') else {'status': 'skipped', 'reason': 'no face landmarks'})
        if use_valve:
            semantics = capture_pskx_semantics(mesh)
            tail_ids = set()
            _src_weights, hair_verts = semantics
            weight_report = transfer_valve_vertex_weights(mesh, arm)
            weight_report['valve_patch'] = valve_patch_weights_from_ref(mesh, ref_mesh, hair_verts)
            if bone_only:
                weight_report['semantic_weights'] = {'status': 'skipped', 'reason': 'bone_only'}
            else:
                weight_report['semantic_weights'] = sifu_pose.restore_semantic_weights(
                    mesh, arm, semantics, {}, [])
            weight_report['cloth_patch'] = valve_patch_cloth_weights_from_ref(mesh, ref_mesh, arm)
            weight_report['limb_bleed'] = valve_fix_cloth_limb_bleed(mesh, arm)
            weight_report['arm_spine_bleed'] = valve_fix_1main_arm_spine_bleed(mesh, ref_mesh, arm)
            weight_report['skirt_arm_bleed'] = valve_fix_1main_skirt_arm_bleed(mesh, arm)
        else:
            semantics = sifu_pose.capture_mmd_semantics(mesh)
            tail_ids = sifu_tail.capture_tail_semantics(mesh)
            weight_report = transfer_surface_weights(mesh, ref_mesh, arm, semantics)
        # 尾巴: 建链 + 按弧长重绑(在逆蒙皮前做, unpose 才能把尾顶点解到静止姿态)
        tail_report = sifu_tail.fix_tail(mesh, arm, pmx_info.get('tail_landmarks'), tail_ids)
        if use_valve:
            face_repair = valve_repair_face_weights(mesh, arm)
        else:
            face_repair = sifu_pose.repair_face_weights(mesh, arm, radius=12.0)
        shoulder_repair = (
            valve_repair_shoulders(mesh, ref_mesh, arm, hair_verts)
            if use_valve else {'status': 'skipped'})
        head_strip = valve_strip_head_outside_face(mesh, arm) if use_valve else {'status': 'skipped'}
        skirt_finalize = (
            valve_patch_cloth_weights_from_ref(mesh, ref_mesh, arm, waist_down_only=True)
            if use_valve else {'status': 'skipped'})
        if use_valve and isinstance(skirt_finalize, dict):
            skirt_finalize = {**skirt_finalize, 'stage': 'post_shoulder_waist_only'}
        shoulder_repair_after_skirt = (
            valve_repair_shoulders(mesh, ref_mesh, arm, hair_verts)
            if use_valve else {'status': 'skipped'})
        head_strip_after_skirt = (
            valve_strip_head_outside_face(mesh, arm)
            if use_valve else {'status': 'skipped'})

        fbx_path = mesh.get('valve_fbx_path', '')
        cache = mesh.get('valve_texture_cache', '')
        if use_valve and bone_only and fbx_path and cache:
            fbm_mat = materialize_valve_fbm_from_scene(fbx_path, cache)
            tex_hydrate = {'status': 'bone_only', 'fbm': fbm_mat}
        elif use_valve:
            tex_hydrate = valve_hydrate_textures(mesh, fbx_path)
        else:
            tex_hydrate = {'status': 'skipped'}
        if use_valve and not bone_only:
            for image in bpy.data.images:
                if image.source == 'FILE' and image.filepath:
                    path = bpy.path.abspath(image.filepath)
                    if not os.path.isfile(path):
                        if not image.has_data:
                            stem = image.name.split('.')[0]
                            cached = os.path.join(cache, stem + '.png') if cache else ''
                            if not (cached and os.path.isfile(cached)):
                                image.filepath = ''
                            continue
                        image.filepath = ''
                if image.has_data and image.packed_file is None:
                    try:
                        if image.filepath and not os.path.isfile(bpy.path.abspath(image.filepath)):
                            image.filepath = ''
                        image.pack()
                    except Exception:
                        pass
        cloth_rigid = (
            valve_rigidify_loose_cloth(mesh, arm) if use_valve else {'status': 'skipped'})
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(export_dir, 'aligned_T_pose.blend'))
        inverse_error = sifu_pose.unpose_mesh(mesh, arm)
        cloth_anim = (
            valve_restore_cloth_anim_weights(mesh, arm) if use_valve else {'status': 'skipped'})
        face_shell = (
            valve_clamp_face_shell_weights(mesh) if use_valve else {'status': 'skipped'})

        # ===== 3) 删参考网格,重命名,绑定骨架 =====
        bpy.data.objects.remove(ref_mesh, do_unlink=True)
        mesh.name = MESH_NAME
        mesh.data.name = MESH_NAME
        mesh.parent = arm
        mesh.matrix_parent_inverse = arm.matrix_world.inverted()
        am = mesh.modifiers.new('Armature', 'ARMATURE')
        am.object = arm
        am.use_vertex_groups = True
        am.use_bone_envelopes = False

        fbx_path = mesh.get('valve_fbx_path', '') or fbx_path
        leg_debris = (
            strip_valve_leg_debris(mesh) if use_valve and not bone_only
            else {'status': 'skipped', 'reason': 'bone_only' if bone_only else 'not valve'})
        if use_valve and not bone_only:
            _capture_valve_polygon_material_map(mesh)
        palm_fixup = valve_fixup_palm_weights(mesh, arm) if use_valve else {'status': 'skipped'}
        if use_valve:
            overlay = {'status': 'skipped', 'reason': 'valve uses original FBX materials'}
            if bone_only:
                materialize_valve_fbm_from_scene(fbx_path, cache)
                materials_report = valve_relink_object_textures(
                    [mesh], cache_dir=cache if cache else None, fbx_path=fbx_path or None)
                face_material = {'status': 'skipped', 'reason': 'bone_only original materials'}
                hand_material = viewport_albedo = materials_report
            else:
                materials_report = valve_preserve_original_textures(mesh, fbx_path)
                restore_valve_polygon_material_map(mesh)
                face_material = {'status': 'skipped', 'reason': 'original per-polygon materials'}
                hand_material = materials_report
                viewport_albedo = materials_report
        else:
            overlay = rebuild_materials(mesh)
            viewport_albedo = {'status': 'skipped'}
            face_material = {'status': 'skipped'}
            hand_material = {'status': 'skipped'}

        bpy.data.orphans_purge(do_recursive=True)

        result = {
            'status': 'success',
            'scale': round(s, 4),
            'scaled_model': 'PSK',
            'height_alignment': alignment,
            'offset': [round(dx, 2), round(dy, 2), round(dz, 2)],
            'psk_tposed': True,
            'inverse_skin_error': inverse_error,
            'psk_fit': fit_report,
            'head_fit': head_fit,
            'clavicle_fit': clavicle_fit,
            'leg_fit': leg_fit,
            'face_fit': face_fit,
            **weight_report,
            **tail_report,
            'face_repair': face_repair,
            'shoulder_repair': shoulder_repair,
            'head_strip': head_strip,
            'skirt_finalize': skirt_finalize,
            'cloth_rigid': cloth_rigid,
            'cloth_anim': cloth_anim,
            'shoulder_repair_after_skirt': shoulder_repair_after_skirt,
            'head_strip_after_skirt': head_strip_after_skirt,
            'palm_fixup': palm_fixup,
            'hand_material': hand_material,
            'viewport_albedo': viewport_albedo if use_valve else {'status': 'skipped'},
            'texture_hydrate': tex_hydrate,
            'face_material': face_material,
            'material_overlay': overlay,
            'leg_debris': leg_debris,
            'bone_only': bone_only,
            'materials': [sl.material.name for sl in mesh.material_slots],
            'material_slots_used': len({p.material_index for p in mesh.data.polygons}),
            'objects': [o.name + ':' + o.type for o in bpy.context.scene.objects],
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}

    return result


def verify_and_export(export_dir):
    import bpy, traceback, math, os
    import numpy as np

    try:
        mesh = bpy.data.objects[MESH_NAME]
        arm = bpy.data.objects[ARM_NAME]

        def snap():
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            me = mesh.evaluated_get(dg)
            n = len(mesh.data.vertices)
            arr = np.empty(n * 3, dtype=np.float64)
            me.data.vertices.foreach_get('co', arr)
            return arr.reshape(-1, 3)

        import sifu_pose, sifu_tail, importlib
        importlib.reload(sifu_pose)
        importlib.reload(sifu_tail)
        hair_audit = sifu_pose.audit_hair(mesh, arm)
        tail_audit = sifu_tail.audit_tail(mesh, arm)

        # 1) 骨盆旋转全量位移
        base = snap()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        pb = arm.pose.bones['pelvis']
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (math.radians(25), 0, 0)
        disp_pelvis = float(np.abs(snap() - base).max())
        pb.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()

        # 2) 手臂旋转,只看手臂区域顶点(动态找存在的臂部组)
        probe_bone = next((n for n in ('upperarm_l', 'lowerarm_twist_01_l', 'elbow_fan_l', 'hand_l')
                           if n in mesh.vertex_groups), None)
        disp_arm = -1.0
        pb2 = None
        if probe_bone:
            gid = mesh.vertex_groups[probe_bone].index
            arm_vids = [v.index for v in mesh.data.vertices
                        if any(g.group == gid and g.weight > 0.3 for g in v.groups)][:400]
            base_arm = snap()[arm_vids]
            bone_rot = next(n for n in ('upperarm_l', 'lowerarm_l') if n in arm.pose.bones)
            pb2 = arm.pose.bones[bone_rot]
            pb2.rotation_mode = 'XYZ'
            pb2.rotation_euler = (0, 0, math.radians(40))
            bpy.context.view_layer.update()
            moved_arm = snap()[arm_vids]
            disp_arm = float(np.abs(moved_arm - base_arm).max()) if arm_vids else -1.0
            pb2.rotation_euler = (0, 0, 0)
            bpy.context.view_layer.update()
        bpy.ops.object.mode_set(mode='OBJECT')

        motion_threshold = 0.01 / bpy.context.scene.unit_settings.scale_length
        if disp_pelvis <= motion_threshold:
            raise RuntimeError(
                'Skin deformation verification failed (pelvis disp=%.6f, threshold=%.6f)'
                % (disp_pelvis, motion_threshold))
        if disp_arm >= 0 and disp_arm <= motion_threshold:
            raise RuntimeError(
                'Skin deformation verification failed (arm disp=%.6f, threshold=%.6f)'
                % (disp_arm, motion_threshold))

        # 2.5) 实际骨骼驱动双臂到水平,渲染验证
        bpy.ops.object.mode_set(mode='POSE')
        import sifu_pose
        sifu_pose.raise_chain(arm, [(s, ['upperarm_'+s, 'lowerarm_'+s, 'hand_'+s], sign) for s,sign in [('l',1),('r',-1)]])
        bpy.context.view_layer.update()
        cam_data = bpy.data.cameras.new('pv_cam')
        cam = bpy.data.objects.new('pv_cam', cam_data)
        bpy.context.scene.collection.objects.link(cam)
        coords = snap()
        low, high = coords.min(axis=0), coords.max(axis=0)
        center = (low + high) / 2
        span = float(max(high - low))
        cam.location = (float(center[0]), float(low[1] - span * 3), float(center[2]))
        cam.rotation_euler = (math.pi/2, 0, 0)
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = span * 1.2
        cam_data.clip_start = span * 0.001
        cam_data.clip_end = span * 10
        bpy.context.scene.camera = cam
        sd = bpy.data.lights.new('pv_sun', 'SUN')
        sd.energy = 3.0
        sun = bpy.data.objects.new('pv_sun', sd)
        bpy.context.scene.collection.objects.link(sun)
        sun.rotation_euler = (0.6, 0.2, 0.4)
        world = bpy.data.worlds.get('World') or bpy.data.worlds.new('World')
        bpy.context.scene.world = world
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
        bg.inputs[0].default_value = (0.35, 0.35, 0.38, 1)
        bg.inputs[1].default_value = 1.0
        sc = bpy.context.scene
        sc.render.engine = 'BLENDER_EEVEE'
        sc.render.resolution_x = 1100
        sc.render.resolution_y = 1100
        sc.render.filepath = export_dir + r'\proof_raise.png'
        bpy.ops.render.render(write_still=True)
        bpy.ops.wm.save_as_mainfile(filepath=export_dir + '/final_T_pose.blend')
        for pb in arm.pose.bones:
            pb.matrix_basis.identity()
        bpy.context.view_layer.update()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.objects.remove(sun, do_unlink=True)

        # 3) 渲染预览
        os.makedirs(export_dir, exist_ok=True)
        cam_data = bpy.data.cameras.new('pv_cam')
        cam = bpy.data.objects.new('pv_cam', cam_data)
        bpy.context.scene.collection.objects.link(cam)
        coords = snap()
        low, high = coords.min(axis=0), coords.max(axis=0)
        center = (low + high) / 2
        span = float(max(high - low))
        cam.location = (float(center[0]), float(low[1] - span * 3), float(center[2]))
        cam.rotation_euler = (math.pi/2, 0, 0)
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = span * 1.2
        cam_data.clip_start = span * 0.001
        cam_data.clip_end = span * 10
        bpy.context.scene.camera = cam
        sd = bpy.data.lights.new('pv_sun', 'SUN')
        sd.energy = 3.0
        sun = bpy.data.objects.new('pv_sun', sd)
        bpy.context.scene.collection.objects.link(sun)
        sun.rotation_euler = (0.6, 0.2, 0.4)
        world = bpy.data.worlds.get('World') or bpy.data.worlds.new('World')
        bpy.context.scene.world = world
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
        bg.inputs[0].default_value = (0.35, 0.35, 0.38, 1)
        bg.inputs[1].default_value = 1.0
        sc = bpy.context.scene
        sc.render.engine = 'BLENDER_EEVEE'
        sc.render.resolution_x = 1100
        sc.render.resolution_y = 1100
        front_png = export_dir + r'\preview_front.png'
        sc.render.filepath = front_png
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.objects.remove(sun, do_unlink=True)

        if mesh.get('valve_texture_cache'):
            fbxp = mesh.get('valve_fbx_path') or ''
            cache = mesh.get('valve_texture_cache')
            if mesh.get('valve_bone_only'):
                materialize_valve_fbm_from_scene(fbxp, cache)
                valve_relink_object_textures([mesh], cache_dir=cache, fbx_path=fbxp or None)
            else:
                valve_preserve_original_textures(mesh, fbxp)
                restore_valve_polygon_material_map(mesh)
                valve_prepare_albedos_for_blend_save(mesh)
        bpy.ops.wm.save_as_mainfile(filepath=export_dir + '/final_rest.blend')

        # 4) 导出 FBX，场景单位 0.01 保持 UE 厘米尺寸
        import shutil
        for leftover in (os.path.join(export_dir, 'SK_W_MainChar_01.fbm'),
                         os.path.join(export_dir, 'tex_ascii')):
            if os.path.isdir(leftover):
                shutil.rmtree(leftover)
        name_map = sanitize_export_names(mesh, export_dir)
        out_path = export_dir + r'\SK_W_MainChar_01.fbx'
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        mesh.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.fbx(
            filepath=out_path, use_selection=True,
            object_types={'ARMATURE', 'MESH'},
            use_mesh_modifiers=True, mesh_smooth_type='FACE',
            add_leaf_bones=False, bake_anim=False,
            path_mode='COPY', embed_textures=False,
            apply_unit_scale=True, global_scale=1.0,
        )

        result = {
            'status': 'success',
            'hair_audit': hair_audit,
            'tail_audit': tail_audit,
            'disp_pelvis': round(disp_pelvis, 3),
            'disp_arm': round(disp_arm, 3),
            'preview': front_png,
            'fbx': out_path,
            'fbx_kb': round(os.path.getsize(out_path) / 1024),
            'export_names': name_map,
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}

    return result


def transfer_surface_weights(mesh, ref_mesh, arm, semantics, arm_map=None, prefix_rules=None):
    """Transfer nearest-surface weights, then restore MMD semantic regions.

    arm_map/prefix_rules stay None for the MMD flow (Japanese bone labels).
    The PSKX flow passes an identity map so same-named game bones keep the
    source's own skinning instead of the surface approximation.
    """
    import bpy
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from collections import defaultdict
    import sifu_pose
    # ===== 2) 权重搬运(重心插值) =====
    # 先记录每个顶点的主导 MMD 骨骼标签(删组前,对应关系准确)
    ARM_MAP = {
        '腕.L': 'upperarm_twist_01_l', '腕捩.L': 'upperarm_twist_02_l', '腕捩1.L': 'upperarm_twist_03_l',
        'ひじ.L': 'lowerarm_twist_01_l', '手捩.L': 'lowerarm_twist_02_l', '手捩1.L': 'lowerarm_twist_03_l',
        '手首.L': 'hand_l', 'ダミー.L': 'hand_l',
        '親指０.L': 'thumb_01_l', '親指1.L': 'thumb_01_l', '親指１.L': 'thumb_01_l',
        '親指１.L': 'thumb_02_l', '親指2.L': 'thumb_02_l', '親指２.L': 'thumb_02_l',
        '親指3.L': 'thumb_03_l', '親指３.L': 'thumb_03_l',
        '人指１.L': 'index_01_l', '人指1.L': 'index_01_l', '人指2.L': 'index_02_l', '人指２.L': 'index_02_l',
        '人指3.L': 'index_03_l', '人指３.L': 'index_03_l',
        '中指１.L': 'middle_01_l', '中指1.L': 'middle_01_l', '中指2.L': 'middle_02_l', '中指２.L': 'middle_02_l',
        '中指3.L': 'middle_03_l', '中指３.L': 'middle_03_l',
        '薬指１.L': 'ring_01_l', '薬指1.L': 'ring_01_l', '薬指2.L': 'ring_02_l', '薬指２.L': 'ring_02_l',
        '薬指3.L': 'ring_03_l', '薬指３.L': 'ring_03_l',
        '小指１.L': 'pinky_01_l', '小指1.L': 'pinky_01_l', '小指2.L': 'pinky_02_l', '小指２.L': 'pinky_02_l',
        '小指3.L': 'pinky_03_l', '小指３.L': 'pinky_03_l',
        '腕.R': 'upperarm_twist_01_r', '腕捩.R': 'upperarm_twist_02_r', '腕捩1.R': 'upperarm_twist_03_r',
        'ひじ.R': 'lowerarm_twist_01_r', '手捩.R': 'lowerarm_twist_02_r', '手捩1.R': 'lowerarm_twist_03_r',
        '手首.R': 'hand_r', 'ダミー.R': 'hand_r',
        '親指０.R': 'thumb_01_r', '親指1.R': 'thumb_01_r', '親指１.R': 'thumb_01_r',
        '親指１.R': 'thumb_02_r', '親指2.R': 'thumb_02_r', '親指２.R': 'thumb_02_r',
        '親指3.R': 'thumb_03_r', '親指３.R': 'thumb_03_r',
        '人指１.R': 'index_01_r', '人指1.R': 'index_01_r', '人指2.R': 'index_02_r', '人指２.R': 'index_02_r',
        '人指3.R': 'index_03_r', '人指３.R': 'index_03_r',
        '中指１.R': 'middle_01_r', '中指1.R': 'middle_01_r', '中指2.R': 'middle_02_r', '中指２.R': 'middle_02_r',
        '中指3.R': 'middle_03_r', '中指３.R': 'middle_03_r',
        '薬指１.R': 'ring_01_r', '薬指1.R': 'ring_01_r', '薬指2.R': 'ring_02_r', '薬指２.R': 'ring_02_r',
        '薬指3.R': 'ring_03_r', '薬指３.R': 'ring_03_r',
        '小指１.R': 'pinky_01_r', '小指1.R': 'pinky_01_r', '小指2.R': 'pinky_02_r', '小指２.R': 'pinky_02_r',
        '小指3.R': 'pinky_03_r', '小指３.R': 'pinky_03_r',
        '肩C.L': 'upperarm_twist_01_l', '肩C.R': 'upperarm_twist_01_r',
        '肩P.L': 'clavicle_l', '肩P.R': 'clavicle_r',
        '手先.L': 'hand_l', '手先.R': 'hand_r',
        '親指先.L': 'thumb_03_l', '人差指先.L': 'index_03_l', '中指先.L': 'middle_03_l',
        '薬指先.L': 'ring_03_l', '小指先.L': 'pinky_03_l',
        '親指先.R': 'thumb_03_r', '人差指先.R': 'index_03_r', '中指先.R': 'middle_03_r',
        '薬指先.R': 'ring_03_r', '小指先.R': 'pinky_03_r',
    }
    # 袖子/护腕布料链按前缀归到手臂链(cloth_L_cuff_* 等不在表里的走这里)
    ARM_PREFIX_RULES = [
        ('cloth_L_UpperArm', 'upperarm_twist_01_l'), ('cloth_R_UpperArm', 'upperarm_twist_01_r'),
        ('cloth_L_sleeve', 'upperarm_twist_02_l'), ('cloth_R_sleeve', 'upperarm_twist_02_r'),
        ('cloth_L_cuff', 'lowerarm_twist_01_l'), ('cloth_R_cuff', 'lowerarm_twist_01_r'),
    ]
    arm_bone_set = set(b.name for b in arm.data.bones)
    if arm_map is None:
        arm_map = {k: v for k, v in ARM_MAP.items() if v in arm_bone_set}
    else:
        arm_map = {k: v for k, v in arm_map.items() if v in arm_bone_set}
    if prefix_rules is None:
        prefix_rules = ARM_PREFIX_RULES
    vg_labels = mesh.vertex_groups
    dom_label = [None] * len(mesh.data.vertices)
    labeled = 0
    sample_labels = []
    SKIP_LABELS = ('mmd_edge_scale', 'mmd_base_scale', 'mmd_root_scale')
    vi = 0
    for v in mesh.data.vertices:
        best_g, best_w = None, 0.0
        for g in v.groups:
            gname = vg_labels[g.group].name
            if gname in SKIP_LABELS:
                continue
            if g.weight > best_w:
                best_w = g.weight
                best_g = g.group
        if best_g is not None and best_w >= 0.35:
            dom_label[vi] = vg_labels[best_g].name
            labeled += 1
            if len(sample_labels) < 8:
                sample_labels.append(dom_label[vi])
        vi += 1

    deps = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(ref_mesh, deps)
    src_groups = [vg.name for vg in ref_mesh.vertex_groups]
    n_src_v = len(ref_mesh.data.vertices)
    W_src = np.zeros((n_src_v, len(src_groups)), dtype=np.float32)
    for v in ref_mesh.data.vertices:
        for g in v.groups:
            W_src[v.index, g.group] = g.weight

    n_dst_v = len(mesh.data.vertices)
    W_dst = np.zeros((n_dst_v, len(src_groups)), dtype=np.float32)
    Mmw = ref_mesh.matrix_world
    target_to_source = Mmw.inverted() @ mesh.matrix_world
    V = ref_mesh.data.vertices
    misses = 0
    for v in mesh.data.vertices:
        loc, normal, face_idx, dist = tree.find_nearest(target_to_source @ v.co)
        if loc is None:
            misses += 1
            continue
        face = ref_mesh.data.polygons[face_idx]
        vs = list(face.vertices)
        a = np.array(V[vs[0]].co)
        b = np.array(V[vs[1]].co)
        c = np.array(V[vs[2]].co)
        p = np.array(loc)
        v0 = b - a; v1 = c - a; v2 = p - a
        d00 = v0.dot(v0); d01 = v0.dot(v1); d11 = v1.dot(v1)
        d20 = v2.dot(v0); d21 = v2.dot(v1)
        denom = d00 * d11 - d01 * d01
        if abs(denom) < 1e-12:
            W_dst[v.index, :] = W_src[vs[0], :]
            continue
        w1 = (d11 * d20 - d01 * d21) / denom
        w2 = (d00 * d21 - d01 * d20) / denom
        w0 = 1.0 - w1 - w2
        W_dst[v.index, :] = w0 * W_src[vs[0], :] + w1 * W_src[vs[1], :] + w2 * W_src[vs[2], :]

    np.clip(W_dst, 0.0, 1.0, out=W_dst)
    for vg in list(mesh.vertex_groups):
        mesh.vertex_groups.remove(vg)
    for name in src_groups:
        mesh.vertex_groups.new(name=name)
    entries = 0
    for gi, name in enumerate(src_groups):
        vg = mesh.vertex_groups[name]
        col = W_dst[:, gi]
        ids = np.nonzero(col > 0.0005)[0]
        buckets = defaultdict(list)
        for i in ids:
            buckets[round(float(col[i]), 4)].append(int(i))
        for w, idxs in buckets.items():
            vg.add(idxs, w, 'REPLACE')
            entries += len(idxs)

    # ===== 2.5) 手臂/手指区域权重修正:主导 MMD 骨骼属于手臂链的顶点强制改到对应游戏骨骼 =====
    semantic_report = sifu_pose.restore_semantic_weights(mesh, arm, semantics, arm_map, ARM_PREFIX_RULES)
    repaired = semantic_report['semantic_vertices']

    return {'semantic_weights': semantic_report, 'groups': len(src_groups), 'entries': entries, 'misses': misses, 'semantic_repaired_verts': repaired, 'diag': {'labeled': labeled, 'sample_labels': sample_labels, 'arm_map_size': len(arm_map)}}


def rebuild_materials(mesh):
    """Rebuild texture slots as Principled+BaseColor; merge slots sharing a texture.

    Generic for any model: a slot keeps its first usable image whatever it is
    named; slots without textures keep their original material untouched.
    """
    import bpy, os
    cache = mesh.get('valve_texture_cache')
    if cache and os.path.isdir(cache):
        for fname in os.listdir(cache):
            if not fname.lower().endswith('.png'):
                continue
            stem = os.path.splitext(fname)[0]
            path = os.path.join(cache, fname)
            for img in bpy.data.images:
                if img.name.split('.')[0] == stem:
                    try:
                        img.filepath = path
                        img.reload()
                    except Exception:
                        pass
                    break
    for img in bpy.data.images:
        try:
            if img.source == 'FILE' and not img.has_data:
                img.reload()
        except Exception:
            pass

    def albedo_image_key(image):
        """Keep 11_main.001 separate from 11_main (gloves vs other)."""
        name = image.name if image else ''
        low = name.lower()
        for ext in ('.png', '.bmp', '.tga', '.jpg', '.jpeg'):
            if low.endswith(ext):
                return name[: -len(ext)]
        return name

    def slot_image(slot):
        material = slot.material
        if not (material and material.use_nodes):
            return None
        candidates = [n.image for n in material.node_tree.nodes
                      if n.type == 'TEX_IMAGE' and n.image]
        if not candidates:
            return None
        # 优先取分辨率最大的: MMD 材质节点里常混有 toon ramp/sphere 小图,
        # 且部分贴图运行时未载入(has_data=False), 不能只认已载入的第一张
        loaded = [img for img in candidates if img.has_data]
        pool = loaded or candidates
        return max(pool, key=lambda img: img.size[0] * img.size[1])

    slot_img = [slot_image(slot) for slot in mesh.material_slots]

    def build_material(key, image):
        material = bpy.data.materials.get(key) or bpy.data.materials.new(key)
        material.use_nodes = True
        node_tree = material.node_tree
        node_tree.nodes.clear()
        output = node_tree.nodes.new('ShaderNodeOutputMaterial')
        bsdf = node_tree.nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Roughness'].default_value = 0.85
        if 'Specular' in bsdf.inputs:
            bsdf.inputs['Specular'].default_value = 0.15
        node_tree.links.new(bsdf.outputs[0], output.inputs[0])
        texture = node_tree.nodes.new('ShaderNodeTexImage')
        texture.image = image
        texture.interpolation = 'Cubic'
        node_tree.links.new(texture.outputs[0], bsdf.inputs['Base Color'])
        return material

    valve_preserve_names = bool(mesh.get('valve_texture_cache'))
    new_mats = []
    pos_of = {}
    slot_target = {}
    for idx, image in enumerate(slot_img):
        if image is None:
            key = ('keep', idx)
            material = mesh.material_slots[idx].material
        else:
            orig = mesh.material_slots[idx].material
            mat_label = (orig.name if (valve_preserve_names and orig) else None) or albedo_image_key(image)
            key = ('tex', mat_label)
            if key not in pos_of:
                build_material(mat_label, image)
            material = bpy.data.materials.get(mat_label)
        if key not in pos_of:
            pos_of[key] = len(new_mats)
            new_mats.append(material)
        slot_target[idx] = pos_of[key]
    # materials.clear() 会把所有面的 material_index 清成 0, 必须先记下再回写
    new_indices = [slot_target.get(poly.material_index, 0) for poly in mesh.data.polygons]
    mesh.data.materials.clear()
    for material in new_mats:
        mesh.data.materials.append(material)
    last = max(0, len(new_mats) - 1)
    for poly, idx in zip(mesh.data.polygons, new_indices):
        poly.material_index = min(idx, last)

    return strip_mmd_overlay_slots(mesh)


def strip_mmd_overlay_slots(mesh):
    """Drop MMD shading layers that turn opaque and hide real albedo in UE.

    Eye masks / 眼白 / sphere maps paint the iris white; 髪+ sp.png paints hair black.
    """
    import bpy, os, bmesh

    def stem(name):
        name = os.path.basename(name or '')
        while True:
            base, ext = os.path.splitext(name)
            if ext.lower() in ('.png', '.bmp', '.tga', '.jpg', '.jpeg') or (ext and ext[1:].isdigit()):
                name = base
                continue
            break
        return name.lower()

    def slot_image(material):
        if not (material and material.use_nodes):
            return None
        imgs = [n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image]
        return max(imgs, key=lambda img: img.size[0] * img.size[1]) if imgs else None

    def is_overlay(material):
        if not material:
            return True
        name = material.name.lower()
        img = slot_image(material)
        iname = stem(img.name) if img else ''
        keys = ('toon', 'emotion_atlas', 'emotionatlas', '遮罩', '遮2', '目光', '目sp',
                'spa', 'sph', 'sphere', 'eye_mask', 'eyemask', 'emo', 'cheek',
                'hi li', 'highlight')
        if any(k in name or k in iname for k in keys):
            return True
        if iname.endswith('_hi') or name.endswith('_hi'):
            return True
        if iname in ('sp', '目', '目2', '目遮罩', '目遮2', 'toon_defo', 'toon01', 'toon02',
                     'hi2', 'hi li', 'sinnk', 'sink2'):
            return True
        if name in ('sp', '目', '目2', '目遮罩', '目遮2', '目光', '目sp', 'toon_defo',
                    'hi2', 'hi li', 'sinnk'):
            return True
        if img and max(img.size) <= 64:
            return True
        return False

    drop = [i for i, sl in enumerate(mesh.material_slots) if is_overlay(sl.material)]
    if not drop:
        return {'dropped': []}
    drop_set = set(drop)
    dropped_names = [mesh.material_slots[i].material.name if mesh.material_slots[i].material else str(i)
                     for i in drop]
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.faces.ensure_lookup_table()
    kills = [f for f in bm.faces if f.material_index in drop_set]
    if kills:
        bmesh.ops.delete(bm, geom=kills, context='FACES')
    bm.to_mesh(mesh.data)
    bm.free()
    keep = [i for i in range(len(mesh.material_slots)) if i not in drop_set]
    remap = {old: new for new, old in enumerate(keep)}
    new_indices = [remap.get(poly.material_index, 0) for poly in mesh.data.polygons]
    kept_mats = [mesh.material_slots[i].material for i in keep]
    mesh.data.materials.clear()
    for mat in kept_mats:
        mesh.data.materials.append(mat)
    last = max(0, len(kept_mats) - 1)
    for poly, idx in zip(mesh.data.polygons, new_indices):
        poly.material_index = min(idx, last)
    mesh.data.update()
    return {'dropped': dropped_names}


def strip_valve_leg_debris(mesh):
    """Drop duplicate stocking shells (UV4_Normal) and floating leg islands off-body."""
    import bpy, bmesh
    from mathutils import Vector

    DROP_MAT_NAMES = {'UV4_Normal'}
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    def mat_name(idx):
        if idx < len(mesh.material_slots) and mesh.material_slots[idx].material:
            return mesh.material_slots[idx].material.name
        return ''

    killed_faces = 0
    kills = [f for f in bm.faces if mat_name(f.material_index) in DROP_MAT_NAMES]
    if kills:
        killed_faces += len(kills)
        bmesh.ops.delete(bm, geom=kills, context='FACES')
    bm.faces.ensure_lookup_table()

    mw = mesh.matrix_world
    visited = set()
    floating = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack, face_ids, faces = [f], set(), []
        while stack:
            face = stack.pop()
            if face.index in face_ids:
                continue
            face_ids.add(face.index)
            visited.add(face.index)
            faces.append(face)
            for e in face.edges:
                for lf in e.link_faces:
                    if lf.index not in face_ids:
                        stack.append(lf)
        idxs = {v.index for face in faces for v in face.verts}
        co = [mw @ bm.verts[i].co for i in idxs]
        lo = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
        hi = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
        cx = (lo.x + hi.x) / 2
        cz = (lo.z + hi.z) / 2
        dom = max(faces, key=lambda ff: ff.material_index).material_index
        name = mat_name(dom)
        if name and ('pantyhose' in name or 'under_pantyhose' in name):
            floating.extend(faces)
            continue
        if name == 'StockTexBlack' and (abs(cx) > 18 or cz < 0):
            floating.extend(faces)
        elif name and name not in (
                'neko_hair', 'Face', '1_main', '11_main', 'Costume',
                'GLEIPNIR_II_Base_Color', 'StockTexBlack', 'StockTexWhite',
        ) and len(idxs) > 400 and abs(cx) > 22:
            floating.extend(faces)
    if floating:
        bm.faces.ensure_lookup_table()
        uniq = list({f for f in floating if f.is_valid})
        killed_faces += len(uniq)
        if uniq:
            bmesh.ops.delete(bm, geom=uniq, context='FACES')

    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    return {'removed_faces': killed_faces}


def sanitize_export_names(mesh, export_dir):
    """Give materials and textures ASCII names UE 4.26 FBX import can keep as slots.

    Chinese / space / punctuation names collapse into one material in Unreal.
    Images are rewritten next to the FBX so path_mode=COPY also stays ASCII.
    """
    import bpy, os, re, json

    os.makedirs(export_dir, exist_ok=True)
    tex_dir = os.path.join(export_dir, 'tex_ascii')
    os.makedirs(tex_dir, exist_ok=True)
    used = set()
    mapping = []

    def token_for(raw, index):
        token = 'T_slot_%02d' % index
        key = token.lower()
        n = 2
        while key in used:
            token = 'T_slot_%02d_%d' % (index, n)
            key = token.lower()
            n += 1
        used.add(key)
        return token

    cache = mesh.get('valve_texture_cache')

    def slot_image(material):
        if not (material and material.use_nodes):
            return None
        candidates = [n.image for n in material.node_tree.nodes
                      if n.type == 'TEX_IMAGE' and n.image]
        if not candidates:
            return None

        def _aux_map(img):
            n = img.name.lower().split('.')[0]
            if 'normal' in n or 'missing_dev' in n:
                return True
            return n.endswith(('_n', '_rough', '_spec', '_metalness'))

        colors = [img for img in candidates if not _aux_map(img)] or candidates
        for image in colors:
            if image.has_data:
                continue
            path = bpy.path.abspath(image.filepath) if image.filepath else ''
            if path and os.path.isfile(path):
                try:
                    image.reload()
                except Exception:
                    pass
        loaded = [img for img in colors if img.has_data]
        pool = loaded or colors
        image = max(pool, key=lambda img: img.size[0] * img.size[1])
        if image and not image.has_data and cache:
            stem = image.name.split('.')[0]
            cached = os.path.join(cache, stem + '.png')
            if os.path.isfile(cached):
                try:
                    image.filepath = cached
                    image.reload()
                except Exception:
                    pass
        return image

    for idx, slot in enumerate(mesh.material_slots):
        material = slot.material
        if not material:
            continue
        image = slot_image(material)
        raw = image.name if image else material.name
        token = token_for(raw, idx)
        if image:
            if not image.has_data:
                try:
                    image.reload()
                except Exception:
                    pass
            dest = os.path.join(tex_dir, token + '.png')
            image.filepath_raw = dest
            image.file_format = 'PNG'
            image.name = token
            try:
                image.save()
            except Exception:
                src = bpy.path.abspath(image.filepath) if image.filepath else ''
                if not (src and os.path.isfile(src)) and cache:
                    stem = raw.split('.')[0]
                    src = os.path.join(cache, stem + '.png')
                if src and os.path.isfile(src):
                    import shutil
                    shutil.copy2(src, dest)
                    image.filepath_raw = dest
                    image.reload()
        old_mat = material.name
        if material.name != token:
            material.name = token
        mapping.append({'slot': idx, 'old': old_mat, 'raw': raw, 'ascii': token,
                        'image': image.name if image else None})

    map_path = os.path.join(export_dir, 'material_name_map.json')
    with open(map_path, 'w', encoding='utf-8') as handle:
        json.dump(mapping, handle, ensure_ascii=False, indent=2)
    return {'count': len(mapping), 'map': map_path, 'names': [row['ascii'] for row in mapping]}


# ============================ PSKX 源（顶替 PMX 生态位） ============================
# 游戏 PSKX 已经是厘米单位、UE 骨名蒙皮，比 PMX 少了单位换算与日文骨名映射；
# 材质贴图不内嵌，从 pskx 兄弟目录 Materials/*.mat 的 Diffuse 指到 Maps/*.png。

def _pskx_base_material_name(name):
    """剥掉 Blender 去重后缀（lian.001 -> lian）再查 .mat 文件。"""
    import re
    return re.sub(r'\.\d{3}$', '', name or '')


def _pskx_load_source(pskx_path):
    """导入 PSK/PSKX/GLTF 作为源模型，不动 stage1 已导入的目标骨架/网格。

    glTF（FModel 导出）自带骨架与蒙皮，单位是米，由调用方统一 ×100。
    """
    import bpy
    pref = bpy.context.preferences.addons
    if 'io_scene_psk_psa' not in pref:
        bpy.ops.preferences.addon_enable(module='io_scene_psk_psa')
    err = ''
    if pskx_path.lower().endswith(('.gltf', '.glb')):
        bpy.ops.import_scene.gltf(filepath=pskx_path)
    else:
        try:
            if hasattr(bpy.ops.import_scene, 'psk'):
                bpy.ops.import_scene.psk(filepath=pskx_path)
        except Exception as e:
            err = repr(e)[:200]
            from io_scene_psk_psa.psk.reader import read_psk
            from io_scene_psk_psa.psk.importer import import_psk, PskImportOptions
            opts = PskImportOptions()
            opts.should_import_mesh = True
            opts.should_import_skeleton = True
            psk = read_psk(pskx_path)
            import_psk(psk, bpy.context, opts)
    arms = [o for o in bpy.context.scene.objects
            if o.type == 'ARMATURE' and o.name != ARM_NAME]
    meshes = [o for o in bpy.context.scene.objects
              if o.type == 'MESH' and o.name != REF_MESH_NAME]
    if not (arms and meshes):
        raise RuntimeError('源模型导入结果缺骨架或网格: ' +
                           str([(o.name, o.type) for o in bpy.context.scene.objects]))
    return arms[0], meshes[0], err


def _pskx_mat_map_dirs(pskx_path, tex_root=None):
    """材质/贴图搜索根：psk 自身兄弟目录 + 可选的 tex_root（如 FModel 导出目录）。"""
    import os
    base = os.path.dirname(os.path.abspath(pskx_path))
    roots = [base, os.path.dirname(base)]
    if tex_root:
        roots.append(os.path.abspath(tex_root))
    mat_dirs = [os.path.join(r, 'Materials') for r in roots]
    map_dirs = [os.path.join(r, 'Maps') for r in roots]
    return mat_dirs, map_dirs


def _pskx_bind_textures(mesh, pskx_path, tex_root=None):
    """绑定源贴图：UModel 的 Materials/<材质>.mat（Diffuse=名）或 FModel 的 <材质>.json
    （Textures.BaseColor 路径末段），贴图取兄弟 Maps/<名>.png。"""
    import bpy, os, json
    mat_dirs, map_dirs = _pskx_mat_map_dirs(pskx_path, tex_root)

    def find_png(name):
        for d in map_dirs:
            p = os.path.join(d, name + '.png')
            if os.path.isfile(p):
                return p
        return None

    diffuse = {}
    for d in mat_dirs:
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.endswith('.mat'):
                with open(os.path.join(d, fn), encoding='utf-8', errors='ignore') as handle:
                    for line in handle:
                        if line.startswith('Diffuse='):
                            diffuse[fn[:-4]] = line.split('=', 1)[1].strip()
                            break
            elif fn.endswith('.json'):
                try:
                    with open(os.path.join(d, fn), encoding='utf-8') as handle:
                        data = json.load(handle)
                except Exception:
                    continue
                textures = data.get('Textures') or {}
                ref = textures.get('BaseColor') or textures.get('PM_Diffuse') or ''
                if ref:
                    diffuse[fn[:-5]] = ref.split('/')[-1].split('.')[0]

    bound, missing = [], []
    images = {}
    for slot in mesh.material_slots:
        material = slot.material
        if not material:
            continue
        base_name = _pskx_base_material_name(material.name)
        tex_name = diffuse.get(base_name)
        png = find_png(tex_name) if tex_name else None
        if not png:
            missing.append(base_name)
            continue
        image = images.get(png)
        if image is None:
            image = bpy.data.images.load(png)
            images[png] = image
        material.use_nodes = True
        node_tree = material.node_tree
        node_tree.nodes.clear()
        output = node_tree.nodes.new('ShaderNodeOutputMaterial')
        bsdf = node_tree.nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Roughness'].default_value = 0.85
        texture = node_tree.nodes.new('ShaderNodeTexImage')
        texture.image = image
        texture.interpolation = 'Cubic'
        node_tree.links.new(texture.outputs['Color'], bsdf.inputs['Base Color'])
        node_tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        bound.append({'slot': base_name, 'texture': tex_name})
    return {'bound': bound, 'missing': sorted(set(missing)),
            'slots': len(mesh.material_slots)}


def _pskx_make_two_sided(mesh, pskx_path, tex_root=None):
    """FModel 材质 JSON 标 TwoSided 的槽（如 touming 透明纱），复制面并翻转法线。

    游戏布料主材质是单面的，不补背面的话这些单面几何换个角度就是破面。
    """
    import os, json, bmesh
    mat_dirs, _map_dirs = _pskx_mat_map_dirs(pskx_path, tex_root)
    flags = set()
    for md in mat_dirs:
        if not os.path.isdir(md):
            continue
        for fn in os.listdir(md):
            if not fn.endswith('.json'):
                continue
            try:
                with open(os.path.join(md, fn), encoding='utf-8') as handle:
                    data = json.load(handle)
            except Exception:
                continue
            props = ((data.get('Parameters') or {}).get('Properties') or {}).get('BasePropertyOverrides') or {}
            if props.get('TwoSided'):
                flags.add(fn[:-5])
    if not flags:
        return {'doubled_slots': []}
    slots = {i for i, s in enumerate(mesh.material_slots)
             if s.material and _pskx_base_material_name(s.material.name) in flags}
    if not slots:
        return {'doubled_slots': [], 'flags': sorted(flags), 'reason': 'no matching slot'}
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.faces.ensure_lookup_table()
    targets = [f for f in bm.faces if f.material_index in slots]
    if not targets:
        bm.free()
        return {'doubled_slots': [], 'reason': 'no faces'}
    duplicated = bmesh.ops.duplicate(bm, geom=targets)
    new_faces = [g for g in duplicated['geom'] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.reverse_faces(bm, faces=new_faces)
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    return {'doubled_slots': sorted(flags), 'original_faces': len(targets),
            'added_backfaces': len(new_faces)}


def capture_pskx_body_landmarks(src_arm):
    """UE 骨名版的腿/脸 landmark（世界坐标，厘米）。"""
    import bpy
    from mathutils import Vector
    mw = src_arm.matrix_world
    names = {b.name for b in src_arm.data.bones}
    legs = {}
    for side in ('l', 'r'):
        found = {}
        for bone, key in (('thigh_' + side, 'thigh'), ('calf_' + side, 'knee'),
                          ('foot_' + side, 'ankle'), ('ball_' + side, 'toe')):
            if bone in names:
                found[key] = list(mw @ src_arm.data.bones[bone].head_local)
        if {'thigh', 'knee', 'ankle'} <= set(found):
            legs[side] = found
    face = {}
    for bone, key in (('eye_l', 'eye_l'), ('eye_r', 'eye_r'), ('jaw', 'jaw')):
        if bone in names:
            face[key] = list(mw @ src_arm.data.bones[bone].head_local)
    if len(face) < 2:
        face = {}
    return {'legs': legs, 'face': face}


def capture_pskx_semantics(mesh):
    """UE 骨名版的语义捕获：源顶点权重 + 头发区域标记（写 mmd_hair 层供 audit 用）。

    游戏改模材质常见拼音名，头发材质按「包含 发/髪/hair 或以 fa 结尾」识别。
    """
    names = {g.index: g.name for g in mesh.vertex_groups}
    weights = [[(names[g.group], g.weight) for g in v.groups if g.weight > 0]
               for v in mesh.data.vertices]
    hair_slots = set()
    for index, slot in enumerate(mesh.material_slots):
        material = slot.material
        if not material:
            continue
        low = material.name.lower()
        if ('发' in material.name or '髪' in material.name or 'hair' in low
                or low.endswith('fa')):
            hair_slots.add(index)
    hair = {i for p in mesh.data.polygons if p.material_index in hair_slots for i in p.vertices}
    hair.update(i for i, gs in enumerate(weights)
                if any(n.startswith('hair_') for n, w in gs))
    layer = mesh.data.vertex_layers_int.get('mmd_hair') or mesh.data.vertex_layers_int.new(name='mmd_hair')
    for i in hair:
        layer.data[i].value = 1
    return weights, hair


def prepare_pskx(pskx_path, tex_root=None):
    """导入 PSKX/GLTF 源模型：绑贴图、T-pose 烘焙、量 landmark、删源骨架（权重留在顶点组）。

    glTF 是米制（FModel 导出），导入后顶层 ×100 转厘米；PSK/PSKX 本身就是厘米。
    """
    import bpy, traceback
    from mathutils import Vector
    import sifu_pose
    import importlib
    importlib.reload(sifu_pose)

    try:
        if ARM_NAME not in bpy.data.objects:
            raise RuntimeError('先运行 stage1 导入目标 PSK，再导入 PSKX 源')
        import os
        pskx_path = os.path.abspath(pskx_path)
        before = {o.name for o in bpy.context.scene.objects}
        arm, mesh, op_err = _pskx_load_source(pskx_path)
        if pskx_path.lower().endswith(('.gltf', '.glb')):
            imported = [o for o in bpy.context.scene.objects if o.name not in before]
            # Blender 2.93 的 glTF 导入器已按场景单位(0.01=厘米)换算，不要再 ×100；
            # 只把导入器留下的对象旋转/缩放烘进数据，姿态矩阵算术才干净
            bpy.ops.object.select_all(action='DESELECT')
            for o in sorted(imported, key=lambda x: x.type != 'ARMATURE'):
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
                o.select_set(False)
            bpy.context.view_layer.update()
        arm.name = 'pskx_src_arm'
        arm.data.name = 'pskx_src_arm'
        mesh.name = 'pskx_src_mesh'
        mesh.data.name = 'pskx_src_mesh'
        bpy.context.scene.unit_settings.scale_length = 0.01

        tex_report = _pskx_bind_textures(mesh, pskx_path, tex_root)
        two_sided = _pskx_make_two_sided(mesh, pskx_path, tex_root)

        mesh.parent = arm
        mesh.matrix_parent_inverse = arm.matrix_world.inverted()
        am = next((m for m in mesh.modifiers if m.type == 'ARMATURE' and m.object == arm), None)
        if am is None:
            am = mesh.modifiers.new('Armature', 'ARMATURE')
        am.object = arm
        am.use_vertex_groups = True
        am.use_bone_envelopes = False

        import numpy as _np

        def _snap():
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            me = mesh.evaluated_get(dg)
            arr = _np.empty(len(mesh.data.vertices) * 3)
            me.data.vertices.foreach_get('co', arr)
            return arr.reshape(-1, 3)

        _before = _snap()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        src_pose = sifu_pose.raise_chain(
            arm, [(s, ['upperarm_' + s, 'lowerarm_' + s, 'hand_' + s], sign)
                  for s, sign in [('l', 1), ('r', -1)]])
        _after = _snap()
        src_mesh_disp = float(_np.abs(_after - _before).max())
        if src_mesh_disp < 1:
            raise RuntimeError('PSKX 源蒙皮没有跟随骨骼')
        bpy.ops.object.mode_set(mode='OBJECT')
        sifu_pose.bake_mesh(mesh)

        required = {'upperarm_l', 'upperarm_r', 'lowerarm_l', 'lowerarm_r',
                    'hand_l', 'hand_r', 'head', 'neck_01'}
        missing = required - {b.name for b in arm.data.bones}
        if missing:
            raise RuntimeError('PSKX 源缺骨骼: ' + str(sorted(missing)))

        def bw(name):
            b = arm.data.bones.get(name)
            return list(arm.matrix_world @ b.head_local) if b else None

        head_landmarks = {'head': bw('head'), 'neck': bw('neck_01')}
        body_landmarks = capture_pskx_body_landmarks(arm)
        bones_n = len(arm.data.bones)

        bb = [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]
        lo = [min(p[i] for p in bb) for i in range(3)]
        hi = [max(p[i] for p in bb) for i in range(3)]

        # landmark 与烘焙完成后删除源骨架，权重已在顶点组里
        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = arm
        bpy.data.objects.remove(arm, do_unlink=True)
        bpy.data.orphans_purge(do_recursive=True)

        result = {
            'status': 'success',
            'mesh': mesh.name,
            'op_err': op_err,
            'unit_conversion': {'status': 'skipped', 'reason': 'PSKX 源已是厘米单位'},
            'pose_measurements': src_pose,
            'src_mesh_disp': round(src_mesh_disp, 2),
            'head_landmarks': head_landmarks,
            'body_landmarks': body_landmarks,
            'tail_landmarks': None,
            'textures': tex_report,
            'two_sided': two_sided,
            'bones_before_delete': bones_n,
            'verts': len(mesh.data.vertices),
            'vgroups': len(mesh.vertex_groups),
            'bbox_lo': lo,
            'bbox_hi': hi,
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}
    return result


def transfer_weights_pskx(pskx_info, export_dir):
    """PSKX 源版权重迁移：目标骨架对齐源 landmark，表面搬运 + 同名骨保留源蒙皮。"""
    import bpy, os, traceback
    import sifu_pose, importlib
    importlib.reload(sifu_pose)

    try:
        ref_mesh = bpy.data.objects[REF_MESH_NAME]
        mesh = bpy.data.objects[pskx_info['mesh']]
        arm = bpy.data.objects[ARM_NAME]

        os.makedirs(export_dir, exist_ok=True)
        alignment = sifu_pose.align_psk_height_to_mmd(arm, ref_mesh, mesh)
        s = alignment['scale']
        dx, dy, dz = alignment['offset']
        bpy.ops.object.select_all(action='DESELECT')
        mesh.select_set(True)
        bpy.context.view_layer.objects.active = mesh
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        targets = {side.lower(): values['points']
                   for side, values in pskx_info['pose_measurements'].items()}
        fit_report = sifu_pose.fit_psk_to_mmd(arm, ref_mesh, targets)
        head_fit = sifu_pose.fit_psk_head_to_mmd(arm, ref_mesh, pskx_info['head_landmarks'])
        body = pskx_info.get('body_landmarks') or {}
        leg_fit = (sifu_pose.fit_psk_legs_to_mmd(arm, ref_mesh, body['legs'])
                   if body.get('legs') else {'status': 'skipped', 'reason': 'no leg landmarks'})
        face_fit = (sifu_pose.fit_psk_face_to_mmd(arm, ref_mesh, body['face'], mmd_mesh=mesh)
                    if body.get('face') else {'status': 'skipped', 'reason': 'no face landmarks'})

        semantics = capture_pskx_semantics(mesh)
        # 源自带 UE 骨名蒙皮：目标里同名的骨直接保留源权重，
        # 目标没有的骨（jiggle/垃圾骨/裙骨）落到表面搬运结果
        target_bones = {b.name for b in arm.data.bones}
        identity_map = {g.name: g.name for g in mesh.vertex_groups if g.name in target_bones}
        weight_report = transfer_surface_weights(mesh, ref_mesh, arm, semantics,
                                                 arm_map=identity_map, prefix_rules=[])
        face_repair = sifu_pose.repair_face_weights(mesh, arm)

        for image in bpy.data.images:
            if image.has_data and image.source == 'FILE':
                image.pack()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(export_dir, 'aligned_T_pose.blend'))
        inverse_error = sifu_pose.unpose_mesh(mesh, arm)

        bpy.data.objects.remove(ref_mesh, do_unlink=True)
        mesh.name = MESH_NAME
        mesh.data.name = MESH_NAME
        mesh.parent = arm
        mesh.matrix_parent_inverse = arm.matrix_world.inverted()
        am = mesh.modifiers.new('Armature', 'ARMATURE')
        am.object = arm
        am.use_vertex_groups = True
        am.use_bone_envelopes = False

        overlay = rebuild_materials(mesh)
        bpy.data.orphans_purge(do_recursive=True)

        result = {
            'status': 'success',
            'scale': round(s, 4),
            'scaled_model': 'PSK(target)',
            'height_alignment': alignment,
            'offset': [round(dx, 2), round(dy, 2), round(dz, 2)],
            'inverse_skin_error': inverse_error,
            'psk_fit': fit_report,
            'head_fit': head_fit,
            'leg_fit': leg_fit,
            'face_fit': face_fit,
            'identity_mapped_bones': len(identity_map),
            **weight_report,
            'face_repair': face_repair,
            'material_overlay': overlay,
            'materials': [sl.material.name for sl in mesh.material_slots],
            'material_slots_used': len({p.material_index for p in mesh.data.polygons}),
            'objects': [o.name + ':' + o.type for o in bpy.context.scene.objects],
        }
    except Exception:
        import traceback as tb
        result = {'status': 'error', 'traceback': tb.format_exc()}
    return result

