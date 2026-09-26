"""Sifu MOD orchestration: backup -> PSK -> MMD units/pose -> transfer -> export.

Blender operations live in sifu_pipeline, shared unit conversion in model_units,
and bone/skin operations in sifu_pose. Every run saves stage reports and checkpoints.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from blender_api import _send_code_to_exec
from sifu_config import PMX_PATH, PSK_PATH, EXPORT_DIR, MESH_NAME, ARM_NAME, REF_MESH_NAME
from workflow_run_log import log_workflow_entry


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


def stage1_import_psk(psk_path=PSK_PATH):
    """Clear scene, import game mesh/skeleton, and bake its T-pose reference."""
    return _run_stage('import_psk', os.path.abspath(psk_path), timeout=900)


def stage2_import_pmx(pmx_path=PMX_PATH, raise_target=90.0):
    """Import MMD, convert meters to centimeters once, and bake its T pose."""
    if raise_target != 90.0:
        raise ValueError('Sifu weight transfer requires a horizontal 90-degree T pose')
    return _run_stage('prepare_mmd', os.path.abspath(pmx_path), timeout=1200)


def stage3_align_and_transfer(ref_info, pmx_info, export_dir=EXPORT_DIR):
    """Fit PSK to MMD height, apply transforms, transfer weights, and bind."""
    return _run_stage('transfer_weights', pmx_info, os.path.abspath(export_dir))


def stage4_verify_and_export(export_dir=EXPORT_DIR):
    """Verify skin/hair motion, render previews, and export the FBX."""
    return _run_stage('verify_and_export', os.path.abspath(export_dir))


def _run_full_migration(pmx_path=PMX_PATH, psk_path=PSK_PATH, export_dir=None, workflow_num=None):
    """Run sequentially into a separate folder; stop immediately on a failed stage."""
    for source in (pmx_path, psk_path):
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
        ('import_psk', lambda: stage1_import_psk(psk_path)),
        ('prepare_mmd', lambda: stage2_import_pmx(pmx_path)),
        ('transfer_weights', lambda: stage3_align_and_transfer(reports['import_psk'], reports['prepare_mmd'], str(folder))),
        ('verify_export', lambda: stage4_verify_and_export(str(folder))),
    ]
    for index, (name, call) in enumerate(calls, 1):
        started = perf_counter()
        try:
            report = call()
        except Exception as error:
            report = {'status': 'error', 'message': str(error)}
        reports[name] = report
        images = []
        if name == 'verify_export':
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
              'preview': reports['verify_export'].get('preview'), 'fbx': reports['verify_export'].get('fbx')}
    (folder / 'run_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def run_full_migration(pmx_path=PMX_PATH, psk_path=PSK_PATH, export_dir=None, workflow_num=None):
    """Run with optional workflow-page logging, including early failures."""
    log_workflow_entry(workflow_num, kind='event', event='start', note='Sifu 模型迁移开始')
    try:
        result = _run_full_migration(pmx_path, psk_path, export_dir, workflow_num)
    except Exception as error:
        log_workflow_entry(workflow_num, kind='event', event='end', success=False, note=str(error))
        raise
    log_workflow_entry(workflow_num, kind='event', event='end', success=result.get('status') == 'success',
                       note=f'Sifu 模型迁移{ "完成" if result.get("status") == "success" else "失败" }',
                       result={'output_dir': result.get('output_dir'), 'stage': result.get('stage')})
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pmx', default=PMX_PATH)
    parser.add_argument('--psk', default=PSK_PATH)
    parser.add_argument('--output', default=None)
    parser.add_argument('--workflow-num', type=int, default=None, help='AI 工作流程页面中的流程编号，用于共享调用日志')
    args = parser.parse_args()
    outcome = run_full_migration(args.pmx, args.psk, args.output, args.workflow_num)
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    sys.exit(0 if outcome.get('status') == 'success' else 1)
