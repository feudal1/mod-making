import json
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from blender_api import _send_code_to_exec


def import_pmx(filepath: str = ""):
    """导入 PMX 文件并自动执行一次 CATS 模型修复。"""
    if not filepath:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        filepath = filedialog.askopenfilename(
            title="选择PMX文件",
            filetypes=[("PMX files", "*.pmx"), ("All files", "*.*")],
        )
        root.destroy()
        if not filepath:
            return {"status": "error", "message": "未选择文件"}

    filepath = os.path.abspath(os.path.expanduser(filepath))
    if not os.path.isfile(filepath):
        return {"status": "error", "message": f"PMX 文件不存在: {filepath}"}
    if os.path.splitext(filepath)[1].lower() not in {".pmx", ".pmd"}:
        return {"status": "error", "message": "只支持 .pmx 或 .pmd 文件"}

    path_literal = json.dumps(filepath, ensure_ascii=False)
    code = f'''import bpy, os

filepath = {path_literal}
before = {{obj.name for obj in bpy.context.scene.objects}}
importer = getattr(getattr(bpy.ops, 'cats_importer', None), 'import_any_model', None)
if importer is None:
    result = {{'status': 'error', 'message': '未找到 CATS 导入操作，请启用 CATS 插件'}}
else:
    try:
        operator_result = importer(filepath=filepath)
        imported = [obj for obj in bpy.context.scene.objects if obj.name not in before]
        meshes = [obj for obj in imported if obj.type == 'MESH']
        armatures = [obj for obj in imported if obj.type == 'ARMATURE']
        for obj in imported:
            if obj.type in {{'MESH', 'ARMATURE'}}:
                obj.scale = (100.0, 100.0, 100.0)
        warnings = []
        fix = getattr(getattr(bpy.ops, 'cats_armature', None), 'fix', None)
        if not meshes or not armatures:
            warnings.append('导入结果未同时发现网格和骨架，跳过 CATS 修复')
        elif fix is None:
            warnings.append('未找到 CATS cats_armature.fix，模型已导入但未修复')
        else:
            try:
                scene = bpy.context.scene
                target = armatures[-1]
                if hasattr(scene, 'armature'):
                    scene.armature = target.name
                bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.object and bpy.context.object.mode != 'OBJECT' else None
                bpy.ops.object.select_all(action='DESELECT')
                target.select_set(True)
                bpy.context.view_layer.objects.active = target
                fix_result = fix()
                if 'FINISHED' not in fix_result:
                    warnings.append('CATS 修复未完成: ' + str(list(fix_result)))
            except Exception as fix_error:
                warnings.append('CATS 修复失败: ' + str(fix_error))
        result = {{
            'status': 'warning' if warnings else 'success',
            'message': 'PMX 文件导入完成' + ('，但模型修复有警告' if warnings else '并已完成模型修复'),
            'operator_result': list(operator_result) if operator_result else [],
            'imported_count': len(imported),
            'mesh_count': len(meshes),
            'armature_count': len(armatures),
            'warnings': warnings,
            'filename': os.path.basename(filepath),
        }}
    except Exception as error:
        result = {{'status': 'error', 'message': 'PMX 导入失败: ' + str(error)}}
'''
    return _send_code_to_exec(code)


if __name__ == "__main__":
    print(import_pmx())
