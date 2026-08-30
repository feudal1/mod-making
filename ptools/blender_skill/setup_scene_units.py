"""场景单位与视口设置命令（在 model-fix 之后调用）。"""
from __future__ import annotations

from typing import Any

from .blender_api import _send_code_to_exec


def build_setup_scene_units_code() -> str:
    """生成设置场景单位与视口裁剪平面的 Blender 脚本。"""
    return '''import bpy

bpy.context.scene.unit_settings.scale_length = 0.01

try:
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.clip_start = 0.01
                    space.clip_end = 300000
                    break
except Exception as e:
    print(f"设置3D视口裁剪平面时出错: {e}")
result = {"status": "success", "message": "场景单位已设为 0.01（1 单位 = 1 cm），视口裁剪平面 0.01 / 300000 已设置"}'''


def setup_scene_units() -> Any:
    """设置场景单位 0.01（1 单位 = 1 cm）并调整视口裁剪平面。"""
    return _send_code_to_exec(build_setup_scene_units_code())


if __name__ == "__main__":
    setup_scene_units()
