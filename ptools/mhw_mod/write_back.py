"""Write the T-pose Agent mesh back onto the hunter body.

The T-pose is only used to line the arms up with the skeleton. Vertex
positions are then stored in the hunter rest pose, so in-game animations
move the arms instead of leaving them stuck out.

  blender --background --factory-startup --python write_back.py
"""
import math
import os
import re
import shutil
import struct
import sys

import bpy
from mathutils import Matrix, Vector

sys.stdout.reconfigure(encoding="utf-8")

ADDON = r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.2\scripts\addons\Modding_Toolkit"
VANILLA_001 = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl001_0000"
VANILLA_038 = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020"
OUT_001 = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl001_0000"
OUT_038 = r"C:\modemake\mhw_agent\run_20261007\mod\nativePC\pl\f_equip\pl038_0020"
PMX = r"C:\modemake\_Agent_代理人原皮_by_少女前线2：追放_51a75a405578a9940aed776272383a84\_Agent_代理人原皮\GirlsFrontline AgentSSR01.pmx"
GAME_001 = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl001_0000"
GAME_038 = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl038_0020"
MHW_ARMS = (
    ("MhBone_005", 1.0),
    ("MhBone_006", 1.0),
    ("MhBone_007", 1.0),
    ("MhBone_008", 1.0),
    ("MhBone_009", -1.0),
    ("MhBone_010", -1.0),
    ("MhBone_011", -1.0),
    ("MhBone_012", -1.0),
)


def log(msg):
    print(msg, flush=True)


def find_pmx():
    if not os.path.isfile(PMX):
        raise SystemExit("pmx not found")
    return PMX


def bone_map():
    import json

    mmd = json.load(open(os.path.join(ADDON, "assets", "presets", "import", "MMD.json"), encoding="utf-8"))
    mh = json.load(open(os.path.join(ADDON, "assets", "presets", "bone", "mhwi_world.json"), encoding="utf-8"))
    out = {}
    for key, entry in mmd["mappings"].items():
        tgt = mh["mappings"].get(key, {}).get("main") or []
        if not tgt:
            continue
        for src in (entry.get("main") or []) + (entry.get("aux") or []):
            out[src] = tgt[0]
    # This PMX keeps 左腕 / 右腕. The preset only lists 腕.L / 腕.R.
    extra = {}
    for src, dst in out.items():
        if src.endswith(".L"):
            extra["左" + src[:-2]] = dst
        elif src.endswith(".R"):
            extra["右" + src[:-2]] = dst
    out.update(extra)
    ignored = set(mmd.get("exclude") or [])
    for src in list(ignored):
        if src.endswith(".L"):
            ignored.add("左" + src[:-2])
        elif src.endswith(".R"):
            ignored.add("右" + src[:-2])
    return out, ignored


def import_mod3(path, clear):
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(path) + os.sep,
        files=[{"name": os.path.basename(path)}],
        clearScene=clear,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    return [o for o in bpy.data.objects if o not in before]


def mod3_collection(objects):
    for obj in objects:
        for col in obj.users_collection:
            if col.get("~TYPE") == "MHW_MOD3_COLLECTION":
                return col
    return None


def bone_dir(pb):
    return (pb.matrix.to_3x3() @ Vector((0, 1, 0))).normalized()


def align_bone(pb, target):
    y = bone_dir(pb)
    q = y.rotation_difference(target.normalized())
    head = pb.head.copy()
    rot = Matrix.Translation(head) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head)
    pb.matrix = rot @ pb.matrix
    bpy.context.view_layer.update()


def pose_t(arm, pairs):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    for name, sign in pairs:
        pb = arm.pose.bones.get(name)
        if pb is None:
            log("missing bone " + name)
            continue
        align_bone(pb, Vector((sign, 0.0, 0.0)))
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_armature(mesh):
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = mesh.evaluated_get(deps)
    eval_mesh = eval_obj.to_mesh()
    coords = [v.co.copy() for v in eval_mesh.vertices]
    eval_obj.to_mesh_clear()
    if len(coords) != len(mesh.data.vertices):
        raise SystemExit("bake vertex count changed")
    for vert, co in zip(mesh.data.vertices, coords):
        vert.co = co
    for mod in list(mesh.modifiers):
        if mod.type == "ARMATURE":
            mesh.modifiers.remove(mod)


def transfer_group(mesh, src_name, dst_name):
    vg = mesh.vertex_groups.get(src_name)
    if vg is None or src_name == dst_name:
        return vg is not None
    dst = mesh.vertex_groups.get(dst_name)
    if dst is None:
        vg.name = dst_name
        return True
    src_index = vg.index
    for vert in mesh.data.vertices:
        weight = 0.0
        for g in vert.groups:
            if g.group == src_index:
                weight = g.weight
                break
        if weight:
            dst.add([vert.index], weight, "ADD")
    mesh.vertex_groups.remove(vg)
    return True


def material_verts(mesh, names):
    wanted = set()
    for index, mat in enumerate(mesh.data.materials):
        if mat and mat.name.split(".")[0] in names:
            wanted.add(index)
    found = set()
    for poly in mesh.data.polygons:
        if poly.material_index in wanted:
            found.update(poly.vertices)
    return found


def weight_names(mesh, vert):
    names = []
    for g in vert.groups:
        if g.weight > 0.001:
            names.append(mesh.vertex_groups[g.group].name)
    return names


def rigid_bind(mesh, verts, bone_name):
    vg = mesh.vertex_groups.get(bone_name) or mesh.vertex_groups.new(name=bone_name)
    for vi in verts:
        for name in [mesh.vertex_groups[g.group].name for g in mesh.data.vertices[vi].groups]:
            mesh.vertex_groups[name].remove([vi])
        vg.add([vi], 1.0, "REPLACE")


def normalize_weights(mesh):
    for vert in mesh.data.vertices:
        total = sum(g.weight for g in vert.groups)
        if total <= 1e-8:
            continue
        for g in vert.groups:
            g.weight /= total


