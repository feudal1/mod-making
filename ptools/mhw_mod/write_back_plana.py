"""Plana PMX to the female leather/Zorah sets, using the established PMX pipeline."""
import os
import sys
import math
import bmesh
import bpy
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
def pack_atlas(mesh):
    global atlas_image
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

def export_collection(col, path):
    originals = [o for o in col.all_objects if o.type == 'MESH']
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
