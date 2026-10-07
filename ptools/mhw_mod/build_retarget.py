"""Bind the Hyacine PMX onto the female leather body and export mod3 files.

Run with Blender:
  blender --background --factory-startup --python build_retarget.py

Head, arms, waist and legs are collapsed to a point so the leather pieces
do not draw over the body. The body keeps the original leather material name
so the game's existing mrl3 still binds.
"""
import json
import os
import shutil
import sys

import bpy
from mathutils import Matrix

sys.stdout.reconfigure(encoding="utf-8")

ADDON = r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.2\scripts\addons\Modding_Toolkit"
VANILLA = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl001_0000"
OUT = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl001_0000"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl001_0000"
PARTS = ("body", "helm", "arm", "wst", "leg")


def log(msg):
    print(msg, flush=True)


def enable(mod):
    bpy.ops.preferences.addon_enable(module=mod)
    log("enabled " + mod)


def find_pmx():
    root = r"C:\modemake"
    for name in os.listdir(root):
        if not name.endswith("d6edf925001c0ecc0fa8a021934b1683"):
            continue
        folder = os.path.join(root, name)
        for fn in os.listdir(folder):
            if fn.lower().endswith(".pmx") and "杖" not in fn:
                return os.path.join(folder, fn)
    raise SystemExit("pmx not found")


def bone_map():
    mmd = json.load(open(os.path.join(ADDON, "assets", "presets", "import", "MMD.json"), encoding="utf-8"))
    mh = json.load(open(os.path.join(ADDON, "assets", "presets", "bone", "mhwi_world.json"), encoding="utf-8"))
    out = {}
    for key, entry in mmd["mappings"].items():
        tgt = mh["mappings"].get(key, {}).get("main") or []
        if not tgt:
            continue
        for src in entry.get("main") or []:
            out[src] = tgt[0]
    return out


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


def head_world(arm, name):
    bone = arm.data.bones.get(name)
    if bone is None:
        return None
    return arm.matrix_world @ bone.head_local


def depth(arm, name):
    bone = arm.data.bones[name]
    n = 0
    while bone.parent:
        n += 1
        bone = bone.parent
    return n