def head_world(arm, name):
    for candidate in (name, "头" if name == "頭" else name):
        bone = arm.data.bones.get(candidate)
        if bone is not None:
            return arm.matrix_world @ bone.head_local
    raise SystemExit("missing bone " + name)


def scale_bones(arm, factor, pivot):
    """Scale the hunter rest pose around the foot so height follows the mesh."""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in arm.data.edit_bones:
        bone.head = pivot + (bone.head - pivot) * factor
        bone.tail = pivot + (bone.tail - pivot) * factor
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def export_collection(col, filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    result = bpy.ops.mhw_mod3.export_mhw_mod3(
        filepath=filepath,
        autoSolveRepeatedUVs=True,
        preserveSharpEdges=True,
        useBlenderMaterialName=True,
        invisibleMantlesModFix=False,
        exportAllLODs=False,
        selectedOnly=False,
        visibleOnly=False,
    )
    size = os.path.getsize(filepath) if os.path.isfile(filepath) else 0
    log(f"export {os.path.basename(filepath)} {set(result)} size={size}")
    return "FINISHED" in result


def primary_mesh(meshes):
    return max(meshes, key=lambda mesh: len(mesh.data.vertices))


def stamp_mesh(mesh, source):
    """Keep the vanilla material name, including the __N suffix the mrl3 hash expects."""
    raw = source.data.materials[0].name if source.data.materials else "Ch_Pl_Standard_Mt"
    name = raw.split(".")[0]
    match = re.search(r"Group_(\d+)", source.name)
    group_id = match.group(1) if match else "0"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mesh.data.materials.clear()
    mesh.data.materials.append(mat)
    mesh.name = f"Group_{group_id}_Sub_0__{name}"
    for key in ("Mod3_Mesh_ShadowFlag", "Mod3_Mesh_RenderMode", "Mod3_Mesh_Unkn", "Mod3_Mesh_Index"):
        if key in source.data:
            mesh.data[key] = source.data[key]
    log(f"stamp {mesh.name}")


# 带 + / (Hide) 的是叠在本体上的壳或隐藏件。身体材质不透明，画出来就是破面和碎片。
DROP_OVERLAYS = {"顏+", "顔+", "髪飾+", "髮飾+", "Eyes+", "Emotions"}


def overlay_material(name):
    base = name.split(".")[0]
    return base in DROP_OVERLAYS or "(Hide)" in base


def drop_overlays(mesh):
    drop = set()
    for index, mat in enumerate(mesh.data.materials):
        if mat and overlay_material(mat.name):
            drop.add(index)
    if not drop:
        log("no overlay materials")
        return
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    faces = [face for face in bm.faces if face.material_index in drop]
    bmesh.ops.delete(bm, geom=faces, context="FACES")
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    log(f"dropped overlay faces {len(faces)}")


def drop_back_sheets(mesh):
    """The back ribbons are flat sheets. On the chest bone they swing out as mirror planes."""
    import bmesh

    drop_index = set()
    for index, mat in enumerate(mesh.data.materials):
        if mat and mat.name.split(".")[0] in {"背帶", "背帶+"}:
            drop_index.add(index)
    cape_groups = {vg.index for vg in mesh.vertex_groups if "披肩" in vg.name}
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    drop = []
    for face in bm.faces:
        if face.material_index in drop_index:
            drop.append(face)
            continue
        hits = 0
        for vert in face.verts:
            for g in mesh.data.vertices[vert.index].groups:
                if g.group in cape_groups and g.weight > 0.3:
                    hits += 1
                    break
        if hits >= 2:
            drop.append(face)
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    log(f"dropped back sheets {len(drop)}")


def drop_upper_half(mesh, arm):
    """Diagnostic cut: waist-down skin and shoes only. Skirt sheets stay out so the next look isolates them."""
    import bmesh

    keep = {"肌", "肌2", "鞋"}
    waist = arm.data.bones["MhBone_013"].head_local.z
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    drop = []
    for face in bm.faces:
        center = sum(v.co.z for v in face.verts) / len(face.verts)
        mat = mesh.data.materials[face.material_index] if mesh.data.materials else None
        name = mat.name.split(".")[0] if mat else ""
        if center > waist or name not in keep:
            drop.append(face)
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()
    log(f"dropped upper and skirt {len(drop)} waist_z {waist:.3f}")


def straighten_shins(mesh, arm):
    """The calf mesh sits off the straight shin. The game pulls that bone straight and the calf shears."""
    pairs = (
        ("MhBone_014", "MhBone_015", "MhBone_016"),
        ("MhBone_018", "MhBone_019", "MhBone_020"),
    )
    for thigh_name, shin_name, ankle_name in pairs:
        knee = arm.data.bones[shin_name].head_local.copy()
        target = arm.data.bones[ankle_name].head_local.copy()
        calf = []
        boots = []
        for vert in mesh.data.vertices:
            best = None
            weight = 0.0
            for g in vert.groups:
                if g.weight > weight:
                    weight = g.weight
                    best = mesh.vertex_groups[g.group].name
            if best == ankle_name:
                boots.append(vert.index)
            elif best == thigh_name and vert.co.z < knee.z + 0.02:
                calf.append(vert.index)
        if len(boots) < 8:
            log(f"straighten {shin_name} skipped boots {len(boots)}")
            continue
        center = Vector()
        for vi in boots:
            center += mesh.data.vertices[vi].co
        center /= len(boots)
        src = center - knee
        dst = target - knee
        if src.length < 1e-5 or dst.length < 1e-5:
            continue
        rot = src.rotation_difference(dst).to_matrix()
        for vi in calf + boots:
            vert = mesh.data.vertices[vi]
            vert.co = knee + rot @ (vert.co - knee)
        shin = mesh.vertex_groups.get(shin_name) or mesh.vertex_groups.new(name=shin_name)
        for vi in calf:
            for name in [mesh.vertex_groups[g.group].name for g in mesh.data.vertices[vi].groups]:
                mesh.vertex_groups[name].remove([vi])
            shin.add([vi], 1.0, "REPLACE")
        log(
            f"straighten {shin_name} calf {len(calf)} boots {len(boots)} "
            f"from {tuple(round(c, 3) for c in center)} to {tuple(round(c, 3) for c in target)}"
        )


def plant_legs(mesh, arm):
    """Slide each slice of the leg onto the bone so the joints sit inside the calf and the boot."""
    chains = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    for names in chains:
        bone = arm.data.bones[names[1]].head_local
        ids = []
        for vert in mesh.data.vertices:
            best = None
            weight = 0.0
            for g in vert.groups:
                if g.weight > weight:
                    weight = g.weight
                    best = mesh.vertex_groups[g.group].name
            if best in names:
                ids.append(vert.index)
        bins = {}
        for vi in ids:
            key = round(mesh.data.vertices[vi].co.z / 0.04)
            bins.setdefault(key, []).append(vi)
        shifted = 0
        for group in bins.values():
            center = Vector()
            for vi in group:
                center += mesh.data.vertices[vi].co
            center /= len(group)
            delta = Vector((bone.x - center.x, bone.y - center.y, 0.0))
            if delta.length < 1e-4:
                continue
            for vi in group:
                mesh.data.vertices[vi].co += delta
            shifted += len(group)
        log(f"plant {names[1]} verts {shifted} onto ({bone.x:.3f}, {bone.y:.3f})")


def lengthen_legs(mesh, arm):
    """Stretch the whole leg bone chain down to the mesh sole. Vertices are not moved."""
    chains = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    soles = {}
    for thigh, shin, ankle, toe in chains:
        vg = mesh.vertex_groups.get(ankle)
        if vg is None:
            continue
        sole = None
        for vert in mesh.data.vertices:
            weight = 0.0
            for g in vert.groups:
                if g.group == vg.index and g.weight > weight:
                    weight = g.weight
            if weight < 0.5:
                continue
            if sole is None or vert.co.z < sole:
                sole = vert.co.z
        if sole is not None:
            soles[toe] = (thigh, shin, ankle, toe, sole)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for thigh, shin, ankle, toe, sole in soles.values():
        hip = arm.data.edit_bones[thigh].head.z
        toe_z = arm.data.edit_bones[toe].head.z
        span = toe_z - hip
        if abs(span) < 1e-5:
            continue
        factor = (sole - hip) / span
        for name in (shin, ankle, toe):
            bone = arm.data.edit_bones[name]
            for attr in ("head", "tail"):
                point = getattr(bone, attr).copy()
                point.z = hip + (point.z - hip) * factor
                setattr(bone, attr, point)
        log(f"lengthen {toe} factor {factor:.3f} sole {sole:.3f}")
    bpy.ops.object.mode_set(mode="OBJECT")


def shift_skeleton_back(mesh, arm):
    """The skeleton sits in front of the mesh. Slide every bone back onto it."""
    pelvis = arm.data.bones["MhBone_013"].head_local
    band = [
        vert.co.y
        for vert in mesh.data.vertices
        if abs(vert.co.z - pelvis.z) < 0.05 and abs(vert.co.x) < 0.2
    ]
    if len(band) < 20:
        log("shift back skipped")
        return
    delta = (sum(band) / len(band)) - pelvis.y
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in arm.data.edit_bones:
        head = bone.head.copy()
        tail = bone.tail.copy()
        head.y += delta
        tail.y += delta
        bone.head = head
        bone.tail = tail
    bpy.ops.object.mode_set(mode="OBJECT")
    log(f"shift skeleton back {delta:.3f}")


def seat_toes(mesh, arm):
    """Put the toe joint inside the boot tip. The shaft above the foot is not an ankle.

    Vertex positions stay where they are. Only the toe bone and some boot weights move.
    """
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    for thigh, shin, ankle, toe in sides:
        vg = mesh.vertex_groups.get(ankle)
        if vg is None:
            continue
        pts = []
        for vert in mesh.data.vertices:
            weight = 0.0
            for g in vert.groups:
                if g.group == vg.index and g.weight > weight:
                    weight = g.weight
            if weight >= 0.5:
                pts.append(vert)
        if len(pts) < 10:
            continue
        sole = min(vert.co.z for vert in pts)
        knee_z = arm.data.bones[shin].head_local.z
        foot_z = sole + 0.2
        to_thigh = [vert.index for vert in pts if vert.co.z > knee_z]
        to_shin = [vert.index for vert in pts if foot_z < vert.co.z <= knee_z]
        kept = [vert for vert in pts if vert.co.z <= foot_z]
        for name, ids in ((thigh, to_thigh), (shin, to_shin)):
            if not ids:
                continue
            vg.remove(ids)
            dst = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
            dst.add(ids, 1.0, "REPLACE")
        front = [vert.co for vert in kept if vert.co.y < 0.0] or [vert.co for vert in kept]
        acc = sum(front, Vector()) / len(front)
        tip = min(front, key=lambda point: point.y)
        target = Vector(((acc.x + tip.x) * 0.5, (acc.y + tip.y) * 0.5, sole))
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        toe_bone = arm.data.edit_bones[toe]
        toe_bone.use_connect = False
        toe_bone.head = target
        toe_bone.tail = target + Vector((0.0, 0.0, 0.05))
        bpy.ops.object.mode_set(mode="OBJECT")
        log(f"seat {toe} {tuple(round(c, 3) for c in target)} shaft thigh {len(to_thigh)} shin {len(to_shin)}")


def skin_legs_like_luoxi(mesh, arm):
    """Weight the legs like Luoxi, and shorten only the height.

    Thickness stays. The sole is pulled up to the vanilla toe so it does not
    sink through the floor. Thigh on the thigh bone, calf and shoe on the shin.
    """
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_017", 1.0),
        ("MhBone_018", "MhBone_019", "MhBone_021", -1.0),
    )
    index_of = {}
    for group in mesh.vertex_groups:
        index_of[group.index] = group.name

    def dominant(vert):
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = g.group
        return index_of.get(best)

    for thigh, shin, toe, sign in sides:
        ankle = "MhBone_016" if sign > 0 else "MhBone_020"
        pivot_z = arm.data.bones[thigh].head_local.z
        knee_z = arm.data.bones[shin].head_local.z
        toe_z = arm.data.bones[toe].head_local.z
        verts = []
        sole = None
        for vert in mesh.data.vertices:
            name = dominant(vert)
            if name not in {thigh, shin, ankle, toe}:
                continue
            verts.append(vert)
            if sole is None or vert.co.z < sole:
                sole = vert.co.z
        if len(verts) < 200 or sole is None:
            log(f"skip {thigh} verts {len(verts)}")
            continue
        span = sole - pivot_z
        factor = (toe_z - pivot_z) / span if abs(span) > 1e-5 else 1.0
        if factor < 0.98:
            for vert in verts:
                vert.co.z = pivot_z + (vert.co.z - pivot_z) * factor
            log(f"shorten {thigh} z-only {factor:.3f} sole {sole:.3f} -> {toe_z:.3f} n {len(verts)}")
        band = 0.04
        buckets = {thigh: [], shin: [], "blend": []}
        for vert in verts:
            if vert.co.z > knee_z + band:
                buckets[thigh].append(vert.index)
            elif vert.co.z < knee_z - band:
                buckets[shin].append(vert.index)
            else:
                buckets["blend"].append(vert.index)
        for vert in verts:
            for group in list(vert.groups):
                mesh.vertex_groups[group.group].remove([vert.index])
        thigh_group = mesh.vertex_groups.get(thigh) or mesh.vertex_groups.new(name=thigh)
        shin_group = mesh.vertex_groups.get(shin) or mesh.vertex_groups.new(name=shin)
        if buckets[thigh]:
            thigh_group.add(buckets[thigh], 1.0, "REPLACE")
        if buckets[shin]:
            shin_group.add(buckets[shin], 1.0, "REPLACE")
        for vert_index in buckets["blend"]:
            vert = mesh.data.vertices[vert_index]
            t = (knee_z + band - vert.co.z) / (band * 2.0)
            t = min(1.0, max(0.0, t))
            thigh_group.add([vert_index], 1.0 - t, "REPLACE")
            shin_group.add([vert_index], t, "ADD")
        log(
            f"skin {thigh} n {len(verts)} thigh {len(buckets[thigh])} "
            f"blend {len(buckets['blend'])} shin {len(buckets[shin])}"
        )


