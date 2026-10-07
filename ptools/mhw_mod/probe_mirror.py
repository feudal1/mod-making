"""List every PMX texture slot, including sphere maps the atlas skipped."""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout.reconfigure(encoding="utf-8")

import write_back

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=write_back.find_pmx(), scale=1.0, types={"MESH", "ARMATURE"})
mesh = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")

print("--- images ---")
for img in bpy.data.images:
    print(f"IMG {img.name} size={img.size[:]}")

print("--- materials ---")
for mat in mesh.data.materials:
    if mat is None:
        continue
    mmd = getattr(mat, "mmd_material", None)
    sphere = ""
    if mmd is not None:
        sphere = f"sphere_type={getattr(mmd, 'sphere_texture_type', '')} enabled={getattr(mmd, 'enabled_sphere_texture', '')}"
    nodes = []
    if mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                nodes.append(node.image.name)
    print(f"MAT {mat.name} {sphere} nodes={nodes}")
