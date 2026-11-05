"""Download pinned tools into ignored vendor/. Does not change global Blender settings."""
import argparse
import hashlib
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FILES={
 'Sollumz.zip':('https://github.com/Sollumz/Sollumz/releases/download/v2.9.0/Sollumz.zip','c30f96d4c05ca74ca075eb5fdbcfbf08441498ca03328eb10fff595b4a4acd49'),
 'mmd_tools.zip':('https://github.com/MMD-Blender/blender_mmd_tools/releases/download/v4.5.14/mmd_tools-v4.5.14-bl4.2.zip','ed3b78184ae9862be0df04e2e147803d011ad067edd8c31029c92fb719e19a6f'),
 'texconv.exe':('https://github.com/microsoft/DirectXTex/releases/download/may2026/texconv.exe','dcfdec10244e02cf5037fba089c55fb7e1326b1c8181742d77d15fa5cb5eef06'),
 'szio-1.3.0.dev9-py3-none-any.whl':('https://files.pythonhosted.org/packages/2b/ab/acf9bbf9efbedf9e68f3d53bcdb9d8f95f0ce73798d4639a0022c749e86b/szio-1.3.0.dev9-py3-none-any.whl','48e387e842003810ac185c3dffc1d6af5e856ad03fd3a9761dc556585c234bf2'),
 'pymateria-0.2.0-cp311-cp311-win_amd64.whl':('https://static.cfx.re/whl/pymateria-0.2.0-cp311-cp311-win_amd64.whl','e476d7a96984861c72b15780b981d7f8be0bb75e449032e63910d24595e0ac1d'),
 'peds-example.meta':('https://raw.githubusercontent.com/Infronixinteractive/fxmanifest-metafile-peds/abc7eaeb0914f169c15ed8c2781422bf56015c7f/peds.meta','b2a393e9ce872560ad4f13a031b05c863dcb6d78e2fa12b1aa66e93a3fbc68b2'),
 'addonpeds-reference.dlc.rpf':('https://raw.githubusercontent.com/Vint0x/GTA-5-Addon-Peds/main/GTA%205%20Addon%20Peds/AddonPeds/addonpeds/dlc.rpf','02d01e3fe9649262e7171672f2ff65c5d4772d0059821d5d6d30c41000cb907c'),
 'RageOpenV.zip':('https://github.com/Chiheb-Bacha/RageOpenV/releases/download/v1.0/RageOpenV.zip','c39d574caa9db4462b20110e87a8229e48deeb2819883800c8e54f1c6c80548c'),
}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--blender',required=True,type=Path,help='Blender 4.5 executable')
    args=parser.parse_args()
    python=args.blender.parent/'4.5/python/bin/python.exe'
    if not python.is_file():
        raise SystemExit('Blender 4.5 with Python 3.11 required')
    vendor=ROOT/'vendor'
    vendor.mkdir(exist_ok=True)
    for name,(url,digest) in FILES.items():
        dest=vendor/name
        if not dest.is_file() or hashlib.sha256(dest.read_bytes()).hexdigest()!=digest:
            request=urllib.request.Request(url,headers={'User-Agent':'gatamodmake/1.0'})
            with urllib.request.urlopen(request,timeout=60) as response:
                data=response.read()
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError(f'Hash mismatch: {name}')
            dest.write_bytes(data)
        print('Verified',name)
    for archive,folder in [('Sollumz.zip',vendor),('mmd_tools.zip',vendor/'mmd_tools'),('RageOpenV.zip',vendor/'RageOpenV')]:
        with zipfile.ZipFile(vendor/archive) as z:
            z.extractall(folder)
    wheels=list(vendor.glob('*.whl'))+list((vendor/'mmd_tools/wheels').glob('*.whl'))
    subprocess.run([str(python),'-m','pip','install','--no-index','--no-deps','--upgrade',
                    '--target',str(vendor/'python'),*[str(p) for p in wheels]],check=True)
    print('Toolchain ready. NumPy is supplied by Blender; no global packages changed.')


if __name__=='__main__':
    main()
