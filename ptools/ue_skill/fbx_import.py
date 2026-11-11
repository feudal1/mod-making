#!/usr/bin/env python3

import argparse
import os

from .ue_api import send_python_code_request

def send_fbx_import_request(fbx_path: str = "", host="localhost", port=8070,
                            char_dir: str = "W", mesh_name: str = "",
                            bind_base_skeleton: bool = False):
    """
    发送FBX导入请求到服务器

    char_dir: MainChar 下的性别目录（"W" 或 "M"）。
    mesh_name: 导入后在 Meshes 下加载的骨骼网格名，默认 SK_<char>_MainChar_01。
    bind_base_skeleton: 导入时直接绑 /Game/Characters/Skeleton/Base_skeleton
        （男性档用，避免再产生一份 skeleton 资产走删除+改名流程）。
    """
    if not fbx_path:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        fbx_path = filedialog.askopenfilename(
            title="选择FBX文件",
            filetypes=[("FBX files", "*.fbx"), ("All files", "*.*")]
        )
        root.destroy()

        if not fbx_path:
            return {"status": "error", "message": "未选择文件"}

    fbx_path = fbx_path.replace("\\", "/")
    report_path = os.path.splitext(fbx_path)[0] + "_ue_import.txt"
    dest_path = "/Game/Characters/MainChar/%s/Meshes" % char_dir
    if not mesh_name:
        mesh_name = "SK_%s_MainChar_01" % char_dir

    code = r"""
import unreal
import os

if not hasattr(unreal, "EditorAssetLibrary"):
    raise RuntimeError(
        "unreal 模块缺少 EditorAssetLibrary：请在 UE「编辑→插件」中启用 "
        "Editor Scripting Utilities（EditorScriptingUtilities）并重启引擎"
    )

fbx_path = __FBX_PATH__
report_path = __REPORT_PATH__
mesh_name = __MESH_NAME__
destination_path = __DEST_PATH__
lines = []

part = ""
for seg in destination_path.strip("/").split("/"):
    part += "/" + seg
    if not unreal.EditorAssetLibrary.does_directory_exist(part):
        if not unreal.EditorAssetLibrary.make_directory(part):
            raise RuntimeError("创建文件夹失败: " + part)
lines.append("目标文件夹就绪: " + destination_path)

asset_paths = unreal.EditorAssetLibrary.list_assets(
    destination_path, recursive=True, include_folder=False
)
deleted = []
for path in asset_paths:
    if unreal.EditorAssetLibrary.delete_asset(path):
        deleted.append(path)
lines.append("共删除 %d 个旧资产" % len(deleted))

if not os.path.exists(fbx_path):
    result = "文件路径无效: " + fbx_path
else:
    import_task = unreal.AssetImportTask()
    import_task.set_editor_property("filename", fbx_path)
    import_task.set_editor_property("destination_path", destination_path)
    import_task.set_editor_property("save", True)
    import_task.set_editor_property("automated", True)
    import_task.set_editor_property("replace_existing", True)

    options = unreal.FbxImportUI()
    options.set_editor_property("automated_import_should_detect_type", False)
    options.set_editor_property("import_mesh", True)
    options.set_editor_property("import_as_skeletal", True)
    options.set_editor_property("import_animations", False)
    options.set_editor_property("import_materials", False)
    options.set_editor_property("import_textures", False)
    options.set_editor_property("create_physics_asset", True)
    options.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)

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
        try:
            skel.set_editor_property(
                "normal_import_method",
                unreal.FBXNormalImportMethod.FBXNIM_COMPUTE_NORMALS,
            )
        except Exception as err:
            lines.append("法线导入项失败: %s" % err)

    try:
        options.texture_import_data.set_editor_property(
            "material_search_location", unreal.MaterialSearchLocation.LOCAL
        )
    except Exception as err:
        lines.append("贴图搜索项失败: %s" % err)

    if __BIND_SKELETON__:
        base_skel = unreal.EditorAssetLibrary.load_asset(
            "/Game/Characters/Skeleton/Base_skeleton")
        if base_skel:
            options.set_editor_property("skeleton", base_skel)
            lines.append("绑定现有骨架: Base_skeleton")
        else:
            lines.append("警告: Base_skeleton 不存在，导入将自带骨架")

    import_task.set_editor_property("options", options)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([import_task])

    imported = []
    try:
        imported = list(import_task.get_editor_property("imported_object_paths") or [])
    except Exception:
        imported = []
    lines.append("imported=%d" % len(imported))
    for p in imported:
        lines.append("  " + str(p))

    mesh = unreal.EditorAssetLibrary.load_asset(destination_path + "/" + mesh_name)
    if mesh is None and imported:
        for p in imported:
            obj = unreal.EditorAssetLibrary.load_asset(p)
            if obj and obj.get_class().get_name() == "SkeletalMesh":
                mesh = obj
                break
    if mesh is None:
        lines.append("未找到 SkeletalMesh")
    else:
        slots = list(mesh.get_editor_property("materials"))
        lines.append("mesh=%s slots=%d" % (mesh.get_name(), len(slots)))
        for i, slot in enumerate(slots):
            mat = None
            name = str(i)
            try:
                name = str(slot.get_editor_property("material_slot_name"))
            except Exception:
                pass
            for prop in ("material_interface", "material"):
                try:
                    mat = slot.get_editor_property(prop)
                    break
                except Exception:
                    continue
            lines.append("  slot %s -> %s" % (name, mat.get_name() if mat else "NONE"))

    result = "\n".join(lines)
    try:
        with open(report_path, "w", encoding="utf-8") as handle:
            handle.write(result)
        result = result + "\nreport=" + report_path
    except Exception as err:
        result = result + "\nreport_write_failed=" + str(err)

result
"""
    code = (code.replace("__FBX_PATH__", repr(fbx_path))
                .replace("__REPORT_PATH__", repr(report_path))
                .replace("__MESH_NAME__", repr(mesh_name))
                .replace("__DEST_PATH__", repr(dest_path))
                .replace("__BIND_SKELETON__", repr(bind_base_skeleton)))
    return send_python_code_request(code, port)


def main():
    """
    主函数，处理命令行参数
    """
    parser = argparse.ArgumentParser(description='UE FBX 导入工具')
    parser.add_argument('command', type=str, choices=['import_fbx'], help='要执行的命令')
    
    args = parser.parse_args()
    
    if args.command == 'import_fbx':
        
        result = send_fbx_import_request()
        print(result)


if __name__ == "__main__":

    send_fbx_import_request()
