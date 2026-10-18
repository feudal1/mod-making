"""Blender-side: bind the PMX mesh to Rochelle and write Source SMDs.

Run with:
  blender --background --python export_body.py -- manifest.json bones.json pmx body_ref body_out arms_ref arms_out
"""
import json
import math
import os
import re
import sys
import traceback

import bpy
from mathutils import Matrix, Vector


DIRECT = {
    "下半身": "ValveBiped.Bip01_Pelvis",
    "上半身": "ValveBiped.Bip01_Spine",
    # Chain is 上半身 -> 上半身1 -> 上半身2 -> 首. Match Rochelle's Spine -> Spine1 -> Spine4.
    "上半身1": "ValveBiped.Bip01_Spine1",
    "上半身2": "ValveBiped.Bip01_Spine4",
    "首": "ValveBiped.Bip01_Neck1",
    "頭": "ValveBiped.Bip01_Head1",
    "左肩": "ValveBiped.Bip01_L_Clavicle",
    "左腕": "ValveBiped.Bip01_L_UpperArm",
    "左ひじ": "ValveBiped.Bip01_L_Forearm",
    "左手首": "ValveBiped.Bip01_L_Hand",
    "右肩": "ValveBiped.Bip01_R_Clavicle",
    "右腕": "ValveBiped.Bip01_R_UpperArm",
    "右ひじ": "ValveBiped.Bip01_R_Forearm",
    "右手首": "ValveBiped.Bip01_R_Hand",
    "左足": "ValveBiped.Bip01_L_Thigh",
    "左足D": "ValveBiped.Bip01_L_Thigh",
    "左ひざ": "ValveBiped.Bip01_L_Calf",
    "左ひざD": "ValveBiped.Bip01_L_Calf",
    "左足首": "ValveBiped.Bip01_L_Foot",
    "左足首D": "ValveBiped.Bip01_L_Foot",
    "左足先EX": "ValveBiped.Bip01_L_Toe0",
    "左つま先": "ValveBiped.Bip01_L_Toe0",
    "右足": "ValveBiped.Bip01_R_Thigh",
    "右足D": "ValveBiped.Bip01_R_Thigh",
    "右ひざ": "ValveBiped.Bip01_R_Calf",
    "右ひざD": "ValveBiped.Bip01_R_Calf",
    "右足首": "ValveBiped.Bip01_R_Foot",
    "右足首D": "ValveBiped.Bip01_R_Foot",
    "右足先EX": "ValveBiped.Bip01_R_Toe0",
    "右つま先": "ValveBiped.Bip01_R_Toe0",
}

_FINGER = re.compile(r"([左右])(親指|人指|中指|薬指|小指)([0-9０-９])")
_DIGIT = {"親指": 0, "人指": 1, "中指": 2, "薬指": 3, "小指": 4}
_FW = str.maketrans("０１２３４５６７８９", "0123456789")
_ARM_MARK = ("_UpperArm", "_Forearm", "_Hand", "_Finger")
_TORSO_MARK = ("Pelvis", "Spine", "Neck", "Head")
_SKIP_MATS = ("表情", "口内", "目影", "发影", "睫眉", "目白")
# studiomdl AVs above ~60k tris on this mesh; stay under that ceiling.
_TARGET = 52000


def _is_torso(name: str) -> bool:
    return any(token in name for token in _TORSO_MARK)


def _limb_only(weights) -> bool:
    return bool(weights) and all(not _is_torso(name) for name, _weight in weights)


def collapse_fingers(weights):
    """Preserve normalized weights for smooth elbows, knees and finger grips."""
    # Retain joint blends and individual fingers for grip animations.
    return ranked_weights(dict(weights))


def log(lines, msg):
    lines.append(str(msg))
    print(msg)


def map_bone(name, valid):
    dest = DIRECT.get(name)
    if dest is None and ("腕捩" in name or "手捩" in name):
        side = "L" if "左" in name else "R" if "右" in name else ""
        if side and "腕捩" in name:
            dest = f"ValveBiped.Bip01_{side}_UpperArm"
        elif side:
            dest = f"ValveBiped.Bip01_{side}_Forearm"
    if dest is None:
        match = _FINGER.search(name)
        if match:
            side = "L" if match.group(1) == "左" else "R"
            digit = _DIGIT[match.group(2)]
            number = int(match.group(3).translate(_FW))
            joint = number if digit == 0 else number - 1
            joint = min(2, max(0, joint))
            suffix = "" if joint == 0 else str(joint)
            dest = f"ValveBiped.Bip01_{side}_Finger{digit}{suffix}"
    if dest in valid:
        return dest
    return None


def resolve(name, parents, valid, cache):
    if name in cache:
        return cache[name]
    seen = set()
    cur = name
    while cur and cur not in seen:
        seen.add(cur)
        dest = map_bone(cur, valid)
        if dest:
            cache[name] = dest
            return dest
        cur = parents.get(cur)
    cache[name] = None
    return None


