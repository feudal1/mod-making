"""Restore only the files recorded by install.py; require an unchanged installation."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('backup',type=Path)
    args=parser.parse_args()
    info=json.loads((args.backup/'restore.json').read_text(encoding='utf-8'))
    game=Path(info['game']).resolve()
    result=subprocess.run(['tasklist','/FI','IMAGENAME eq GTA5.exe','/FO','CSV','/NH'],capture_output=True,text=True)
    if 'gta5.exe' in result.stdout.lower():
        raise SystemExit('Exit GTA5 before restoring')
    resolved=[]
    for item in info['files']:
        path=(game/item['path']).resolve()
        path.relative_to(game)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:
            raise SystemExit(f'File changed since install; preserve and reconcile manually: {path}')
        saved=(args.backup/item['path']).resolve()
        saved.relative_to(args.backup.resolve())
        if item['existed'] and not saved.is_file():
            raise SystemExit(f'Backup missing: {saved}')
        resolved.append((item,path,saved))
    for item,path,saved in resolved:
        if item['existed']:
            shutil.copy2(saved,path)
        else:
            path.unlink()
    print('Restored recorded files. Empty newmods directories may remain.')


if __name__=='__main__':
    main()
