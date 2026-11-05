"""Validate the actual packed binaries, not just export completion."""
import hashlib
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
sys.path.append(str(ROOT/'vendor/python'))
import numpy as np
from szio import VPath
from szio.gta5 import try_load_asset, LodLevel
from szio.jenkhash import name_to_hash


def verify():
    dlc=ROOT/'dist/ricebuddy/dlc.rpf'
    manifest=json.loads((ROOT/'dist/manifest.json').read_text())
    assert hashlib.sha256(dlc.read_bytes()).hexdigest()==manifest['sha256']
    root=VPath(dlc)
    for filename in ('content.xml','setup2.xml','peds.meta'):
        ET.fromstring((root/filename).read_bytes())
    assert ET.fromstring((root/'peds.meta').read_bytes()).findtext('InitDatas/Item/Name')=='rice_buddy'
    data=try_load_asset(root/'peds.rpf/rice_buddy.ydd')
    skeleton=try_load_asset(root/'peds.rpf/rice_buddy.yft').drawable.skeleton
    assert len(skeleton.bones)==100
    assert len(data.drawables)==8
    geometries=vertices=triangles=0
    for name,drawable in data.drawables.items():
        is_upper=name_to_hash(name) in {name_to_hash(f'uppr_{i:03}_r') for i in range(10)}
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
        for shader in drawable.shader_group.shaders:
            diffuse=next(p.value for p in shader.parameters if name_to_hash(p.name)==name_to_hash('DiffuseSampler'))
            texture=next(t for n,t in drawable.shader_group.embedded_textures.items() if name_to_hash(n)==name_to_hash(diffuse))
            assert texture.data.read_bytes().startswith(b'DDS ')
    report={'binary_validation':'passed','high_lod_geometries':geometries,
            'high_lod_vertices_with_uv_splits':vertices,'high_lod_triangles':triangles,
            'game_validation':'not_run'}
    (ROOT/'work/verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    verify()
