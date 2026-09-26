"""Run directly with Python; no Blender or third-party packages required."""
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(MODULE_DIR))


class WorkflowLoggingTests(unittest.TestCase):
    def test_failure_stops_later_stages_and_records_selected_workflow(self):
        bridge = types.ModuleType('blender_api')
        bridge._send_code_to_exec = lambda *a, **kw: {'status': 'success'}
        spec = importlib.util.spec_from_file_location('sifu_migrate_log_test', MODULE_DIR / 'sifu_migrate.py')
        migration = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'blender_api': bridge}):
            spec.loader.exec_module(migration)
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {'MY_DATA_DIR': temporary}):
            folder = Path(temporary)
            pmx, psk = folder / 'model.pmx', folder / 'source.psk'
            pmx.touch()
            psk.touch()
            with patch.object(migration, 'stage1_import_psk', return_value={'status': 'success'}), \
                 patch.object(migration, 'stage2_import_pmx', return_value={'status': 'error', 'message': 'missing head'}), \
                 patch.object(migration, 'stage3_align_and_transfer') as transfer:
                result = migration.run_full_migration(str(pmx), str(psk), str(folder / 'run'), workflow_num=12)
            self.assertEqual(result['stage'], 2)
            transfer.assert_not_called()
            records = [json.loads(line) for line in (folder / 'ai_workflow_runs/calls.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual([record['kind'] for record in records], ['event', 'call', 'call', 'event'])
            self.assertTrue(all(record['wfNum'] == 12 and record['wfStep'] == 'st-sifu-run' for record in records))
            self.assertFalse(records[-1]['success'])
            self.assertFalse(records[-2]['success'])
            self.assertTrue((folder / 'run/stage2_prepare_mmd.json').is_file())

    def test_invalid_workflow_number_is_rejected_before_execution(self):
        from workflow_run_log import log_workflow_entry
        with self.assertRaises(ValueError):
            log_workflow_entry(0, kind='event', event='start')


if __name__ == '__main__':
    unittest.main()
