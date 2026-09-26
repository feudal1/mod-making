"""Render the saved transfer pose, with the actual PSK pose bones overlaid."""
import bpy
import math
from mathutils import Vector

folder = 'E:/mod_make/typhoea_sifu/pose_fix/'
bpy.ops.wm.open_mainfile(filepath=folder + 'aligned_T_pose.blend')
arm = bpy.data.objects['Armature']
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
source = bpy.data.objects['ref_source_mesh']
target = next(o for o in meshes if o != source)
for slot in target.material_slots:
    material = slot.material
    if not material or not material.use_nodes:
        continue
    image = next((n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'T_actor' in n.image.name and n.image.has_data),None)
    if image:
        material.node_tree.nodes.clear()
        out = material.node_tree.nodes.new('ShaderNodeOutputMaterial')
        shader = material.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
        texture = material.node_tree.nodes.new('ShaderNodeTexImage')
        texture.image = image
        material.node_tree.links.new(texture.outputs[0],shader.inputs['Base Color'])
        material.node_tree.links.new(shader.outputs[0],out.inputs[0])
        shader.inputs['Roughness'].default_value = 0.85

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 32
scene.render.resolution_x = 1100
scene.render.resolution_y = 1100
scene.render.resolution_percentage = 100
world = bpy.data.worlds.new('Pose proof world')
scene.world = world
world.use_nodes = True
next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND').inputs[0].default_value = (0.12, 0.14, 0.18, 1)
next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND').inputs[1].default_value = 0.8
cd = bpy.data.cameras.new('Proof camera')
cam = bpy.data.objects.new('Proof camera', cd)
scene.collection.objects.link(cam)
cam.location = (0, -400, 100)
cam.rotation_euler = (math.pi/2, 0, 0)
cd.type = 'ORTHO'
cd.ortho_scale = 235
scene.camera = cam
ld = bpy.data.lights.new('Proof light','AREA')
light = bpy.data.objects.new('Proof light',ld)
scene.collection.objects.link(light)
light.location = (0,-200,230)
light.rotation_euler = (Vector((0,0,100))-light.location).to_track_quat('-Z','Y').to_euler()
ld.energy = 300000
ld.size = 200
mat = bpy.data.materials.new('Actual PSK bones cyan')
mat.use_nodes = True
nodes = mat.node_tree.nodes
nodes.clear()
out = nodes.new('ShaderNodeOutputMaterial')
emission = nodes.new('ShaderNodeEmission')
emission.inputs[0].default_value = (0.0,1.0,1.0,1)
mat.node_tree.links.new(emission.outputs[0],out.inputs[0])
for side in ('l','r'):
    names = ['upperarm_'+side,'lowerarm_'+side,'hand_'+side]
    points = [arm.matrix_world @ arm.pose.bones[n].head for n in names]
    curve = bpy.data.curves.new('Actual shoulder elbow wrist '+side,'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = 0.35
    spline = curve.splines.new('POLY')
    spline.points.add(2)
    for p,co in zip(spline.points,points):
        p.co = (co.x,-70,co.z,1)
    obj = bpy.data.objects.new(curve.name,curve)
    scene.collection.objects.link(obj)
    curve.materials.append(mat)
for obj, name in [(source,'psk_T_pose'), (target,'mmd_T_pose')]:
    for mesh in meshes:
        mesh.hide_render = mesh != obj
    scene.render.filepath = folder + name + '.png'
    bpy.ops.render.render(write_still=True)
for mesh in meshes:
    mesh.hide_render = False
arm.show_in_front = True
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.context.view_layer.update()
result = {'status':'success','images':[folder+'psk_T_pose.png',folder+'mmd_T_pose.png']}