def smd_header(path):
    header = []
    nodes = {}
    mode = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped == "triangles":
                break
            header.append(line.rstrip("\n"))
            if stripped == "nodes":
                mode = "nodes"
                continue
            if stripped == "end":
                mode = None
                continue
            if mode == "nodes":
                index, rest = stripped.split(None, 1)
                name, _parent = rest.rsplit(None, 1)
                nodes[name.strip('"')] = int(index)
    return header, nodes


def mat4(rows):
    return Matrix(tuple(tuple(row) for row in rows))


def xform_point(pt, scale, yaw, mirror, trans):
    x, y, z = pt
    x *= scale
    y *= scale
    z *= scale
    if mirror:
        x = -x
    c, s = math.cos(yaw), math.sin(yaw)
    return (c * x - s * y + trans[0], s * x + c * y + trans[1], z + trans[2])


def xform_normal(normal, yaw, mirror):
    x, y, z = normal
    if mirror:
        x = -x
    c, s = math.cos(yaw), math.sin(yaw)
    xr, yr = c * x - s * y, s * x + c * y
    length = math.sqrt(xr * xr + yr * yr + z * z) or 1.0
    return (xr / length, yr / length, z / length)


def ranked_weights(acc, limit=3):
    ranked = sorted(acc.items(), key=lambda item: -item[1])[:limit]
    total = sum(weight for _, weight in ranked) or 1.0
    return [(name, weight / total) for name, weight in ranked]


_CHAIN = {
    "Pelvis": "Spine",
    "Spine": "Spine1",
    "Spine1": "Spine4",
    "Spine2": "Spine4",
    "Spine4": "Neck1",
    "Neck1": "Head1",
    "Clavicle": "UpperArm",
    "UpperArm": "Forearm",
    "Forearm": "Hand",
    "Hand": "Finger2",
    "Thigh": "Calf",
    "Calf": "Foot",
    "Foot": "Toe0",
}
for _digit in range(5):
    _CHAIN[f"Finger{_digit}"] = f"Finger{_digit}1"
    _CHAIN[f"Finger{_digit}1"] = f"Finger{_digit}2"
_LENGTH_FIT = ("Clavicle", "UpperArm", "Forearm", "Hand", "Finger", "Thigh", "Calf", "Foot")


def smd_parents(path):
    parents = {}
    names = {}
    mode = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped == "skeleton":
                break
            if stripped == "nodes":
                mode = "nodes"
                continue
            if stripped == "end":
                mode = None
                continue
            if mode != "nodes":
                continue
            index, rest = stripped.split(None, 1)
            name, parent = rest.rsplit(None, 1)
            names[int(index)] = name.strip('"')
            parents[name.strip('"')] = int(parent)
    return {name: names.get(parent) if parent >= 0 else None for name, parent in parents.items()}


def _suffix(name):
    return name.rsplit("_", 1)[-1]


def _aim(name, heads, parents):
    suffix = _suffix(name)
    child_suffix = _CHAIN.get(suffix)
    if child_suffix and name.endswith("_" + suffix):
        child = name[: -len(suffix)] + child_suffix
        if child in heads and name in heads:
            delta = heads[child] - heads[name]
            if delta.length > 1e-4:
                return delta
    parent = parents.get(name)
    if parent in heads and name in heads:
        delta = heads[name] - heads[parent]
        if delta.length > 1e-4:
            return delta
    return None


def _basis(forward, up_hint):
    axis = forward.normalized()
    side = axis.cross(up_hint)
    if side.length < 1e-4:
        fallback = Vector((1.0, 0.0, 0.0)) if abs(axis.z) > 0.85 else Vector((0.0, 0.0, 1.0))
        side = axis.cross(fallback)
    if side.length < 1e-6:
        return None
    side.normalize()
    up = side.cross(axis)
    return Matrix((axis, up, side)).transposed()


def _up_hint(name):
    if any(token in name for token in ("Thigh", "Calf", "Foot", "Toe", "Pelvis", "Spine", "Neck", "Head")):
        return Vector((0.0, -1.0, 0.0))
    return Vector((0.0, 0.0, 1.0))


def xform_bone_matrix(mat, scale, yaw, mirror, trans):
    """Put a Blender bone world matrix into the same Source space as vert_p."""
    origin = Vector(mat.to_translation())
    rot = mat.to_3x3()
    new_origin = Vector(xform_point(tuple(origin), scale, yaw, mirror, trans))
    cols = []
    for index in range(3):
        axis = Vector((rot[0][index], rot[1][index], rot[2][index]))
        end = Vector(xform_point(tuple(origin + axis), scale, yaw, mirror, trans))
        cols.append(end - new_origin)
    if mirror:
        cols[2] = -cols[2]
    out = Matrix.Identity(4)
    for row in range(3):
        out[row][0] = cols[0][row]
        out[row][1] = cols[1][row]
        out[row][2] = cols[2][row]
        out[row][3] = new_origin[row]
    return out


