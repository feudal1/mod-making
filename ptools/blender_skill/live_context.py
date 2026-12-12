"""读取**当前正在运行的 Blender**里的选择、材质等现场，写成 Markdown。

后台 --background 打开的 .blend 没有用户视口里的选区；AI 若只读磁盘上的 .blend，看不到你在 GUI 里框了什么。
本机 Blender HTTP 插件（默认 127.0.0.1:3000 POST /exec）在主线程执行 Python，读的是 bpy.context。

用法（外部终端，Blender 图形界面要开着）::

    python -m ptools.blender_skill.live_context
    python -m ptools.blender_skill.live_context -o E:\\mod_make\\heise3_sifu\\live_selection.md
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from ptools.blender_skill.blender_api import _send_code_to_exec

# 在 Blender 主线程执行；必须设置 ``result``，HTTP 会把其作为 JSON 返回。
_BLENDER_DUMP_CODE = r"""
import bpy
import json
from datetime import datetime

def _image_status(mat):
    if not mat or not mat.use_nodes:
        return []
    rows = []
    for node in mat.node_tree.nodes:
        if node.type != 'TEX_IMAGE' or not node.image:
            continue
        img = node.image
        path = bpy.path.abspath(img.filepath) if img.filepath else ''
        rows.append({
            'node': node.name,
            'image': img.name,
            'filepath': path,
            'packed': img.packed_file is not None,
            'missing_file': bool(path and not __import__('os').path.isfile(path)),
            'has_pixels': img.has_data,
        })
    return rows

def _mesh_selection(obj):
    info = {'object': obj.name, 'verts': len(obj.data.vertices), 'materials': []}
    for i, slot in enumerate(obj.material_slots):
        mat = slot.material
        info['materials'].append({
            'index': i,
            'name': mat.name if mat else None,
            'images': _image_status(mat),
        })
    if bpy.context.mode == 'EDIT_MESH' and bpy.context.edit_object == obj:
        import bmesh
        bm = bmesh.from_edit_mesh(obj.data)
        info['edit'] = {
            'verts_sel': sum(1 for v in bm.verts if v.select),
            'edges_sel': sum(1 for e in bm.edges if e.select),
            'faces_sel': sum(1 for f in bm.faces if f.select),
        }
        by_mat = {}
        for f in bm.faces:
            if not f.select:
                continue
            mid = f.material_index
            mname = obj.material_slots[mid].material.name if mid < len(obj.material_slots) and obj.material_slots[mid].material else str(mid)
            by_mat[mname] = by_mat.get(mname, 0) + 1
        info['edit']['selected_faces_by_material'] = by_mat
    return info

out = {
    'time': datetime.now().isoformat(timespec='seconds'),
    'filepath': bpy.data.filepath,
    'mode': bpy.context.mode,
    'active_object': bpy.context.active_object.name if bpy.context.active_object else None,
    'selected_objects': [o.name for o in bpy.context.selected_objects],
    'selected_pose_bones': [b.name for b in bpy.context.selected_pose_bones] if bpy.context.mode.startswith('POSE') else [],
    'meshes': [],
}
for o in bpy.context.selected_objects:
    if o.type == 'MESH':
        out['meshes'].append(_mesh_selection(o))
if bpy.context.active_object and bpy.context.active_object.type == 'MESH' and bpy.context.active_object.name not in out['selected_objects']:
    out['meshes'].append(_mesh_selection(bpy.context.active_object))

lines = [
    '# Blender 现场快照',
    '',
    f"- 时间: {out['time']}",
    f"- 文件: {out['filepath'] or '(未保存)'}",
    f"- 模式: `{out['mode']}`",
    f"- 活动物体: `{out['active_object']}`",
    f"- 选中物体: {', '.join('`'+n+'`' for n in out['selected_objects']) or '（无）'}",
]
if out['selected_pose_bones']:
    lines.append(f"- 选中骨骼: {', '.join('`'+n+'`' for n in out['selected_pose_bones'])}")
lines.append('')
for m in out['meshes']:
    lines.append(f"## 网格 `{m['object']}` ({m['verts']} verts)")
    if 'edit' in m:
        e = m['edit']
        lines.append(f"- 编辑模式选区: {e['verts_sel']} 点 / {e['edges_sel']} 边 / {e['faces_sel']} 面")
        if e.get('selected_faces_by_material'):
            lines.append('- 选中面按材质:')
            for name, cnt in sorted(e['selected_faces_by_material'].items(), key=lambda x: -x[1]):
                lines.append(f'  - `{name}`: {cnt} 面')
    for slot in m['materials']:
        lines.append(f"- 材质槽 [{slot['index']}] `{slot['name']}`")
        for im in slot['images']:
            flag = ' **文件缺失**' if im['missing_file'] else (' packed' if im['packed'] else '')
            lines.append(f"  - 贴图 `{im['image']}` → `{im['filepath']}`{flag}")
    lines.append('')

markdown = '\n'.join(lines)
_written = None
if out_path:
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(markdown)
    _written = out_path
result = {'status': 'success', 'snapshot': out, 'markdown': markdown, 'out_path': _written}
"""


def dump_live_context(out_path: str | None = None) -> dict:
    resolved = str(Path(out_path).resolve()) if out_path else ''
    payload = _send_code_to_exec(_BLENDER_DUMP_CODE, timeout=60, out_path=resolved)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='从活动 Blender 读取当前选区并写 Markdown')
    parser.add_argument('-o', '--out', help='写出 .md 路径（不给则只打印到终端）')
    args = parser.parse_args(argv)
    try:
        resp = dump_live_context(args.out)
    except Exception as exc:
        print(f'失败: {exc}', file=sys.stderr)
        print('确认 Blender 已打开，且控制台有 Blender HTTP Server listening on :3000', file=sys.stderr)
        return 1
    if resp.get('status') == 'error':
        print(json.dumps(resp, ensure_ascii=False, indent=2))
        return 1
    md = resp.get('markdown') or resp.get('result', {}).get('markdown')
    if md and not args.out:
        print(md)
    elif args.out:
        print(resp.get('out_path') or args.out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())