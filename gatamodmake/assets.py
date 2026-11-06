"""Read local templates and package a standalone Legacy ped DLC. Python 3.11."""
import argparse
import copy
import hashlib
import io
import json
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT/'vendor/python'))
from szio import VPath
from szio.gta5 import try_load_asset
from pymateria.rpf7 import PackFile, PackFileEntry

TEMPLATE = 'a_f_y_hipster_02'
MODEL = 'rice_buddy'
PACK = 'ricebuddy'


def extract(game, model=MODEL):
    game = VPath(game)
    folder = game/'x64v.rpf/models/cdimages/componentpeds_a_f_y.rpf'
    dest = ROOT/'work/template'
    dest.mkdir(parents=True,exist_ok=True)
    for ext in ('.ydd','.yft','.ymt','.ytd'):
        source = folder/(TEMPLATE+ext)
        (dest/source.name).write_bytes(source.read_bytes())
    for path in ('update/update.rpf/common/data/peds.meta','common.rpf/data/peds.meta'):
        source = game/path
        if not source.is_file():
            continue
        root = ET.fromstring(source.read_bytes())
        ped = next((p for p in root.findall('.//InitDatas/Item') if p.findtext('Name')==TEMPLATE),None)
        if ped is None:
            continue
        ped = copy.deepcopy(ped)
        ped.find('Name').text = model
        model_root = ET.Element('CPedModelInfo__InitDataList')
        ET.SubElement(model_root,'residentTxd')
        ET.SubElement(model_root,'residentAnims')
        ET.SubElement(model_root,'InitDatas').append(ped)
        ET.indent(model_root)
        ET.ElementTree(model_root).write(dest/'peds.meta',encoding='utf-8',xml_declaration=True)
        break
    else:
        # Legacy stores core metadata in binary peds.ymt on this installation.
        # Use the pinned public addon-ped example, with female movement metadata.
        model_root = ET.parse(ROOT/'vendor/peds-example.meta').getroot()
        ped = model_root.find('InitDatas/Item')
        assert ped is not None
        values = {'Name':model,'ClipDictionaryName':'move_f@generic',
                  'ExpressionSetName':'expr_set_ambient_female','Pedtype':'CIVFEMALE',
                  'MovementClipSet':'move_f@multiplayer',
                  'DefaultGestureClipSet':'ANIM_GROUP_GESTURE_F_GENERIC',
                  'FacialClipsetGroupName':'facial_clipset_group_gen_female',
                  'DefaultVisemeClipSet':'ANIM_GROUP_VISEMES_F_LO',
                  'PoseMatcherName':'Female','PoseMatcherProneName':'Female_prone',
                  'PedCapsuleName':'STANDARD_FEMALE','RelationshipGroup':'CIVFEMALE',
                  'Personality':'STREAMED_FEMALE'}
        for key,value in values.items():
            node=ped.find(key)
            if node is None:
                node=ET.SubElement(ped,key)
            node.text=value
        ET.indent(model_root)
        ET.ElementTree(model_root).write(dest/'peds.meta',encoding='utf-8',xml_declaration=True)
    print('Template extracted:',dest)


def ped_metadata(model, template_name='ped_item_female.xml'):
    """Build ap_m.xml from a full retail InitDatas item (70 fields).

    The minimal peds-example.meta entry misses fields this game's parser expects.
    Templates are extracted from mpheist's common/data/peds.meta.
    """
    item = ET.parse(ROOT/'work/template'/template_name).getroot()
    item.find('Name').text = model
    root = ET.Element('CPedModelInfo__InitDataList')
    ET.SubElement(root,'residentTxd')
    ET.SubElement(root,'residentAnims')
    ET.SubElement(root,'InitDatas').append(item)
    ET.indent(root)
    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, encoding='utf-8', xml_declaration=True)
    return buf.getvalue()


def make_rpf(files, seed=None, strip_seed=False):
    archive = PackFile.import_rpf(io.BytesIO(seed),'seed.rpf') if seed else PackFile.create()
    if strip_seed:
        # The reference seed carries its own ped files; drop them so every pack
        # streams only its own model (duplicate resource names break registration).
        # Files must go before their parent directories or the TOC map breaks.
        from pymateria.rpf7 import PackFileEntryDirectory
        entries=list(archive.entries)
        removable=[e for e in entries if not (isinstance(e,PackFileEntryDirectory) and e.name=='')]
        removable.sort(key=lambda e:isinstance(e,PackFileEntryDirectory))
        for entry in removable:
            archive.remove_entry(entry)
    for name, data in files.items():
        # importer creates parent directories and detects RSC7 resources.
        entry = PackFileEntry.import_file(archive,name,io.BytesIO(data),Path(name).name)
        archive.add_entry(entry,allow_override=True)
    stream = io.BytesIO()
    PackFile.export_rpf(archive,stream)
    return stream.getvalue()