def rebind_bracelets(mesh):
    """Beads left on the chest bone stay in the air when the arm swings down."""
    chest = mesh.vertex_groups.get("MhBone_002")
    if chest is None:
        return
    grabbed = {"MhBone_008": [], "MhBone_012": []}
    for vert in mesh.data.vertices:
        weight = 0.0
        best = None
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = g.group
        if best != chest.index or abs(vert.co.x) < 0.4:
            continue
        target = "MhBone_008" if vert.co.x > 0.0 else "MhBone_012"
        grabbed[target].append(vert.index)
    for name, ids in grabbed.items():
        if not ids:
            continue
        for vert_index in ids:
            for group in list(mesh.data.vertices[vert_index].groups):
                mesh.vertex_groups[group.group].remove([vert_index])
        dst = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
        dst.add(ids, 1.0, "REPLACE")
        log(f"bracelet {name} {len(ids)}")


def bind_legs_to_pelvis(mesh):
    """Idle stance tips the thigh backward and the shin further back.

    The skirt stays upright on the pelvis, so the legs go on that same bone.
    """
    leg = {
        "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017",
        "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021",
    }
    index_of = {}
    for name in leg:
        group = mesh.vertex_groups.get(name)
        if group is not None:
            index_of[group.index] = name
    ids = []
    for vert in mesh.data.vertices:
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = g.group
        if index_of.get(best):
            ids.append(vert.index)
    if not ids:
        log("no leg verts")
        return
    for vert_index in ids:
        for group in list(mesh.data.vertices[vert_index].groups):
            mesh.vertex_groups[group.group].remove([vert_index])
    dst = mesh.vertex_groups.get("MhBone_013") or mesh.vertex_groups.new(name="MhBone_013")
    dst.add(ids, 1.0, "REPLACE")
    log(f"legs bound to pelvis {len(ids)}")


