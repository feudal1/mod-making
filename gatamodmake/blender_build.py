"""Run inside Blender 4.5, via build.py. Local game assets never enter Git."""
import json
import math
import shutil
import sys
import subprocess
from collections import defaultdict
from pathlib import Path

import addon_utils
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
MODEL = 'rice_buddy'
sys.path.insert(0, str(ROOT / 'vendor'))
sys.path.append(str(ROOT / 'vendor/python'))
addon_utils.enable('mmd_tools', default_set=True)
addon_utils.enable('Sollumz', default_set=True)
assert bpy.context.preferences.addons.get('Sollumz'), 'Sollumz registration failed'

from Sollumz.sollumz_properties import SollumType, LODLevel
from Sollumz.ydr.shader_materials import create_shader
from Sollumz.ydd.yddexport import export_ydd
from Sollumz.iecontext import ExportContext, ExportSettings, export_context_scope
from szio.gta5 import AssetTarget, AssetFormat, AssetVersion, try_load_asset
from szio.jenkhash import name_to_hash


def bone_map(arm):
    basic = {'下半身': 'SKEL_Pelvis', '上半身': 'SKEL_Spine0',
             '上半身2': 'SKEL_Spine2', '上半身3': 'SKEL_Spine3',
             '首': 'SKEL_Neck_1', '頭': 'SKEL_Head'}
    for side, prefix in [('左', 'L'), ('右', 'R')]:
        for jp, gta in [('肩', 'Clavicle'), ('腕', 'UpperArm'), ('ひじ', 'Forearm'),
                        ('手首', 'Hand'), ('足', 'Thigh'), ('足D', 'Thigh'),
                        ('ひざ', 'Calf'), ('ひざD', 'Calf'), ('足首', 'Foot'),
                        ('足首D', 'Foot'), ('つま先', 'Toe0'), ('足先EX', 'Toe0')]:
            basic[side + jp] = f'SKEL_{prefix}_{gta}'
        for finger, num in [('親指', 0), ('人指', 1), ('中指', 2), ('薬指', 3), ('小指', 4)]:
            for index in range(3):
                digit = index if num == 0 else index + 1
                basic[side + finger + '０１２３'[digit]] = f'SKEL_{prefix}_Finger{num}{index}'
    # English rig (e.g. 1085_ダイイチルビー): Hip/Waist/Spine/Chest, Shoulder/Arm/Elbow/Wrist,
    # Thigh/Knee/Ankle/Toe, fingers as Thumb/Index/Middle/Ring/Pinky_0N_side.
    basic.update({'Hip': 'SKEL_Pelvis', 'Waist': 'SKEL_Spine0', 'Spine': 'SKEL_Spine2',
                  'Chest': 'SKEL_Spine3', 'Neck': 'SKEL_Neck_1', 'Head': 'SKEL_Head'})
    for side, prefix in [('L', 'L'), ('R', 'R')]:
        for name, gta in [('Shoulder', 'Clavicle'), ('Arm', 'UpperArm'), ('Elbow', 'Forearm'),
                          ('Wrist', 'Hand'), ('Thigh', 'Thigh'), ('Knee', 'Calf'),
                          ('Ankle', 'Foot'), ('Toe', 'Toe0')]:
            basic[f'{name}_{side}'] = f'SKEL_{prefix}_{gta}'
        for finger, num in [('Thumb', 0), ('Index', 1), ('Middle', 2), ('Ring', 3), ('Pinky', 4)]:
            for index in range(1, 4):
                basic[f'{finger}_0{index}_{side}'] = f'SKEL_{prefix}_Finger{num}{index - 1}'
    direct = {b.name: basic[b.mmd_bone.name_j] for b in arm.pose.bones if b.mmd_bone.name_j in basic}
    resolved = {}
    for bone in arm.data.bones:
        ancestor = bone
        while ancestor and ancestor.name not in direct:
            ancestor = ancestor.parent
        resolved[bone.name] = direct[ancestor.name] if ancestor else 'SKEL_Pelvis'
    return direct, resolved


