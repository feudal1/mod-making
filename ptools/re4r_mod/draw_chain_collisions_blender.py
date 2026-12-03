import bpy
import json
import os
from mathutils import Vector

SHAPES_JSON = r"E:\code\ts-assistant\public\modref\chain_collision_shapes.json"
OUT_BLEND = r"E:\mod_make\RE4_Aha\run\viewer_chain_collision.blend"
OUT_PNG = r"E:\mod_make\RE4_Aha\run\chain_collision_preview.png"


def make_mat(name, color):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        if "Base Color" in bsdf.inputs:
            bsdf.inputs["Base Color"].default_value = color
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = color[3]
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (color[0], color[1], color[2], 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 0.35
    try:
        mat.surface_render_method = "DITHERED"
    except Exception:
        try:
            mat.blend_method = "BLEND"
        except Exception:
            pass
    return mat


def move_to_collection(obj, coll):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)


def finish_obj(obj, coll, mat, color, meta):
    move_to_collection(obj, coll)
    if mat:
        obj.data.materials.append(mat)
    obj.color = color
    obj.display_type = "WIRE"
    obj.show_in_front = True
    for k, v in meta.items():
        obj[k] = v
    return obj


def joint_matrix(arm, name):
    bone = arm.data.bones.get(name)
    if bone is None:
        return None
    return arm.matrix_world @ bone.matrix_local


def joint_point(arm, name, offset):
    mat = joint_matrix(arm, name)
    if mat is None:
        return None
    off = Vector((offset[0] or 0, offset[1] or 0, offset[2] or 0)) if offset else Vector((0, 0, 0))
    return mat.translation + mat.to_3x3() @ off


def add_sphere(center, radius, name, coll, mat, color, meta):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=radius, location=center)
    obj = bpy.context.object
    obj.name = name
    return finish_obj(obj, coll, mat, color, meta)


def add_capsule(p0, p1, radius, end_radius, tapered, name, coll, mat, color, meta):
    direction = p1 - p0
    length = direction.length
    if length < 1e-5:
        return []
    mid = (p0 + p1) * 0.5
    quat = direction.to_track_quat("Z", "Y")
    made = []

    if tapered:
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=radius, radius2=end_radius, depth=length, location=mid)
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=length, location=mid)
    shaft = bpy.context.object
    shaft.name = name + "_shaft"
    shaft.rotation_mode = "QUATERNION"
    shaft.rotation_quaternion = quat
    finish_obj(shaft, coll, mat, color, meta)
    made.append(shaft)

    r1 = end_radius if tapered else radius
    for suffix, point, rad in (("start", p0, radius), ("end", p1, r1)):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rad, location=point)
        cap = bpy.context.object
        cap.name = f"{name}_{suffix}"
        finish_obj(cap, coll, mat, color, meta)
        made.append(cap)
    return made


def color_for(c):
    joint = c.get("joint") or ""
    pair = c.get("pairJoint") or ""
    if joint == "Head":
        return (1.0, 0.05, 0.05, 0.34), "red"
    if "Thigh" in joint or "Shin" in joint or "Thigh" in pair or "Shin" in pair:
        return (0.05, 0.35, 1.0, 0.30), "blue"
    if "Arm" in joint or "Hand" in joint or "Arm" in pair or "Hand" in pair:
        return (0.05, 1.0, 0.20, 0.28), "green"
    return (1.0, 0.65, 0.02, 0.27), "yellow"


def clear_old():
    for coll_name in ("ChainCollision_00", "ChainCollision_20"):
        coll = bpy.data.collections.get(coll_name)
        if coll:
            for obj in list(coll.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(coll)


def main():
    with open(SHAPES_JSON, "r", encoding="utf-8") as f:
        defs = json.load(f)

    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is None:
        raise RuntimeError("no armature")

    clear_old()
    root = bpy.context.scene.collection
    coll00 = bpy.data.collections.new("ChainCollision_00")
    coll20 = bpy.data.collections.new("ChainCollision_20")
    root.children.link(coll00)
    root.children.link(coll20)
    coll20.hide_viewport = True
    coll20.hide_render = True

    mats = {
        "red": make_mat("Collision_Head_Red", (1.0, 0.05, 0.05, 0.34)),
        "blue": make_mat("Collision_Leg_Blue", (0.05, 0.35, 1.0, 0.30)),
        "green": make_mat("Collision_Arm_Green", (0.05, 1.0, 0.20, 0.28)),
        "yellow": make_mat("Collision_Body_Yellow", (1.0, 0.65, 0.02, 0.27)),
    }

    total = 0
    missing = []
    for chain in defs.get("chains", []):
        chain_file = chain.get("file") or ""
        target_coll = coll20 if "_20" in chain_file else coll00
        for index, c in enumerate(chain.get("collisions", [])):
            color, color_name = color_for(c)
            meta = {
                "chain": chain_file,
                "joint": c.get("joint") or "",
                "pairJoint": c.get("pairJoint") or "",
                "shape": c.get("shape") or 0,
                "collisionFilterFlags": c.get("flags"),
            }
            base_name = f"COL_{'20' if '_20' in chain_file else '00'}_{index:02d}_{c.get('joint')}"
            shape = c.get("shape")
            if shape == 1:
                center = joint_point(arm, c.get("joint"), c.get("pos"))
                if center is None:
                    missing.append(c.get("joint"))
                    continue
                add_sphere(center, c.get("radius") or 0.02, base_name + "_sphere", target_coll, mats[color_name], color, meta)
                total += 1
            else:
                p0 = joint_point(arm, c.get("joint"), c.get("pos"))
                p1 = joint_point(arm, c.get("pairJoint"), c.get("pairPos"))
                if p0 is None or p1 is None:
                    missing.append((c.get("joint"), c.get("pairJoint")))
                    continue
                tapered = shape == 5
                total += len(add_capsule(
                    p0,
                    p1,
                    c.get("radius") or 0.02,
                    c.get("endRadius") or c.get("radius") or 0.02,
                    tapered,
                    base_name + "_capsule",
                    target_coll,
                    mats[color_name],
                    color,
                    meta,
                ))

    # Camera/render preview. The source blend already has a front camera named Cam.
    scene = bpy.context.scene
    cam = bpy.data.objects.get("Cam")
    if cam:
        scene.camera = cam
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 700
    scene.render.resolution_y = 700
    scene.render.resolution_percentage = 100
    scene.render.filepath = OUT_PNG
    scene.render.film_transparent = False
    try:
        scene.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
    except Exception as exc:
        print("RENDER_FAILED", exc)

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("COLLISION_BLEND_SAVED", OUT_BLEND, "objects", total, "missing", missing)


main()
