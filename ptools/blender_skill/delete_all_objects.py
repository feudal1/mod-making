import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from blender_api import _send_code_to_exec
def delete_all_objects():
    """删除所有对象和集合（场景单位与视口裁剪设置已移到 setup_scene_units，在 model-fix 之后执行）"""
    code = '''import bpy
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
for collection in bpy.data.collections:
    bpy.data.collections.remove(collection)
result = {"status": "success", "message": "所有对象和集合已删除"}'''

    return _send_code_to_exec(code)


if __name__ == "__main__":
    delete_all_objects()
