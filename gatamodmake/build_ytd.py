"""Build a .ytd texture dictionary for the Rice ped from the DDS files in
work/textures. Texture names = DDS filename stem lowercased, matching Sollumz's
`sollumz_texture_name` (= image filepath basename stem, lowercased) which is what
the exported .ydd shader samplers reference.

Usage:  py -3.11 build_ytd.py
Writes: dist/stream/rice_buddy.ytd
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
# Hipster's stock .ytd: keep its textures so any component the .ymt still
# references (and the degenerate placeholder drawables) don't lose theirs.
BASE_YTD = ROOT/'work/template/a_f_y_hipster_02.ytd'
MODEL = 'rice_buddy'
OUT = ROOT/'dist/stream'/f'{MODEL}.ytd'


def dds_size(path):
    b = path.read_bytes()[:28]
    if b[:4] != b'DDS ':
        return 0, 0
    h, w = struct.unpack_from('<II', b, 12)  # dwHeight, dwWidth
    return w, h


def main():
    global MODEL, OUT
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='rice_buddy')
    args = ap.parse_args()
    MODEL = args.model
    OUT = ROOT/'dist/stream'/f'{MODEL}.ytd'
    rice = {}
    for dds in sorted(TEXDIR.glob('*.dds')):
        name = dds.stem.lower()
        if name in rice:
            print(f'skip duplicate name {name} ({dds.name})')
            continue
        w, h = dds_size(dds)
        data = DataSource.create(dds.read_bytes(), dds.name)
        rice[name] = EmbeddedTexture(name, w, h, data)
        print(f'{name:45s} {w}x{h} {dds.stat().st_size}B')
    if not rice:
        raise SystemExit('no DDS textures found')

    # Merge: Rice textures take precedence; stock hipster fills any names the
    # .ymt/degenerate drawables still reference so nothing loses its texture.
    textures = dict(rice)
    if BASE_YTD.is_file():
        base = pmg8.TextureDictionary.import_rsc(str(BASE_YTD)).result
        base_asset = load_txd_from_native_g8(base)
        added = 0
        for name, tex in base_asset.textures.items():
            if name not in textures:
                textures[name] = tex
                added += 1
        print(f'base hipster textures merged: +{added} (total {len(textures)})')

    asset = AssetTextureDictionary(textures=textures)
    txd = save_txd_to_native_g8(asset)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    settings = pma.ExportSettings()
    pmg8.TextureDictionary.export_rsc(txd, OUT, settings)
    print(f'wrote {OUT} ({OUT.stat().st_size} bytes, {len(textures)} textures)')


if __name__ == '__main__':
    main()
