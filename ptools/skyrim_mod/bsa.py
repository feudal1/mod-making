"""Read Skyrim Special Edition BSA archives far enough to pull named files out."""
from __future__ import annotations

import struct
from pathlib import Path

import lz4.frame


class BSAFile:
    def __init__(self, name: str, offset: int, size: int, compressed: bool):
        self.name = name.replace("/", "\\")
        self.offset = offset
        self.size = size
        self.compressed = compressed


class BSAArchive:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._fh = self.path.open("rb")
        magic, version, _header, flags, folders, files, name_len, file_names_len, _file_flags = struct.unpack(
            "<4sIIIIIIII", self._fh.read(36)
        )
        if magic != b"BSA\x00" or version != 105:
            raise ValueError(f"not an SSE BSA: {self.path}")
        self._default_compressed = bool(flags & 0x4)
        self._file_names_len = file_names_len
        folder_records = [struct.unpack("<QIIQ", self._fh.read(24)) for _ in range(folders)]
        entries: list[tuple[str, int, int, bool]] = []
        for _hash, count, _pad, offset in folder_records:
            self._fh.seek(offset - file_names_len)
            length = self._fh.read(1)[0]
            folder = self._fh.read(length).split(b"\x00", 1)[0].decode("latin1")
            for _ in range(count):
                _file_hash, size, file_offset = struct.unpack("<QII", self._fh.read(16))
                compressed = self._default_compressed
                if size & 0x40000000:
                    compressed = not compressed
                    size &= 0x3FFFFFFF
                entries.append((folder, file_offset, size, compressed))
        name_pos = 36 + folders * 24 + name_len + folders + files * 16
        self._fh.seek(name_pos)
        names = self._fh.read(file_names_len).split(b"\x00")
        if len(names) < len(entries):
            raise ValueError(f"name count {len(names)} < files {len(entries)}")
        self.files = []
        for (folder, offset, size, compressed), raw_name in zip(entries, names):
            name = raw_name.decode("latin1")
            full = f"{folder}\\{name}" if folder else name
            self.files.append(BSAFile(full, offset, size, compressed))

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> "BSAArchive":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def extract(self, item: BSAFile) -> bytes:
        self._fh.seek(item.offset)
        blob = self._fh.read(item.size)
        if not item.compressed:
            return blob
        return lz4.frame.decompress(blob[4:])
