"""CATS 模型修复命令。"""
from __future__ import annotations

import json
from typing import Any, Optional

from .blender_api import _send_code_to_exec


def build_model_fix_code() -> str:
    """生成在 Blender 主线程执行的 CATS 0.19 模型修复脚本。"""
    return r'''import bpy

meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
armatures = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
warnings = []
if not meshes:
    result = {'status': 'error', 'message': '场景中没有可修复的网格模型', 'warnings': warnings}
elif not armatures:
    result = {'status': 'error', 'message': '场景中没有可修复的骨架', 'warnings': warnings}
else:
    cats_armature = getattr(getattr(bpy.ops, 'cats_armature', None), 'fix', None)
    if cats_armature is None:
        result = {'status': 'error', 'message': '未找到 CATS cats_armature.fix 操作，请启用 CATS 插件', 'warnings': warnings}
    else:
        scene = bpy.context.scene
        target = getattr(scene, 'armature', '')
        armature = bpy.data.objects.get(target) if isinstance(target, str) and target else None
        if armature not in armatures:
            armature = armatures[-1]
        try:
            scene.armature = armature.name
        except Exception:
            warnings.append('当前 CATS 版本不支持 scene.armature 属性')
        bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.object and bpy.context.object.mode != 'OBJECT' else None
        bpy.ops.object.select_all(action='DESELECT')
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature
        try:
            response = cats_armature()
            if 'FINISHED' not in response:
                result = {'status': 'warning', 'message': 'CATS 修复未完成', 'operator_result': list(response), 'mesh_count': len(meshes), 'armature_count': len(armatures), 'warnings': warnings}
            else:
                result = {'status': 'success', 'message': 'CATS 模型修复完成', 'operator_result': list(response), 'mesh_count': len(meshes), 'armature_count': len(armatures), 'armature': armature.name, 'warnings': warnings}
        except Exception as exc:
            result = {'status': 'error', 'message': 'CATS 模型修复失败: ' + str(exc), 'mesh_count': len(meshes), 'armature_count': len(armatures), 'warnings': warnings}
'''


def fix_model() -> Any:
    """修复当前 Blender 场景中的 CATS 模型。"""
    return _send_code_to_exec(build_model_fix_code())