def export_collection(col, filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    result = bpy.ops.mhw_mod3.export_mhw_mod3(
        filepath=filepath,
        autoSolveRepeatedUVs=True,
        preserveSharpEdges=True,
        useBlenderMaterialName=True,
        invisibleMantlesModFix=True,
        exportAllLODs=False,
        selectedOnly=False,
        visibleOnly=False,
    )
    log(f"export {filepath} {set(result)} size={os.path.getsize(filepath) if os.path.isfile(filepath) else 0}")
    return "FINISHED" in result


def collapse_part(part):
    path = os.path.join(VANILLA, part, "mod", f"f_{part}001_0000.mod3")
    created = import_mod3(path, clear=False)
    col = mod3_collection(created)
    meshes = [o for o in created if o.type == "MESH"]
    if not meshes or col is None:
        log("collapse skip " + part)
        return
    for obj in meshes:
        obj.scale = (0.0, 0.0, 0.0)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.select_set(False)
    out = os.path.join(OUT, part, "mod", f"f_{part}001_0000.mod3")
    export_collection(col, out)


def main():
    enable("mmd_tools")
    enable("MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False

    body_path = os.path.join(VANILLA, "body", "mod", "f_body001_0000.mod3")
    created = import_mod3(body_path, clear=True)
    mhw_arm = next(o for o in created if o.type == "ARMATURE")
    leather_meshes = [o for o in created if o.type == "MESH"]
    col = mod3_collection(created)
    leather_mat = None
    for mesh in leather_meshes:
        if mesh.data.materials:
            leather_mat = mesh.data.materials[0]
            leather_mat.name = "Ch_Pl_Standard_Mt"
            break
    log(f"leather meshes {len(leather_meshes)} mat {leather_mat.name if leather_mat else None} col {col.name if col else None}")

    pmx = find_pmx()
    before = set(bpy.data.objects)
    bpy.ops.mmd_tools.import_model(filepath=pmx, scale=1.0, types={"MESH", "ARMATURE"})
    new_objs = [o for o in bpy.data.objects if o not in before]
    pmx_arm = next(o for o in new_objs if o.type == "ARMATURE")
    pmx_meshes = [o for o in new_objs if o.type == "MESH"]
    log(f"pmx arm {pmx_arm.name} bones {len(pmx_arm.data.bones)} meshes {len(pmx_meshes)}")

    mapping = bone_map()
    pairs = [(s, d) for s, d in mapping.items() if s in pmx_arm.data.bones and d in mhw_arm.data.bones]
    log(f"mapped bones {len(pairs)}")

    src_name = "下半身" if "下半身" in pmx_arm.data.bones else pairs[0][0]
    dst_name = "MhBone_013" if "MhBone_013" in mhw_arm.data.bones else pairs[0][1]
    src_head = "頭" if "頭" in pmx_arm.data.bones else None
    span_mhw = (head_world(mhw_arm, "MhBone_004") - head_world(mhw_arm, dst_name)).length
    span_pmx = (head_world(pmx_arm, src_head) - head_world(pmx_arm, src_name)).length
    scale = span_mhw / span_pmx
    log(f"scale {scale:.4f} span mhw {span_mhw:.3f} pmx {span_pmx:.3f}")
    pmx_pelvis = head_world(pmx_arm, src_name)
    mhw_pelvis = head_world(mhw_arm, dst_name)

    for mesh in pmx_meshes:
        if mesh.data.shape_keys:
            bpy.context.view_layer.objects.active = mesh
            bpy.ops.object.shape_key_remove(all=True)
        for mod in list(mesh.modifiers):
            mesh.modifiers.remove(mod)
        for vert in mesh.data.vertices:
            world = mesh.matrix_world @ vert.co
            placed = (world - pmx_pelvis) * scale + mhw_pelvis
            vert.co = mhw_arm.matrix_world.inverted() @ placed
        mesh.parent = None
        mesh.matrix_world = mhw_arm.matrix_world.copy()
        zs = [v.co.z for v in mesh.data.vertices]
        log(f"placed {mesh.name} z {min(zs):.3f} {max(zs):.3f}")
        if leather_mat:
            mesh.data.materials.clear()
            mesh.data.materials.append(leather_mat)
        groups = {vg.name: vg for vg in mesh.vertex_groups}
        for src, dst in pairs:
            vg = groups.get(src)
            if vg is None:
                continue
            if dst in mesh.vertex_groups and mesh.vertex_groups[dst] != vg:
                mesh.vertex_groups.remove(mesh.vertex_groups[dst])
            vg.name = dst
        mod = mesh.modifiers.new("Armature", "ARMATURE")
        mod.object = mhw_arm
        for old_col in list(mesh.users_collection):
            old_col.objects.unlink(mesh)
        col.objects.link(mesh)

    for mesh in leather_meshes:
        bpy.data.objects.remove(mesh, do_unlink=True)

    body_out = os.path.join(OUT, "body", "mod", "f_body001_0000.mod3")
    ok = export_collection(col, body_out)
    if not ok:
        raise SystemExit("body export failed")

    for part in PARTS:
        if part == "body":
            continue
        collapse_part(part)

    # Ship the body material files the mrl3 already points at, plus the new meshes.
    for part in PARTS:
        src_dir = os.path.join(VANILLA, part, "mod")
        dst_dir = os.path.join(OUT, part, "mod")
        os.makedirs(dst_dir, exist_ok=True)
        for fn in os.listdir(src_dir):
            if fn.endswith(".mod3"):
                continue
            shutil.copy2(os.path.join(src_dir, fn), os.path.join(dst_dir, fn))

    if os.path.isdir(GAME):
        shutil.rmtree(GAME)
    shutil.copytree(OUT, GAME)
    log("installed " + GAME)


if __name__ == "__main__":
    main()
