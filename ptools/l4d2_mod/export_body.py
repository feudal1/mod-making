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
    "上半身2": "ValveBiped.Bip01_Spine1",
    "上半身1": "ValveBiped.Bip01_Spine4",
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
_TARGET = 40000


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
_LENGTH_FIT = ("Clavicle", "UpperArm", "Forearm", "Hand", "Finger")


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


def build_frames(src_heads, dst_heads, parents):
    frames = {}
    for name, src_head in src_heads.items():
        if name not in dst_heads:
            continue
        src_aim = _aim(name, src_heads, parents)
        dst_aim = _aim(name, dst_heads, parents)
        fit = 1.0
        if src_aim is None or dst_aim is None:
            rotation = Matrix.Identity(3)
        else:
            up = _up_hint(name)
            src_basis = _basis(src_aim, up)
            dst_basis = _basis(dst_aim, up)
            if src_basis is None or dst_basis is None:
                rotation = Matrix.Identity(3)
            else:
                rotation = dst_basis @ src_basis.inverted()
            if any(token in name for token in _LENGTH_FIT) and src_aim.length > 1e-4:
                fit = dst_aim.length / src_aim.length
        frames[name] = (rotation, src_head, dst_heads[name], fit)
    return frames


def apply_frames(pos, normal, weights, frames):
    acc_p = Vector((0.0, 0.0, 0.0))
    acc_n = Vector((0.0, 0.0, 0.0))
    total = 0.0
    point = Vector(pos)
    norm = Vector(normal)
    for name, weight in weights:
        frame = frames.get(name)
        if frame is None:
            continue
        rotation, src_head, dst_head, fit = frame
        acc_p += weight * (dst_head + (rotation @ (point - src_head)) * fit)
        acc_n += weight * (rotation @ norm)
        total += weight
    if total <= 1e-6:
        return pos, normal
    acc_n /= total
    if acc_n.length > 1e-8:
        acc_n.normalize()
    else:
        acc_n = Vector((0.0, 0.0, 1.0))
    return (acc_p / total).to_tuple(), acc_n.to_tuple()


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
        tri = src.modifiers.new("Triangulate", "TRIANGULATE")
        bpy.ops.object.modifier_apply(modifier=tri.name)
        count = len(src.data.vertices)
        if count > _TARGET:
            dec = src.modifiers.new("Decimate", "DECIMATE")
            dec.ratio = _TARGET / count
            bpy.ops.object.modifier_apply(modifier=dec.name)
            log(lines, f"decimate {count} -> {len(src.data.vertices)}")
        else:
            log(lines, f"verts {count}")

        def bone_world(arm, name):
            return arm.matrix_world @ arm.data.bones[name].head_local

        pmx = {
            "pelvis": bone_world(mmd_arm, "下半身"),
            "head": bone_world(mmd_arm, "頭"),
            "lhand": bone_world(mmd_arm, "左手首"),
            "rhand": bone_world(mmd_arm, "右手首"),
            "lfoot": bone_world(mmd_arm, "左足首"),
            "rfoot": bone_world(mmd_arm, "右足首"),
        }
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

        best = None
        for mirror in (False, True):
            for step in range(4):
                yaw = step * math.pi / 2
                total, trans = score_of(yaw, mirror)
                if best is None or total < best[0]:
                    best = (total, yaw, mirror, trans)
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
            vert_w.append(ranked_weights(acc))
        vert_p = [xform_point(tuple(src.matrix_world @ vert.co), scale, yaw, mirror, trans) for vert in mesh.vertices]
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
        for label in ("ValveBiped.Bip01_L_UpperArm", "ValveBiped.Bip01_L_Forearm", "ValveBiped.Bip01_L_Hand"):
            frame = body_frames.get(label)
            if frame:
                _rotation, _src, _dst, fit = frame
                log(lines, f"fit {label.split('_')[-1]} {fit:.3f}")
        used_names = sorted({name for weights in vert_w for name, _w in weights})
        arm_primary = [weights for weights in vert_w if weights and any(mark in weights[0][0] for mark in _ARM_MARK)]
        log(lines, f"weight bones {len(used_names)} pmx heads {len(pmx_heads)} arm primary {len(arm_primary)} arm nodes {len(arms_nodes)}")
        log(lines, "used " + ", ".join(used_names))
        from collections import Counter
        primary = Counter(weights[0][0] for weights in vert_w if weights)
        log(lines, "primary " + ", ".join(f"{name}:{count}" for name, count in primary.most_common(12)))
        for weights in vert_w:
            if any("_Hand" in name or "_Finger" in name or "_UpperArm" in name for name, _weight in weights):
                log(lines, f"example {weights}")
                break
        if arm_primary:
            sample = arm_primary[0][0][0]
            log(lines, f"sample {sample} body {sample in body_m} arms {sample in arms_m} nodes {sample in arms_nodes} {arm_primary[0][:3]}")

        def material_of(poly):
            if poly.material_index >= len(mesh.materials) or mesh.materials[poly.material_index] is None:
                return "m00"
            material = mesh.materials[poly.material_index]
            names = [material.name]
            mmd = getattr(material, "mmd_material", None)
            if mmd is not None and getattr(mmd, "name_j", ""):
                names.insert(0, mmd.name_j)
            for name in names:
                if name in by_name:
                    return by_name[name]
                base = name.split(".")[0]
                if base in by_name:
                    return by_name[base]
            return "m00"

        body_tris = []
        arm_tris = []
        arm_points = []
        for poly in mesh.polygons:
            if len(poly.loop_indices) != 3:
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
                uv = (uv[0], 1.0 - uv[1])
                weights = vert_w[vid]
                pos, normal = apply_frames(vert_p[vid], rest_normal, weights, body_frames)
                corners.append((pos, normal, uv, weights))
                if not weights or not any(mark in weights[0][0] for mark in _ARM_MARK):
                    keep_arm = False
                elif weights[0][0] not in arms_frames or weights[0][0] not in arms_nodes:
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
        log(lines, f"body tris {len(body_tris)}")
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
