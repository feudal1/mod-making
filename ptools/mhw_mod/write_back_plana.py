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
    # Preserve the source proportions and fit its full silhouette to 1.4 m.
    # Source hair follows the head; this does not hide the hunter hairstyle.
    wb.rigid_bind(mesh, list(crown_ids), 'MhBone_004')
    # Measure the central scalp, excluding halo and the off-centre ribbon.
    center_head = [mesh.data.vertices[i].co.z for i in crown_ids if abs(mesh.data.vertices[i].co.x) < 0.045]
    if not center_head: raise RuntimeError('Missing scalp measurement')
    sole = min(v.co.z for v in mesh.data.vertices)
    crown = max(center_head)
    height = max(v.co.z for v in mesh.data.vertices) - min(v.co.z for v in mesh.data.vertices)
    target_height = 1.4
    factor = target_height / height
    pivot = Vector((0, 0, sole))
    for v in mesh.data.vertices:
        v.co = pivot + (v.co - pivot) * factor
    zmin = min(v.co.z for v in mesh.data.vertices)
    for v in mesh.data.vertices:
        v.co.z += -1.04611015 - zmin
    # The hunter armature must follow the same scale as the replacement body.
    wb.scale_bones(arm, factor, Vector((0, 0, -1.04611015)))
    mesh['PlanaHeightFactor']=factor
    arm['PlanaHeightFactor']=factor
    wb.log(f'full-body fit {height:.4f} -> {target_height:.4f} factor {factor:.6f} ground -1.0461')
wb.skin_legs_like_luoxi = fit_joints

def export_collection(col, path):
    originals = [o for o in col.all_objects if o.type == 'MESH']
    scaled_arm = None
    factor = 1.0
    if '038_0020' in path:
        scaled_arm = next(o for o in col.all_objects if o.type == 'ARMATURE')
        factor = scaled_arm.get('PlanaHeightFactor', 1.0)
        wb.scale_bones(scaled_arm, factor, Vector((0, 0, -1.04611015)))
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
            wb.scale_bones(scaled_arm, 1.0 / factor, Vector((0, 0, -1.04611015)))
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