def fit_leg_length(mesh, arm):
    """Pull each leg in toward the hip so the sole meets the vanilla toe.

    Hyacine's legs are longer than the hunter's. The idle pose is built for the
    hunter length, so the extra length leans backward as one straight piece.
    """
    sides = (("MhBone_014", "MhBone_017"), ("MhBone_018", "MhBone_021"))
    leg_groups = {
        "MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017",
        "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021",
    }
    index_of = {}
    for name in leg_groups:
        group = mesh.vertex_groups.get(name)
        if group is not None:
            index_of[group.index] = name

    def dominant(vert):
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = g.group
        return index_of.get(best)

    for thigh, toe in sides:
        pivot = arm.data.bones[thigh].head_local.copy()
        toe_z = arm.data.bones[toe].head_local.z
        verts = []
        sole = None
        sign = 1.0 if pivot.x >= 0.0 else -1.0
        for vert in mesh.data.vertices:
            name = dominant(vert)
            if name is None or name not in {thigh, "MhBone_015" if sign > 0 else "MhBone_019", "MhBone_016" if sign > 0 else "MhBone_020", toe}:
                continue
            if abs(vert.co.x) > 0.22:
                continue
            verts.append(vert)
            if sole is None or vert.co.z < sole:
                sole = vert.co.z
        if not verts or sole is None:
            continue
        span = sole - pivot.z
        target = toe_z - pivot.z
        if abs(span) < 1e-5:
            continue
        factor = target / span
        if factor > 0.98:
            log(f"leg {thigh} already fits factor {factor:.3f}")
            continue
        for vert in verts:
            vert.co = pivot + (vert.co - pivot) * factor
        log(f"fit leg {thigh} factor {factor:.3f} sole {sole:.3f} -> {toe_z:.3f} verts {len(verts)}")


