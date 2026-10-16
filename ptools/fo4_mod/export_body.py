"""Blender-side: bind the PMX mesh to the Fallout 4 skeleton and export a nif.

Run with:
  blender --background --python export_body.py -- manifest.json out.nif
"""
import json
import os
import re
import sys
import traceback

import bpy
from mathutils import Vector


DIRECT = {
    "下半身": "Pelvis",
    "上半身": "SPINE1",
    "上半身2": "SPINE2",
    "上半身1": "Chest",
    "上半身3": "Chest",
    "首": "Neck",
    "頭": "HEAD",
    "左肩": "LArm_Collarbone",
    "左腕": "LArm_UpperArm",
    "左ひじ": "LArm_ForeArm1",
    "左手首": "LArm_Hand",
    "右肩": "RArm_Collarbone",
    "右腕": "RArm_UpperArm",
    "右ひじ": "RArm_ForeArm1",
    "右手首": "RArm_Hand",
    "左足": "LLeg_Thigh",
    "左足D": "LLeg_Thigh",
    "左ひざ": "LLeg_Calf",
    "左ひざD": "LLeg_Calf",
    "左足首": "LLeg_Foot",
    "左足首D": "LLeg_Foot",
    "左足先EX": "LLeg_Toe1",
    "左つま先": "LLeg_Toe1",
    "右足": "RLeg_Thigh",
    "右足D": "RLeg_Thigh",
    "右ひざ": "RLeg_Calf",
    "右ひざD": "RLeg_Calf",
    "右足首": "RLeg_Foot",
    "右足首D": "RLeg_Foot",
    "右足先EX": "RLeg_Toe1",
    "右つま先": "RLeg_Toe1",
}

_FINGER = re.compile(r"([左右])(親指|人指|中指|薬指|小指)([0-9０-９])")
_DIGIT = {"親指": "1", "人指": "2", "中指": "3", "薬指": "4", "小指": "5"}
_FW = str.maketrans("０１２３４５６７８９", "0123456789")


def log(lines, msg):
    lines.append(str(msg))
    print(msg)


def map_bone(name, fo4_names):
    dest = DIRECT.get(name)
    if dest is None and ("腕捩" in name or "手捩" in name):
        side = "L" if "左" in name else "R" if "右" in name else ""
        if side:
            dest = f"{side}Arm_UpperArm" if "腕捩" in name else f"{side}Arm_ForeArm1"
    if dest is None:
        match = _FINGER.search(name)
        if match:
            side = "L" if match.group(1) == "左" else "R"
            digit = _DIGIT[match.group(2)]
            joint = int(match.group(3).translate(_FW)) + 1
            joint = min(3, max(1, joint))
            dest = f"{side}Arm_Finger{digit}{joint}"
    if dest in fo4_names:
        return dest
    return None


