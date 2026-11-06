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
from paths import documents_directory


def merge_ped_metadata(existing, addon):
    addon_root=ET.fromstring(addon)
    incoming=addon_root.find('InitDatas/Item')
    if incoming is None or not incoming.findtext('Name'):
        raise ValueError('Generated ped metadata has no named InitDatas item')
    if existing.is_file():
        root=ET.fromstring(existing.read_bytes())
        if root.tag!=addon_root.tag:
            raise ValueError(f'Unexpected metadata root: {root.tag}')
    else:
        root=ET.Element(addon_root.tag)
        for tag in ('residentTxd','residentAnims'):
            ET.SubElement(root,tag)
        ET.SubElement(root,'InitDatas')
    items=root.find('InitDatas')
    if items is None:
        items=ET.SubElement(root,'InitDatas')
    name=incoming.findtext('Name')
    for item in list(items):
        if item.findtext('Name')==name:
            items.remove(item)
    items.append(incoming)
    ET.indent(root)
    # Retail metadata files carry a UTF-8 BOM; keep it so the game parser sees the same shape.
    return b'\xef\xbb\xbf'+ET.tostring(root,encoding='utf-8',xml_declaration=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--game',type=Path,default=Path(r'G:\SteamLibrary\steamapps\common\Grand Theft Auto V'))
    parser.add_argument('--asi',required=True,type=Path,help='Freshly built GameBuddyStory.asi with Model INI support')
    args=parser.parse_args()
    manifest=json.loads((ROOT/'dist/manifest.json').read_text(encoding='utf-8'))
    model,pack=manifest['model'],manifest['pack']
    game=args.game.resolve()
    if not (game/'GTA5.exe').is_file() or not (game/'ScriptHookV.dll').is_file() or not args.asi.is_file():
        raise SystemExit('Missing game, ScriptHookV or built companion ASI')
    running=subprocess.run(['tasklist','/FI','IMAGENAME eq GTA5.exe','/FO','CSV','/NH'],capture_output=True,text=True)
    if 'gta5.exe' in running.stdout.lower():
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
    metadata_root=documents_directory()/'Rockstar Games/GTA V'
    metadata_path=metadata_root/'UserMods/ap_m.xml'
    metadata=merge_ped_metadata(metadata_path,(VPath(ROOT/f'dist/{pack}/dlc.rpf')/'ap_m.xml').read_bytes())
    files={game/'RageOpenV.asi':(ROOT/'vendor/RageOpenV/RageOpenV.asi').read_bytes(),
           game/f'newmods/dlcpacks/{pack}/dlc.rpf':(ROOT/f'dist/{pack}/dlc.rpf').read_bytes(),
           dlclist:xml,game/'GameBuddyStory.asi':args.asi.read_bytes(),
           ini:buffer.getvalue().encode('utf-8'),
           rage_ini:rage_buffer.getvalue().encode('utf-8'),
           metadata_path:metadata}
    backup=Path(r'E:\my_data\gta5-mod-backups')/(pack+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.mkdir(parents=True,exist_ok=False)
    manifest=[]
    for dest,data in files.items():
        try:
            relative=dest.relative_to(game)
            root_name='game'
        except ValueError:
            relative=dest.relative_to(metadata_root)
            root_name='documents'
        old=backup/root_name/relative
        exists=dest.is_file()
        if exists:
            old.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(dest,old)
        manifest.append({'root':root_name,'path':str(relative),'existed':exists,
                         'sha256':hashlib.sha256(data).hexdigest()})
    (backup/'restore.json').write_text(json.dumps({'game':str(game),'files':manifest},indent=2),encoding='utf-8')
    for dest,data in files.items():
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        assert hashlib.sha256(dest.read_bytes()).hexdigest()==hashlib.sha256(data).hexdigest()
    print('Installed and hash verified. Game validation still required.')
    print('Backup:',backup)


if __name__=='__main__':
    main()