def split_leg_weights(mesh, arm):
    """Thigh, calf and foot follow their own joints.

    Binding the whole leg to the thigh makes the idle pose lean backward,
    because that pose tips the thigh and uses the shin to bring the foot back.
    """
    sides = (
        ("MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017"),
        ("MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"),
    )
    names = {name for side in sides for name in side}
    index_of = {}
    for name in names:
        group = mesh.vertex_groups.get(name)
        if group is not None:
            index_of[group.index] = name
    plan = []
    for vert in mesh.data.vertices:
        best_index = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best_index = g.group
        name = index_of.get(best_index)
        if name is None:
            continue
        side = next(s for s in sides if name in s)
        thigh, shin, ankle, toe = side
        knee_z = arm.data.bones[shin].head_local.z
        ankle_z = arm.data.bones[ankle].head_local.z
        # Wide panels are skirt, not the leg column.
        if abs(vert.co.x) > 0.22:
            target = thigh
        elif vert.co.z <= ankle_z:
            target = ankle
        elif vert.co.z <= knee_z:
            target = shin
        else:
            target = thigh
        if target != name:
            plan.append((vert.index, name, target))
    buckets = {}
    for vi, src, dst in plan:
        buckets.setdefault((src, dst), []).append(vi)
    for (src, dst), ids in buckets.items():
        for vert_index in ids:
            for group in list(mesh.data.vertices[vert_index].groups):
                mesh.vertex_groups[group.group].remove([vert_index])
        dst_group = mesh.vertex_groups.get(dst) or mesh.vertex_groups.new(name=dst)
        dst_group.add(ids, 1.0, "REPLACE")
        log(f"split {src} -> {dst} {len(ids)}")


def lock_straight_legs(mesh):
    """Keep the calf on the thigh. The standing pose bends the shin bone, and the calf follows it."""
    pairs = (
        ("MhBone_015", "MhBone_014"),
        ("MhBone_016", "MhBone_014"),
        ("MhBone_017", "MhBone_014"),
        ("MhBone_019", "MhBone_018"),
        ("MhBone_020", "MhBone_018"),
        ("MhBone_021", "MhBone_018"),
    )
    for src_name, dst_name in pairs:
        src = mesh.vertex_groups.get(src_name)
        if src is None:
            continue
        ids = []
        for vert in mesh.data.vertices:
            best = None
            weight = 0.0
            for g in vert.groups:
                if g.weight > weight:
                    weight = g.weight
                    best = g.group
            if best == src.index:
                ids.append(vert.index)
        if not ids:
            continue
        for vert_index in ids:
            for group in list(mesh.data.vertices[vert_index].groups):
                mesh.vertex_groups[group.group].remove([vert_index])
        dst = mesh.vertex_groups.get(dst_name) or mesh.vertex_groups.new(name=dst_name)
        dst.add(ids, 1.0, "REPLACE")
        log(f"lock {src_name} -> {dst_name} {len(ids)}")


def rebind_far_arm(mesh, arm):
    """Verts weighted to an arm bone but sitting far from it turn into the head planes."""
    arm_names = {
        "MhBone_005", "MhBone_006", "MhBone_007", "MhBone_008",
        "MhBone_009", "MhBone_010", "MhBone_011", "MhBone_012",
        "MhBone_080", "MhBone_081", "MhBone_082", "MhBone_083",
    }
    for index in range(31, 64):
        arm_names.add(f"MhBone_{index:03d}")
    head = arm.data.bones["MhBone_004"].head_local
    moved = 0
    pending = []
    for vert in mesh.data.vertices:
        best = None
        weight = 0.0
        for g in vert.groups:
            if g.weight > weight:
                weight = g.weight
                best = mesh.vertex_groups[g.group].name
        bone = arm.data.bones.get(best) if best in arm_names else None
        if bone is None:
            continue
        if (vert.co - bone.head_local).length < 0.45:
            continue
        target = "MhBone_004" if vert.co.z > head.z - 0.02 else "MhBone_002"
        pending.append((vert.index, target))
    for vi, target in pending:
        for name in [mesh.vertex_groups[g.group].name for g in mesh.data.vertices[vi].groups]:
            mesh.vertex_groups[name].remove([vi])
        vg = mesh.vertex_groups.get(target) or mesh.vertex_groups.new(name=target)
        vg.add([vi], 1.0, "REPLACE")
        moved += 1
    log(f"rebound far arm verts {moved}")


def snap_bones(arm, mesh, names):
    """Put the joint where the mesh is, so bending rotates the foot instead of stretching it."""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for name in names:
        vg = mesh.vertex_groups.get(name)
        bone = arm.data.edit_bones.get(name)
        if vg is None or bone is None:
            continue
        acc = Vector((0.0, 0.0, 0.0))
        count = 0
        for vert in mesh.data.vertices:
            for g in vert.groups:
                if g.group == vg.index and g.weight > 0.5:
                    acc += vert.co
                    count += 1
                    break
        if count < 8:
            continue
        delta = (acc / count) - bone.head
        bone.head += delta
        bone.tail += delta
        log(f"snap {name} n={count} delta={tuple(round(c, 3) for c in delta)}")
    bpy.ops.object.mode_set(mode="OBJECT")


def material_image(mat):
    if mat is None or not mat.use_nodes:
        return None
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            return node.image
    return None


