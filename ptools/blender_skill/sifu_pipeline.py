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
        fit_report = sifu_pose.fit_psk_to_mmd(arm, ref_mesh, targets)
        head_fit = sifu_pose.fit_psk_head_to_mmd(arm, ref_mesh, pmx_info['head_landmarks'])
        # 腿部/面部适配: 骨架 rest 位置对进 MMD 体型, 表面搬运前完成
        body = pmx_info.get('body_landmarks') or {}
        leg_fit = (sifu_pose.fit_psk_legs_to_mmd(arm, ref_mesh, body['legs'])
                   if body.get('legs') else {'status': 'skipped', 'reason': 'no leg landmarks'})
        face_fit = (sifu_pose.fit_psk_face_to_mmd(arm, ref_mesh, body['face'], mmd_mesh=mesh)
                    if body.get('face') else {'status': 'skipped', 'reason': 'no face landmarks'})
        semantics = sifu_pose.capture_mmd_semantics(mesh)
        # 尾巴顶点必须在表面搬运删组前标记
        tail_ids = sifu_tail.capture_tail_semantics(mesh)

        # PSK 骨骼驱动网格到 T-pose 后已烘焙,查询与插值使用同一表面

        weight_report = transfer_surface_weights(mesh, ref_mesh, arm, semantics)
        # 尾巴: 建链 + 按弧长重绑(在逆蒙皮前做, unpose 才能把尾顶点解到静止姿态)
        tail_report = sifu_tail.fix_tail(mesh, arm, pmx_info.get('tail_landmarks'), tail_ids)
        # 面部权重钳制: 下巴/脸颊混入的 spine/teeth/tongue 权重并回 head
        face_repair = sifu_pose.repair_face_weights(mesh, arm)

        # Keep an inspectable checkpoint: actual PSK bones and both meshes in T pose.
        for image in bpy.data.images:
            if image.has_data and image.source == 'FILE':
                image.pack()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(export_dir, 'aligned_T_pose.blend'))
        inverse_error = sifu_pose.unpose_mesh(mesh, arm)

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

        overlay = rebuild_materials(mesh)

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
            'leg_fit': leg_fit,
            'face_fit': face_fit,
            **weight_report,
            **tail_report,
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
        if disp_pelvis <= motion_threshold or disp_arm <= motion_threshold:
            raise RuntimeError('Skin deformation verification failed')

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


def transfer_surface_weights(mesh, ref_mesh, arm, semantics):
    """Transfer nearest-surface weights, then restore MMD semantic regions."""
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
    arm_map = {k: v for k, v in ARM_MAP.items() if v in arm_bone_set}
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
    for img in bpy.data.images:
        try:
            if img.source == 'FILE' and not img.has_data:
                img.reload()
        except Exception:
            pass

    def stem(name):
        name = os.path.basename(name or '')
        while True:
            base, ext = os.path.splitext(name)
            if ext.lower() in ('.png', '.bmp', '.tga', '.jpg', '.jpeg') or ext[1:].isdigit():
                name = base
                continue
            break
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

    new_mats = []
    pos_of = {}
    slot_target = {}
    for idx, image in enumerate(slot_img):
        if image is None:
            key = ('keep', idx)
            material = mesh.material_slots[idx].material
        else:
            key = ('tex', stem(image.name))
            if key not in pos_of:
                build_material(key[1], image)
            material = bpy.data.materials.get(key[1])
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

    def slot_image(material):
        if not (material and material.use_nodes):
            return None
        candidates = [n.image for n in material.node_tree.nodes
                      if n.type == 'TEX_IMAGE' and n.image]
        if not candidates:
            return None
        loaded = [img for img in candidates if img.has_data]
        pool = loaded or candidates
        return max(pool, key=lambda img: img.size[0] * img.size[1])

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