def resolve(name, parents, fo4_names, cache):
    if name in cache:
        return cache[name]
    seen = set()
    cur = name
    while cur and cur not in seen:
        seen.add(cur)
        dest = map_bone(cur, fo4_names)
        if dest:
            cache[name] = dest
            return dest
        cur = parents.get(cur)
    cache[name] = "Pelvis"
    return "Pelvis"


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    manifest_path, out_nif, skel_nif, pmx_path = argv
    lines = []
    out_dir = os.path.dirname(out_nif)
    os.makedirs(out_dir, exist_ok=True)
    log_path = os.path.join(out_dir, "export_log.txt")

    try:
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.preferences.addon_enable(module="io_scene_nifly")
        bpy.ops.preferences.addon_enable(module="mmd_tools")

        before = {obj.name for obj in bpy.data.objects}
        bpy.ops.import_scene.pynifly(
            filepath=skel_nif,
            blender_xf=True,
            rename_bones=False,
            rename_bones_niftools=False,
            create_bones=False,
            import_animations=False,
            import_collisions=False,
            import_tris=False,
            import_cutpoints=False,
            rotate_bones_pretty=False,
        )
        fo4_arm = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE" and obj.name not in before)
        fo4_arm["PYN_GAME"] = "FO4"
        fo4_names = {bone.name for bone in fo4_arm.data.bones}
        log(lines, f"fo4 bones {len(fo4_names)}")

        before = {obj.name for obj in bpy.data.objects}
        bpy.ops.mmd_tools.import_model(
            filepath=pmx_path,
            files=[{"name": os.path.basename(pmx_path)}],
            directory=os.path.dirname(pmx_path),
            types={"MESH", "ARMATURE"},
            scale=1.0,
            rename_bones=False,
            clean_model=False,
            remove_doubles=False,
            import_adduv2_as_vertex_colors=False,
            fix_ik_links=False,
            apply_bone_fixed_axis=False,
        )
        imported = [obj for obj in bpy.data.objects if obj.name not in before]
        mmd_arm = next(obj for obj in imported if obj.type == "ARMATURE")
        src = next(obj for obj in imported if obj.type == "MESH")
        root = src.parent.parent if src.parent and src.parent.parent else src.parent
        log(lines, f"src {src.name} verts {len(src.data.vertices)} mats {len(src.data.materials)} uv {[u.name for u in src.data.uv_layers]}")
        if len(src.data.materials) != len(manifest["materials"]):
            raise RuntimeError(f"material count {len(src.data.materials)} != manifest {len(manifest['materials'])}")

        head = mmd_arm.data.bones.get("頭")
        pelvis = mmd_arm.data.bones.get("下半身")
        if head is None or pelvis is None:
            raise RuntimeError("PMX is missing 頭 or 下半身")

        def bone_world(arm, bone):
            return arm.matrix_world @ bone.head_local

        # Scale so the top of the mesh sits near a Fallout body height, then plant the feet.
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_src = src.evaluated_get(depsgraph)
        eval_mesh = eval_src.to_mesh()
        sample = [eval_src.matrix_world @ v.co for v in eval_mesh.vertices]
        eval_src.to_mesh_clear()
        top = max(v.z for v in sample)
        scale = 13.4 / top if top else 1.0
        if root is None:
            root = mmd_arm
        root.scale = Vector((scale, scale, scale))
        bpy.context.view_layer.update()
        pelvis_w = bone_world(mmd_arm, pelvis)
        fo4_pelvis = bone_world(fo4_arm, fo4_arm.data.bones["Pelvis"])
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_src = src.evaluated_get(depsgraph)
        eval_mesh = eval_src.to_mesh()
        bottoms = [(eval_src.matrix_world @ v.co).z for v in eval_mesh.vertices]
        eval_src.to_mesh_clear()
        root.location = Vector((
            fo4_pelvis.x - pelvis_w.x,
            fo4_pelvis.y - pelvis_w.y,
            -min(bottoms),
        ))
        bpy.context.view_layer.update()

        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_src = src.evaluated_get(depsgraph)
        eval_mesh = eval_src.to_mesh()
        coords = [tuple(eval_src.matrix_world @ v.co) for v in eval_mesh.vertices]
        eval_src.to_mesh_clear()
        zs = [c[2] for c in coords]
        log(lines, f"scale {scale:.4f} bbox z {min(zs):.3f}..{max(zs):.3f} x {min(c[0] for c in coords):.3f}..{max(c[0] for c in coords):.3f}")
        head_w = bone_world(mmd_arm, head)
        fo4_head = bone_world(fo4_arm, fo4_arm.data.bones["HEAD"])
        log(lines, f"head mmd {tuple(round(v, 3) for v in head_w)} fo4 {tuple(round(v, 3) for v in fo4_head)}")

        parents = {bone.name: bone.parent.name if bone.parent else None for bone in mmd_arm.data.bones}
        cache = {}
        collapsed = {}
        name_by_index = {group.index: group.name for group in src.vertex_groups}
        per_bone = {}
        for vert in src.data.vertices:
            acc = {}
            for grp in vert.groups:
                src_name = name_by_index.get(grp.group)
                if not src_name or grp.weight <= 1e-4:
                    continue
                dest = resolve(src_name, parents, fo4_names, cache)
                if dest != src_name and src_name not in DIRECT:
                    collapsed[src_name] = dest
                acc[dest] = acc.get(dest, 0.0) + grp.weight
            if not acc:
                acc["Pelvis"] = 1.0
            ranked = sorted(acc.items(), key=lambda item: -item[1])[:4]
            total = sum(weight for _, weight in ranked) or 1.0
            for dest, weight in ranked:
                per_bone.setdefault(dest, []).append((vert.index, weight / total))
        log(lines, f"weight bones {sorted(per_bone)} collapsed {len(collapsed)}")

        faces = [tuple(poly.vertices) for poly in src.data.polygons]
        body_mesh = bpy.data.meshes.new("SuomingBody")
        body_mesh.from_pydata(coords, [], faces)
        if src.data.uv_layers:
            body_mesh.uv_layers.new(name="UVMap")
            src_uv = src.data.uv_layers[0].data
            dst_uv = body_mesh.uv_layers[0].data
            for index, loop in enumerate(src_uv):
                dst_uv[index].uv = loop.uv
        for slot, src_mat in enumerate(src.data.materials):
            info = manifest["materials"][slot]
            src_mat["BSLSP_Shader_Name"] = info["bgsm"]
            src_mat["BS_Shader_Block_Name"] = "BSLightingShaderProperty"
            src_mat["BSShaderTextureSet_Diffuse"] = info["diffuse"]
            src_mat["suoming_index"] = slot
            src_mat.use_nodes = True
            nodes = src_mat.node_tree.nodes
            nodes.clear()
            out = nodes.new("ShaderNodeOutputMaterial")
            bsdf = nodes.new("ShaderNodeBsdfPrincipled")
            src_mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
            body_mesh.materials.append(src_mat)
        for poly, src_poly in zip(body_mesh.polygons, src.data.polygons):
            poly.material_index = src_poly.material_index
        body_mesh.update()

        body = bpy.data.objects.new("SuomingBody", body_mesh)
        bpy.context.scene.collection.objects.link(body)
        for bone_name, pairs in per_bone.items():
            group = body.vertex_groups.new(name=bone_name)
            for index, weight in pairs:
                group.add((index,), weight, "REPLACE")
        all_indices = list(range(len(body_mesh.vertices)))
        # Parent segment stays empty so faces belong only to the torso subsegment.
        body.vertex_groups.new(name="FO4 Seg 000")
        body.vertex_groups.new(name="FO4 Seg 000 | [A] Torso").add(all_indices, 1.0, "REPLACE")
        mod = body.modifiers.new("Armature", "ARMATURE")
        mod.object = fo4_arm

        for obj in imported:
            if obj.name in bpy.data.objects:
                bpy.data.objects.remove(obj, do_unlink=True)

        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.separate(type="MATERIAL")
        bpy.ops.object.mode_set(mode="OBJECT")
        pieces = [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
        for piece in pieces:
            mat = piece.data.materials[0]
            piece.name = f"Suoming_{int(mat['suoming_index']):02d}"
            piece.data.name = piece.name
            if not any(item.type == "ARMATURE" and item.object == fo4_arm for item in piece.modifiers):
                item = piece.modifiers.new("Armature", "ARMATURE")
                item.object = fo4_arm
        log(lines, f"pieces {len(pieces)} " + ", ".join(sorted(obj.name for obj in pieces)))

        bpy.ops.object.select_all(action="DESELECT")
        for piece in pieces:
            piece.select_set(True)
        fo4_arm.select_set(True)
        bpy.context.view_layer.objects.active = fo4_arm
        result = bpy.ops.export_scene.pynifly(
            filepath=out_nif,
            target_game="FO4",
            blender_xf=True,
            rename_bones=False,
            rename_bones_niftools=False,
            rotate_bones_pretty=False,
            preserve_hierarchy=False,
            export_pose=False,
            export_modifiers=False,
            export_animations=False,
            export_colors=False,
            write_tris=False,
            write_bodytri=False,
            export_full_precision=True,
            intuit_defaults=False,
        )
        log(lines, f"export {set(result)} bytes {os.path.getsize(out_nif) if os.path.exists(out_nif) else 0}")
    except Exception:
        log(lines, traceback.format_exc())
        raise
    finally:
        with open(log_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))


if __name__ == "__main__":
    main()
