"""Plana PMX to the female leather/Zorah sets, using the established PMX pipeline."""
import os
import sys
import math
import bmesh
import bpy
from mathutils import Vector
sys.path.insert(0, os.path.dirname(__file__))
import write_back as wb
import write_back_alice as support

ROOT = r'C:\modemake\mhw_plana\run_20261028'
wb.PMX = r'E:\edge下载\普拉娜原皮_by_冬瓜炒菜_4717af29801667677fc2851e8a0f5ff3\（25.12.4更新）普拉娜原皮.pmx'
for suffix, code in [('001', '001_0000'), ('038', '038_0020')]:
    setattr(wb, 'VANILLA_' + suffix, os.path.join(support.VANILLA, 'pl' + code))
    setattr(wb, 'OUT_' + suffix, os.path.join(ROOT, 'mod', 'nativePC', 'pl', 'f_equip', 'pl' + code))
    setattr(wb, 'GAME_' + suffix, os.path.join(support.GAME, 'pl' + code))
support.OUT = os.path.join(ROOT, 'mod', 'nativePC', 'pl', 'f_equip')
support.LOGS = os.path.join(ROOT, 'logs')
original_bone_map = wb.bone_map
skirt_vertex_ids = set()
def bone_map():
    global skirt_vertex_ids
    mapping, ignored = original_bone_map()
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            group_ids = {group.index for group in obj.vertex_groups
                         if group.name.startswith(('dayi_', 'qun_'))}
            for vertex in obj.data.vertices:
                if any(group.group in group_ids and group.weight > 0.001
                       for group in vertex.groups):
                    skirt_vertex_ids.add(vertex.index)
            for group in obj.vertex_groups:
                if group.name.startswith(('dayi_', 'qun_')):
                    mapping[group.name] = 'MhBone_013'
    return mapping, ignored
wb.bone_map = bone_map
original_pack_atlas = wb.pack_atlas
atlas_image = None
crown_ids = set()
def pack_atlas(mesh):
    global atlas_image, crown_ids
    crown_ids = {i for p in mesh.data.polygons if mesh.data.materials[p.material_index].name in {'backhair','fronthair','fronthair.001'} for i in p.vertices}
    atlas_image = original_pack_atlas(mesh)
    if atlas_image:
        atlas_image.scale(2048, 2048)
        atlas_image.pack()
    return atlas_image
wb.pack_atlas = pack_atlas

original_material_verts = wb.material_verts
def material_verts(mesh, names):
    if 'HairA' in names:
        names = set(names) | {'backhair', 'fronthair', 'fronthair.001', 'halo'}
    return original_material_verts(mesh, names)
wb.material_verts = material_verts

# The generic bracelet heuristic belongs to the old Agent model; Plana's
# wide sleeves/coat must retain their original torso blend.
wb.rebind_bracelets = lambda mesh: wb.log('Plana: no bracelet reassignment')
original_skin_legs = wb.skin_legs_like_luoxi
adapted_skeleton = {}

def source_to_game(point, source, source_pelvis, target_pelvis, unit_scale,
                   pivot, factor, z_offset):
    point = source.matrix_world @ point
    point = (point - source_pelvis) * unit_scale + target_pelvis
    point = pivot + (point - pivot) * factor
    point.z += z_offset
    return point

def adapt_armature(arm, source, unit_scale, source_pelvis, target_pelvis,
                   pivot, factor, z_offset):
    wb.scale_bones(arm, factor, Vector((0, 0, -1.04611015)))
    source_to_target = {
        '下半身': 'MhBone_013', '上半身': 'MhBone_001',
        '上半身2': 'MhBone_002', '首': 'MhBone_003', '頭': 'MhBone_004',
        '肩.L': 'MhBone_005', '腕.L': 'MhBone_006', 'ひじ.L': 'MhBone_007',
        '手首.L': 'MhBone_008', '肩.R': 'MhBone_009', '腕.R': 'MhBone_010',
        'ひじ.R': 'MhBone_011', '手首.R': 'MhBone_012',
    }
    bpy.context.view_layer.objects.active = arm
    game_leg_rest = {}
    for name in [f'MhBone_{i:03d}' for i in range(14, 31)]:
        bone = arm.data.bones.get(name)
        if bone:
            game_leg_rest[name] = (bone.head_local.copy(), bone.tail_local.copy())
    bpy.ops.object.mode_set(mode='EDIT')
    for bone in arm.data.edit_bones:
        bone.head.z += z_offset
        bone.tail.z += z_offset
    for source_name, target_name in source_to_target.items():
        src = source.pose.bones.get(source_name)
        dst = arm.data.edit_bones.get(target_name)
        if src is None or dst is None:
            continue
        dst.use_connect = False
        dst.head = source_to_game(src.head, source, source_pelvis, target_pelvis,
                                  unit_scale, pivot, factor, z_offset)
        dst.tail = source_to_game(src.tail, source, source_pelvis, target_pelvis,
                                  unit_scale, pivot, factor, z_offset)
    for name, (head, tail) in game_leg_rest.items():
        dst = arm.data.edit_bones.get(name)
        if dst:
            dst.use_connect = False
            dst.head, dst.tail = head, tail
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    return {bone.name: (arm.matrix_world @ bone.head_local,
                        arm.matrix_world @ bone.tail_local)
            for bone in arm.data.bones}