def pack_atlas(mesh):
    images = []
    slot_image = []
    for mat in mesh.data.materials:
        img = material_image(mat)
        slot_image.append(img)
        if img is not None and img not in images:
            images.append(img)
    if not images:
        log("no pmx images")
        return None
    cols = max(1, math.ceil(math.sqrt(len(images))))
    cell = 512
    atlas = bpy.data.images.new("hyacine_atlas", cols * cell, cols * cell, alpha=True)
    atlas.colorspace_settings.name = "sRGB"
    pixels = [0.0] * (atlas.size[0] * atlas.size[1] * 4)
    cell_of = {}
    for index, img in enumerate(images):
        cx = index % cols
        cy = index // cols
        cell_of[img] = (cx, cy)
        src = list(img.pixels)
        sw, sh = img.size
        for y in range(cell):
            sy = min(sh - 1, int(y * sh / cell))
            for x in range(cell):
                sx = min(sw - 1, int(x * sw / cell))
                si = (sy * sw + sx) * 4
                dx = cx * cell + x
                dy = cy * cell + y
                di = (dy * atlas.size[0] + dx) * 4
                pixels[di:di + 4] = src[si:si + 4]
        log(f"atlas {img.name} cell {cx},{cy} src {sw}x{sh}")
    atlas.pixels[:] = pixels
    atlas.pack()

    uv = mesh.data.uv_layers.active
    if uv is None:
        return None
    for poly in mesh.data.polygons:
        img = slot_image[poly.material_index] if poly.material_index < len(slot_image) else None
        if img is None or img not in cell_of:
            continue
        cx, cy = cell_of[img]
        for loop in poly.loop_indices:
            u, v = uv.data[loop].uv
            uv.data[loop].uv = ((cx + min(max(u, 0.0), 1.0)) / cols, (cy + min(max(v, 0.0), 1.0)) / cols)
    return atlas


def write_rgba_dds(path, image):
    w, h = image.size
    raw = list(image.pixels)
    # Blender is bottom-up. DDS rows start at the top.
    body = bytearray(w * h * 4)
    for y in range(h):
        src_y = h - 1 - y
        for x in range(w):
            si = (src_y * w + x) * 4
            di = (y * w + x) * 4
            body[di] = int(max(0.0, min(1.0, raw[si])) * 255)
            body[di + 1] = int(max(0.0, min(1.0, raw[si + 1])) * 255)
            body[di + 2] = int(max(0.0, min(1.0, raw[si + 2])) * 255)
            body[di + 3] = int(max(0.0, min(1.0, raw[si + 3])) * 255)
    header = struct.pack(
        "<4sI",
        b"DDS ",
        124,
    )
    flags = 0x1 | 0x2 | 0x4 | 0x8 | 0x1000
    pitch = w * 4
    header += struct.pack("<IIIIIII", flags, h, w, pitch, 0, 1, 0)
    header += b"\x00" * (11 * 4)
    # pixel format: size, flags RGBA, fourcc 0, 32 bits, masks
    header += struct.pack("<II4sIIIII", 32, 0x41, b"\x00\x00\x00\x00", 32, 0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000)
    header += struct.pack("<IIII", 0x1000, 0, 0, 0)
    if len(header) != 128:
        raise SystemExit("dds header " + str(len(header)))
    open(path, "wb").write(header + body)
    return path


def atlas_to_tex(atlas, tex_path):
    from MHW_Model_Editor.addons.MHW_Model_Editor.modules.tex.tex_function import DDSToTex

    w, h = atlas.size
    raw = list(atlas.pixels)
    body = bytearray(w * h * 4)
    for y in range(h):
        src_y = h - 1 - y
        for x in range(w):
            si = (src_y * w + x) * 4
            di = (y * w + x) * 4
            body[di] = int(max(0.0, min(1.0, raw[si])) * 255)
            body[di + 1] = int(max(0.0, min(1.0, raw[si + 1])) * 255)
            body[di + 2] = int(max(0.0, min(1.0, raw[si + 2])) * 255)
            body[di + 3] = int(max(0.0, min(1.0, raw[si + 3])) * 255)

    class Pix:
        dwFourCC = 0

    class Head:
        dwFlags = 0x100F
        dwMipMapCount = 1
        dwWidth = w
        dwHeight = h
        dwDepth = 1
        ddpfPixelFormat = Pix()
        dx10Header = None

    class Fake:
        header = Head()
        data = body

    tex = DDSToTex([Fake()])
    tex.tex.header.format = 9
    os.makedirs(os.path.dirname(tex_path), exist_ok=True)
    tex.write(tex_path)
    log(f"tex {tex_path} {os.path.getsize(tex_path)}")


def install_body(mod3_path, tex_path, out_dir, game_dir, mod3_name, tex_name):
    for dest_root in (out_dir, game_dir):
        body = os.path.join(dest_root, "body", "mod")
        os.makedirs(body, exist_ok=True)
        dest_mod3 = os.path.join(body, mod3_name)
        if os.path.abspath(mod3_path) != os.path.abspath(dest_mod3):
            shutil.copy2(mod3_path, dest_mod3)
        if tex_path and os.path.isfile(tex_path):
            dest_tex = os.path.join(body, tex_name)
            if os.path.abspath(tex_path) != os.path.abspath(dest_tex):
                shutil.copy2(tex_path, dest_tex)
    log("installed " + game_dir)


