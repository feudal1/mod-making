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


def delete_materials_in_folder():
    """
    删除 Meshes 文件夹中的材质资产（跳过受保护资产）

    Returns:
        dict: API响应结果
    """
    protected = ", ".join(repr(n) for n in _PROTECTED_ASSET_NAMES)
    code = """
import unreal

folder_path = "/Game/Characters/MainChar/W/Meshes"
protected_names = [""" + protected + """]
material_classes = {"Material", "MaterialInstanceConstant", "MaterialInstance"}

asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
asset_registry.scan_paths_synchronous([folder_path], force_rescan=True)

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

lines = [f"扫描: {folder_path}"]
asset_paths = unreal.EditorAssetLibrary.list_assets(
    folder_path, recursive=True, include_folder=False
)
lines.append(f"共 {len(asset_paths)} 个资产")

deleted = []
skipped = []
for asset_path in asset_paths:
    skip_protected = False
    for name in protected_names:
        if name in asset_path:
            skip_protected = True
            break
    if skip_protected:
        skipped.append(asset_path)
        continue

    class_name = get_class_name(asset_path)
    if class_name not in material_classes:
        lines.append(f"保留 ({class_name}): {asset_path}")
        continue

    lines.append(f"删除材质 ({class_name}): {asset_path}")
    if unreal.EditorAssetLibrary.delete_asset(asset_path):
        deleted.append(asset_path)
    else:
        lines.append(f"  删除失败（可能被引用）: {asset_path}")

lines.append(f"跳过受保护: {len(skipped)}")
lines.append(f"已删除材质: {len(deleted)}")
for p in deleted:
    lines.append(f"  - {p}")

result = "\\n".join(lines)
"""
    return send_python_code_request(code)


if __name__ == "__main__":
    result = delete_materials_in_folder()
    print(result)