def package(model=MODEL, pack=PACK):
    template = ROOT/'work/template'
    stream_dir = ROOT/'dist/stream'
    for ext in ('.ymt','.ytd'):
        shutil.copy2(template/(TEMPLATE+ext),stream_dir/(model+ext))
    reference = VPath(ROOT/'vendor/addonpeds-reference.dlc.rpf')
    ped_seed = (reference/'peds.rpf').read_bytes()
    ped_archive = make_rpf({p.name:p.read_bytes() for p in stream_dir.iterdir()
                            if p.suffix in ('.ydd','.yft','.ytd','.ymt') and p.stem==model},ped_seed,strip_seed=True)
    ped_path='peds.rpf'
    setup = f'''<?xml version="1.0" encoding="UTF-8"?>
<SSetupData>
 <deviceName>o_{pack}</deviceName><datFile>appdata.xml</datFile>
 <timeStamp>11/05/2026 00:00:00</timeStamp><nameHash>{pack}</nameHash>
 <contentChangeSetGroups><Item><NameHash>GROUP_STARTUP</NameHash><ContentChangeSets><Item>{pack.upper()}_AUTOGEN</Item></ContentChangeSets></Item></contentChangeSetGroups>
 <startupScript /><scriptCallstackSize value="0" />
 <type>EXTRACONTENT_COMPAT_PACK</type><order value="1"/><minorOrder value="0"/>
 <isLevelPack value="false" /><dependencyPackHash /><requiredVersion /><subPackCount value="0"/>
</SSetupData>'''
    content = f'''<?xml version="1.0" encoding="UTF-8"?>
<CDataFileMgr__ContentsOfDataFileXml>
 <disabledFiles/><includedXmlFiles/><includedDataFiles/>
 <dataFiles>
  <Item><filename>o_{pack}:/{ped_path}</filename><fileType>PEDSTREAM_FILE</fileType><overlay value="false"/><disabled value="true"/><persistent value="true"/></Item>
 <Item><filename>o_{pack}:/ap_m.xml</filename><fileType>PED_METADATA_FILE</fileType><overlay value="false"/><disabled value="true"/><persistent value="false"/></Item>
 </dataFiles>
 <contentChangeSets><Item><changeSetName>{pack.upper()}_AUTOGEN</changeSetName><mapChangeSetData/><filesToInvalidate/><filesToDisable/><filesToEnable><Item>o_{pack}:/{ped_path}</Item><Item>o_{pack}:/ap_m.xml</Item></filesToEnable><txdToLoad/><txdToUnload/><residentResources/><unregisterResources/></Item></contentChangeSets>
 <patchFiles/>
</CDataFileMgr__ContentsOfDataFileXml>'''
    meta_buf = io.BytesIO(ped_metadata(model))
    files = {'setup2.xml':b'\xef\xbb\xbf'+setup.encode(),'appdata.xml':b'\xef\xbb\xbf'+content.encode(),
             'ap_m.xml':b'\xef\xbb\xbf'+meta_buf.getvalue(),'peds.rpf':ped_archive}
    output = ROOT/f'dist/{pack}/dlc.rpf'
    output.parent.mkdir(parents=True,exist_ok=True)
    dlc_seed = reference.read_bytes()
    output.write_bytes(make_rpf(files,dlc_seed))
    # Read back through an independent virtual-path traversal of nested RPFs.
    packed = VPath(output)/'peds.rpf'
    loaded = try_load_asset(packed/(model+'.ydd'))
    assert loaded is not None and len(loaded.drawables)==8
    for ext in ('.ydd','.yft','.ymt','.ytd'):
        path=packed/(model+ext)
        assert path.read_bytes()==(stream_dir/(model+ext)).read_bytes()
    inner_header=(packed.read_bytes()[:8])
    # RPF7 offset 4 is the TOC entry count, not a format version.
    inner_count=int.from_bytes(inner_header[4:8],'little')
    assert inner_count>=2, f'Ped stream RPF is empty: {inner_count}'
    manifest={'model':model,'pack':pack,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
              'bytes':output.stat().st_size,'archive_roundtrip':'passed',
              'ped_stream_rpf_entries':inner_count,
              'game_validation':'not_run'}
    (ROOT/f'dist/{pack}').mkdir(parents=True,exist_ok=True)
    (ROOT/f'dist/{pack}'/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (ROOT/'dist/manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['extract','package'])
    parser.add_argument('--game',default=r'G:\SteamLibrary\steamapps\common\Grand Theft Auto V')
    parser.add_argument('--model',default=MODEL)
    parser.add_argument('--pack',default=PACK)
    args=parser.parse_args()
    if args.action=='extract':
        extract(args.game,args.model)
    else:
        package(args.model,args.pack)
