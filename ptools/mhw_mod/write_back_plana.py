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
def bone_map():
    mapping, ignored = original_bone_map()
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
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
def fit_joints(mesh, arm):
    source = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o != arm and o.pose.bones.get('下半身'))
    source_pelvis = wb.head_world(source, '下半身')
    target_pelvis = wb.head_world(arm, 'MhBone_013')
    scale = (wb.head_world(arm, 'MhBone_004') - target_pelvis).length / (wb.head_world(source, '頭') - source_pelvis).length
    mapping, _ = original_bone_map()
    corrections = {}
    for source_name, target_name in mapping.items():
        if not source_name.startswith(('肩.', '腕.', 'ひじ.', '手首.', '親指', '小指', '薬指', '中指', '人指')):
            continue
        pb = source.pose.bones.get(source_name)
        target = arm.data.bones.get(target_name)
        if pb is None or target is None:
            continue
        fitted = arm.matrix_world.inverted() @ ((source.matrix_world @ pb.head - source_pelvis) * scale + target_pelvis)
        corrections[target_name] = target.head_local - fitted
    for name in ('MhBone_006','MhBone_007','MhBone_008','MhBone_010','MhBone_011','MhBone_012'):
        if name not in corrections:
            raise RuntimeError('Missing source joint ' + name)
        wb.log(f'joint alignment {name} delta {tuple(round(v,4) for v in corrections[name])}')
    for vert in mesh.data.vertices:
        delta = Vector((0,0,0))
        for membership in vert.groups:
            delta += corrections.get(mesh.vertex_groups[membership.group].name, Vector((0,0,0))) * membership.weight
        vert.co += delta
    original_skin_legs(mesh, arm)
    # Source hair follows the head; this does not hide the hunter hairstyle.
    wb.rigid_bind(mesh, list(crown_ids), 'MhBone_004')
    # Measure the central scalp, excluding halo and the off-centre ribbon.
    center_head = [mesh.data.vertices[i].co.z for i in crown_ids if abs(mesh.data.vertices[i].co.x) < 0.045]
    if not center_head: raise RuntimeError('Missing scalp measurement')
    sole = min(v.co.z for v in mesh.data.vertices)
    crown = max(center_head)
    height = crown - sole
    factor = 1.4 / height
    pivot = Vector((0,0,-1.04611015))
    for v in mesh.data.vertices: v.co = pivot + (v.co-pivot)*factor
    wb.scale_bones(arm, factor, pivot)
    # Re-seat the lowest shoe vertex on the unchanged ground plane after scaling.
    zmin=min(v.co.z for v in mesh.data.vertices)
    for v in mesh.data.vertices: v.co.z += -1.04611015-zmin
    mesh['PlanaHeightFactor']=factor
    arm['PlanaHeightFactor']=factor
    wb.log(f'petite crown height {height:.4f} -> 1.4000 factor {factor:.6f} sole {sole:.4f}')
wb.skin_legs_like_luoxi = fit_joints

def export_collection(col, path):
    originals = [o for o in col.all_objects if o.type == 'MESH']
    if '038_0020' in path:
        target_arm = next(o for o in col.all_objects if o.type=='ARMATURE')
        factor = target_arm.get('PlanaHeightFactor',1.0)
        target_arm = next(o for o in col.all_objects if o.type=='ARMATURE')
        wb.scale_bones(target_arm,factor,Vector((0,0,-1.04611015)))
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
        if '038_0020' in path:
            wb.scale_bones(target_arm,1.0/factor,Vector((0,0,-1.04611015)))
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
