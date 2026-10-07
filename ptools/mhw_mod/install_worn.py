"""Put the built Hyacine body on the armor this hunter is actually wearing.

Save slot: female, armor series 520 = pl038_0020. Leather pl001 is not equipped.
Run:
  blender --background --factory-startup --python install_worn.py
"""
import os
import shutil
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

VANILLA = r"C:\modemake\mhw_fengjin\run_20261006\vanilla\pl\f_equip\pl038_0020"
HYACINE = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl001_0000\body\mod\f_body001_0000.mod3"
OUT = r"C:\modemake\mhw_fengjin\run_20261006\mod\nativePC\pl\f_equip\pl038_0020"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World\nativePC\pl\f_equip\pl038_0020"
PARTS = ("body", "helm", "arm", "wst", "leg")


def log(msg):
    print(msg, flush=True)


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
    log(f"export {os.path.basename(filepath)} {set(result)} size={os.path.getsize(filepath) if os.path.isfile(filepath) else 0}")
    return "FINISHED" in result


def collapse(part):
    path = os.path.join(VANILLA, part, "mod", f"f_{part}038_0020.mod3")
    created = import_mod3(path, clear=False)
    col = mod3_collection(created)
    meshes = [o for o in created if o.type == "MESH"]
    if not meshes or col is None:
        raise SystemExit("collapse failed " + part)
    for obj in meshes:
        obj.scale = (0.0, 0.0, 0.0)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.select_set(False)
    out = os.path.join(OUT, part, "mod", f"f_{part}038_0020.mod3")
    if not export_collection(col, out):
        raise SystemExit("export failed " + part)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False

    body_path = os.path.join(VANILLA, "body", "mod", "f_body038_0020.mod3")
    created = import_mod3(body_path, clear=True)
    arm = next(o for o in created if o.type == "ARMATURE")
    armor_meshes = [o for o in created if o.type == "MESH"]
    col = mod3_collection(created)
    mat = None
    for mesh in armor_meshes:
        if mesh.data.materials:
            mat = mesh.data.materials[0]
            break
    if mat is not None:
        mat.name = "Ch_Pl_Standard_Mt"
    log(f"zorah bones {len(arm.data.bones)} mat {mat.name if mat else None}")

    hy = import_mod3(HYACINE, clear=False)
    hy_meshes = [o for o in hy if o.type == "MESH"]
    hy_arm = next(o for o in hy if o.type == "ARMATURE")
    missing = []
    for mesh in hy_meshes:
        if mat:
            mesh.data.materials.clear()
            mesh.data.materials.append(mat)
        for mod in list(mesh.modifiers):
            if mod.type == "ARMATURE":
                mesh.modifiers.remove(mod)
        mod = mesh.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        for old in list(mesh.users_collection):
            old.objects.unlink(mesh)
        col.objects.link(mesh)
        for vg in mesh.vertex_groups:
            if vg.name not in arm.data.bones:
                missing.append(vg.name)
    log(f"hyacine meshes {len(hy_meshes)} groups missing on zorah {sorted(set(missing))}")
    for mesh in armor_meshes:
        bpy.data.objects.remove(mesh, do_unlink=True)
    bpy.data.objects.remove(hy_arm, do_unlink=True)

    body_out = os.path.join(OUT, "body", "mod", "f_body038_0020.mod3")
    if not export_collection(col, body_out):
        raise SystemExit("body export failed")

    for part in PARTS:
        if part == "body":
            continue
        collapse(part)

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
