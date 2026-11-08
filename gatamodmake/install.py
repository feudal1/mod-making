"""Install via RageOpenV's documented newmods device; never rewrite base RPFs."""
import argparse
import configparser
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
sys.path.append(str(ROOT/'vendor/python'))
from szio import VPath
from verify import verify


def _rpf_files(data):
    """Read an RPF from disk as dlc.rpf; return {path: sha256} or None if it fails to decrypt."""
    import tempfile
    from pymateria.rpf7 import PackFile
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'dlc.rpf'
        path.write_bytes(data)
        try:
            archive=PackFile.import_rpf(str(path))
            return {str(e.path):hashlib.sha256(bytes(e.export().raw)).hexdigest()
                    for e in archive.entries if e.type.name!='DIRECTORY'}
        except Exception:
            return None


def align_ng_key(encrypted,plain_path):
    """Pad a gtautil-encrypted dlc.rpf so its NG key matches the final file size.

    The NG header key is chosen from (hash(filename) + file size) % 101. gtautil
    picks the key before the archive reaches its final size, so for larger packs
    the game reads the 16-byte header, fails to decrypt the TOC and silently
    drops the pack (RageOpenV.log: ReadBulk 16 then Close, no inner OpenArchive).
    Appending 512-byte zero blocks restores the size the key was chosen for.
    """
    expected=_rpf_files(plain_path.read_bytes())
    if expected is None:
        raise SystemExit(f'Cannot read unencrypted build {plain_path}')
    for blocks in range(101):
        candidate=encrypted+b'\0'*(512*blocks)
        if _rpf_files(candidate)==expected:
            return candidate
    raise SystemExit('Encrypted dlc.rpf does not decrypt at any 512-aligned size')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--game',type=Path,default=Path(r'G:\SteamLibrary\steamapps\common\Grand Theft Auto V'))
    parser.add_argument('--asi',required=True,type=Path,help='Freshly built GameBuddyStory.asi with Model INI support')
    parser.add_argument('--pack',default=None,help='DLC pack to install; default = latest build')
    args=parser.parse_args()
    # dist/manifest.json tracks the latest build; --pack selects a specific one.
    manifest_path=ROOT/'dist/manifest.json'
    if args.pack:
        candidate=ROOT/f'dist/{args.pack}'/'manifest.json'
        if candidate.is_file():
            manifest_path=candidate
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    model,pack=manifest['model'],manifest['pack']
    game=args.game.resolve()
    if not (game/'GTA5.exe').is_file() or not (game/'ScriptHookV.dll').is_file() or not args.asi.is_file():
        raise SystemExit('Missing game, ScriptHookV or built companion ASI')
    running=subprocess.run(['tasklist','/FI','IMAGENAME eq GTA5.exe','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace')
    if 'gta5.exe' in (running.stdout or '').lower():
        raise SystemExit('Exit GTA5 first; no installed files changed')
    if any((game/n).exists() for n in ('OpenIV.asi','OpenRPF.asi','ClosedIV.asi')):
        raise SystemExit('Existing RPF loader found; reconcile loaders before installing RageOpenV')
    verify(model,pack)
    dlclist=game/'newmods/common/data/dlclist.xml'
    if dlclist.is_file():
        tree=ET.parse(dlclist)
    else:
        modded=game/'mods/update/update.rpf'
        source=VPath(modded if modded.is_file() else game/'update/update.rpf')/'common/data/dlclist.xml'
        tree=ET.ElementTree(ET.fromstring(source.read_bytes()))
    paths=tree.getroot().find('Paths')
    assert paths is not None
    if not any((p.text or '').lower().strip().rstrip('/')==f'dlcpacks:/{pack}' for p in paths):
        ET.SubElement(paths,'Item').text=f'dlcpacks:/{pack}/'
    ET.indent(tree)
    xml=ET.tostring(tree.getroot(),encoding='utf-8',xml_declaration=True)
    # Preserve user INI settings while selecting the new companion.
    config=configparser.ConfigParser()
    ini=game/'GameBuddyStory.ini'
    if ini.is_file():
        config.read(ini,encoding='utf-8-sig')
    if not config.has_section('Companion'):
        config.add_section('Companion')
    config.set('Companion','Model',model)
    import io
    buffer=io.StringIO();config.write(buffer)
    rage_ini=game/'RageOpenV.ini'
    rage_config=configparser.ConfigParser()
    if rage_ini.is_file():
        rage_config.read(rage_ini,encoding='utf-8-sig')
    for section,key in (('log','device'),('log','info'),('log','mods'),('log','rpf')):
        if not rage_config.has_section(section):
            rage_config.add_section(section)
        rage_config.set(section,key,'true')
    rage_buffer=io.StringIO();rage_config.write(rage_buffer)
    # Ped InitData must reach the game as a loose XML on the user: device --
    # loose files inside a newmods dlc.rpf crash the metadata loader at mount.
    # Merge our ped's InitData item into the shared ap_m.xml (AddonPeds style).
    from paths import documents_directory
    usermods=documents_directory()/'Rockstar Games/GTA V/UserMods'
    ap_m=usermods/'ap_m.xml'
    new_item=ET.fromstring((ROOT/f'dist/{pack}'/'ap_m.xml').read_bytes()
                           .lstrip(b'\xef\xbb\xbf')).find('InitDatas/Item')
    if ap_m.is_file():
        ap_tree=ET.parse(ap_m)
        ap_root=ap_tree.getroot()
    else:
        ap_root=ET.Element('CPedModelInfo__InitDataList')
        txd=ET.SubElement(ap_root,'residentTxd');txd.text='comp_peds_generic'
        ET.SubElement(ap_root,'residentAnims')
        ET.SubElement(ap_root,'InitDatas')
        ap_tree=ET.ElementTree(ap_root)
    init=ap_root.find('InitDatas')
    for stale in [i for i in init.findall('Item') if i.findtext('Name')==model]:
        init.remove(stale)
    init.append(new_item)
    ET.indent(ap_tree)
    ap_buf=io.BytesIO()
    ap_tree.write(ap_buf,encoding='utf-8',xml_declaration=True)
    ap_bytes=b'\xef\xbb\xbf'+ap_buf.getvalue()
    # Retail dlcpacks are NG-encrypted; pymateria exports plaintext RPF7 that the
    # game's pack discovery pass rejects. Encrypt a temp copy via gtautil.
    dlc_bytes=(ROOT/f'dist/{pack}/dlc.rpf').read_bytes()
    gtautil=ROOT/'vendor/gtautil/GTAUtil.exe'
    if gtautil.is_file():
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp=Path(td)/'dlc.rpf'
            tmp.write_bytes(dlc_bytes)
            proc=subprocess.run([str(gtautil),'fixarchive','--input',str(tmp),'--recursive'],
                                input=str(game)+'\n',capture_output=True,text=True,errors='replace',timeout=600)
            if proc.returncode!=0 or not tmp.is_file():
                raise SystemExit(f'gtautil fixarchive failed: {proc.stderr.strip()}')
            dlc_bytes=align_ng_key(tmp.read_bytes(),ROOT/f'dist/{pack}/dlc.rpf')
    files=[('game',game/'RageOpenV.asi',(ROOT/'vendor/RageOpenV/RageOpenV.asi').read_bytes()),
           ('game',game/f'newmods/dlcpacks/{pack}/dlc.rpf',dlc_bytes),
           ('game',dlclist,xml),
           ('game',game/'GameBuddyStory.asi',args.asi.read_bytes()),
           ('game',ini,buffer.getvalue().encode('utf-8')),
           ('game',rage_ini,rage_buffer.getvalue().encode('utf-8')),
           ('documents',ap_m,ap_bytes)]
    backup=Path(r'E:\my_data\gta5-mod-backups')/(pack+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.mkdir(parents=True,exist_ok=False)
    manifest=[]
    for root_name,dest,data in files:
        root=game if root_name=='game' else usermods.parent
        relative=dest.relative_to(root)
        old=backup/root_name/relative
        exists=dest.is_file()
        if exists:
            old.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(dest,old)
        manifest.append({'root':root_name,'path':str(relative),'existed':exists,
                         'sha256':hashlib.sha256(data).hexdigest()})
    (backup/'restore.json').write_text(json.dumps({'game':str(game),'files':manifest},indent=2),encoding='utf-8')
    for root_name,dest,data in files:
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        assert hashlib.sha256(dest.read_bytes()).hexdigest()==hashlib.sha256(data).hexdigest()
    print('Installed and hash verified. Game validation still required.')
    print('Backup:',backup)


if __name__=='__main__':
    main()
