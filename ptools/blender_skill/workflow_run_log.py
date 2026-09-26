"""Shared JSONL format consumed by the AI workflow page (also used by SW)."""
import json
import os
import time
from pathlib import Path


def log_workflow_entry(num, **entry):
    if num is None:
        return
    if not isinstance(num, int) or num < 1:
        raise ValueError('Workflow number must be a positive integer')
    directory = Path(os.environ.get('MY_DATA_DIR', 'E:/my_data')) / 'ai_workflow_runs'
    directory.mkdir(parents=True, exist_ok=True)
    record = {'ts': int(time.time() * 1000), 'wfNum': num,
              'wfStep': 'st-sifu-run', 'executor': 'python', **entry}
    data = (json.dumps(record, ensure_ascii=False) + '\n').encode('utf-8')
    descriptor = os.open(str(directory / 'calls.jsonl'), os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o666)
    try:
        os.write(descriptor, data)
    finally:
        os.close(descriptor)
