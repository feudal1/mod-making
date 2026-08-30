import json
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from blender_api import _send_code_to_exec


def import_pmx(filepath: str = ""):
    """导入 PMX 文件（模型整体放大 100 倍：仅顶层对象乘 100，子级跟随；场景单位 0.01，视口远裁剪 3000 m，不自动执行 CATS 修复）。"""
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
        imported = []
        for _obj in bpy.context.scene.objects:
            if _obj.name not in before:
                imported.append(_obj)
        meshes = [obj for obj in imported if obj.type == 'MESH']
        armatures = [obj for obj in imported if obj.type == 'ARMATURE']
        new_names = {{obj.name for obj in imported}}
        roots = [obj for obj in imported if obj.parent is None or obj.parent.name not in new_names]
        for obj in roots:
            obj.scale = tuple(s * 100.0 for s in obj.scale)
        bpy.context.scene.unit_settings.scale_length = 0.01
        clip_end_set = False
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.clip_end = 300000
                        clip_end_set = True
        result = {{
            'status': 'success',
            'message': 'PMX 文件导入完成（模型整体放大 100 倍：仅顶层对象乘 100，子级跟随不叠乘；场景单位 0.01，视口远裁剪 3000 m，未执行 CATS 修复）',
            'operator_result': list(operator_result) if operator_result else [],
            'imported_count': len(imported),
            'mesh_count': len(meshes),
            'armature_count': len(armatures),
            'scaled_roots': [obj.name for obj in roots],
            'clip_end_3000m': clip_end_set,
            'filename': os.path.basename(filepath),
        }}
    except Exception as error:
        result = {{'status': 'error', 'message': 'PMX 导入失败: ' + str(error)}}
'''
    return _send_code_to_exec(code)


if __name__ == "__main__":
    print(import_pmx())
