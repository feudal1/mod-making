"""Build rice .ytd WITHOUT the *Sampler/*DiffPal 4x4 placeholder textures.

Hypothesis: the .ydd's bumpsampler/specsampler/texturesamplerdiffpal params bind
'rice_buddy_*' textures that exist only in our custom .ytd. Working Sollumz peds
(Neptunia/Kiki) leave DiffPal unset and use 'givemechecker' volume. If binding a
real (tiny DXT5) texture to DiffPal crashes the ped renderer, dropping these
textures makes the refs fall back -> isolates diffuse textures as the only
newly-bound set.

Writes: dist/stream/rice_buddy_nosamp.ytd
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT/'vendor/python'))

import pymateria as pma
import pymateria.gta5.gen8 as pmg8
from szio.gta5.textures import AssetTextureDictionary, EmbeddedTexture
from szio.gta5.native.adapters.texture import save_txd_to_native_g8, load_txd_from_native_g8
from szio.types import DataSource

TEXDIR = ROOT/'work/textures'
BASE_YTD = ROOT/'work/template/a_f_y_hipster_02.ytd'
OUT = ROOT/'dist/stream/rice_buddy_nosamp.ytd'
SKIP = ('sampler', 'diffpal')  # substring match on lowercase filename


def dds_size(path):
    b = path.read_bytes()[:28]
    if b[:4] != b'DDS ':
        return 0, 0
    h, w = struct.unpack_from('<II', b, 12)
    return w, h


def main():
    rice = {}
    skipped = []
    for dds in sorted(TEXDIR.glob('*.dds')):
        low = dds.name.lower()
        if any(s in low for s in SKIP):
            skipped.append(dds.name)
            continue
        name = dds.stem.lower()
        w, h = dds_size(dds)
        rice[name] = EmbeddedTexture(name, w, h, DataSource.create(dds.read_bytes(), dds.name))
    print(f'rice textures kept: {len(rice)}; skipped: {skipped}')

    textures = dict(rice)
    base = pmg8.TextureDictionary.import_rsc(str(BASE_YTD)).result
    base_asset = load_txd_from_native_g8(base)
    added = 0
    for name, tex in base_asset.textures.items():
        if name not in textures:
            textures[name] = tex
            added += 1
    print(f'base hipster merged: +{added} (total {len(textures)})')

    asset = AssetTextureDictionary(textures=textures)
    txd = save_txd_to_native_g8(asset)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pmg8.TextureDictionary.export_rsc(txd, OUT, pma.ExportSettings())
    print(f'wrote {OUT} ({OUT.stat().st_size} bytes, {len(textures)} textures)')


if __name__ == '__main__':
    main()