def build_deltas(src_world, dst_world):
    """Exact bind transfer: v' = M_dst · M_src⁻¹ · v, same idea as port_body."""
    deltas = {}
    for name, src in src_world.items():
        if name not in dst_world:
            continue
        try:
            deltas[name] = dst_world[name] @ src.inverted()
        except ValueError:
            continue
    return deltas


def apply_deltas(pos, normal, weights, deltas):
    acc_p = Vector((0.0, 0.0, 0.0))
    acc_n = Vector((0.0, 0.0, 0.0))
    total = 0.0
    point = Vector((*pos, 1.0))
    norm = Vector(normal)
    for name, weight in weights:
        delta = deltas.get(name)
        if delta is None:
            continue
        moved = delta @ point
        acc_p += weight * moved.to_3d()
        acc_n += weight * (delta.to_3x3() @ norm)
        total += weight
    if total <= 1e-6:
        return pos, normal
    acc_n /= total
    if acc_n.length > 1e-8:
        acc_n.normalize()
    else:
        acc_n = Vector((0.0, 0.0, 1.0))
    return (acc_p / total).to_tuple(), acc_n.to_tuple()


def build_frames(src_heads, dst_heads, parents):
    """Align joint positions and segment directions in a common world space."""
    frames = {}
    for name, src_head in src_heads.items():
        if name not in dst_heads:
            continue
        src_aim = _aim(name, src_heads, parents)
        dst_aim = _aim(name, dst_heads, parents)
        fit = 1.0
        axis = None
        if src_aim is None or dst_aim is None:
            rotation = Matrix.Identity(3)
        else:
            rotation = src_aim.rotation_difference(dst_aim).to_matrix().to_3x3()
            if any(token in name for token in _LENGTH_FIT) and src_aim.length > 1e-4:
                fit = dst_aim.length / src_aim.length
                axis = dst_aim.normalized()
        frames[name] = (rotation, src_head, dst_heads[name], fit, axis)
    return frames


def apply_frames(pos, normal, weights, frames):
    point, norm = Vector(pos), Vector(normal)
    out, out_n = Vector(), Vector()
    for name, weight in weights:
        if name not in frames:
            raise RuntimeError(f"missing bind frame: {name}")
        rotation, origin, target, fit, axis = frames[name]
        offset = rotation @ (point - origin)
        n = rotation @ norm
        if axis is not None:
            offset += axis * offset.dot(axis) * (fit - 1.0)
            n += axis * n.dot(axis) * (1.0 / fit - 1.0)
        out += weight * (target + offset)
        out_n += weight * n
    return out.to_tuple(), out_n.normalized().to_tuple()


def write_smd(path, header, triangles, node_of):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for line in header:
            handle.write(line + "\n")
        handle.write("triangles\n")
        for material, corners in triangles:
            handle.write(material + "\n")
            for pos, normal, uv, weights in corners:
                links = ranked_weights({node_of[name]: weight for name, weight in weights if name in node_of})
                if not links:
                    links = [(node_of["ValveBiped.Bip01_Pelvis"], 1.0)] if "ValveBiped.Bip01_Pelvis" in node_of else [(0, 1.0)]
                # ranked_weights keyed by index; rebuild pairs of (index, weight)
                pairs = links
                text = " ".join(f"{index} {weight:.6f}" for index, weight in pairs)
                handle.write(
                    f"{pairs[0][0]} {pos[0]:.6f} {pos[1]:.6f} {pos[2]:.6f} "
                    f"{normal[0]:.6f} {normal[1]:.6f} {normal[2]:.6f} {uv[0]:.6f} {uv[1]:.6f} "
                    f"{len(pairs)} {text}\n"
                )
        handle.write("end\n")