def convert_materials(mesh):
    from Sollumz.tools.meshhelper import get_uv_map_name
    mesh.data.uv_layers[0].name = get_uv_map_name(0)
    texture_dir = ROOT/'work/textures'
    texture_dir.mkdir(parents=True,exist_ok=True)
    def dds_image(image):
        source_path = Path(bpy.path.abspath(image.filepath))
        if image.source == 'GENERATED':
            source_path = texture_dir/(image.name+'.png')
            image.filepath_raw = str(source_path)
            image.file_format = 'PNG'
            image.save()
        dest = texture_dir/(source_path.stem+'.dds')
        if not dest.is_file() or dest.stat().st_mtime < source_path.stat().st_mtime:
            subprocess.run([str(ROOT/'vendor/texconv.exe'),'-nologo','-y','-f','BC3_UNORM',
                            '-o',str(texture_dir),str(source_path)],check=True)
        converted = bpy.data.images.load(str(dest),check_existing=True)
        return converted
    for index, old in enumerate(list(mesh.data.materials)):
        image = next((n.image for n in old.node_tree.nodes if n.type == 'TEX_IMAGE'
                      and n.name == 'mmd_base_tex' and n.image), None)
        if image is None:
            # Textureless PMX material (beads/toon-only): give it a neutral
            # white DDS so the ped shader still has a DiffuseSampler.
            image_name = MODEL + '_notex' + str(index)
            flat = bpy.data.images.get(image_name) or bpy.data.images.new(image_name, 4, 4, alpha=True)
            flat.colorspace_settings.name = 'sRGB'
            flat.generated_color = (1, 1, 1, 1)
            flat.pixels[:] = [1, 1, 1, 1] * 16
            flat.update()
            source_path = texture_dir/(image_name + '.png')
            flat.filepath_raw = str(source_path)
            flat.file_format = 'PNG'
            flat.save()
            image = flat
        image.filepath = bpy.path.abspath(image.filepath)
        if not Path(image.filepath).is_file():
            raise FileNotFoundError(image.filepath)
        # Alpha-tested materials (hair cards/eyelashes) need the CUTOUT bucket;
        # everything else must be OPAQUE like stock ped shaders. Putting the
        # whole ped in CUTOUT makes the alpha-test pass discard all fragments
        # and the ped renders invisible while alive.
        px = image.pixels[:]
        has_alpha = any(px[i] < 0.99 for i in range(3, len(px), 4))
        mat = create_shader('ped_default_cutout.sps' if has_alpha else 'ped_default.sps')
        mat.name = MODEL + '_' + old.name
        diffuse = mat.node_tree.nodes.get('DiffuseSampler')
        assert diffuse is not None
        diffuse.image = dds_image(image)
        # Ped drawables must NOT embed a texture dictionary -- an embedded
        # texdict crashes the Legacy ped renderer (verified twice). Keep
        # textures external in the .ytd instead.
        diffuse.texture_properties.embedded = False
        # Stock ped shaders keep TextureSamplerDiffPal=None and
        # VolumeSampler='givemechecker' (an engine-side dev texture that is
        # never shipped in the ped .ytd). Match that exactly: leave DiffPal
        # imageless, and point VolumeSampler at a nominal 'givemechecker'
        # image so Sollumz exports the stock parameter values.
        for sampler, color in [('BumpSampler', (0.5,0.5,1,1)),
                               ('SpecSampler', (0,0,0,1))]:
            node = mat.node_tree.nodes.get(sampler)
            if node:
                image_name = MODEL + '_' + sampler
                flat = bpy.data.images.get(image_name) or bpy.data.images.new(image_name,4,4,alpha=True)
                flat.colorspace_settings.name = 'Non-Color'
                flat.generated_color = color
                flat.pixels[:] = list(color)*16
                flat.update()
                node.image = dds_image(flat)
                node.texture_properties.embedded = False
        vol = next((n for n in mat.node_tree.nodes
                    if n.type == 'TEX_IMAGE' and n.name.lower() == 'volumesampler'), None)
        if vol is not None:
            flat = bpy.data.images.get('givemechecker') or bpy.data.images.new('givemechecker',4,4,alpha=True)
            flat.colorspace_settings.name = 'Non-Color'
            flat.generated_color = (0.5,0.5,0.5,1)
            flat.pixels[:] = list((0.5,0.5,0.5,1))*16
            flat.update()
            vol.image = dds_image(flat)
            vol.texture_properties.embedded = False
        mesh.data.materials[index] = mat


