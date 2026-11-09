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
from mathutils import Vector, Matrix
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
    # 3ds Max Biped naming (Unity/FBX exports, e.g. CampusLead).
    biped = {'Pelvis': 'SKEL_Pelvis', 'Spine': 'SKEL_Spine0', 'Spine1': 'SKEL_Spine2',
             'Spine2': 'SKEL_Spine3', 'Neck': 'SKEL_Neck_1', 'Head': 'SKEL_Head'}
    for s, gta in biped.items():
        basic[f'Bip001 {s}'] = gta
    for side, prefix in [('L', 'L'), ('R', 'R')]:
        for name, gta in [('Clavicle', 'Clavicle'), ('UpperArm', 'UpperArm'), ('Forearm', 'Forearm'),
                          ('Hand', 'Hand'), ('Thigh', 'Thigh'), ('Calf', 'Calf'),
                          ('Foot', 'Foot'), ('Toe0', 'Toe0')]:
            basic[f'Bip001 {side} {name}'] = f'SKEL_{prefix}_{gta}'
        for num in range(5):
            for seg in range(3):
                suff = str(num) if seg == 0 else f'{num}{seg}'
                basic[f'Bip001 {side} Finger{suff}'] = f'SKEL_{prefix}_Finger{num}{seg}'

    def _key(b):
        mb = getattr(b, 'mmd_bone', None)
        n = getattr(mb, 'name_j', '') or ''
        return n if n in basic else b.name
    direct = {b.name: basic[k] for b in arm.pose.bones if (k := _key(b)) in basic}
    resolved = {}
    for bone in arm.data.bones:
        ancestor = bone
        while ancestor and ancestor.name not in direct:
            ancestor = ancestor.parent
        if ancestor and ancestor.name != bone.name:
            resolved[bone.name] = direct[ancestor.name]
        elif direct:
            # Unmapped bone (bang physics bones hanging off a root/center
            # node): bind to the GTA bone whose source joint is nearest, so
            # the tuft follows the head instead of riding the pelvis.
            bp = bone.head_local
            nearest = min(direct,
                          key=lambda n: (arm.data.bones[n].head_local - bp).length)
            resolved[bone.name] = direct[nearest]
        else:
            resolved[bone.name] = 'SKEL_Pelvis'
    return direct, resolved


def convert_materials(mesh):
    from Sollumz.tools.meshhelper import get_uv_map_name
    mesh.data.uv_layers[0].name = get_uv_map_name(0)
    texture_dir = ROOT/'work/textures'
    texture_dir.mkdir(parents=True,exist_ok=True)
    # Clear stale conversions from a previous model so its textures can't
    # leak into this build's .ytd.
    for stale in texture_dir.glob('*'):
        stale.unlink()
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