def fit_skeleton_to_mesh(header, reference, authored_heads):
    """Move Source joints onto the authored mesh without moving any vertex.

    Keep native rotation axes for the shared survivor animations. The QC adds
    a position-only proportion delta so included animations use these offsets.
    """
    nodes = {}
    in_nodes = False
    for line in header:
        if line.strip() == "nodes":
            in_nodes = True
        elif line.strip() == "end":
            in_nodes = False
        elif in_nodes:
            index, name, parent = line.split('"')
            nodes[int(index)] = (name, int(parent))
    heads = {name: value.copy() for name, value in authored_heads.items()}
    # PMX has three spine joints; Source also has an intermediate Spine2.
    mid = "ValveBiped.Bip01_Spine2"
    lo, hi = "ValveBiped.Bip01_Spine1", "ValveBiped.Bip01_Spine4"
    if mid in reference and lo in heads and hi in heads:
        a, b, c = (Vector(reference[name]["head"]) for name in (lo, mid, hi))
        fraction = (b - a).length / (c - a).length
        heads[mid] = heads[lo].lerp(heads[hi], fraction)
    # Auxiliary bones retain their native offset from their nearest moved parent.
    for index in sorted(nodes):
        name, parent = nodes[index]
        if name in heads:
            continue
        old = Vector(reference[name]["head"])
        if parent >= 0:
            parent_name = nodes[parent][0]
            old += heads[parent_name] - Vector(reference[parent_name]["head"])
        heads[name] = old
    locals_by_id = {}
    for index, (name, parent) in nodes.items():
        if parent < 0:
            local = heads[name]
        else:
            parent_name = nodes[parent][0]
            rotation = mat4(reference[parent_name]["m"]).to_3x3()
            local = rotation.inverted() @ (heads[name] - heads[parent_name])
        locals_by_id[index] = local
    result = []
    in_frame = False
    for line in header:
        text = line.strip()
        if text.startswith("time "):
            in_frame = True
        elif text == "end":
            in_frame = False
        elif in_frame:
            parts = text.split()
            index = int(parts[0])
            xyz = locals_by_id[index]
            line = f"{index} " + " ".join(f"{v:.9f}" for v in xyz) + " " + " ".join(parts[4:7])
        result.append(line)
    return result, heads


