"""Single-file overlay bisect packs for a_f_y_hipster_02 (fresh pymateria RPF).

Each pack mounts an RPF_FILE overlay whose inner rpf holds only the chosen
a_f_y_hipster_02.* files; every other ped file falls through to stock. Mounting
several single-file packs at once composes the union overlay, and RageOpenV.log
attributes each ped file read to a specific pack device, so one launch can
identify which file crashes the parser.

Usage:
    py -3.11 work/build_overlay.py ydd yft ytd          # build only
    py -3.11 work/build_overlay.py ydd --install        # build + install

Variants:
    ydd      our dist/stream .ydd
    yddold   pre-skeleton-embed .ydd that rendered OK (repack dir)
    yft      our dist/stream .yft
    yftk     stock template .yft (control)
    ytd      our dist/stream .ytd
    ymt      stock template .ymt (control / packaging sanity)
    stock    all four stock template files (packaging control)
"""
import argparse
import hashlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GTM = ROOT
sys.path.append(str(GTM / 'vendor/python'))
from pymateria.rpf7 import PackFile, PackFileEntry

REPACK = Path(r'E:\edge下载\ricebuddy_repack')
PED = 'a_f_y_hipster_02'
TEMPLATE = GTM / 'work/template'
STREAM = GTM / 'dist/stream'
GAME = Path(r'G:\SteamLibrary\steamapps\common\Grand Theft Auto V')
GTAUTIL = GTM / 'vendor/gtautil/GTAUtil.exe'

MODEL = 'rice_buddy'
PREFIX = 'bis'


def _variants():
    return {
    'ydd':    {f'{PED}.ydd': STREAM / f'{MODEL}.ydd'},
    'yddold': {f'{PED}.ydd': REPACK / 'work_riceydd.ydd'},
    'yft':    {f'{PED}.yft': STREAM / f'{MODEL}.yft'},
    'yftk':   {f'{PED}.yft': TEMPLATE / f'{PED}.yft'},
    'yddk':   {f'{PED}.ydd': TEMPLATE / f'{PED}.ydd'},
    'ytdk':   {f'{PED}.ytd': TEMPLATE / f'{PED}.ytd'},
    'ytd':    {f'{PED}.ytd': STREAM / f'{MODEL}.ytd'},
    'ymt':    {f'{PED}.ymt': TEMPLATE / f'{PED}.ymt'},
    'stock':  {f'{PED}{e}': TEMPLATE / f'{PED}{e}'
               for e in ('.ydd', '.yft', '.ymt', '.ytd')},
    }


def _roundtrip(src, cls):
    """Re-export a stock resource through pymateria (the lossy writer) to test
    whether the writer itself produces a crashing file."""
    import tempfile
    obj = cls.import_rsc(str(src)).result
    out = Path(__file__).resolve().parent / '_rt.rsc'
    cls.export_rsc(obj, str(out))
    return out.read_bytes()


def variant_files(variant):
    import pymateria.gta5.gen8 as pmg8
    if variant == 'yftrt':
        return {f'{PED}.yft': _roundtrip(TEMPLATE / f'{PED}.yft', pmg8.Fragment)}
    if variant == 'ytdrt':
        return {f'{PED}.ytd': _roundtrip(TEMPLATE / f'{PED}.ytd', pmg8.TextureDictionary)}
    return {name: src.read_bytes() for name, src in _variants()[variant].items()}


def make_rpf(files):
    archive = PackFile.create()
    for name, data in files.items():
        entry = PackFileEntry.import_file(archive, name, io.BytesIO(data), Path(name).name)
        archive.add_entry(entry, allow_override=True)
    stream = io.BytesIO()
    PackFile.export_rpf(archive, stream)
    return stream.getvalue()


def _rpf_files(data):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / 'dlc.rpf'
        path.write_bytes(data)
        try:
            archive = PackFile.import_rpf(str(path))
            return {str(e.path): hashlib.sha256(bytes(e.export().raw)).hexdigest()
                    for e in archive.entries if e.type.name != 'DIRECTORY'}
        except Exception:
            return None


def align_ng_key(encrypted, plain_path):
    expected = _rpf_files(plain_path.read_bytes())
    if expected is None:
        raise SystemExit(f'Cannot read unencrypted build {plain_path}')
    for blocks in range(101):
        candidate = encrypted + b'\0' * (512 * blocks)
        if _rpf_files(candidate) == expected:
            return candidate
    raise SystemExit('Encrypted dlc.rpf does not decrypt at any 512-aligned size')


