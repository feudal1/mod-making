"""Write Fallout 4 BGSM v2 files and check them with PyNifly's reader."""
from __future__ import annotations

import importlib.util
import struct
from pathlib import Path


_BGSM_READER = Path(
    r"C:\Users\Administrator\AppData\Roaming\Blender Foundation\Blender\4.5\scripts\addons\io_scene_nifly\pyn\bgsmaterial.py"
)


def _bool(value: bool) -> bytes:
    return struct.pack("<?", bool(value))


def _text(value: str) -> bytes:
    raw = value.encode("utf-8")
    return struct.pack("<I", len(raw)) + raw


def write_bgsm(
    path: str | Path,
    diffuse: str,
    *,
    alpha: str = "opaque",
    two_sided: bool = True,
) -> None:
    """alpha is 'opaque', 'blend', or 'test'."""
    blend = alpha == "blend"
    test = alpha == "test"
    parts = [
        b"BGSM",
        struct.pack("<I", 2),
        struct.pack("<I", 3),  # tile both axes
        struct.pack("<ffff", 0.0, 0.0, 1.0, 1.0),
        struct.pack("<f", 1.0),
        struct.pack("<B", 1 if blend else 0),
        struct.pack("<II", 6 if blend else 0, 7 if blend else 0),  # src/dst blend
        struct.pack("<B", 128),
        _bool(test),
        _bool(not blend),  # z write
        _bool(True),  # z test
        _bool(False),
        _bool(False),
        _bool(False),
        _bool(two_sided),
        _bool(False),
        _bool(False),
        _bool(False),
        _bool(False),
        struct.pack("<f", 0.0),  # refraction power
        _bool(False),  # environment mapping
        struct.pack("<f", 1.0),  # environment mask scale
        _bool(False),  # grayscale to palette
        _text(diffuse),
        _text(""),  # normal
        _text(""),  # specular
        _text(""),  # greyscale
        _text(""),  # envmap
        _text(""),  # glow
        _text(""),  # inner
        _text(""),  # wrinkles
        _text(""),  # height
        _bool(False),  # enableEditorAlphaRef
        _bool(False),  # rim
        struct.pack("<f", 2.0),
        struct.pack("<f", 0.0),
        _bool(False),  # subsurface
        struct.pack("<f", 0.3),
        _bool(True),  # specular enabled
        struct.pack("<fff", 1.0, 1.0, 1.0),
        struct.pack("<f", 0.25),  # specular mult
        struct.pack("<f", 0.35),  # smoothness
        struct.pack("<f", 5.0),
        struct.pack("<f", -1.0),
        struct.pack("<f", -1.0),
        struct.pack("<f", -1.0),
        struct.pack("<f", -1.0),  # wetness envmap scale
        struct.pack("<f", -1.0),  # wetness fresnel
        struct.pack("<f", -1.0),  # wetness metalness
        _text(""),  # root material
        _bool(False),  # emit
        struct.pack("<f", 1.0),  # emittance mult
        _bool(False),  # model space normals
        _bool(False),  # external emittance
        _bool(False),  # back lighting
        _bool(True),  # receive shadows
        _bool(False),
        _bool(True),  # cast shadows
        _bool(False),
        _bool(False),
        _bool(False),  # glowmap
        _bool(False),  # env window
        _bool(False),  # env eye
        _bool(False),  # hair
        struct.pack("<III", 0, 0, 0),
        _bool(False),  # tree
        _bool(False),  # facegen
        _bool(False),  # skin tint
        _bool(False),  # tessellate
        struct.pack("<f", 0.0),
        struct.pack("<f", 1.0),
        struct.pack("<f", 1.0),
        struct.pack("<f", 1.0),
        struct.pack("<f", 0.0),
        struct.pack("<f", 1.0),  # grayscale to palette scale
        _bool(False),  # skew specular alpha
    ]
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"".join(parts))


def read_bgsm(path: str | Path):
    spec = importlib.util.spec_from_file_location("bgsmaterial", _BGSM_READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BGSMaterial(str(path))