def retarget(mesh, source, target):
    # PMX morph basis would otherwise overwrite the converted vertex positions at render/export.
    mesh.shape_key_clear()
    direct, resolved = bone_map(source)
    available = set(target.data.bones.keys())
    resolved = {n: t if t in available else 'SKEL_Pelvis' for n, t in resolved.items()}
    # Representatives use primary deform joints, not MMD duplicate D/IK controls.
    representatives = {}
    for name, target_name in direct.items():
        representatives.setdefault(target_name, source.data.bones[name])
    # Keep GTA local rotation axes/tags, move rest joints to the untouched PMX.
    # One translation recenters the entire character at the game's pelvis origin.
    offset = (target.matrix_world @ target.data.bones['SKEL_Pelvis'].head_local
              - source.matrix_world @ representatives['SKEL_Pelvis'].head_local)
    old = {b.name: b.matrix_local.copy() for b in target.data.bones}
    # Fit the mesh to the STOCK GTA skeleton instead of retargeting bones.
    # GTA ped animations are authored for the stock skeleton; a retargeted
    # .yft distorts every anim (scarecrow). Each vertex is re-placed at the
    # weighted blend of (GTA joint + offset from its PMX joint).
    gta_world = {b.name: (target.matrix_world @ b.matrix_local).translation.copy()
                 for b in target.data.bones}
    pmx_world = {name: source.matrix_world @ representatives[name].head_local + offset
                 for name in representatives if name in available}
    source_positions = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    weights = []
    vertices = []
    for vertex in mesh.data.vertices:
        grouped = defaultdict(float)
        for g in vertex.groups:
            name = mesh.vertex_groups[g.group].name
            if name in resolved:
                grouped[resolved[name]] += g.weight
        influences = sorted(grouped.items(), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in influences)
        if total < 1e-8:
            raise ValueError(f'Unweighted vertex {vertex.index}')
        influences = [(n, w / total) for n, w in influences]
        pw = mesh.matrix_world @ vertex.co
        fitted = Vector((0.0, 0.0, 0.0))
        for n, w in influences:
            if n in pmx_world:
                fitted += w * (gta_world[n] + (pw + offset - pmx_world[n]))
            else:
                fitted += w * (pw + offset)
        vertices.append(target.matrix_world.inverted() @ fitted)
        weights.append(influences)
    mesh.parent = None
    mesh.matrix_parent_inverse.identity()
    mesh.matrix_world.identity()
    mesh.vertex_groups.clear()
    for name in sorted(available):
        mesh.vertex_groups.new(name=name)
    for vertex, pos, influences in zip(mesh.data.vertices, vertices, weights):
        vertex.co = pos
        for name, weight in influences:
            mesh.vertex_groups[name].add([vertex.index], weight, 'REPLACE')
    mesh.modifiers.clear()
    modifier = mesh.modifiers.new('GTA skeleton', 'ARMATURE')
    modifier.object = target
    for name, color in [('Color 1', (1,1,1,1)), ('Color 2', (0,0,0,1))]:
        attr = mesh.data.color_attributes.get(name) or mesh.data.color_attributes.new(name=name,type='BYTE_COLOR',domain='CORNER')
        for value in attr.data:
            value.color = color
    bpy.context.view_layer.update()
    evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    evaluated_mesh = evaluated.to_mesh()
    error = max((target.matrix_world @ v.co - fitted_w).length
                for v,fitted_w in zip(evaluated_mesh.vertices,
                                      [target.matrix_world @ c for c in vertices]))
    evaluated.to_mesh_clear()
    assert error < 2e-6, f'Rest mesh changed: {error}'
    # Save source positions and fitted rest skeleton independently for binary regression.
    import numpy as np
    np.save(ROOT/'work/source_positions.npy', [list(target.matrix_world.inverted() @ (v+offset)) for v in source_positions])
    np.save(ROOT/'work/fitted_positions.npy', np.array([[v.x,v.y,v.z] for v in vertices]))
    from Sollumz.ydr.ydrexport import create_skeleton
    skeleton = create_skeleton(target)
    (ROOT/'work/fitted_skeleton.json').write_text(json.dumps([
        {'name':b.name,'tag':b.tag,'parent':b.parent_index,'position':list(b.position),
         'rotation':list(b.rotation),'scale':list(b.scale)} for b in skeleton.bones],indent=2),encoding='utf-8')
    # pymateria's Fragment.export_rsc is lossy (roundtrip drops ~400 bytes the
    # model API never exposes) and the exported .yft crashes the game during
    # ped streaming. The fitted skeleton is the stock skeleton anyway, so the
    # byte-perfect template .yft is shipped verbatim.
    template_skeleton = try_load_asset(ROOT/'work/template/a_f_y_hipster_02.yft').drawable.skeleton
    assert len(template_skeleton.bones) == len(skeleton.bones)
    for sb, fb in zip(template_skeleton.bones, skeleton.bones):
        assert np.allclose(list(sb.position), list(fb.position), atol=1e-5), \
            f'Fitted skeleton diverged from stock at {fb.name}; cannot ship template .yft'
    shutil.copy2(ROOT/'work/template/a_f_y_hipster_02.yft', ROOT/'dist/stream'/(MODEL+'.yft'))
    return {'vertices': len(vertices), 'source_bones': len(source.data.bones),
            'target_bones': len(target.data.bones), 'mapped_joints': len(direct),
            'max_influences': max(map(len, weights)), 'mesh_rest_max_error_m': error,
            'skeleton_joint_max_error_m': 0.0, 'mesh_change':'fit_to_stock_skeleton',
            'mesh_translation':list(offset)}



