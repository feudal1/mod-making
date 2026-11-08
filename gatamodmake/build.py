"""Reproducible PMX -> Legacy addon ped build, with logs and failure propagation."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DEFAULT_BLENDER=Path(r'D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe')


def run(command,log):
    with log.open('w',encoding='utf-8') as out:
        result=subprocess.run([str(p) for p in command],cwd=ROOT,stdout=out,stderr=subprocess.STDOUT)
    if result.returncode:
        print(log.read_text(encoding='utf-8',errors='replace')[-6000:])
        raise SystemExit(f'Failed ({result.returncode}); see {log}')
    print('Passed:',log.name)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',required=True,type=Path,help='PMX source file (textures remain next to it)')
    parser.add_argument('--model',default='rice_buddy',help='Ped model name, e.g. mike')
    parser.add_argument('--pack',default='ricebuddy',help='DLC pack/device name, e.g. mike')
    parser.add_argument('--blender',type=Path,default=DEFAULT_BLENDER)
    parser.add_argument('--game',type=Path,default=Path(r'G:\SteamLibrary\steamapps\common\Grand Theft Auto V'))
    args=parser.parse_args()
    if not args.source.is_file() or not args.blender.is_file() or not (args.game/'GTA5.exe').is_file():
        raise SystemExit('Check --source, --blender and Legacy --game paths')
    python=args.blender.parent/'4.5/python/bin/python.exe'
    if not (ROOT/'vendor/Sollumz').is_dir():
        raise SystemExit('Run setup.py first')
    work=ROOT/'work'
    work.mkdir(exist_ok=True)
    run([python,ROOT/'assets.py','extract','--game',args.game,'--model',args.model],work/'extract.log')
    run([args.blender,'-b','--factory-startup','--python-exit-code','1','--python',
         ROOT/'blender_build.py','--',args.source.resolve(),args.model],work/'build.log')
    run([python,ROOT/'build_ytd.py','--model',args.model],work/'build_ytd.log')
    run([python,ROOT/'assets.py','package','--model',args.model,'--pack',args.pack],work/'package.log')
    run([python,ROOT/'verify.py','--model',args.model,'--pack',args.pack],work/'verify.log')
    print('Built:',ROOT/f'dist/{args.pack}/dlc.rpf')
    print('Preview:',work/(args.model+'_preview.png'))


if __name__=='__main__':
    main()
