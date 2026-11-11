#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把第二个网格导入 /Game/Characters/MainChar/W/Meshes/Orig（不动 Meshes 主目录）。

步骤：清 Orig → 导 FBX（复用 Base_skeleton，不建新骨架）→ 指物理资产 →
导 O_slot_XX 贴图 → 建同名 MI → 按槽位绑材质 → 保存。
"""
import os

from .ue_api import send_python_code_request
from .mat_instance import sync_sample_content, ensure_asset_from_sample


def import_sk_w_orig(fbx_path: str, tex_dir: str, asset_name: str = "SK_W_Orig"):
    fbx_path = (fbx_path or "").replace("\\", "/")
    tex_dir = (tex_dir or "").replace("\\", "/")
    master_material_path = "/Game/Characters/_Shared/Materials/Master/M_CharaMaster_Cloth"
    sync_sample_content()
    ensure_asset_from_sample(master_material_path)
    code = r'''
import unreal, os, glob

fbx_path = __FBX_PATH__
tex_dir = __TEX_DIR__
asset_name = __ASSET_NAME__
orig_dir = "/Game/Characters/MainChar/W/Meshes/Orig"
tex_folder = "/Game/Characters/MainChar/W/Textures"
mat_folder = "/Game/Characters/MainChar/W/Materials"
lines = []

part = ""
for seg in orig_dir.strip("/").split("/"):
    part += "/" + seg
    if not unreal.EditorAssetLibrary.does_directory_exist(part):
        if not unreal.EditorAssetLibrary.make_directory(part):
            raise RuntimeError("创建文件夹失败: " + part)

for p in unreal.EditorAssetLibrary.list_assets(orig_dir, recursive=True, include_folder=False):
    unreal.EditorAssetLibrary.delete_asset(p)

if not os.path.exists(fbx_path):
    result = "文件路径无效: " + fbx_path
else:
    base_skel = unreal.EditorAssetLibrary.load_asset("/Game/Characters/Skeleton/Base_skeleton")
    phys = unreal.EditorAssetLibrary.load_asset("/Game/Characters/MainChar/W/Meshes/SK_W_MainChar_01_PhysicsAsset")
    lines.append("skeleton=%s physics=%s" % (bool(base_skel), bool(phys)))

    task = unreal.AssetImportTask()
    task.set_editor_property("filename", fbx_path)
    task.set_editor_property("destination_path", orig_dir)
    task.set_editor_property("save", True)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)

    options = unreal.FbxImportUI()
    options.set_editor_property("automated_import_should_detect_type", False)
    options.set_editor_property("import_mesh", True)
    options.set_editor_property("import_as_skeletal", True)
    options.set_editor_property("import_animations", False)
    options.set_editor_property("import_materials", False)
    options.set_editor_property("import_textures", False)
    options.set_editor_property("create_physics_asset", False)
    options.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    if base_skel:
        try:
            options.set_editor_property("skeleton", base_skel)
        except Exception as e:
            lines.append("skeleton 设置失败: %s" % e)

    skel = options.skeletal_mesh_import_data
    for name, value in (
        ("import_meshes_in_bone_hierarchy", True),
        ("import_morph_targets", False),
        ("preserve_smoothing_groups", True),
        ("update_skeleton_reference_pose", False),
        ("use_t0_as_ref_pose", False),
        ("convert_scene", True),
        ("import_uniform_scale", 1.0),
    ):
        try:
            skel.set_editor_property(name, value)
        except Exception as err:
            lines.append("跳过骨骼导入项 %s: %s" % (name, err))
    try:
        skel.set_editor_property(
            "normal_import_method",
            unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS,
        )
    except Exception:
        pass
    task.set_editor_property("options", options)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

    mesh = unreal.EditorAssetLibrary.load_asset(orig_dir + "/" + asset_name)
    if mesh is None:
        for p in list(task.get_editor_property("imported_object_paths") or []):
            obj = unreal.EditorAssetLibrary.load_asset(p)
            if obj and obj.get_class().get_name() == "SkeletalMesh":
                mesh = obj
                break
    if mesh is None:
        lines.append("未找到 SkeletalMesh")
    else:
        mesh_path = mesh.get_path_name()
        lines.append("mesh=%s" % mesh_path)
        if phys:
            try:
                mesh.set_editor_property("physics_asset", phys)
                lines.append("physics_asset -> %s" % phys.get_name())
            except Exception as e:
                lines.append("physics_asset 设置失败: %s" % e)
        cur_skel = None
        try:
            cur_skel = mesh.get_editor_property("skeleton")
        except Exception:
            pass
        lines.append("mesh.skeleton=%s" % (cur_skel.get_path_name() if cur_skel else "NONE"))

        # 导入 O_slot 贴图并建同名 MI
        master = unreal.EditorAssetLibrary.load_asset("/Game/Characters/_Shared/Materials/Master/M_CharaMaster_Cloth")
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

        def assign_basecolor(mi, texture):
            try:
                unreal.MaterialEditingLibrary.set_material_instance_parent(mi, master)
            except Exception:
                mi.set_editor_property("parent", master)
            info = unreal.MaterialParameterInfo()
            info.set_editor_property("name", "BaseColor")
            try:
                info.set_editor_property("association", unreal.MaterialParameterAssociation.GLOBAL_PARAMETER)
            except Exception:
                pass
            tpv = unreal.TextureParameterValue()
            tpv.set_editor_property("parameter_info", info)
            tpv.set_editor_property("parameter_value", texture)
            mi.set_editor_property("texture_parameter_values", [tpv])

        mi_by_name = {}
        for png in sorted(glob.glob(os.path.join(tex_dir, "*.png"))):
            name = os.path.splitext(os.path.basename(png))[0]
            t = unreal.AssetImportTask()
            t.set_editor_property("filename", png.replace("\\", "/"))
            t.set_editor_property("destination_path", tex_folder)
            t.set_editor_property("destination_name", name)
            t.set_editor_property("replace_existing", True)
            t.set_editor_property("automated", True)
            t.set_editor_property("save", True)
            asset_tools.import_asset_tasks([t])
            tex = unreal.EditorAssetLibrary.load_asset(tex_folder + "/" + name)
            if not tex:
                lines.append("FAIL tex " + name)
                continue
            inst_path = mat_folder + "/" + name
            if unreal.EditorAssetLibrary.does_asset_exist(inst_path):
                mi = unreal.EditorAssetLibrary.load_asset(inst_path)
            else:
                mi = asset_tools.create_asset(
                    asset_name=name,
                    package_path=mat_folder,
                    asset_class=unreal.MaterialInstanceConstant,
                    factory=unreal.MaterialInstanceConstantFactoryNew(),
                )
            assign_basecolor(mi, tex)
            unreal.EditorAssetLibrary.save_asset(inst_path, only_if_is_dirty=False)
            mi_by_name[name] = mi
            lines.append("tex+MI %s" % name)

        # 槽位 T_slot_XX -> MI O_slot_XX
        slots = list(mesh.get_editor_property("materials"))
        new_slots = []
        bound = 0
        for slot in slots:
            slot_name = str(slot.get_editor_property("material_slot_name"))
            o_name = "O" + slot_name[1:] if slot_name.startswith("T_") else ("O_" + slot_name)
            mi = mi_by_name.get(o_name)
            sm = unreal.SkeletalMaterial()
            sm.set_editor_property("material_slot_name", slot.get_editor_property("material_slot_name"))
            if mi is not None:
                sm.set_editor_property("material_interface", mi)
                bound += 1
                lines.append("bind %s -> %s" % (slot_name, o_name))
            else:
                try:
                    sm.set_editor_property("material_interface", slot.get_editor_property("material_interface"))
                except Exception:
                    pass
                lines.append("skip %s (无 %s)" % (slot_name, o_name))
            new_slots.append(sm)
        mesh.set_editor_property("materials", new_slots)
        unreal.EditorAssetLibrary.save_asset(mesh_path, only_if_is_dirty=False)
        lines.append("slots=%d bound=%d saved" % (len(new_slots), bound))

    result = "\n".join(lines)

result
'''
    code = (code
            .replace("__FBX_PATH__", repr(fbx_path))
            .replace("__TEX_DIR__", repr(tex_dir))
            .replace("__ASSET_NAME__", repr(asset_name)))
    return send_python_code_request(code)


if __name__ == "__main__":
    import sys
    print(import_sk_w_orig(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "SK_W_Orig"))
