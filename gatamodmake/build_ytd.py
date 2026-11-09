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

    # The stock .ymt's texId selects the component's main diffuse by name
    # convention (`{part}_diff_{NNN}_{letter}_{variant}`); those lookups land on
    # the stock contents above and render hipster textures. Steal the names:
    # keep the stock keys but swap in rice DDS data per body part.
    body_src = TEXDIR / '1.dds'
    # One diffuse per component is all the .ymt gives us, so each part's detail
    # materials (eyes/tail/...) got their UVs remapped into reserved strips of
    # the component texture by blender_build. Composite the detail textures
    # into those strips of the part's base image here.
    import json, subprocess
    from PIL import Image
    TEXCONV = ROOT / 'vendor/texconv.exe'
    rects_file = ROOT / 'work/part_uv_rects.json'
    part_rects = json.loads(rects_file.read_text(encoding='utf-8')) \
        if rects_file.is_file() else {}
    _png_cache = {}
    _comp_cache = {}

    def _png(stem):
        if stem not in _png_cache:
            out = ROOT / 'work/_comp' / f'{stem}.png'
            out.parent.mkdir(exist_ok=True)
            subprocess.run([TEXCONV, '-nologo', '-y', '-ft', 'png', '-o',
                            out.parent, TEXDIR / f'{stem}.dds'],
                           check=True, capture_output=True)
            _png_cache[stem] = Image.open(out).convert('RGBA')
        return _png_cache[stem]

    def composited(part, stem):
        """Base `stem` DDS with the part's detail textures pasted at their UV rects."""
        key = (part, stem)
        if key in _comp_cache:
            return _comp_cache[key]
        spec = part_rects.get(part, {})
        rects = spec.get('rects', {}) if spec.get('dominant') == stem else {}
        if not rects:
            src = TEXDIR / f'{stem}.dds'
            _comp_cache[key] = src
            return src
        # Column-atlas layout: every stem (dominant included) is pasted into
        # its own rect of a blank canvas — the .ymt forces one texture per
        # component so this is the only way all atlases survive.
        from PIL import Image as _I
        base = _I.new('RGBA', (256, 256), (0, 0, 0, 255))
        W, H = base.size
        for st, (u0, v0, u1, v1) in rects.items():
            det = _png(st)
            w = max(1, int((u1 - u0) * W))
            h = max(1, int((v1 - v0) * H))
            alpha = det.getchannel('A')
            opaque = sum(1 for a in alpha.getdata() if a > 8)
            if opaque < det.size[0] * det.size[1] * 0.3:
                # Mostly-transparent atlas (e.g. a small skin-tone patch):
                # fill the strip with the mean opaque colour so remapped
                # skin UVs sample a solid tone, not a transparent gap.
                px = det.convert('RGBA').resize((64, 64)).getdata()
                op = [p for p in px if p[3] > 8]
                if not op:
                    continue
                col = tuple(sum(p[i] for p in op) // len(op) for i in range(4))
                from PIL import Image as _I
                det = _I.new('RGBA', (w, h), col)
            else:
                det = det.resize((w, h))
            # Blender UV V is up, DDS/game V is down: the exported UVs land
            # in the mirrored row range of the file.
            base.paste(det, (int(u0 * W), int((1 - v1) * H)))
        out = ROOT / 'work/_comp' / f'comp_{part}_{stem}.png'
        base.save(out)
        dst = out.with_suffix('.dds')
        # Opaque parts don't need an alpha channel: DXT1 halves the bytes so
        # the convention-name composites fit inside the RPF entry cap.
        fmt = 'DXT5' if part in ('head', 'hair') else 'DXT1'
        subprocess.run([TEXCONV, '-nologo', '-y', '-ft', 'dds', '-f', fmt,
                        '-o', out.parent, out], check=True, capture_output=True)
        _comp_cache[key] = dst
        return dst

    swapped = 0
    for name in list(textures):
        if '_diff_' not in name:
            continue
        part = name.split('_diff_', 1)[0]
        # Convention name -> semantically right texture for the part: prefer
        # stems containing part keywords (face/面->head, hair/髪->hair,
        # cloth/服/肌/body->body) over the face-count dominant, which can be
        # hijacked by shared-atlas materials (e.g. bangs in the head slot).
        KWS = {'head': ('face', '面', '颜', 'head'),
               'hair': ('hair', '髪', '发', 'twin'),
               'uppr': ('cloth', '服', '衣', 'body', '肌', 'skin', '肤', '1'),
               'lowr': ('cloth', '服', '衣', 'body', '肌', 'skin', '肤', '1')}
        spec = part_rects.get(part, {})
        stems = ([spec['dominant']] if spec.get('dominant') else []) + \
            list(spec.get('rects', {}))
        stem = next((s for kw in KWS.get(part, ())
                     for s in stems if kw in s), spec.get('dominant'))
        src = composited(part, stem) if stem else body_src
        if not src.is_file():
            continue
        w, h = dds_size(src)
        textures[name] = EmbeddedTexture(name, w, h, DataSource.create(src.read_bytes(), src.name))
        swapped += 1
    print(f'stock convention names stolen: {swapped}')

    # Prune the dictionary: entries >~15MB get truncated inside the packed RPF,
    # so drop stock textures nothing references. Keep convention *_diff_* names
    # (the .ymt looks them up) plus every material texture this model uses.
    used = set()
    for spec in part_rects.values():
        if spec.get('dominant'):
            used.add(spec['dominant'])
        used.update(spec.get('rects', {}))
        used.update(spec.get('details', ()))
    # Re-encode oversized detail textures (the .ydd samplers reference them at
    # their own names) to keep the dictionary under the RPF entry cap.
    for n in list(textures):
        if n in used:
            img = _png(n)
            if max(img.size) > 256:
                img = img.resize((256, 256))
            out = ROOT / 'work/_comp' / f'small_{n}.png'
            img.save(out)
            dst = out.with_suffix('.dds')
            subprocess.run([TEXCONV, '-nologo', '-y', '-ft', 'dds', '-f', 'DXT5',
                            '-o', out.parent, out], check=True, capture_output=True)
            w, h = dds_size(dst)
            textures[n] = EmbeddedTexture(n, w, h, DataSource.create(dst.read_bytes(), dst.name))
    textures = {n: t for n, t in textures.items()
                if ('_diff_' in n and '_a_' in n) or n in used}
    print(f'pruned to {len(textures)} textures')

    asset = AssetTextureDictionary(textures=textures)
    txd = save_txd_to_native_g8(asset)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    settings = pma.ExportSettings()
    pmg8.TextureDictionary.export_rsc(txd, OUT, settings)
    print(f'wrote {OUT} ({OUT.stat().st_size} bytes, {len(textures)} textures)')


if __name__ == '__main__':
    main()
