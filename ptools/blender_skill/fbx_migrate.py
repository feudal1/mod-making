"""Sifu MOD: ValveBiped FBX 源（去配件后）迁到主角 SK_W_MainChar_01。

用法:
    python -m ptools.blender_skill.fbx_migrate \\
        --fbx "C:\\Users\\...\\heise3.fbx" \\
        --psk "G:\\相关工程文件\\相关工程文件\\SK_W_MainChar_01.psk" \\
        --drop Tail glasses \\
        --output "E:\\mod_make\\heise3_sifu\\run1"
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

STAGES = ('import_psk', 'prepare_valve_fbx', 'transfer_weights', 'verify_and_export')


def _run_stage(method, *args, timeout=1750):
    helper_dir = os.path.dirname(os.path.abspath(__file__))
    code = f'''import sys, importlib
sys.path.insert(0, {helper_dir!r})
import model_units, sifu_pose, sifu_tail, sifu_pipeline
for module in (model_units, sifu_pose, sifu_tail, sifu_pipeline):
    importlib.reload(module)
result = getattr(sifu_pipeline, {method!r})(*{args!r})
'''
    return _send_code_to_exec(code, timeout=timeout)


def _run_full_migration(fbx_path, psk_path, export_dir=None, workflow_num=None, drop_objects=None):
    for source in (fbx_path, psk_path):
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
    drop = list(drop_objects or ('Tail', 'glasses'))
    reports = {}
    calls = [
        ('import_psk', lambda: _run_stage('import_psk', os.path.abspath(psk_path)), 900),
        ('prepare_valve_fbx', lambda: _run_stage('prepare_valve_fbx', os.path.abspath(fbx_path), drop), 1200),
        ('transfer_weights', lambda: _run_stage('transfer_weights', reports['prepare_valve_fbx'], str(folder)), 1750),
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


def run_full_migration(fbx_path, psk_path=PSK_PATH, export_dir=None, workflow_num=None, drop_objects=None):
    log_workflow_entry(workflow_num, kind='event', event='start', note='Sifu Valve FBX 迁移开始')
    try:
        result = _run_full_migration(fbx_path, psk_path, export_dir, workflow_num, drop_objects)
    except Exception as error:
        log_workflow_entry(workflow_num, kind='event', event='end', success=False, note=str(error))
        raise
    log_workflow_entry(workflow_num, kind='event', event='end', success=result.get('status') == 'success',
                       note=f'Sifu Valve FBX 迁移{ "完成" if result.get("status") == "success" else "失败" }',
                       result={'output_dir': result.get('output_dir'), 'stage': result.get('stage')})
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fbx', required=True, help='ValveBiped 多网格 FBX')
    parser.add_argument('--psk', default=PSK_PATH, help='目标主角 PSK')
    parser.add_argument('--drop', nargs='*', default=['Tail', 'glasses'], help='导入后删除的对象名')
    parser.add_argument('--output', default=None)
    parser.add_argument('--workflow-num', type=int, default=None)
    args = parser.parse_args()
    outcome = run_full_migration(args.fbx, args.psk, args.output, args.workflow_num, tuple(args.drop))
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    sys.exit(0 if outcome.get('status') == 'success' else 1)