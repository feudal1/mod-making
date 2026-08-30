#!/usr/bin/env python3

import argparse


from .ue_api import send_python_code_request

def send_fbx_import_request(fbx_path: str = "", host="localhost", port=8070):
    """
    发送FBX导入请求到服务器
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

    code = f"""
import unreal
import os

# EditorAssetLibrary 由 Editor Scripting Utilities 插件提供，插件未启用时给出可操作的报错
if not hasattr(unreal, "EditorAssetLibrary"):
    raise RuntimeError(
        "unreal 模块缺少 EditorAssetLibrary：请在 UE「编辑→插件」中启用 "
        "Editor Scripting Utilities（EditorScriptingUtilities）并重启引擎"
    )

# 检查文件是否存在
fbx_path = r"{fbx_path}"
print(fbx_path)
destination_path = "/Game/Characters/MainChar/W/Meshes"

# 逐级创建目标文件夹，缺失的层级自动补齐（换工程/目录被删也能自愈）
part = ""
for seg in destination_path.strip("/").split("/"):
    part += "/" + seg
    if not unreal.EditorAssetLibrary.does_directory_exist(part):
        if not unreal.EditorAssetLibrary.make_directory(part):
            raise RuntimeError("创建文件夹失败: " + part + "，请检查磁盘权限或路径")
print("目标文件夹就绪: " + destination_path)

# 清空目标文件夹中的所有资产（需启用 Editor Scripting Utilities 插件）
print(f"正在扫描文件夹: {{destination_path}}")
asset_paths = unreal.EditorAssetLibrary.list_assets(
    destination_path, recursive=True, include_folder=False
)
print(f"在 {{destination_path}} 中找到 {{len(asset_paths)}} 个资产")

deleted = []
for path in asset_paths:
    print(f"找到资产: {{path}}")
    success = unreal.EditorAssetLibrary.delete_asset(path)
    if success:
        print(f"成功删除资产: {{path}}")
        deleted.append(path)
    else:
        print(f"删除资产失败: {{path}} - 可能被引用或锁定")

print(f"共删除 {{len(deleted)}} 个资产。")

if not os.path.exists(fbx_path):
    result = "文件路径无效: " + fbx_path
else:
    # 创建导入任务
    import_task = unreal.AssetImportTask()
    import_task.set_editor_property('filename', fbx_path)
    import_task.set_editor_property('destination_path', destination_path)
    import_task.set_editor_property('save', True)
    import_task.set_editor_property('automated', True)
    import_task.set_editor_property('replace_existing', True)
    
    # 执行导入任务
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    asset_tools.import_asset_tasks([import_task])
    
    # 获取文件名
    filename = os.path.basename(fbx_path)
    result = "成功导入文件: " + filename + " 到 " + destination_path

result
"""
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