#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import subprocess
import time
import sys
import socket
import json
import shutil
from pathlib import Path

from .ue_api import send_python_code_request


_PROTECTED_ASSET_NAMES = (
    "SK_W_MainChar_01_PhysicsAsset",
)


def _scan_materials_code(action: str) -> str:
    """生成扫描 Meshes 文件夹并对材质资产执行 copy/delete 的 UE 代码。"""
    if action not in ("copy", "delete"):
        raise ValueError(f"未知的 action: {action}")
    protected = ", ".join(repr(n) for n in _PROTECTED_ASSET_NAMES)
    code = """
import unreal

meshes_folder = "/Game/Characters/MainChar/W/Meshes"
materials_folder = "/Game/Characters/MainChar/W/Materials"
action_is_copy = __ACTION_VALUE__
done_label = __DONE_LABEL__
protected_names = [""" + protected + """]
material_classes = {"Material", "MaterialInstanceConstant", "MaterialInstance"}

asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
asset_registry.scan_paths_synchronous([meshes_folder], force_rescan=True)

def get_class_name(asset_path):
    asset_name = asset_path.rsplit("/", 1)[-1]
    candidates = [asset_path, f"{asset_path}.{asset_name}"]
    for candidate in candidates:
        data = asset_registry.get_asset_by_object_path(candidate)
        if data.is_valid():
            try:
                return str(data.asset_class_path.asset_name)
            except Exception:
                return str(data.asset_class)
    loaded = unreal.EditorAssetLibrary.load_asset(asset_path)
    if loaded:
        return loaded.get_class().get_name()
    return None

lines = [f"扫描: {meshes_folder}"]
asset_paths = unreal.EditorAssetLibrary.list_assets(
    meshes_folder, recursive=True, include_folder=False
)
lines.append(f"共 {len(asset_paths)} 个资产")

handled = []
skipped = []
for asset_path in asset_paths:
    if any(name in asset_path for name in protected_names):
        skipped.append(asset_path)
        continue

    class_name = get_class_name(asset_path)
    if class_name not in material_classes:
        lines.append(f"保留 ({class_name}): {asset_path}")
        continue

    asset_name = asset_path.rsplit("/", 1)[-1]
    target_path = f"{materials_folder}/{asset_name}"
    if action_is_copy:
        if unreal.EditorAssetLibrary.does_asset_exist(target_path):
            lines.append(f"目标已存在，跳过: {target_path}")
            skipped.append(target_path)
            continue
        dup = unreal.EditorAssetLibrary.duplicate_asset(target_path, asset_path)
        if dup:
            lines.append(f"已复制 ({class_name}): {asset_path} -> {dup}")
            handled.append(str(dup))
        else:
            lines.append(f"  复制失败: {asset_path}")
    else:
        lines.append(f"删除材质 ({class_name}): {asset_path}")
        if unreal.EditorAssetLibrary.delete_asset(asset_path):
            handled.append(asset_path)
        else:
            lines.append(f"  删除失败（可能被引用）: {asset_path}")

lines.append(f"跳过受保护/已存在: {len(skipped)}")
lines.append(done_label + f": {len(handled)}")
for p in handled:
    lines.append(f"  - {p}")

result = "\\n".join(lines)
"""
    code = code.replace("__ACTION_VALUE__", "True" if action == "copy" else "False")
    code = code.replace("__DONE_LABEL__", '"已复制材质"' if action == "copy" else '"已删除材质"')
    return code


def copy_materials_to_folder():
    """
    将 Meshes 文件夹中的材质资产复制到 Materials 文件夹（不删除原件）

    Returns:
        dict: API响应结果
    """
    return send_python_code_request(_scan_materials_code("copy"))


def delete_materials_in_folder():
    """
    删除 Meshes 文件夹中的材质资产（跳过受保护资产，仅手动调用）

    Returns:
        dict: API响应结果
    """
    return send_python_code_request(_scan_materials_code("delete"))


if __name__ == "__main__":
    result = delete_materials_in_folder()
    print(result)
