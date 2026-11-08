"""Validate the actual packed binaries, not just export completion."""
import hashlib
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
sys.path.append(str(ROOT/'vendor/python'))
import numpy as np
import pymateria.gta5.gen8 as pmg8
from szio import VPath
from szio.gta5 import try_load_asset, LodLevel
from szio.jenkhash import name_to_hash


def verify(model='rice_buddy',pack='ricebuddy'):
    dlc=ROOT/f'dist/{pack}/dlc.rpf'
    manifest=json.loads((ROOT/f'dist/{pack}'/'manifest.json').read_text())
    assert hashlib.sha256(dlc.read_bytes()).hexdigest()==manifest['sha256']
    if manifest.get('thirdparty'):
        # Ready-made ped binaries: check pack structure and that assets load.
        root=VPath(dlc)
        for filename in ('content.xml','setup2.xml','common/data/peds.meta'):
            ET.fromstring((root/filename).read_bytes())
        assert ET.fromstring((root/'common/data/peds.meta').read_bytes()).findtext('InitDatas/Item/Name')==model
        archive=root/f'x64/models/cdimages/peds/{pack}_streamedpeds.rpf'
        assert archive.read_bytes()[:4]==b'7FPR'
        for ext in ('.ydd','.yft','.ytd'):
            assert try_load_asset(archive/(model+ext)) is not None
        assert (archive/(model+'.ymt')).read_bytes()[:4]==b'RSC7'
        print('third-party pack structure: passed')
        return
    root=VPath(dlc)
    for filename in ('content.xml','setup2.xml','common/data/peds.meta'):
        ET.fromstring((root/filename).read_bytes())
    meta=ET.fromstring((root/'common/data/peds.meta').read_bytes().lstrip(b'\xef\xbb\xbf'))
    assert meta.findtext('InitDatas/Item/Name')==model
    content=ET.fromstring((root/'content.xml').read_bytes())
    files={item.findtext('filename'):item for item in content.findall('dataFiles/Item')}
    dev=f'dlc_{pack}'
    ped_path=f'{dev}:/%PLATFORM%/models/cdimages/peds/{pack}_streamedpeds.rpf'
    metadata_path=f'{dev}:/common/data/peds.meta'
    assert files[ped_path].find('disabled').get('value')=='true'
    assert files[ped_path].findtext('fileType')=='PEDSTREAM_FILE'
    assert files[metadata_path].find('disabled').get('value')=='true'
    assert files[metadata_path].findtext('fileType')=='PED_METADATA_FILE'
    setup=ET.fromstring((root/'setup2.xml').read_bytes())
    assert setup.findtext('deviceName')==f'dlc_{pack.upper()}'
    assert setup.findtext('datFile')=='content.xml'
    startup=setup.findtext('./contentChangeSetGroups/Item/ContentChangeSets/Item')
    assert startup==f'{pack.upper()}_AUTOGEN'
    enabled={item.text for item in content.findall('./contentChangeSets/Item/filesToEnable/Item')}
    assert enabled=={ped_path,metadata_path}
    archive=root/f'x64/models/cdimages/peds/{pack}_streamedpeds.rpf'
    inner_header=archive.read_bytes()[:8]
    assert inner_header[:4]==b'7FPR'
    # RPF7 offset 4 is the TOC entry count, not a format version.
    assert int.from_bytes(inner_header[4:8],'little')>=2, 'Ped stream RPF is empty'
    data=try_load_asset(archive/(model+'.ydd'))
    skeleton=try_load_asset(archive/(model+'.yft')).drawable.skeleton
    assert len(skeleton.bones)==100
    fitted=json.loads((ROOT/'work/fitted_skeleton.json').read_text(encoding='utf-8'))
    for bone,expected in zip(skeleton.bones,fitted):
        assert bone.tag==expected['tag'] and bone.parent_index==expected['parent']
        assert np.allclose(list(bone.position),expected['position'],atol=1e-6,rtol=0)
        assert np.allclose(list(bone.rotation),expected['rotation'],atol=1e-6,rtol=0)
    # The mesh is fitted to the STOCK skeleton so retail anims play
    # undistorted; the exported .yft skeleton must therefore match the template.
    template_skeleton=try_load_asset(ROOT/'work/template/a_f_y_hipster_02.yft').drawable.skeleton
    for a,b in zip(skeleton.bones,template_skeleton.bones):
        # 1e-5 covers binary round-trip noise; real retargets move cm-scale.
        assert np.allclose(list(a.position),list(b.position),atol=1e-5), \
            'Skeleton diverged from stock; mesh fitting expects stock joints'
        # q and -q encode the same rotation; compare sign-invariantly.
        ra,rb=np.array(a.rotation),np.array(b.rotation)
        assert min(np.abs(ra-rb).max(),np.abs(ra+rb).max())<1e-4, \
            'Skeleton rotation diverged from stock'
    # Retail bones carry default_scale.w=1.0; szio once wrote 0.0 which crashes the game.
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix='.yft',delete=False) as tf:
        tf.write((archive/(model+'.yft')).read_bytes()); tmp_yft=tf.name
    try:
        frag=pmg8.Fragment.import_rsc(tmp_yft).result
        def _walk(b):
            yield b
            for c in getattr(b,'children',[]) or []:
                yield from _walk(c)
        pm_bones=list(_walk(frag.drawable.skeleton.root_bone))
        assert pm_bones and all(abs(b.default_scale.w-1.0)<1e-6 for b in pm_bones), 'Bone default_scale.w must be 1.0'
    finally:
        os.unlink(tmp_yft)
    # The mesh is intentionally re-placed onto the stock skeleton, so the
    # binary must match the fitted positions, not the original PMX ones.
    source=np.load(ROOT/'work/fitted_positions.npy')
    source_lookup={tuple(p) for p in np.round(source,5)}
    binary_mesh_error=0.0
    # The stock .ymt resolves every component drawable by name hash; a missing
    # slot crashes the game while assembling the ped. The dictionary must ship
    # exactly the template's drawable set -- real mesh in the upper slots,
    # degenerate stub triangles elsewhere.
    template_ydd=try_load_asset(ROOT/'work/template/a_f_y_hipster_02.ydd')
    assert set(data.drawables)==set(template_ydd.drawables), \
        f'Drawable set {sorted(data.drawables)} != stock {sorted(template_ydd.drawables)}'
    geometries=vertices=triangles=0
    for name,drawable in data.drawables.items():
        is_upper=name_to_hash(name) in {name_to_hash(f'uppr_{i:03}_r') for i in range(10)}
        if is_upper:
            # Mesh-carrying drawables must embed the skeleton; without it the
            # game cannot bind the skinned mesh and renders a scarecrow.
            assert drawable.skeleton is not None and drawable.skeleton.bones, \
                f'{name}: no embedded skeleton'
            assert len(drawable.skeleton.bones)==len(skeleton.bones), \
                f'{name}: embedded skeleton does not match the .yft'
            for emb,ref in zip(drawable.skeleton.bones,skeleton.bones):
                assert emb.tag==ref.tag and emb.parent_index==ref.parent_index
                assert np.allclose(list(emb.position),list(ref.position),atol=1e-6,rtol=0)
                ra,rb=np.array(emb.rotation),np.array(ref.rotation)
                assert min(np.abs(ra-rb).max(),np.abs(ra+rb).max())<1e-6
        assert drawable.models.get(LodLevel.HIGH)
        for lod,models in drawable.models.items():
            for model in models:
                assert model.has_skin
                for g in model.geometries:
                    vb=g.vertex_buffer
                    assert np.isfinite(vb['Position']).all()
                    assert np.isfinite(vb['TexCoord0']).all()
                    assert np.all(vb['BlendWeights'].sum(axis=1)==255)
                    assert int(g.bone_ids.max())<len(skeleton.bones)
                    assert int(vb['BlendIndices'].max())<len(g.bone_ids)
                    assert int(g.index_buffer.max())<len(vb)
                    assert 0<=g.shader_index<len(drawable.shader_group.shaders)
                    if lod==LodLevel.HIGH:
                        geometries+=1; vertices+=len(vb); triangles+=len(g.index_buffer)//3
                    if not is_upper:
                        assert np.allclose(vb['Position'],0), 'Stock geometry leaked into addon'
                    else:
                        for point in np.unique(vb['Position'],axis=0):
                            if tuple(np.round(point.astype(float),5)) not in source_lookup:
                                error=float(np.sqrt(((source-point)**2).sum(axis=1).min()))
                                binary_mesh_error=max(binary_mesh_error,error)
                                assert error<2e-6, f'Exported mesh stretched: {error}'
        for shader in drawable.shader_group.shaders:
            diffuse=next(p.value for p in shader.parameters if name_to_hash(p.name)==name_to_hash('DiffuseSampler'))
            # Textures are external (.ytd), never embedded in ped .ydd.
            assert not drawable.shader_group.embedded_textures, 'Embedded textures crash the ped renderer'
            if diffuse:
                assert (ROOT/'work/textures'/(diffuse+'.dds')).is_file() or diffuse.startswith(model), \
                    f'Diffuse texture missing for {diffuse}'
    report={'binary_validation':'passed','high_lod_geometries':geometries,
            'high_lod_vertices_with_uv_splits':vertices,'high_lod_triangles':triangles,
            'fitted_shape_preserved':True,'external_skeleton_matches_fitted':True,
            'binary_mesh_unmatched_max_error_m':binary_mesh_error,
            'game_validation':'not_run'}
    (ROOT/'work/verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',default='rice_buddy')
    parser.add_argument('--pack',default='ricebuddy')
    args=parser.parse_args()
    verify(args.model,args.pack)
