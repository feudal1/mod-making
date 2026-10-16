"""Minimal PMX 2.0 reader: textures, materials, bones, and vertex groups."""
from __future__ import annotations

import struct
from pathlib import Path


def _read(fmt: str, data: bytes, cursor: list[int]):
    size = struct.calcsize(fmt)
    values = struct.unpack_from(fmt, data, cursor[0])
    cursor[0] += size
    return values[0] if len(values) == 1 else values


def _text(data: bytes, cursor: list[int], encoding: str) -> str:
    (length,) = struct.unpack_from("<i", data, cursor[0])
    cursor[0] += 4
    raw = data[cursor[0] : cursor[0] + length]
    cursor[0] += length
    return raw.decode(encoding, "replace")


def _index(data: bytes, cursor: list[int], size: int) -> int:
    if size == 1:
        value = struct.unpack_from("<b", data, cursor[0])[0]
    elif size == 2:
        value = struct.unpack_from("<h", data, cursor[0])[0]
    elif size == 4:
        value = struct.unpack_from("<i", data, cursor[0])[0]
    else:
        raise ValueError(f"bad index size {size}")
    cursor[0] += size
    return value


class PMX:
    def __init__(self, path: str | Path):
        blob = Path(path).read_bytes()
        cursor = [0]
        magic = blob[0:4]
        cursor[0] = 4
        if magic != b"PMX ":
            raise ValueError(f"not a PMX: {path}")
        version = _read("<f", blob, cursor)
        (global_count,) = struct.unpack_from("<B", blob, cursor[0])
        cursor[0] += 1
        globals_ = list(blob[cursor[0] : cursor[0] + global_count])
        cursor[0] += global_count
        encoding = "utf-16-le" if globals_[0] == 0 else "utf-8"
        extra_uv = globals_[1]
        vertex_size, texture_size, material_size, bone_size = globals_[2:6]
        self.name = _text(blob, cursor, encoding)
        self.name_en = _text(blob, cursor, encoding)
        _text(blob, cursor, encoding)
        _text(blob, cursor, encoding)

        (vertex_count,) = struct.unpack_from("<i", blob, cursor[0])
        cursor[0] += 4
        self.vertex_count = vertex_count
        weights: list[list[tuple[int, float]]] = []
        for _ in range(vertex_count):
            cursor[0] += 12 + 12 + 8 + 16 * extra_uv
            (deform,) = struct.unpack_from("<B", blob, cursor[0])
            cursor[0] += 1
            if deform == 0:
                bone = _index(blob, cursor, bone_size)
                weights.append([(bone, 1.0)])
            elif deform == 1:
                b0 = _index(blob, cursor, bone_size)
                b1 = _index(blob, cursor, bone_size)
                w0 = _read("<f", blob, cursor)
                weights.append([(b0, w0), (b1, 1.0 - w0)])
            elif deform in (2, 4):
                bones = [_index(blob, cursor, bone_size) for _ in range(4)]
                values = [_read("<f", blob, cursor) for _ in range(4)]
                weights.append([(b, w) for b, w in zip(bones, values) if w > 0 and b >= 0])
            elif deform == 3:
                b0 = _index(blob, cursor, bone_size)
                b1 = _index(blob, cursor, bone_size)
                w0 = _read("<f", blob, cursor)
                cursor[0] += 12 * 3
                weights.append([(b0, w0), (b1, 1.0 - w0)])
            else:
                raise ValueError(f"unknown deform {deform}")
            cursor[0] += 4  # edge
        self.weights = weights

        (index_count,) = struct.unpack_from("<i", blob, cursor[0])
        cursor[0] += 4
        self.face_count = index_count // 3
        cursor[0] += index_count * vertex_size

        (texture_count,) = struct.unpack_from("<i", blob, cursor[0])
        cursor[0] += 4
        self.textures = [_text(blob, cursor, encoding) for _ in range(texture_count)]

        (material_count,) = struct.unpack_from("<i", blob, cursor[0])
        cursor[0] += 4
        self.materials = []
        for _ in range(material_count):
            name = _text(blob, cursor, encoding)
            name_en = _text(blob, cursor, encoding)
            cursor[0] += 16 + 12 + 4 + 12 + 1 + 16 + 4
            tex = _index(blob, cursor, texture_size)
            _index(blob, cursor, texture_size)  # sphere
            cursor[0] += 1  # sphere mode
            (toon_flag,) = struct.unpack_from("<B", blob, cursor[0])
            cursor[0] += 1
            if toon_flag == 0:
                _index(blob, cursor, texture_size)
            else:
                cursor[0] += 1
            _text(blob, cursor, encoding)
            (faces,) = struct.unpack_from("<i", blob, cursor[0])
            cursor[0] += 4
            self.materials.append(
                {"name": name, "name_en": name_en, "texture": tex, "faces": faces // 3}
            )

        (bone_count,) = struct.unpack_from("<i", blob, cursor[0])
        cursor[0] += 4
        self.bones = []
        for _ in range(bone_count):
            name = _text(blob, cursor, encoding)
            name_en = _text(blob, cursor, encoding)
            x, y, z = struct.unpack_from("<fff", blob, cursor[0])
            cursor[0] += 12
            parent = _index(blob, cursor, bone_size)
            cursor[0] += 4  # layer
            (flags,) = struct.unpack_from("<H", blob, cursor[0])
            cursor[0] += 2
            if flags & 0x0001:
                tail = _index(blob, cursor, bone_size)
                tail_offset = None
            else:
                tail = -1
                tail_offset = struct.unpack_from("<fff", blob, cursor[0])
                cursor[0] += 12
            if flags & 0x0100 or flags & 0x0200:
                _index(blob, cursor, bone_size)
                cursor[0] += 4
            if flags & 0x0400:
                cursor[0] += 12
            if flags & 0x0800:
                cursor[0] += 24
            if flags & 0x2000:
                cursor[0] += 4
            if flags & 0x0020:
                _index(blob, cursor, bone_size)  # IK target
                cursor[0] += 4  # loop count
                cursor[0] += 4  # angle limit
                (link_limit,) = struct.unpack_from("<i", blob, cursor[0])
                cursor[0] += 4
                for _link in range(link_limit):
                    _index(blob, cursor, bone_size)
                    (has_limit,) = struct.unpack_from("<B", blob, cursor[0])
                    cursor[0] += 1
                    if has_limit:
                        cursor[0] += 24
            self.bones.append(
                {
                    "name": name,
                    "name_en": name_en,
                    "pos": (x, y, z),
                    "parent": parent,
                    "flags": flags,
                    "tail": tail,
                    "tail_offset": tail_offset,
                }
            )
        self.version = version