def pack_xml(pack):
    dev = f'dlc_{pack}'
    stream_path = f'{dev}:/%PLATFORM%/models/cdimages/{pack}.rpf'
    setup = f'''<?xml version="1.0" encoding="UTF-8"?>
<SSetupData>
  <deviceName>{dev}</deviceName>
  <datFile>content.xml</datFile>
  <timeStamp>08/11/2026 00:00:00</timeStamp>
  <nameHash>{pack}</nameHash>
  <type>EXTRACONTENT_LEVEL_PACK</type>
  <order value="533" />
  <isLevelPack value="true" />
  <contentChangeSetGroups>
    <Item>
      <NameHash>GROUP_EARLY_ON</NameHash>
      <ContentChangeSets>
        <Item>CCS_{pack.upper()}_INIT</Item>
      </ContentChangeSets>
    </Item>
    <Item>
      <NameHash>GROUP_UPDATE_STREAMING</NameHash>
      <ContentChangeSets>
        <Item>CCS_{pack.upper()}_STREAMING</Item>
      </ContentChangeSets>
    </Item>
  </contentChangeSetGroups>
</SSetupData>'''
    content = f'''<?xml version="1.0" encoding="UTF-8"?>
<CDataFileMgr__ContentsOfDataFileXml>
  <dataFiles>
    <Item>
      <filename>{stream_path}</filename>
      <fileType>RPF_FILE</fileType>
      <overlay value="true" />
      <disabled value="true" />
      <persistent value="true" />
    </Item>
  </dataFiles>
  <contentChangeSets>
    <Item>
      <changeSetName>CCS_{pack.upper()}_INIT</changeSetName>
    </Item>
    <Item>
      <changeSetName>CCS_{pack.upper()}_STREAMING</changeSetName>
      <filesToEnable>
        <Item>{stream_path}</Item>
      </filesToEnable>
    </Item>
  </contentChangeSets>
</CDataFileMgr__ContentsOfDataFileXml>'''
    return setup.encode('utf-8'), content.encode('utf-8')


VARIANTS_EXTRA = ('yftrt', 'ytdrt')


def build(variant):
    pack = f'{PREFIX}{variant}'
    ped_files = variant_files(variant)
    inner = make_rpf(ped_files)
    setup, content = pack_xml(pack)
    dlc = make_rpf({'setup2.xml': setup, 'content.xml': content,
                    f'x64/models/cdimages/{pack}.rpf': inner})
    out = REPACK / f'out_{pack}'
    out.mkdir(parents=True, exist_ok=True)
    plain = out / 'dlc.plain.rpf'
    plain.write_bytes(dlc)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / 'dlc.rpf'
        tmp.write_bytes(dlc)
        proc = subprocess.run([str(GTAUTIL), 'fixarchive', '--input', str(tmp), '--recursive'],
                              input=str(GAME) + '\n', capture_output=True, text=True,
                              errors='replace', timeout=600)
        if proc.returncode != 0 or not tmp.is_file():
            raise SystemExit(f'gtautil fixarchive failed: {proc.stderr.strip()} {proc.stdout.strip()}')
        enc = tmp.read_bytes()
    final = out / 'dlc.rpf'
    final.write_bytes(align_ng_key(enc, plain))
    print(f'{pack}: {sorted(ped_files)} -> {final} ({final.stat().st_size}B)')
    return pack, final


def install(pack, dlc):
    dest = GAME / f'update/x64/dlcpacks/{pack}/dlc.rpf'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(dlc.read_bytes())
    print('installed', dest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('variants', nargs='+', choices=sorted(list(_variants())+list(VARIANTS_EXTRA)))
    parser.add_argument('--model', default='rice_buddy')
    parser.add_argument('--prefix', default='bis')
    parser.add_argument('--install', action='store_true')
    args = parser.parse_args()
    global MODEL, PREFIX
    MODEL, PREFIX = args.model, args.prefix
    running = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq GTA5.exe', '/FO', 'CSV', '/NH'],
                             capture_output=True, text=True, errors='replace')
    if args.install and 'gta5.exe' in (running.stdout or '').lower():
        raise SystemExit('GTA5 is running; exit it first')
    for variant in args.variants:
        pack, dlc = build(variant)
        if args.install:
            install(pack, dlc)
    if args.install:
        print('Add dlcpacks:/<pack>/ lines to newmods/common/data/dlclist.xml, then launch.')


if __name__ == '__main__':
    main()
