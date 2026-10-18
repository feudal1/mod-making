"""Turn a PNG/TGA into a Left 4 Dead 2 VTF via texconv DXT blocks."""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path

from PIL import Image


def _mip_bytes(width: int, height: int, block: int) -> int:
    return max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * block


def _dds_payload(blob: bytes) -> tuple[int, int, int, bytes, int]:
    if blob[:4] != b"DDS ":
        raise ValueError("texconv did not write a DDS")
    height, width, _pitch, _depth, mips = struct.unpack_from("<IIIII", blob, 12)
    fourcc = blob[84:88]
    data = blob[128:]
    if fourcc == b"DX10":
        data = blob[148:]
        dxgi = struct.unpack_from("<I", blob, 128)[0]
        # 71/72 = BC1, 77/78 = BC3, including the sRGB variants.
        block = 8 if dxgi in (71, 72) else 16
        image_format = 13 if block == 8 else 15
    elif fourcc in (b"DXT1", b"BC1 "):
        block = 8
        image_format = 13
    else:
        block = 16
        image_format = 15
    mips = max(1, mips)
    chunks = []
    cursor = 0
    w, h = width, height
    for _ in range(mips):
        size = _mip_bytes(w, h, block)
        chunks.append(data[cursor : cursor + size])
        cursor += size
        w, h = max(1, w // 2), max(1, h // 2)
    if cursor > len(data) + 4:
        raise ValueError(f"DDS mip chain overruns payload ({cursor} > {len(data)})")
    # VTF stores the smallest mip first.
    return width, height, image_format, b"".join(reversed(chunks)), len(chunks)


def _fit_pot(source: Path, staged: Path, limit: int = 2048) -> None:
    with Image.open(source) as image:
        image = image.convert("RGBA")
        scale = min(1.0, limit / max(image.size))
        width = max(1, int(round(image.size[0] * scale)))
        height = max(1, int(round(image.size[1] * scale)))

        def pot(value: int) -> int:
            power = 1
            while power < value:
                power *= 2
            return min(power, limit)

        image = image.resize((pot(width), pot(height)), Image.Resampling.LANCZOS)
        image.save(staged)


def write_vtf(texconv: Path, source: Path, dest: Path, srgb_format: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.parent / "_dds"
    staging.mkdir(parents=True, exist_ok=True)
    staged = staging / f"{dest.stem}.png"
    _fit_pot(source, staged)
    subprocess.run(
        [str(texconv), "-f", srgb_format, "-m", "0", "-y", "-o", str(staging), str(staged)],
        check=True,
        capture_output=True,
        text=True,
    )
    dds = staging / f"{staged.stem}.dds"
    width, height, image_format, payload, mips = _dds_payload(dds.read_bytes())
    header = bytearray(80)
    struct.pack_into("<4s", header, 0, b"VTF\x00")
    struct.pack_into("<II", header, 4, 7, 2)
    struct.pack_into("<I", header, 12, 80)
    struct.pack_into("<HH", header, 16, width, height)
    struct.pack_into("<I", header, 20, 0)
    struct.pack_into("<HH", header, 24, 1, 0)
    struct.pack_into("<fff", header, 32, 0.5, 0.5, 0.5)
    struct.pack_into("<f", header, 48, 1.0)
    struct.pack_into("<I", header, 52, image_format)
    struct.pack_into("<B", header, 56, mips)
    struct.pack_into("<I", header, 57, 0xFFFFFFFF)
    struct.pack_into("<H", header, 63, 1)
    dest.write_bytes(header + payload)


def alpha_mode(path: Path) -> str:
    with Image.open(path) as image:
        if image.mode == "P" and "transparency" in image.info:
            image = image.convert("RGBA")
        if image.mode not in ("RGBA", "LA"):
            return "opaque"
        alpha = image.getchannel("A")
        low, _high = alpha.getextrema()
        if low >= 250:
            return "opaque"
        hist = alpha.histogram()
        total = sum(hist) or 1
        cutout = sum(hist[:16]) / total
        partial = sum(hist[16:240]) / total
        # A few antialiased edge pixels are not a see-through material. Source
        # draws the whole model in the translucent pass once any material is
        # $translucent, which makes the body look hollow.
        if cutout < 0.01 and partial < 0.08:
            return "opaque"
        if partial > 0.05:
            return "blend"
        return "test"