def fit_joints(mesh, arm):
    global adapted_skeleton
    source = next(o for o in bpy.data.objects
                  if o.type == 'ARMATURE' and o != arm
                  and o.pose.bones.get('下半身'))
    source_pelvis = wb.head_world(source, '下半身')
    source_head = wb.head_world(source, '頭')
    target_pelvis = wb.head_world(arm, 'MhBone_013')
    target_head = wb.head_world(arm, 'MhBone_004')
    unit_scale = (target_head - target_pelvis).length / (source_head - source_pelvis).length
    # Source hair follows the head; this does not hide the hunter hairstyle.
    wb.rigid_bind(mesh, list(crown_ids), 'MhBone_004')
    # Measure the central scalp, excluding halo and the off-centre ribbon.
    center_head = [mesh.data.vertices[i].co.z for i in crown_ids if abs(mesh.data.vertices[i].co.x) < 0.045]
    if not center_head: raise RuntimeError('Missing scalp measurement')
    if skirt_vertex_ids:
        wb.rigid_bind(mesh, skirt_vertex_ids, 'MhBone_013')
        wb.log(f'Plana skirt panels rigid-bound to pelvis {len(skirt_vertex_ids)}')
    sole = min(v.co.z for v in mesh.data.vertices)
    crown = max(center_head)
    height = max(v.co.z for v in mesh.data.vertices) - min(v.co.z for v in mesh.data.vertices)
    target_height = 1.4
    factor = target_height / height
    pivot = Vector((0, 0, sole))
    for v in mesh.data.vertices:
        v.co = pivot + (v.co - pivot) * factor
    zmin = min(v.co.z for v in mesh.data.vertices)
    z_offset = -1.04611015 - zmin
    for v in mesh.data.vertices:
        v.co.z += z_offset
    adapted_skeleton = adapt_armature(
        arm, source, unit_scale, source_pelvis, target_pelvis,
        pivot, factor, z_offset)
    mesh['PlanaHeightFactor']=factor
    arm['PlanaHeightFactor']=factor
    wb.log(f'full-body unit conversion and joint retarget {height:.4f} -> '
            f'{target_height:.4f} unit_scale {unit_scale:.6f} fit {factor:.6f}')
wb.skin_legs_like_luoxi = fit_joints

def export_collection(col, path):
    originals = [o for o in col.all_objects if o.type == 'MESH']
    scaled_arm = None
    previous = {}
    if '038_0020' in path:
        scaled_arm = next(o for o in col.all_objects if o.type == 'ARMATURE')
        bpy.context.view_layer.objects.active = scaled_arm
        bpy.ops.object.mode_set(mode='EDIT')
        for name, (head, tail) in adapted_skeleton.items():
            bone = scaled_arm.data.edit_bones.get(name)
            if bone is None:
                continue
            previous[name] = (bone.head.copy(), bone.tail.copy(), bone.use_connect)
            bone.use_connect = False
            bone.head = scaled_arm.matrix_world.inverted() @ head
            bone.tail = scaled_arm.matrix_world.inverted() @ tail
        bpy.ops.object.mode_set(mode='OBJECT')
    copies = []
    for obj in originals:
        if len(obj.data.loops) <= 30000:
            continue
        for part in range(math.ceil(len(obj.data.polygons) / 9000)):
            clone = obj.copy()
            clone.data = obj.data.copy()
            col.objects.link(clone)
            clone.name = obj.name + '_part_' + str(part)
            bm = bmesh.new()
            bm.from_mesh(clone.data)
            bm.faces.ensure_lookup_table()
            remove = [f for f in bm.faces if not part * 9000 <= f.index < (part + 1) * 9000]
            bmesh.ops.delete(bm, geom=remove, context='FACES')
            loose = [v for v in bm.verts if not v.link_faces]
            bmesh.ops.delete(bm, geom=loose, context='VERTS')
            bm.to_mesh(clone.data)
            bm.free()
            copies.append(clone)
            assert len(clone.data.loops) < 32000
        for collection in list(obj.users_collection):
            if collection == col or collection in col.children_recursive:
                collection.objects.unlink(obj)
    try:
        if atlas_image:
            for obj in col.all_objects:
                if obj.type != 'MESH':
                    continue
                for mat in obj.data.materials:
                    mat.use_nodes = True
                    nodes = mat.node_tree.nodes
                    tex = nodes.new('ShaderNodeTexImage')
                    tex.image = atlas_image
                    mat.node_tree.links.new(tex.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])
                    nodes.active = tex
        support.render_views([o for o in col.all_objects if o.type == 'MESH'], 'plana_' + os.path.basename(path))
        return support.export_try(col, path)
    finally:
        if scaled_arm:
            bpy.context.view_layer.objects.active = scaled_arm
            bpy.ops.object.mode_set(mode='EDIT')
            for name, (head, tail, connected) in previous.items():
                bone = scaled_arm.data.edit_bones.get(name)
                if bone:
                    bone.head, bone.tail, bone.use_connect = head, tail, connected
            bpy.ops.object.mode_set(mode='OBJECT')
        for clone in copies:
            bpy.data.objects.remove(clone, do_unlink=True)
        for obj in originals:
            if obj.name not in col.objects:
                col.objects.link(obj)
wb.export_collection = export_collection

if __name__ == '__main__':
    wb.main()
    for folder, suffix in support.FOLDERS:
        for part in support.PARTS:
            support.park_part(folder, suffix, part)
    support.install_flat_maps()
    support.hide_hunter_faces()
    print('PLANA BUILD COMPLETE', flush=True)

