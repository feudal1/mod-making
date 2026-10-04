"""Sifu MOD: PSKX 源迁移（pskx 顶替 PMX 生态位）。

与 sifu_migrate 同构，但 stage2 导入的是游戏 PSKX 源模型：
无单位换算、UE 骨名 landmark、贴图从兄弟 Materials/Maps 目录取。
目标 PSK 仍是主角 SK_W_MainChar_01，FBX/PAK 路径与 PMX 流程完全一致。

用法:
    python -m ptools.blender_skill.pskx_migrate \
        --pskx "E:\mod_make\10.4\psk\Game\Characters\Boss\Yang\Meshes\SK_Yang_Hideout00.pskx" \
        --psk  "E:\edge下载\SK_W_MainChar_01\SK_W_MainChar_01.pskx" \
        --output "E:\mod_make\10.4\run_xxx"
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from blender_api import _send_code_to_exec
from sifu_config import PSK_PATH, EXPORT_DIR
from workflow_run_log import log_workflow_entry

STAGES = ('import_psk', 'prepare_pskx', 'transfer_weights_pskx', 'verify_and_export')


def _run_stage(method, *args, timeout=1750):
    helper_dir = os.path.dirname(os.path.abspath(__file__))
    code = f'''import sys, importlib
sys.path.insert(0, {helper_dir!r})
import model_units, sifu_pose, sifu_pipeline
for module in (model_units, sifu_pose, sifu_pipeline):
    importlib.reload(module)
result = getattr(sifu_pipeline, {method!r})(*{args!r})
'''
    return _send_code_to_exec(code, timeout=timeout)


def _run_full_migration(pskx_path, psk_path, export_dir=None, workflow_num=None, tex_root=None):
    for source in (pskx_path, psk_path):
        if not Path(source).is_file():
            raise FileNotFoundError(source)
    folder = Path(export_dir) if export_dir else Path(EXPORT_DIR) / datetime.now().strftime('run_%Y%m%d_%H%M%S_%f')
    folder.mkdir(parents=True, exist_ok=True)
    backup_path = str((folder / 'before_rerun.blend').resolve())
    if Path(backup_path).exists():
        raise FileExistsError('Use a fresh output folder to preserve the existing backup: ' + backup_path)
    backup = _send_code_to_exec(f'''import bpy
bpy.ops.wm.save_as_mainfile(filepath={backup_path!r}, copy=True)
result = {{'status': 'success', 'backup': {backup_path!r}}}
''')
    if backup.get('status') != 'success':
        return {'status': 'error', 'stage': 'backup', 'details': backup}
    reports = {}
    calls = [
        ('import_psk', lambda: _run_stage('import_psk', os.path.abspath(psk_path)), 900),
        ('prepare_pskx', lambda: _run_stage('prepare_pskx', os.path.abspath(pskx_path), os.path.abspath(tex_root) if tex_root else None), 1200),
        ('transfer_weights_pskx', lambda: _run_stage('transfer_weights_pskx', reports['prepare_pskx'], str(folder)), 1750),
        ('verify_and_export', lambda: _run_stage('verify_and_export', str(folder)), 1750),
    ]
    for index, (name, call, timeout) in enumerate(calls, 1):
        started = perf_counter()
        try:
            report = call()
        except Exception as error:
            report = {'status': 'error', 'message': str(error)}
        reports[name] = report
        images = []
        if name == 'verify_and_export':
            images = [{'name': path.stem, 'path': str(path.resolve())}
                      for path in (folder / 'proof_raise.png', folder / 'preview_front.png') if path.is_file()]
        log_workflow_entry(workflow_num, kind='call', action=name,
                           success=report.get('status') == 'success',
                           message=f'{index}/4 {name}: {report.get("status")}',
                           durationMs=round((perf_counter() - started) * 1000),
                           result=report, images=images)
        (folder / f'stage{index}_{name}.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'{index}/4 {name}: {report.get("status")}', flush=True)
        if report.get('status') != 'success':
            return {'status': 'error', 'stage': index, 'output_dir': str(folder), 'reports': reports}
    result = {'status': 'success', 'stage': 4, 'output_dir': str(folder), 'reports': reports,
              'preview': reports['verify_and_export'].get('preview'), 'fbx': reports['verify_and_export'].get('fbx')}
    (folder / 'run_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def run_full_migration(pskx_path, psk_path=PSK_PATH, export_dir=None, workflow_num=None, tex_root=None):
    """Run with optional workflow-page logging, including early failures."""
    log_workflow_entry(workflow_num, kind='event', event='start', note='Sifu PSKX 源迁移开始')
    try:
        result = _run_full_migration(pskx_path, psk_path, export_dir, workflow_num, tex_root)
    except Exception as error:
        log_workflow_entry(workflow_num, kind='event', event='end', success=False, note=str(error))
        raise
    log_workflow_entry(workflow_num, kind='event', event='end', success=result.get('status') == 'success',
                       note=f'Sifu PSKX 源迁移{ "完成" if result.get("status") == "success" else "失败" }',
                       result={'output_dir': result.get('output_dir'), 'stage': result.get('stage')})
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pskx', required=True, help='源 PSKX（替代 PMX 的游戏网格）')
    parser.add_argument('--psk', default=PSK_PATH, help='目标主角 PSK/PSKX')
    parser.add_argument('--tex-root', default=None, help='材质/贴图根目录（源不带兄弟 Materials/Maps 时指定，如 FModel 导出的角色目录）')
    parser.add_argument('--output', default=None)
    parser.add_argument('--workflow-num', type=int, default=None, help='AI 工作流程页面中的流程编号，用于共享调用日志')
    args = parser.parse_args()
    outcome = run_full_migration(args.pskx, args.psk, args.output, args.workflow_num, args.tex_root)
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    sys.exit(0 if outcome.get('status') == 'success' else 1)