def render_preview(mesh, model):
    from mathutils import Vector
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    points = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    lo = Vector(tuple(min(v[i] for v in points) for i in range(3)))
    hi = Vector(tuple(max(v[i] for v in points) for i in range(3)))
    center = (hi + lo) / 2
    camera_data = bpy.data.cameras.new('Preview')
    camera = bpy.data.objects.new('Preview', camera_data)
    scene.collection.objects.link(camera)
    camera.location = center + Vector((2.4, -4.5, 1.1))
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera_data.type = 'ORTHO'
    camera_data.ortho_scale = (hi.z - lo.z) * 1.25
    scene.camera = camera
    for location, energy, size in [((1, -3, 4), 400, 4), ((-3, -1, 1), 250, 3)]:
        data = bpy.data.lights.new('Studio', 'AREA')
        data.energy, data.shape, data.size = energy, 'DISK', size
        light = bpy.data.objects.new('Studio', data)
        scene.collection.objects.link(light)
        light.location = center + Vector(location)
        light.rotation_euler = (center-light.location).to_track_quat('-Z', 'Y').to_euler()
    scene.world.color = (0.15, 0.15, 0.15)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.render.resolution_x, scene.render.resolution_y = 720, 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(ROOT/'work'/(model+'_preview.png'))
    bpy.ops.render.render(write_still=True)
    return {'min': list(lo), 'max': list(hi)}