def main():
    bpy.ops.preferences.addon_enable(module="mmd_tools")
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False

    created = import_mod3(os.path.join(VANILLA_001, "body", "mod", "f_body001_0000.mod3"), clear=True)
    mhw = next(o for o in created if o.type == "ARMATURE")
    leather_meshes = [o for o in created if o.type == "MESH"]
    col = mod3_collection(created)
    leather_body = primary_mesh(leather_meshes)
    log(f"hunter bones {len(mhw.data.bones)} src {leather_body.name}")

    before = set(bpy.data.objects)
    bpy.ops.mmd_tools.import_model(filepath=find_pmx(), scale=1.0, types={"MESH", "ARMATURE"})
    new_objs = [o for o in bpy.data.objects if o not in before]
    pmx_arm = next(o for o in new_objs if o.type == "ARMATURE")
    pmx_mesh = next(o for o in new_objs if o.type == "MESH")
    if pmx_mesh.data.shape_keys:
        bpy.context.view_layer.objects.active = pmx_mesh
        bpy.ops.object.shape_key_remove(all=True)

    pairs = []
    for side, sign, prefix in ((".L", 1.0, "左"), (".R", -1.0, "右")):
        for key in ("肩", "腕", "ひじ", "手首"):
            pairs.append((key + side, sign))
            pairs.append((prefix + key, sign))
    pose_t(pmx_arm, pairs)
    bake_armature(pmx_mesh)
    log(f"baked pmx verts {len(pmx_mesh.data.vertices)}")

    drop_overlays(pmx_mesh)
    drop_back_sheets(pmx_mesh)
    hair_verts = set()
    for vg in pmx_mesh.vertex_groups:
        if not any(k in vg.name for k in ("髪", "髮", "发")):
            continue
        group_index = vg.index
        for vert in pmx_mesh.data.vertices:
            for g in vert.groups:
                if g.group == group_index and g.weight > 0.001:
                    hair_verts.add(vert.index)
                    break
    hair_verts.update(material_verts(pmx_mesh, {"HairA", "HairB", "Cth2-Hat"}))
    log(f"hair ornament verts {len(hair_verts)}")

    # 后长披肩和背带是尾翼。顶点若还带着手臂权重，T 姿逆蒙皮会把它们甩到头两侧。
    wing = material_verts(pmx_mesh, {"背帶", "背帶+", "珠飾"})
    for vg in pmx_mesh.vertex_groups:
        if "披肩" not in vg.name:
            continue
        for vert in pmx_mesh.data.vertices:
            for g in vert.groups:
                if g.group == vg.index and g.weight > 0.001:
                    wing.add(vert.index)
                    break
    arm_keys = ("肩", "腕", "ひじ", "手首", "捩", "指")
    wing_on_arm = 0
    for vi in wing:
        names = weight_names(pmx_mesh, pmx_mesh.data.vertices[vi])
        if any(any(key in name for key in arm_keys) for name in names):
            wing_on_arm += 1
    log(f"wing verts {len(wing)} sharing arm weights {wing_on_arm}")

    shoe_left = set()
    shoe_right = set()
    shoe_knee = 0
    for vi in material_verts(pmx_mesh, {"鞋", "Cth2-Shoes"}):
        names = weight_names(pmx_mesh, pmx_mesh.data.vertices[vi])
        if any("ひざ" in name for name in names):
            shoe_knee += 1
        if any(name.endswith(".L") or name.startswith("左") for name in names):
            shoe_left.add(vi)
        elif any(name.endswith(".R") or name.startswith("右") for name in names):
            shoe_right.add(vi)
    log(f"shoe left {len(shoe_left)} right {len(shoe_right)} knee-weighted {shoe_knee}")

    atlas = pack_atlas(pmx_mesh)

    mapping, ignored = bone_map()
    for src, dst in mapping.items():
        if dst in mhw.data.bones:
            transfer_group(pmx_mesh, src, dst)

    def mapped_target(name):
        if name in ignored:
            return None
        seen = set()
        cur = name
        while cur and cur not in seen:
            seen.add(cur)
            if cur in ignored:
                return None
            dst = mapping.get(cur)
            if dst and dst in mhw.data.bones:
                return dst
            bone = pmx_arm.data.bones.get(cur)
            if bone is None or bone.parent is None:
                break
            cur = bone.parent.name
        if any(k in name for k in ("髪", "發", "頭", "头")):
            return "MhBone_004"
        return None

    pending = [vg.name for vg in pmx_mesh.vertex_groups if vg.name not in mhw.data.bones]
    for name in pending:
        vg = pmx_mesh.vertex_groups.get(name)
        if vg is None:
            continue
        dst = mapped_target(name)
        if not dst:
            pmx_mesh.vertex_groups.remove(vg)
            continue
        dst_vg = pmx_mesh.vertex_groups.get(dst)
        if dst_vg is None:
            vg.name = dst
            continue
        src_index = vg.index
        for vert in pmx_mesh.data.vertices:
            weight = 0.0
            for g in vert.groups:
                if g.group == src_index:
                    weight = g.weight
                    break
            if weight:
                dst_vg.add([vert.index], weight, "ADD")
        pmx_mesh.vertex_groups.remove(vg)
    head = pmx_mesh.vertex_groups.get("MhBone_004")
    if head is None:
        head = pmx_mesh.vertex_groups.new(name="MhBone_004")
    for vi in hair_verts:
        vert = pmx_mesh.data.vertices[vi]
        for name in [pmx_mesh.vertex_groups[g.group].name for g in vert.groups]:
            pmx_mesh.vertex_groups[name].remove([vi])
        head.add([vi], 1.0, "REPLACE")
    log(f"hair bound to head {len(hair_verts)}")
    rigid_bind(pmx_mesh, wing, "MhBone_002")
    rigid_bind(pmx_mesh, shoe_left, "MhBone_016")
    rigid_bind(pmx_mesh, shoe_right, "MhBone_020")
    log(f"wing bound to chest {len(wing)}")
    normalize_weights(pmx_mesh)
    heavy = []
    for vg in pmx_mesh.vertex_groups:
        if not vg.name.startswith("MhBone_"):
            continue
        count = 0
        for vert in pmx_mesh.data.vertices:
            for g in vert.groups:
                if g.group == vg.index and g.weight > 0.2:
                    count += 1
                    break
        if count:
            heavy.append((count, vg.name))
    heavy.sort(reverse=True)
    log("weights " + ", ".join(f"{name}:{count}" for count, name in heavy[:12]))

    pmx_pelvis = head_world(pmx_arm, "下半身")
    pmx_head = head_world(pmx_arm, "頭")
    mhw_pelvis = head_world(mhw, "MhBone_013")
    mhw_head = head_world(mhw, "MhBone_004")
    # PMX 单位大约是猎人的 8 倍。按那个倍数拉高会变成巨人。
    # 头到骨盆对齐普通猎人的身高，身体比例保持模型原样。
    petite = 1.0
    fit = (mhw_head - mhw_pelvis).length / (pmx_head - pmx_pelvis).length
    mesh_scale = petite * fit
    foot = mhw.data.bones["MhBone_017"].head_local.copy()
    log(f"height petite {petite:.2f} mesh_scale {mesh_scale:.4f} foot {tuple(round(v, 3) for v in foot)}")
    scale_bones(mhw, petite, foot)
    mhw_pelvis = head_world(mhw, "MhBone_013")
    inv = mhw.matrix_world.inverted()
    for vert in pmx_mesh.data.vertices:
        world = pmx_mesh.matrix_world @ vert.co
        vert.co = inv @ ((world - pmx_pelvis) * mesh_scale + mhw_pelvis)
    pmx_mesh.parent = None
    pmx_mesh.matrix_world = mhw.matrix_world.copy()

    # 猎人手臂骨的朝向是竖直的，头却排在身体两侧。
    # 把骨拧成 T 再逆蒙皮，前臂会被卷到头顶，游戏里就变成头两侧的镜片，手臂本身消失。
    # 顶点留在缩放后的原位置，权重仍在对应的手臂骨上。
    # 洛茜的腿在腿甲上：大腿、小腿分开，鞋子绑在小腿上，不绑脚踝。
    # 脚踝那节在站立时会把脚往后踢。
    skin_legs_like_luoxi(pmx_mesh, mhw)
    rebind_bracelets(pmx_mesh)

    arm_n = 0
    upper = pmx_mesh.vertex_groups.get("MhBone_006")
    if upper is not None:
        for vert in pmx_mesh.data.vertices:
            for g in vert.groups:
                if g.group == upper.index and g.weight > 0.2:
                    arm_n += 1
                    break
    log(f"upper-arm verts {arm_n}")

    stamp_mesh(pmx_mesh, leather_body)
    for mesh in leather_meshes:
        bpy.data.objects.remove(mesh, do_unlink=True)
    bpy.data.objects.remove(pmx_arm, do_unlink=True)
    for old in list(pmx_mesh.users_collection):
        old.objects.unlink(pmx_mesh)
    col.objects.link(pmx_mesh)
    mod = pmx_mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = mhw

    def shoe_shift(bone_name, vert_ids):
        def center():
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            ev = pmx_mesh.evaluated_get(deps)
            shaped = ev.to_mesh()
            acc = Vector((0.0, 0.0, 0.0))
            count = 0
            for vi in vert_ids:
                if vi >= len(shaped.vertices):
                    continue
                acc += shaped.vertices[vi].co
                count += 1
            ev.to_mesh_clear()
            return acc / max(count, 1)

        rest = center()
        bpy.context.view_layer.objects.active = mhw
        bpy.ops.object.mode_set(mode="POSE")
        pb = mhw.pose.bones.get(bone_name)
        if pb is None:
            log("shoe sim missing " + bone_name)
            bpy.ops.object.mode_set(mode="OBJECT")
            return
        pb.rotation_mode = "XYZ"
        pb.rotation_euler.x += 0.7
        moved = center()
        bpy.ops.pose.transforms_clear()
        bpy.ops.object.mode_set(mode="OBJECT")
        log(f"shoe sim {bone_name} shift {(moved - rest).length:.4f}")

    shoe_shift("MhBone_016", shoe_left)
    shoe_shift("MhBone_020", shoe_right)

    body_001 = os.path.join(OUT_001, "body", "mod", "f_body001_0000.mod3")
    if not export_collection(col, body_001):
        raise SystemExit("leather export failed")

    tex_path = os.path.join(OUT_001, "body", "mod", "f_body001_0000_BML.tex")
    if atlas is not None:
        try:
            atlas_to_tex(atlas, tex_path)
        except Exception as exc:
            log("tex failed " + str(exc))
            tex_path = None
    else:
        tex_path = None

    created038 = import_mod3(os.path.join(VANILLA_038, "body", "mod", "f_body038_0020.mod3"), clear=False)
    mhw038 = next(o for o in created038 if o.type == "ARMATURE")
    foot038 = mhw038.data.bones["MhBone_017"].head_local.copy()
    scale_bones(mhw038, petite, foot038)
    # 腿骨保持原版长度。拉长后游戏仍把脚踩在原版高度，膝盖会一直弯着伸不直。
    col038 = mod3_collection(created038)
    meshes038 = [o for o in created038 if o.type == "MESH"]
    stamp_mesh(pmx_mesh, primary_mesh(meshes038))
    for mesh in meshes038:
        bpy.data.objects.remove(mesh, do_unlink=True)
    for old in list(pmx_mesh.users_collection):
        old.objects.unlink(pmx_mesh)
    col038.objects.link(pmx_mesh)
    for mod in list(pmx_mesh.modifiers):
        if mod.type == "ARMATURE":
            mod.object = mhw038
    body_038 = os.path.join(OUT_038, "body", "mod", "f_body038_0020.mod3")
    if not export_collection(col038, body_038):
        raise SystemExit("zorah export failed")

    install_body(body_001, tex_path, OUT_001, GAME_001, "f_body001_0000.mod3", "f_body001_0000_BML.tex")
    tex_038 = None
    if tex_path:
        tex_038 = os.path.join(OUT_038, "body", "mod", "f_body038_0020_BML.tex")
        shutil.copy2(tex_path, tex_038)
    install_body(body_038, tex_038, OUT_038, GAME_038, "f_body038_0020.mod3", "f_body038_0020_BML.tex")
    log("done")


if __name__ == "__main__":
    main()