def fit_grip_axes(header, reference, heads):
    """Fit palm/finger bind axes, while shared animations keep native rotations.

    The proportion pose uses the fitted local offsets but native rotations;
    its rotation delta must remain identity. Mesh vertices never change.
    """
    nodes, angles = {}, {}
    mode = None
    for line in header:
        text = line.strip()
        if text == "nodes":
            mode = "nodes"
        elif text.startswith("time "):
            mode = "frame"
        elif text == "end":
            mode = None
        elif mode == "nodes":
            index, name, parent = text.split('"')
            nodes[int(index)] = (name, int(parent))
        elif mode == "frame":
            fields = text.split()
            angles[int(fields[0])] = fields[4:7]
    native_heads = {name: Vector(item["head"]) for name, item in reference.items()}
    worlds = {name: mat4(item["m"]) for name, item in reference.items()}
    for name, point in heads.items():
        worlds[name].translation = point
    rotations = {}

    def palm_frame(points, prefix, name):
        across = points[prefix + "Finger1"] - points[prefix + "Finger4"]
        child = _CHAIN.get(_suffix(name))
        child_name = name[:-len(_suffix(name))] + child if child else None
        if child_name in points:
            along = points[child_name] - points[name]
        else:
            index = next(i for i, pair in nodes.items() if pair[0] == name)
            parent = nodes[index][1]
            along = points[name] - points[nodes[parent][0]]
        along.normalize()
        across -= along * across.dot(along)
        if across.length < 1e-5:
            raise RuntimeError(f"degenerate palm/finger frame: {name}")
        across.normalize()
        normal = along.cross(across).normalized()
        return Matrix((along, across, normal)).transposed()

    for side in ("L", "R"):
        prefix = f"ValveBiped.Bip01_{side}_"
        for name in heads:
            if not name.startswith(prefix) or not (name.endswith("_Hand") or "_Finger" in name):
                continue
            authored = palm_frame(heads, prefix, name)
            native = palm_frame(native_heads, prefix, name)
            correction = authored @ native.transposed()
            rotations[name] = correction
            rotation = correction @ mat4(reference[name]["m"]).to_3x3()
            worlds[name] = rotation.to_4x4()
            worlds[name].translation = heads[name]
    # Transport weapon/clip/bolt descendants in the new palm frame, retaining
    # the native hand-local grip transform used by every shared weapon animation.
    for index in sorted(nodes):
        name, parent = nodes[index]
        if parent < 0 or name in rotations:
            continue
        parent_name = nodes[parent][0]
        if parent_name in rotations:
            old_parent = mat4(reference[parent_name]["m"])
            old_child = mat4(reference[name]["m"])
            worlds[name] = worlds[parent_name] @ old_parent.inverted() @ old_child
            rotations[name] = rotations[parent_name]
    bind_lines, proportion_lines = [], []
    mode = None
    for line in header:
        text = line.strip()
        bind_line = proportion_line = line
        if text.startswith("time "):
            mode = "frame"
        elif text == "end":
            mode = None
        elif mode == "frame":
            index = int(text.split()[0])
            name, parent = nodes[index]
            local = worlds[name] if parent < 0 else worlds[nodes[parent][0]].inverted() @ worlds[name]
            xyz = " ".join(f"{v:.9f}" for v in local.translation)
            # Retain the exact native Euler strings on unaffected bones.
            changed = name in rotations or (parent >= 0 and nodes[parent][0] in rotations)
            euler = [f"{v:.9f}" for v in local.to_euler("XYZ")] if changed else angles[index]
            bind_line = f"{index} {xyz} " + " ".join(euler)
            proportion_line = f"{index} {xyz} " + " ".join(angles[index])
        bind_lines.append(bind_line)
        proportion_lines.append(proportion_line)
    audit = {name: round(math.degrees(rot.to_quaternion().angle), 4)
             for name, rot in rotations.items() if "_Hand" in name}
    return bind_lines, proportion_lines, audit


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    manifest_path, bones_path, pmx_path, body_ref, body_out, arms_ref, arms_out = argv
    lines = []
    log_path = os.path.join(os.path.dirname(body_out), "export_log.txt")
    try:
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        bones = json.load(open(bones_path, encoding="utf-8"))
        by_name = {item["name"]: item["smd"] for item in manifest["materials"]}
        body_m = {name: mat4(item["m"]) for name, item in bones["body"].items()}
        arms_m = {name: mat4(item["m"]) for name, item in bones["arms"].items()}
        body_header, body_nodes = smd_header(body_ref)
        arms_header, arms_nodes = smd_header(arms_ref)
        valid = set(body_nodes)

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.preferences.addon_enable(module="mmd_tools")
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
        meshes = [obj for obj in imported if obj.type == "MESH"]
        log(lines, f"meshes {len(meshes)} bones {len(mmd_arm.data.bones)}")
        if len(meshes) > 1:
            bpy.ops.object.select_all(action="DESELECT")
            for mesh_obj in meshes:
                mesh_obj.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.join()
            src = bpy.context.view_layer.objects.active
        else:
            src = meshes[0]
        bpy.context.view_layer.objects.active = src
        for modifier in list(src.modifiers):
            if modifier.type == "ARMATURE":
                src.modifiers.remove(modifier)
        if src.data.shape_keys:
            bpy.ops.object.shape_key_remove(all=True)

        # Drop morph/overlay shells before decimate so blush/emotion planes cannot
        # leak into the SMD and so cloth keeps decimate budget for real UVs.
        import bmesh

        skip_names = set(_SKIP_MATS)
        for item in manifest["materials"]:
            if item.get("smd") == "skip" or item.get("alpha") == "skip":
                skip_names.add(item["name"])
        mesh = src.data
        hide = set()
        for index, material in enumerate(mesh.materials):
            if material is None:
                continue
            names = [material.name, material.name.split(".")[0]]
            mmd = getattr(material, "mmd_material", None)
            if mmd is not None:
                for attr in ("name_j", "name_e", "name"):
                    value = getattr(mmd, attr, "") or ""
                    if value:
                        names.append(value)
                        names.append(value.split(".")[0])
            if any(name in skip_names for name in names):
                hide.add(index)
        if hide:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            doomed = [face for face in bm.faces if face.material_index in hide]
            bmesh.ops.delete(bm, geom=doomed, context="FACES")
            bm.to_mesh(mesh)
            bm.free()
            mesh.update()
            log(lines, f"removed overlay faces mats {sorted(hide)} kept {len(mesh.polygons)}")

        tri = src.modifiers.new("Triangulate", "TRIANGULATE")
        bpy.ops.object.modifier_apply(modifier=tri.name)
        count = len(src.data.vertices)
        if count > _TARGET:
            # Prefer chewing hair/head verts so cloth UV islands stay intact.
            keep = src.vertex_groups.new(name="decimate_ok")
            hair_mats = set()
            for index, material in enumerate(src.data.materials):
                if material is None:
                    continue
                names = [material.name, material.name.split(".")[0]]
                mmd = getattr(material, "mmd_material", None)
                if mmd is not None and getattr(mmd, "name_j", ""):
                    names.insert(0, mmd.name_j)
                if any(token in name for name in names for token in ("发", "髪", "Hair")):
                    hair_mats.add(index)
            weights = [0.0] * len(src.data.vertices)
            for poly in src.data.polygons:
                if poly.material_index in hair_mats:
                    for vid in poly.vertices:
                        weights[vid] = 1.0
            for vid, weight in enumerate(weights):
                if weight > 0:
                    keep.add([vid], 1.0, "REPLACE")
            dec = src.modifiers.new("Decimate", "DECIMATE")
            dec.ratio = max(0.55, _TARGET / count)
            dec.vertex_group = keep.name
            # Only dissolve verts in the group (hair/face), leave cloth alone.
            dec.invert_vertex_group = False
            bpy.ops.object.modifier_apply(modifier=dec.name)
            log(lines, f"decimate hair-first {count} -> {len(src.data.vertices)} hair_mats {sorted(hair_mats)}")
            if len(src.data.vertices) > _TARGET * 1.08:
                # Still over budget: light global pass.
                dec2 = src.modifiers.new("Decimate2", "DECIMATE")
                dec2.ratio = _TARGET / len(src.data.vertices)
                bpy.ops.object.modifier_apply(modifier=dec2.name)
                log(lines, f"decimate fallback -> {len(src.data.vertices)}")
        else:
            log(lines, f"verts {count}")

        def bone_world(arm, name):
            return arm.matrix_world @ arm.data.bones[name].head_local

        def maybe_bone(name):
            return bone_world(mmd_arm, name) if name in mmd_arm.data.bones else None

        pmx = {
            "pelvis": bone_world(mmd_arm, "下半身"),
            "head": bone_world(mmd_arm, "頭"),
            "lhand": bone_world(mmd_arm, "左手首"),
            "rhand": bone_world(mmd_arm, "右手首"),
            "lfoot": bone_world(mmd_arm, "左足首"),
            "rfoot": bone_world(mmd_arm, "右足首"),
        }
        leye, reye = maybe_bone("左目"), maybe_bone("右目")
        pmx["face"] = (leye + reye) * 0.5 if leye is not None and reye is not None else pmx["head"]
        src_head = bones["body"]["ValveBiped.Bip01_Head1"]["head"]
        src_pelvis = bones["body"]["ValveBiped.Bip01_Pelvis"]["head"]
        src_lhand = bones["body"]["ValveBiped.Bip01_L_Hand"]["head"]
        src_rhand = bones["body"]["ValveBiped.Bip01_R_Hand"]["head"]
        foot_z = min(
            bones["body"]["ValveBiped.Bip01_L_Foot"]["head"][2],
            bones["body"]["ValveBiped.Bip01_R_Foot"]["head"][2],
        )
        pmx_foot_z = min(pmx["lfoot"].z, pmx["rfoot"].z)
        height = src_head[2] - foot_z
        pmx_height = pmx["head"].z - pmx_foot_z
        scale = height / pmx_height if pmx_height else 1.0

        def score_of(yaw, mirror):
            foot = xform_point((0, 0, pmx_foot_z), scale, yaw, mirror, (0, 0, 0))
            pelvis = xform_point(tuple(pmx["pelvis"]), scale, yaw, mirror, (0, 0, 0))
            trans = (src_pelvis[0] - pelvis[0], src_pelvis[1] - pelvis[1], foot_z - foot[2])
            total = 0.0
            for key, target in (("head", src_head), ("lhand", src_lhand), ("rhand", src_rhand)):
                point = xform_point(tuple(pmx[key]), scale, yaw, mirror, trans)
                total += sum((point[i] - target[i]) ** 2 for i in range(3))
            return total, trans

        # Vanilla eye attachment sits on -Y from the head (face is -Y, hair is +Y).
        # Yaw 180 still scores well on the hands because the head is on the
        # vertical axis, and that turn puts the nose on the back of the skull.
        # Keep the eyes on -Y and the left hand on +X.
        best = None
        for mirror in (False, True):
            for step in range(4):
                yaw = step * math.pi / 2
                total, trans = score_of(yaw, mirror)
                head = xform_point(tuple(pmx["head"]), scale, yaw, mirror, trans)
                face = xform_point(tuple(pmx["face"]), scale, yaw, mirror, trans)
                lhand = xform_point(tuple(pmx["lhand"]), scale, yaw, mirror, trans)
                rhand = xform_point(tuple(pmx["rhand"]), scale, yaw, mirror, trans)
                face_y = face[1] - head[1]
                facing = face_y < -0.05 and lhand[0] > rhand[0]
                log(lines, f"  cand yaw {math.degrees(yaw):.0f} mirror {mirror} score {total:.1f} face_y {face_y:.2f} lx {lhand[0]:.1f} rx {rhand[0]:.1f} ok {facing}")
                if not facing:
                    continue
                if best is None or total < best[0]:
                    best = (total, yaw, mirror, trans)
        if best is None:
            raise RuntimeError("no orientation keeps the face on -Y and the left hand on +X")
        _total, yaw, mirror, trans = best
        log(lines, f"scale {scale:.4f} yaw {math.degrees(yaw):.0f} mirror {mirror} score {best[0]:.2f}")
        for key, target in (("head", src_head), ("lhand", src_lhand), ("rhand", src_rhand)):
            point = xform_point(tuple(pmx[key]), scale, yaw, mirror, trans)
            log(lines, f"  {key} {tuple(round(v, 2) for v in point)} target {tuple(round(v, 2) for v in target)}")

        parents = {bone.name: bone.parent.name if bone.parent else None for bone in mmd_arm.data.bones}
        cache = {}
        name_by_index = {group.index: group.name for group in src.vertex_groups}
        mesh = src.data
        rot3 = src.matrix_world.to_3x3()
        try:
            corner_normals = [mesh.corner_normals[i].vector for i in range(len(mesh.loops))]
        except Exception:
            corner_normals = None
        uv_data = mesh.uv_layers[0].data if mesh.uv_layers else None
        vert_w = []
        for vert in mesh.vertices:
            acc = {}
            for grp in vert.groups:
                src_name = name_by_index.get(grp.group)
                if not src_name or grp.weight <= 1e-4:
                    continue
                dest = resolve(src_name, parents, valid, cache)
                if not dest:
                    continue
                acc[dest] = acc.get(dest, 0.0) + grp.weight
            if not acc:
                acc["ValveBiped.Bip01_Pelvis"] = 1.0
            vert_w.append(collapse_fingers(ranked_weights(acc)))
        vert_p = [xform_point(tuple(src.matrix_world @ vert.co), scale, yaw, mirror, trans) for vert in mesh.vertices]
        source_proportions = manifest.get("body_binding") == "source_proportions"
        if source_proportions:
            # A single uniform transform is allowed; no per-bone body reshaping.
            lift = -min(point[2] for point in vert_p)
            vert_p = [(x, y, z + lift) for x, y, z in vert_p]
            trans = (trans[0], trans[1], trans[2] + lift)
        pmx_heads = {}
        head_rank = {}
        for bone in mmd_arm.data.bones:
            dest = map_bone(bone.name, valid)
            if not dest:
                continue
            rank = 0 if bone.name in DIRECT or _FINGER.search(bone.name) else 1
            if dest in head_rank and rank >= head_rank[dest]:
                continue
            head_rank[dest] = rank
            pmx_heads[dest] = Vector(xform_point(tuple(bone_world(mmd_arm, bone.name)), scale, yaw, mirror, trans))
        body_heads = {name: Vector(item["head"]) for name, item in bones["body"].items()}
        arms_heads = {name: Vector(item["head"]) for name, item in bones["arms"].items()}
        bone_parents = smd_parents(body_ref)
        body_frames = build_frames(pmx_heads, body_heads, bone_parents)
        arms_frames = build_frames(pmx_heads, arms_heads, bone_parents)
        if source_proportions:
            from pathlib import Path

            output_dir = Path(body_out).parent
            native_header = body_header
            body_header, fitted_heads = fit_skeleton_to_mesh(body_header, bones["body"], pmx_heads)
            body_header, proportion_header, grip_audit = fit_grip_axes(body_header, bones["body"], fitted_heads)
            (output_dir / "si_native_reference.smd").write_text("\n".join(native_header) + "\n", encoding="utf-8")
            (output_dir / "si_bind.smd").write_text("\n".join(body_header) + "\n", encoding="utf-8")
            (output_dir / "si_proportions.smd").write_text("\n".join(proportion_header) + "\n", encoding="utf-8")
            audit = {
                "binding": "source_proportions",
                "uniform_scale": scale,
                "translation": trans,
                "heads": {name: list(head) for name, head in fitted_heads.items()},
                "mapped_heads": {name: list(head) for name, head in pmx_heads.items()},
                "grip_axis_correction_degrees": grip_audit,
            }
            (output_dir / "si_bind_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
            log(lines, "body: preserve authored mesh; relocate Source joints; position-only proportion delta")
        used_names = sorted({name for weights in vert_w for name, _w in weights})
        arm_primary = [weights for weights in vert_w if weights and any(mark in weights[0][0] for mark in _ARM_MARK)]
        log(lines, f"weight bones {len(used_names)} pmx heads {len(pmx_heads)} arm primary {len(arm_primary)} arm nodes {len(arms_nodes)}")
        log(lines, "used " + ", ".join(used_names))
        from collections import Counter
        primary = Counter(weights[0][0] for weights in vert_w if weights)
        log(lines, "primary " + ", ".join(f"{name}:{count}" for name, count in primary.most_common(12)))
        for weights in vert_w:
            if any("_Hand" in name or "_UpperArm" in name for name, _weight in weights):
                log(lines, f"example {weights}")
                break
        if arm_primary:
            sample = arm_primary[0][0][0]
            log(lines, f"sample {sample} body {sample in body_m} arms {sample in arms_m} nodes {sample in arms_nodes} {arm_primary[0][:3]}")
        sole_now = min(point[2] for point in vert_p)
        log(lines, f"mesh z_min {sole_now:.3f} z_max {max(point[2] for point in vert_p):.3f}")

        skip_lookup = set(_SKIP_MATS)
        for item in manifest["materials"]:
            if item.get("smd") == "skip" or item.get("alpha") == "skip":
                skip_lookup.add(item["name"])

        def _mat_names(material):
            names = [material.name, material.name.split(".")[0]]
            mmd = getattr(material, "mmd_material", None)
            if mmd is not None:
                for attr in ("name_j", "name_e", "name"):
                    value = getattr(mmd, attr, "") or ""
                    if value:
                        names.append(value)
                        names.append(value.split(".")[0])
            return names

        def material_of(poly):
            if poly.material_index >= len(mesh.materials) or mesh.materials[poly.material_index] is None:
                raise RuntimeError(f"missing material slot {poly.material_index}")
            material = mesh.materials[poly.material_index]
            for name in _mat_names(material):
                if name in by_name:
                    stem = by_name[name]
                    return "m00" if stem == "skip" else stem
            raise RuntimeError(f"unmapped PMX material: {material.name}")

        def skip_poly(poly):
            if poly.material_index >= len(mesh.materials) or mesh.materials[poly.material_index] is None:
                return False
            material = mesh.materials[poly.material_index]
            names = _mat_names(material)
            if any(name in skip_lookup for name in names):
                return True
            for name in names:
                if name in by_name and by_name[name] == "skip":
                    return True
            return False

        body_tris = []
        arm_tris = []
        arm_points = []
        body_shape_error = 0.0
        import hashlib
        source_shape_hash = hashlib.sha256()
        skipped = 0
        for poly in mesh.polygons:
            if len(poly.loop_indices) != 3:
                continue
            if skip_poly(poly):
                skipped += 1
                continue
            corners = []
            arm_corners = []
            keep_arm = True
            for loop_index in poly.loop_indices:
                loop = mesh.loops[loop_index]
                vid = loop.vertex_index
                if corner_normals is not None:
                    normal = rot3 @ corner_normals[loop_index]
                else:
                    normal = rot3 @ mesh.vertices[vid].normal
                rest_normal = xform_normal((normal.x, normal.y, normal.z), yaw, mirror)
                uv = uv_data[loop_index].uv if uv_data else (0.0, 0.0)
                # SMD and Blender both use bottom-left UVs. PMX import already flips V.
                uv = (uv[0], uv[1])
                weights = vert_w[vid]
                if source_proportions:
                    pos, normal = vert_p[vid], rest_normal
                else:
                    pos, normal = apply_frames(vert_p[vid], rest_normal, weights, body_frames)
                corners.append((pos, normal, uv, weights))
                if source_proportions:
                    body_shape_error = max(body_shape_error, (Vector(pos) - Vector(vert_p[vid])).length)
                    source_shape_hash.update((" ".join(f"{v:.6f}" for v in vert_p[vid]) + "\n").encode("ascii"))
                if not weights or not any(mark in weights[0][0] for mark in _ARM_MARK):
                    keep_arm = False
                elif weights[0][0] not in arms_heads or weights[0][0] not in arms_nodes:
                    keep_arm = False
                else:
                    arm_pos, arm_normal = apply_frames(vert_p[vid], rest_normal, weights, arms_frames)
                    arm_corners.append((arm_pos, arm_normal, uv, weights))
                    arm_points.append(arm_pos)
            if mirror:
                corners = list(reversed(corners))
                arm_corners = list(reversed(arm_corners))
            body_tris.append((material_of(poly), corners))
            if keep_arm:
                arm_tris.append((material_of(poly), arm_corners))
        if arm_points:
            xs = [point[0] for point in arm_points]
            ys = [point[1] for point in arm_points]
            zs = [point[2] for point in arm_points]
            log(lines, f"arms tris {len(arm_tris)} bbox x {min(xs):.1f}..{max(xs):.1f} y {min(ys):.1f}..{max(ys):.1f} z {min(zs):.1f}..{max(zs):.1f}")
            if max(abs(min(xs)), abs(max(xs)), abs(min(ys)), abs(max(ys)), abs(min(zs)), abs(max(zs))) > 400:
                raise RuntimeError("viewmodel retarget left the arm mesh far from the origin")
        log(lines, f"body tris {len(body_tris)} skipped mats {skipped}")
        dots = []
        for _material, corners in body_tris[:40]:
            p0, p1, p2 = (Vector(corner[0]) for corner in corners)
            geom = (p1 - p0).cross(p2 - p0)
            stored = Vector(corners[0][1])
            if geom.length < 1e-8 or stored.length < 1e-8:
                continue
            dots.append(geom.normalized().dot(stored.normalized()))
        mean_dot = sum(dots) / len(dots) if dots else 0.0
        log(lines, f"winding dot {mean_dot:.3f}")
        if mean_dot < 0.3:
            raise RuntimeError(f"faces are inside out (winding dot {mean_dot:.3f})")
        if not body_tris or not arm_tris:
            raise RuntimeError(f"empty export body {len(body_tris)} arms {len(arm_tris)}")
        write_smd(body_out, body_header, body_tris, body_nodes)
        write_smd(arms_out, arms_header, arm_tris, arms_nodes)
        if source_proportions:
            if body_shape_error > 1e-7:
                raise RuntimeError(f"authored body mesh was deformed: {body_shape_error}")
            audit["mesh_deformation_max"] = body_shape_error
            audit["source_corner_position_sha256"] = source_shape_hash.hexdigest()
            (output_dir / "si_bind_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
        log(lines, f"wrote {body_out} {os.path.getsize(body_out)}")
        log(lines, f"wrote {arms_out} {os.path.getsize(arms_out)}")
    except Exception:
        log(lines, traceback.format_exc())
        raise SystemExit(1)
    finally:
        with open(log_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))


if __name__ == "__main__":
    main()