def main():
    args = sys.argv[sys.argv.index('--')+1:]
    source = Path(args[0]).resolve()
    global MODEL
    MODEL = args[1] if len(args) > 1 else 'rice_buddy'
    template = ROOT/'work/template'
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    assert bpy.ops.mmd_tools.import_model(filepath=str(source), scale=0.08) == {'FINISHED'}
    mesh = max((o for o in bpy.data.objects if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
    arm = mesh.find_armature()
    assert arm is not None
    source_objects = list(bpy.data.objects)
    convert_materials(mesh)
    assert bpy.ops.sollumz.import_assets(directory=str(template),
        files=[{'name':'a_f_y_hipster_02.ydd'}], use_custom_settings=True,
        dwd_import_external_skeleton='FROM_DIR') == {'FINISHED'}
    target = bpy.data.objects['a_f_y_hipster_02']
    bpy.context.view_layer.update()
    (ROOT/'dist/stream').mkdir(parents=True,exist_ok=True)
    report = retarget(mesh, arm, target)
    drawables = list(target.children)
    # Fill EVERY component slot with the rice mesh: the stock .ymt picks
    # drawables by hash across all eight slots, and a slot carrying only a
    # degenerate stub leaves the assembled ped invisible in-game.
    upper = drawables
    if not upper:
        raise ValueError('No component drawables in template')
    # Keep every drawable slot: the stock .ymt resolves each component by name
    # hash and a missing entry crashes the game while it assembles the ped.
    stubs = [d for d in drawables if d not in upper]
    for i, drawable in enumerate(stubs):
        for obj in list(drawable.children_recursive):
            bpy.data.objects.remove(obj, do_unlink=True)
        if drawable.type == 'ARMATURE':
            # Imported skeletoned drawables (head slots) would export an
            # embedded skeleton attached to a degenerate stub -- the game
            # crashes binding it. Re-create the slot as a plain drawable so
            # it exports skeleton=None like the proven-working stubs.
            old_name = drawable.name
            stub = bpy.data.objects.new(old_name + '_tmp', None)
            stub.sollum_type = SollumType.DRAWABLE
            for attr in ('lod_dist_high', 'lod_dist_med', 'lod_dist_low', 'lod_dist_vlow'):
                setattr(stub.drawable_properties, attr, getattr(drawable.drawable_properties, attr))
            for level in (LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW):
                stub.skinned_model_properties.get_lod(level).render_mask = \
                    drawable.skinned_model_properties.get_lod(level).render_mask
            bpy.context.collection.objects.link(stub)
            stub.parent = drawable.parent
            stub.matrix_parent_inverse.identity()
            bpy.data.objects.remove(drawable, do_unlink=True)
            stub.name = old_name
            stubs[i] = stub
    # Every mesh-carrying drawable must embed its own skeleton: Sollumz only
    # writes drawable.skeleton when the component object itself is an armature
    # (yddexport keeps skeleton=None for empties). Without it the game cannot
    # bind the skinned mesh and the ped renders as a scarecrow. Rebuild each
    # upper component as an armature sharing the fitted skeleton; object.copy()
    # also carries the pose-bone constraints create_skeleton reads.
    rebuilt = []
    for drawable in upper:
        for obj in list(drawable.children_recursive):
            bpy.data.objects.remove(obj, do_unlink=True)
        arm_obj = target.copy()
        arm_obj.sollum_type = SollumType.DRAWABLE
        arm_obj.name = drawable.name
        for attr in ('lod_dist_high', 'lod_dist_med', 'lod_dist_low', 'lod_dist_vlow'):
            setattr(arm_obj.drawable_properties, attr, getattr(drawable.drawable_properties, attr))
        for level in (LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW):
            arm_obj.skinned_model_properties.get_lod(level).render_mask = \
                drawable.skinned_model_properties.get_lod(level).render_mask
        bpy.context.collection.objects.link(arm_obj)
        arm_obj.parent = target
        arm_obj.matrix_parent_inverse.identity()
        bpy.data.objects.remove(drawable, do_unlink=True)
        rebuilt.append(arm_obj)
    upper = rebuilt
    drawables = stubs + upper
    for drawable in upper:
        model = mesh.copy()
        model.data = mesh.data.copy()
        model.name = MODEL + '_model'
        bpy.context.collection.objects.link(model)
        model.parent = drawable
        model.matrix_parent_inverse.identity()
        model.sollum_type = SollumType.DRAWABLE_MODEL
        for level in (LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW):
            model.sz_lods.get_lod(level).mesh = model.data
        model.sz_lods.active_lod_level = LODLevel.HIGH
        for modifier in model.modifiers:
            if modifier.type == 'ARMATURE':
                modifier.object = drawable
        if drawable != upper[0]:
            model.hide_render = True
    for drawable in stubs:
        model = mesh.copy()
        model.data = mesh.data.copy()
        model.name = MODEL + '_stub'
        bpy.context.collection.objects.link(model)
        model.parent = drawable
        model.matrix_parent_inverse.identity()
        model.sollum_type = SollumType.DRAWABLE_MODEL
        # A degenerate triangle keeps variation entries valid without stock body fragments.
        model.data.clear_geometry()
        model.data.from_pydata([(0,0,0)]*3, [], [(0,1,2)])
        group = model.vertex_groups.get('SKEL_Pelvis') or model.vertex_groups.new(name='SKEL_Pelvis')
        group.add([0,1,2],1,'REPLACE')
        if not model.data.uv_layers:
            model.data.uv_layers.new(name='UVMap 0')
        # Invisible drawables must still emit the full vertex format. A buffer
        # missing DIFFUSE/SPECULAR colour channels crashes the ped renderer even
        # though the triangle is never drawn.
        for cname, ccol in (('Color 1',(1,1,1,1)), ('Color 2',(0,0,0,1))):
            attr = model.data.color_attributes.get(cname) or model.data.color_attributes.new(
                name=cname, type='BYTE_COLOR', domain='CORNER')
            for value in attr.data:
                value.color = ccol
        model.hide_render = True
        for level in (LODLevel.HIGH, LODLevel.MEDIUM, LODLevel.LOW, LODLevel.VERYLOW):
            model.sz_lods.get_lod(level).mesh = model.data
        model.sz_lods.active_lod_level = LODLevel.HIGH
    for obj in source_objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    target.name = MODEL
    for obj in bpy.data.objects:
        if obj.type=='ARMATURE':
            obj.show_in_front = True
    out = ROOT/'dist/stream'
    out.mkdir(parents=True, exist_ok=True)
    target_format = AssetTarget(AssetFormat.NATIVE, AssetVersion.GEN8)
    with export_context_scope(ExportContext(MODEL, ExportSettings((target_format,), exclude_skeleton=False))):
        bundle = export_ydd(target)
        assert bundle and bundle.main_asset.drawables
        bundle.save(out, (target_format,))
    exported = try_load_asset(out/(MODEL+'.ydd'))
    assert exported is not None and len(exported.drawables) == len(drawables)
    # Every slot now carries the rice mesh, so every exported drawable must
    # embed the skeleton it was built with.
    assert all(d.skeleton is not None and d.skeleton.bones
               for d in exported.drawables.values()), \
        'Exported drawable is missing its embedded skeleton'
    report['drawables'] = len(exported.drawables)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'work'/(MODEL+'.blend')))
    visible = next(o for o in upper[0].children if o.type=='MESH')
    report['bounds'] = render_preview(visible, MODEL)
    (ROOT/'work/build_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('BUILD_OK',json.dumps(report))


if __name__ == '__main__':
    main()