def align_limbs_to_gta(mesh, source, target, direct):
    """Pose source limb bones to GTA rest directions and bake the pose in.

    A source rig whose rest pose isn't GTA's T-pose (e.g. an FBX with bent or
    A-posed arms) leaves those verts misaligned: the joints move to source
    positions but retail animations assume stock rest directions. Rotate each
    mapped limb bone in pose space so its world direction matches the GTA
    bone's rest direction, apply as the new bind pose, then bake the mesh —
    rigid rotations only, proportions untouched.
    """
    # Legs are usually GTA-compatible already; only arms/hands get pose-
    # normalized (raised or A-posed source arms would otherwise hang wrong).
    LIMBS = ('Clavicle', 'UpperArm', 'Forearm', 'Hand', 'Finger')
    direct_inv = {}
    for name, gta in direct.items():
        direct_inv.setdefault(gta, name)
    reps = [g for g in direct_inv
            if any(k in g for k in LIMBS) and g in target.data.bones]
    if not reps:
        return
    reps_set = set(reps)
    reps.sort(key=lambda g: len(target.data.bones[g].parent_recursive))
    sw, tw = source.matrix_world, target.matrix_world
    bpy.context.view_layer.objects.active = source
    bpy.ops.object.mode_set(mode='POSE')
    for gta in reps:
        src_name = direct_inv[gta]
        pb = source.pose.bones.get(src_name)
        tb = target.data.bones.get(gta)
        if not pb or not tb:
            continue
        # FBX bone tails are placeholder stubs: the true bone direction is
        # head -> first mapped child's head, on both rigs.
        sc = next((source.pose.bones.get(c.name)
                   for c in source.data.bones[src_name].children
                   if direct.get(c.name) in reps_set), None)
        tc = next((c for c in tb.children if c.name in reps_set), None)
        if not sc or not tc:
            continue
        cur = (sw @ sc.head) - (sw @ pb.head)
        tgt = (tw @ tc.head_local) - (tw @ tb.head_local)
        if cur.length < 1e-6 or tgt.length < 1e-6:
            continue
        # Rotate around the bone's head, not the world origin — a bare
        # rotation slings the whole limb off the body.
        head_w = sw @ pb.head
        rot = (Matrix.Translation(head_w)
               @ cur.normalized().rotation_difference(tgt.normalized()).to_matrix().to_4x4()
               @ Matrix.Translation(-head_w))
        pb.matrix = sw.inverted() @ (rot @ (sw @ pb.matrix))
        bpy.context.view_layer.update()
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = mesh
    for mod in mesh.modifiers:
        if mod.type == 'ARMATURE':
            bpy.ops.object.modifier_apply(modifier=mod.name)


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
    # Pose normalization to GTA rest directions was tried and produced
    # worse deformation than it solved; joint-position retarget alone keeps
    # the mesh and skeleton self-consistent.
    # align_limbs_to_gta(mesh, source, target, direct)
    # Skeleton adapts to the mesh: move every mapped GTA joint's rest position
    # onto the PMX joint so the ped keeps PMX proportions. Bone rotations,
    # hierarchy and tags stay stock so retail animations still drive the rig.
    # One translation recenters the character at the game's pelvis origin.
    offset = (target.matrix_world @ target.data.bones['SKEL_Pelvis'].head_local
              - source.matrix_world @ representatives['SKEL_Pelvis'].head_local)
    old = {b.name: b.matrix_local.copy() for b in target.data.bones}
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.mode_set(mode='EDIT')
    moved = 0
    # Cosmetic stance tweaks: PMX legs sit slightly wide and shoulders slightly
    # narrow versus a natural GTA idle, so nudge the root joints a touch.
    # Stance tweaks are per-model: rice needed legs out / knees+arms in.
    NUDGES = {'rice_buddy': {'SKEL_L_Thigh': (-0.05, 0, 0), 'SKEL_R_Thigh': (0.05, 0, 0),
                             'SKEL_L_Calf': (0.03, 0, 0), 'SKEL_R_Calf': (-0.03, 0, 0),
                             'SKEL_L_UpperArm': (-0.04, 0, 0), 'SKEL_R_UpperArm': (0.04, 0, 0)}}
    NUDGE = NUDGES.get(MODEL, {})
    for gta_name, pmx_bone in representatives.items():
        eb = target.data.edit_bones.get(gta_name)
        if eb is None:
            continue
        new_head = target.matrix_world.inverted() @ \
            (source.matrix_world @ pmx_bone.head_local + offset)
        new_head += Vector(NUDGE.get(gta_name, (0, 0, 0)))
        eb.tail = new_head + (eb.tail - eb.head)
        eb.head = new_head
        moved += 1
    bpy.ops.object.mode_set(mode='OBJECT')
    # Mesh keeps PMX shape: vertices only take the global offset, no fitting.
    source_positions = [mesh.matrix_world @ v.co + offset for v in mesh.data.vertices]
    weights = []
    vertices = []
    for vertex in mesh.data.vertices:
        grouped = defaultdict(float)
        for g in vertex.groups:
            name = mesh.vertex_groups[g.group].name
            if name in resolved:
                grouped[resolved[name]] += g.weight
        if not grouped:
            # Unweighted vertex (e.g. a stray bang tuft): bind it rigidly to
            # the nearest GTA joint instead of leaving it floating.
            p = source_positions[vertex.index]
            nearest = min(target.data.bones,
                          key=lambda b: (b.head_local - p).length)
            grouped[nearest.name] += 1.0
        influences = sorted(grouped.items(), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in influences)
        if total < 1e-8:
            raise ValueError(f'Unweighted vertex {vertex.index}')
        influences = [(n, w / total) for n, w in influences]
        pw = mesh.matrix_world @ vertex.co + offset
        vertices.append(target.matrix_world.inverted() @ pw)
        weights.append(influences)
    # (vert positions already carry the global `fit` scale via source_positions)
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
    # Ship a .yft whose skeleton matches the fitted (rice-proportioned) rig.
    # pymateria's Fragment.export_rsc roundtrip drops bytes the model API does
    # not expose, so patch the stock fragment's bone positions in place and let
    # export rewrite only what it knows -- tags, hierarchy and anim axes stay.
    import pymateria.gta5.gen8 as pmg8
    frag = pmg8.Fragment.import_rsc(str(ROOT/'work/template/a_f_y_hipster_02.yft')).result
    def _walk(b):
        yield b
        for c in getattr(b, 'children', []) or []:
            yield from _walk(c)
    pm_bones = list(_walk(frag.drawable.skeleton.root_bone))
    pm_by_name = {pb.name: pb for pb in pm_bones}
    for fb in skeleton.bones:
        pb = pm_by_name.get(fb.name)
        assert pb is not None, f'fitted bone {fb.name} missing in template .yft'
        old_w = list(pb.default_translation)
        pb.default_translation = type(pb.default_translation)(
            *list(fb.position), *(old_w[3:] or [0.0]))
    pmg8.Fragment.export_rsc(frag, str(ROOT/'dist/stream'/(MODEL+'.yft')))
    return {'vertices': len(vertices), 'source_bones': len(source.data.bones),
            'target_bones': len(target.data.bones), 'mapped_joints': len(direct),
            'moved_joints': moved, 'max_influences': max(map(len, weights)),
            'mesh_rest_max_error_m': error,
            'mesh_change': 'skeleton_fit_to_mesh', 'mesh_translation': list(offset)}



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
    if str(source).lower().endswith('.fbx'):
        assert bpy.ops.import_scene.fbx(filepath=str(source)) == {'FINISHED'}
        meshes = [o for o in bpy.data.objects if o.type == 'MESH']
        # Unity exports often split body/hair/props into separate objects.
        if len(meshes) > 1:
            bpy.ops.object.select_all(action='DESELECT')
            for o in meshes:
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.join()
            meshes = [o for o in bpy.data.objects if o.type == 'MESH']
        # Normalize to human height in case the FBX uses cm units.
        zs = [(o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices]
        h = max(zs) - min(zs)
        if h > 5 or h < 0.5:
            s = 1.65 / max(h, 0.001)
            for o in meshes + [o for o in bpy.data.objects if o.type == 'ARMATURE']:
                if o.parent is None:
                    o.matrix_world = Matrix.Scale(s, 4) @ o.matrix_world
            bpy.context.view_layer.update()
        # Unity FBX doesn't embed textures: bind each material to the _D PNG
        # named in its MAT_*.json so convert_materials has a DiffuseSampler.
        src_dir = Path(source).parent
        import re as _re
        for mat in bpy.data.materials:
            if not mat or not mat.node_tree:
                continue
            node = mat.node_tree.nodes.get('mmd_base_tex')
            if node is None:
                node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                node.name = 'mmd_base_tex'
            tex = None
            for jf in src_dir.rglob(mat.name.split('.')[0] + '*.json'):
                m = _re.search(r'"Name"\s*:\s*"([^"]+_D)"',
                               jf.read_text('utf-8', 'replace'))
                if m:
                    tex = m.group(1)
                    break
            if tex is None:
                low = mat.name.lower()
                tex = ('CampusLead_Face_D' if any(k in low for k in ('face', 'eye', 'brow', 'mouth'))
                       else 'CampusLead_Body_Map2_D' if 'body_2' in low
                       else 'CampusLead_Body_Map1_D')
            png = next(src_dir.rglob(tex + '.png'), None)
            if png:
                node.image = bpy.data.images.load(str(png), check_existing=True)
        # Merge the main atlases into ONE combined 2048² image (each atlas in
        # a 1024² quadrant) and remap the affected UVs. Downstream every
        # component then has a single texture — no per-part UV gymnastics.
        ATLASES = {n: (i % 2, i // 2) for i, n in enumerate(
            ('CampusLead_Body_Map1_D', 'CampusLead_Body_Map2_D', 'CampusLead_Face_D'))}
        used_atlases = {}
        for mat in bpy.data.materials:
            node = mat.node_tree.nodes.get('mmd_base_tex') if mat and mat.node_tree else None
            stem = Path(node.image.filepath).stem if node and node.image else ''
            if stem in ATLASES:
                used_atlases[stem] = node
        if used_atlases:
            from PIL import Image as _PILImage
            canvas = _PILImage.new('RGBA', (2048, 2048), (0, 0, 0, 255))
            quad = {}
            for stem, node in used_atlases.items():
                img = _PILImage.open(node.image.filepath).convert('RGBA').resize((1024, 1024))
                qx, qy = ATLASES[stem]
                # Clothes atlas goes in at ~50% alpha so the cutout shader
                # renders the outfit as a see-through layer.
                canvas.paste(img, (qx * 1024, qy * 1024))
                # PIL pastes top-left-origin; Blender UV v is bottom-up and
                # gets flipped to DDS v-down on export — mirror the row.
                quad[stem] = (qx * 0.5, (1 - qy) * 0.5)
            merged_path = ROOT / 'work' / 'campuslead_merged_d.png'
            merged_path.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(merged_path)
            merged_img = bpy.data.images.load(str(merged_path), check_existing=True)
            uv = meshes[0].data.uv_layers[0]
            # Hair-weighted verts: bangs hang below the head-box, so spatial
            # tests miss them — a vertex driven by a *Hair* bone is the
            # reliable signal.
            hair_groups = {g.index for g in meshes[0].vertex_groups
                           if 'hair' in g.name.lower()}
            hair_verts = {v.index for v in meshes[0].data.vertices
                          if any(g.group in hair_groups for g in v.groups)}
            for mat_i, mat in enumerate(meshes[0].data.materials):
                node = mat.node_tree.nodes.get('mmd_base_tex') if mat and mat.node_tree else None
                stem = Path(node.image.filepath).stem if node and node.image else ''
                if stem not in quad:
                    continue
                ox, oy = quad[stem]
                m1 = quad.get('CampusLead_Body_Map1_D')
                for p in meshes[0].data.polygons:
                    if p.material_index != mat_i:
                        continue
                    # Faces authored against Map1's hair area can hang on the
                    # Body_2 (Map2) slot — remap them to the Map1 quadrant or
                    # the bangs sample clothing pixels.
                    if (m1 and stem == 'CampusLead_Body_Map2_D'
                            and all(v in hair_verts for v in p.vertices)):
                        ox2, oy2 = m1
                    else:
                        ox2, oy2 = ox, oy
                    for li in p.loop_indices:
                        c = uv.data[li].uv
                        c.x = ox2 + c.x * 0.5
                        c.y = oy2 + c.y * 0.5
                node.image = merged_img
    else:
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
    # Split the mesh into GTA component parts. The .ymt picks one drawable per
    # component and applies that component's texture -- a whole-body mesh in
    # every slot renders four copies of the body and the .ymt's texture index
    # then paints one texture across all of it.
    import bmesh
    vg_names = [g.name for g in mesh.vertex_groups]
    LOWER = ('thigh', 'calf', 'foot', 'toe', 'pelvis', 'root')

    def dominant(v):
        if not v.groups:
            return ''
        g = max(v.groups, key=lambda g: g.weight)
        return vg_names[g.group].lower()

    def diffuse_stem(mat):
        node = mat.node_tree.nodes.get('DiffuseSampler') if mat and mat.node_tree else None
        img = getattr(node, 'image', None)
        if not img:
            return ''
        return Path(img.filepath_raw or img.filepath or img.name).stem.lower()

    HEADBONES = ('head', 'neck')
    HAIR_WORDS = ('hair', '髪', '毛', '前髪', '横髪', '後髪', 'ツインテ', 'twin',
                  '发', 'hl')
    HEAD_WORDS = ('颜', '面', '眼', '眉', '睫', '目', '口', '舌', '唇', '脸',
                  'face', 'eye', 'mayu', 'mouth', 'tooth')
    LOWR_WORDS = ('腿', '足', '膝', '脚', '靴', '袜', 'leg', 'foot', 'shoe', 'sock')
    lower_flags = [any(m in dominant(v) for m in LOWER) for v in mesh.data.vertices]
    head_flags = [any(m in dominant(v) for m in HEADBONES) for v in mesh.data.vertices]
    hair_flags = ['hair' in dominant(v) or '髪' in dominant(v)
                  for v in mesh.data.vertices]
    face_part = []
    for poly in mesh.data.polygons:
        mat = mesh.data.materials[poly.material_index] \
            if poly.material_index < len(mesh.data.materials) else None
        stem = diffuse_stem(mat)
        mname = (mat.name if mat else '').lower()
        part = None
        if 'hair' in stem or any(w in mname for w in HAIR_WORDS):
            part = 'hair'
        elif 'face' in stem or 'eye' in stem or 'head' in stem \
                or any(w in mname for w in HEAD_WORDS):
            part = 'head'
        elif any(w in mname for w in LOWR_WORDS):
            part = 'lowr'
        else:
            lowers = sum(1 for vi in poly.vertices if lower_flags[vi])
            heads = sum(1 for vi in poly.vertices if head_flags[vi])
            hairs = sum(1 for vi in poly.vertices if hair_flags[vi])
            if hairs * 2 > len(poly.vertices):
                part = 'hair'
            elif lowers * 2 > len(poly.vertices):
                part = 'lowr'
            elif heads * 2 > len(poly.vertices):
                part = 'head'
            else:
                part = 'uppr'
        face_part.append(part)

    # Every component renders with a single .ymt-picked diffuse, so detail
    # materials (eyes='4', tail='3', etc.) can never bind their own texture.
    # Remap each detail material's UVs into a reserved strip of the component
    # texture and record the rect -> build_ytd composites the detail texture
    # into that strip.
    RECT_SLOTS = [(0.90, 0.00, 0.99, 0.24), (0.90, 0.25, 0.99, 0.49),
                  (0.90, 0.50, 0.99, 0.74), (0.90, 0.75, 0.99, 0.99)]
    part_uv_rects = {}
    part_meshes = {}
    # "Transparent clothes" = drop the uniform but keep the accessories on the
    # same material (boots, wristbands, flowers). The outfit is the big
    # connected island of Body_2 faces; accessories are small islands.
    clothes_drop = set()
    if MODEL == 'derezhina':
        b2 = {i for i, m in enumerate(mesh.data.materials)
              if 'body_2' in m.name.lower()}
        adj = defaultdict(set)
        edge_faces = defaultdict(list)
        for p in mesh.data.polygons:
            if p.material_index in b2:
                for e in p.edge_keys:
                    edge_faces[e].append(p.index)
        for e, fs in edge_faces.items():
            for a in fs:
                adj[a].update(x for x in fs if x != a)
        seen = set()
        islands = []
        for p in mesh.data.polygons:
            if p.index in seen or p.material_index not in b2:
                continue
            stack, isl = [p.index], set()
            while stack:
                f = stack.pop()
                if f in isl:
                    continue
                isl.add(f)
                stack.extend(adj[f] - isl)
            islands.append(isl)
            seen |= isl
        for isl in islands:
            if len(isl) >= 400:
                clothes_drop |= isl
        # Body_1 = skin + the blue underlayer (shorts/collar). Keep only the
        # largest island (the skin body); smaller islands are garments.
        b1 = {i for i, m in enumerate(mesh.data.materials)
              if 'body_1' in m.name.lower()}
        edge_faces = defaultdict(list)
        for p in mesh.data.polygons:
            if p.material_index in b1:
                for e in p.edge_keys:
                    edge_faces[e].append(p.index)
        adj1 = defaultdict(set)
        for e, fs in edge_faces.items():
            for a in fs:
                adj1[a].update(x for x in fs if x != a)
        seen, islands1 = set(), []
        for p in mesh.data.polygons:
            if p.index in seen or p.material_index not in b1:
                continue
            stack, isl = [p.index], set()
            while stack:
                f = stack.pop()
                if f in isl:
                    continue
                isl.add(f)
                stack.extend(adj1[f] - isl)
            islands1.append(isl)
            seen |= isl
        if len(islands1) > 1:
            biggest = max(islands1, key=len)
            for isl in islands1:
                if isl is not biggest:
                    clothes_drop |= isl
    for part in ('head', 'hair', 'uppr', 'lowr'):
        data = mesh.data.copy()
        bm = bmesh.new()
        bm.from_mesh(data)
        SKIP_MATS = ('hairshadow',)
        to_del = [f for f in bm.faces if face_part[f.index] != part
                or f.index in clothes_drop
                or any(s in data.materials[f.material_index].name.lower() for s in SKIP_MATS)]
        bmesh.ops.delete(bm, geom=to_del, context='FACES')
        bm.to_mesh(data)
        bm.free()
        counts = {}
        for p in data.polygons:
            counts[p.material_index] = counts.get(p.material_index, 0) + 1
        # The part's dominant material keeps full-atlas UVs; details are
        # squeezed into strips. Face-area parts must let the semantic
        # material win even when neck/skin faces outnumber it, or the face
        # atlas gets crushed into a 46px strip.
        PART_FIRST = {'head': ('face', '面', '颜')}
        stems_by_i = {i: diffuse_stem(m) for i, m in enumerate(data.materials)
                      if counts.get(i)}
        dom_i = next((i for kw in PART_FIRST.get(part, ())
                      for i, st in stems_by_i.items() if kw in st),
                     (max(counts, key=counts.get) if counts else -1))
        dom_stem = stems_by_i.get(dom_i, '') if dom_i >= 0 else ''
        detail_mats = []
        for i, m in enumerate(data.materials):
            st = diffuse_stem(m)
            if i != dom_i and st and st != dom_stem and counts.get(i):
                detail_mats.append((i, st))
        rects = {}
        detail_stems = [st for _, st in detail_mats]
        # Atlases are pre-merged into one combined image at convert time —
        # no per-part UV remapping needed.
        if False and detail_mats:
            uv = data.uv_layers[0]
            for mi, (mat_i, st) in enumerate(detail_mats):
                u0, v0, u1, v1 = RECT_SLOTS[min(mi, len(RECT_SLOTS) - 1)]
                rects[st] = [u0, v0, u1, v1]
                us, vs = [], []
                for p in data.polygons:
                    if p.material_index != mat_i:
                        continue
                    for li in p.loop_indices:
                        us.append(uv.data[li].uv.x)
                        vs.append(uv.data[li].uv.y)
                if not us:
                    continue
                su = (u1 - u0) / max(1e-6, max(us) - min(us))
                sv = (v1 - v0) / max(1e-6, max(vs) - min(vs))
                for p in data.polygons:
                    if p.material_index != mat_i:
                        continue
                    for li in p.loop_indices:
                        c = uv.data[li].uv
                        c.x = u0 + (c.x - min(us)) * su
                        c.y = v0 + (c.y - min(vs)) * sv
        part_uv_rects[part] = {'dominant': dom_stem, 'rects': rects,
                               'details': detail_stems}
        if len(data.polygons) == 0:
            # An empty slot still gets picked by the .ymt -- give it a
            # degenerate triangle (with full vertex format) rather than an
            # empty drawable.
            data.clear_geometry()
            data.from_pydata([(0, 0, 0)] * 3, [], [(0, 1, 2)])
            if not data.uv_layers:
                data.uv_layers.new(name='UVMap 0')
            for cname, ccol in (('Color 1', (1, 1, 1, 1)), ('Color 2', (0, 0, 0, 1))):
                attr = data.color_attributes.get(cname) or data.color_attributes.new(
                    name=cname, type='BYTE_COLOR', domain='CORNER')
                for value in attr.data:
                    value.color = ccol
        part_meshes[part] = data
    (ROOT / 'work/part_uv_rects.json').write_text(
        json.dumps(part_uv_rects, indent=2), encoding='utf-8')
    print('PARTS', {p: len(d.polygons) for p, d in part_meshes.items()})

    # --- tail cloth physics -------------------------------------------------
    # The tail (material stem '3') becomes a CHARACTER_CLOTH_MESH physics mesh:
    # root verts pinned near the head joint, the rest simulated with verlet
    # edges, collision capsules on the thighs. The rendered drawable verts get
    # the CLOTH vertex group + ped cloth shader so the sim drives them.
    from Sollumz.ydr.cloth import ClothAttr
    tail_mi = next((i for i, m in enumerate(mesh.data.materials)
                    if diffuse_stem(m) == '3'), -1)
    tail_part = None
    tail_cloth_data = None
    tail_groups = None
    pin_verts = set()
    if tail_mi >= 0:
        tail_part = next((face_part[p.index] for p in mesh.data.polygons
                          if p.material_index == tail_mi), None)
        cdata = mesh.data.copy()
        bm = bmesh.new()
        bm.from_mesh(cdata)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces
                                   if f.material_index != tail_mi],
                         context='FACES')
        bm.to_mesh(cdata)
        bm.free()
        cdata.materials.clear()
        if len(cdata.vertices) > 254:
            # cloth cap is 254 verts; collapse the densest area by merging
            # verts under a small threshold until it fits.
            while len(cdata.vertices) > 254:
                before = len(cdata.vertices)
                bm = bmesh.new()
                bm.from_mesh(cdata)
                bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.004)
                bm.to_mesh(cdata)
                bm.free()
                if len(cdata.vertices) >= before:
                    break
        tail_cloth_data = cdata
        # copy the SKEL skin weights so the cloth binds to bones
        tail_groups = {}
        for v in mesh.data.vertices:
            for g in v.groups:
                nm = mesh.vertex_groups[g.group].name
                if nm.startswith('SKEL_') and g.weight > 0.05:
                    if v.index < len(cdata.vertices):
                        tail_groups.setdefault(nm, []).append((v.index, g.weight))
        # Ped cloth shader so the game drives the tail verts from the sim.
        tail_mat = mesh.data.materials[tail_mi]
        if tail_mat is not None and hasattr(tail_mat, 'shader_properties'):
            tail_mat.shader_properties.filename = \
                'ped_hair_cutout_alpha_cloth.sps'
        head_world = (target.matrix_world @
                      target.data.bones['SKEL_Head'].matrix_local).translation
        arm_inv = target.matrix_world.inverted()
        by_head = sorted(range(len(cdata.vertices)),
                         key=lambda vi: (arm_inv @ head_world - cdata.vertices[vi].co).length)
        pin_verts = set(by_head[:max(3, len(by_head) // 8)])
        pin_attr = cdata.attributes.new(ClothAttr.PINNED, 'INT', 'POINT')
        w_attr = cdata.attributes.new(ClothAttr.VERTEX_WEIGHT, 'FLOAT', 'POINT')
        for vi in range(len(cdata.vertices)):
            pin_attr.data[vi].value = 1 if vi in pin_verts else 0
            w_attr.data[vi].value = 0.0025
    print('TAIL', tail_part, 'verts', len(tail_cloth_data.vertices)
          if tail_cloth_data else 0, 'pinned', len(pin_verts))

    # The .ymt overrides the first N shader slots per component with a
    # convention-built name ({part}_diff_{idx}_{letter}_{variant}) that the
    # .ytd maps to rice data. Shaders past N keep their own names and resolve
    # their own rice textures -- so eye/detail materials must sit past the
    # covered indices. Order materials: dominant first, detail/eye last.
    # Slots are matched by hash: imported template drawables are anonymous
    # 'hash_XXXX' names, not 'head_000_r' strings.
    HASH_PART = {
        name_to_hash('hash_976fbf04'): 'head', name_to_hash('hash_a1286be2'): 'head',
        name_to_hash('hash_e439ca4f'): 'hair', name_to_hash('hash_ac5ffc0c'): 'hair',
        name_to_hash('hash_57aff7fb'): 'uppr', name_to_hash('hash_2a94b00e'): 'uppr',
        name_to_hash('hash_0739fe07'): 'lowr', name_to_hash('hash_ad5b91cf'): 'lowr'}
    for drawable in upper:
        model = mesh.copy()
        # Strip Blender's '.NNN' duplicate-name suffix before hashing.
        h = name_to_hash(drawable.name.split('.')[0])
        part = HASH_PART.get(h, 'uppr')
        part_data = part_meshes.get(part) or part_meshes['uppr']
        model.data = part_data.copy()
        if len(part_data.polygons) <= 1:
            group = model.vertex_groups.get('SKEL_Pelvis') \
                or model.vertex_groups.new(name='SKEL_Pelvis')
            group.add([0, 1, 2], 1, 'REPLACE')
        counts = {}
        for p in model.data.polygons:
            counts[p.material_index] = counts.get(p.material_index, 0) + 1
        mats = list(model.data.materials)
        ordered = sorted(range(len(mats)), key=lambda i: -counts.get(i, 0))
        dom = ordered[0]
        rest = ordered[1:]
        order = [dom]
        # The .ymt overrides the first N shader slots with the component's
        # convention texture. Pad every covered slot with a duplicate of the
        # dominant material so ALL real detail materials (eyes='4', tail='3',
        # eyebrows) sit past the override zone and keep their own textures.
        while len(order) < 6:
            dup = mats[dom].copy()
            model.data.materials.append(dup)
            dup_i = len(model.data.materials) - 1
            dom_faces = [p for p in model.data.polygons
                         if p.material_index == order[-1]]
            if dom_faces:
                min(dom_faces, key=lambda p: p.area).material_index = dup_i
            order.append(dup_i)
            mats = list(model.data.materials)
        order += rest
        remap = {old: new for new, old in enumerate(order)}
        for p in model.data.polygons:
            p.material_index = remap[p.material_index]
        reordered = [mats[i] for i in order]
        for _ in range(len(model.data.materials)):
            model.data.materials.pop(index=0)
        for m in reordered:
            model.data.materials.append(m)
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
        if part == tail_part and tail_cloth_data is not None:
            # Flag the rendered tail verts as cloth-driven.
            cloth_vg = model.vertex_groups.get('CLOTH') \
                or model.vertex_groups.new(name='CLOTH')
            tail_vs = sorted({vi for p in model.data.polygons
                              if p.material_index < len(model.data.materials)
                              and model.data.materials[p.material_index]
                              and diffuse_stem(
                                  model.data.materials[p.material_index]) == '3'
                              for vi in p.vertices})
            if tail_vs:
                cloth_vg.add(tail_vs, 1.0, 'REPLACE')
            # Physics mesh + thigh collision capsules under this drawable.
            cloth = bpy.data.objects.new(MODEL + '_tail_cloth', tail_cloth_data)
            bpy.context.collection.objects.link(cloth)
            cloth.sollum_type = SollumType.CHARACTER_CLOTH_MESH
            cloth.parent = drawable
            cloth.matrix_parent_inverse.identity()
            for gname, ws in tail_groups.items():
                g = cloth.vertex_groups.new(name=gname)
                for vi, w in ws:
                    g.add([vi], w, 'REPLACE')
            # Bigger, lazier swings: heavier cloth + stronger wind response.
            drawable.drawable_properties.char_cloth.weight = 0.02
            drawable.drawable_properties.char_cloth.wind_scale = 3.0
            comp = bpy.data.objects.new(MODEL + '_tail_bounds', None)
            bpy.context.collection.objects.link(comp)
            comp.sollum_type = SollumType.BOUND_COMPOSITE
            comp.parent = cloth
            for bn in ('SKEL_L_Thigh', 'SKEL_R_Thigh'):
                seg = 8
                r, hl = 0.045, 0.16
                vs, fs = [], []
                import math
                for y in (-hl, hl):
                    for i in range(seg):
                        a = 2 * math.pi * i / seg
                        vs.append((r * math.cos(a), y, r * math.sin(a)))
                for i in range(seg):
                    j = (i + 1) % seg
                    fs.append((i, j, seg + j, seg + i))
                cdata2 = bpy.data.meshes.new('cap_' + bn)
                cdata2.from_pydata(vs, [], fs)
                cap = bpy.data.objects.new('cap_' + bn, cdata2)
                bpy.context.collection.objects.link(cap)
                cap.sollum_type = SollumType.BOUND_CAPSULE
                cap.parent = comp
                bone_head = target.data.bones[bn].head_local
                cap.location = bone_head
                cap.rotation_euler = (math.pi / 2, 0, 0)
                from Sollumz.tools.blenderhelper import add_child_of_bone_constraint
                add_child_of_bone_constraint(cap, target, bn)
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
