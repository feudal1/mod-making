"""Read and write Valve VPK v1/v2 archives far enough to pull and pack named files."""
from __future__ import annotations

import struct
from pathlib import Path


_SIG = 0x55AA1234
_DIR_ARCHIVE = 0x7FFF


class VPKFile:
    def __init__(self, name: str, archive_index: int, offset: int, length: int, preload: bytes):
        self.name = name.replace("\\", "/")
        self.archive_index = archive_index
        self.offset = offset
        self.length = length
        self.preload = preload


class VPKArchive:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        blob = self.path.read_bytes()
        signature, version, tree_size = struct.unpack_from("<III", blob, 0)
        if signature != _SIG:
            raise ValueError(f"not a VPK: {self.path}")
        if version == 1:
            header_size = 12
        elif version == 2:
            header_size = 28
        else:
            raise ValueError(f"unsupported VPK version {version}: {self.path}")
        self.version = version
        tree = blob[header_size : header_size + tree_size]
        self._data_start = header_size + tree_size
        self._blob = blob
        self.files: list[VPKFile] = []
        cursor = 0

        def cstr() -> str:
            nonlocal cursor
            end = tree.index(b"\x00", cursor)
            text = tree[cursor:end].decode("utf-8", "replace")
            cursor = end + 1
            return text

        while True:
            ext = cstr()
            if not ext:
                break
            while True:
                folder = cstr()
                if not folder:
                    break
                while True:
                    filename = cstr()
                    if not filename:
                        break
                    _crc, preload_bytes, archive_index, offset, length, term = struct.unpack_from(
                        "<IHHIIH", tree, cursor
                    )
                    cursor += 18
                    if term != 0xFFFF:
                        raise ValueError(f"bad VPK terminator in {self.path} at {filename}")
                    preload = tree[cursor : cursor + preload_bytes]
                    cursor += preload_bytes
                    parts = [part for part in (folder, f"{filename}.{ext}") if part and part != " "]
                    self.files.append(VPKFile("/".join(parts), archive_index, offset, length, preload))

    def extract(self, item: VPKFile) -> bytes:
        if item.archive_index == _DIR_ARCHIVE:
            start = self._data_start + item.offset
            payload = self._blob[start : start + item.length]
        else:
            archive = self.path.with_name(f"{self.path.name[:-8]}_{item.archive_index:03d}.vpk")
            # pak01_dir.vpk -> pak01_000.vpk; name[:-8] strips "_dir.vpk" only if the suffix matches.
            archive = self.path.parent / self.path.name.replace("_dir.vpk", f"_{item.archive_index:03d}.vpk")
            with archive.open("rb") as handle:
                handle.seek(item.offset)
                payload = handle.read(item.length)
        if len(payload) != item.length:
            raise ValueError(f"short read for {item.name}")
        return item.preload + payload


def install_loose_materials(game: str | Path, files: dict[str, bytes]) -> int:
    """Install VTF/VMT files as loose materials for this build pipeline.

    Keys may include the materials/ prefix or be relative to that folder.
    This installation choice does not imply that VPK materials are unsupported.
    """
    root = Path(game)
    written = 0
    for name, data in files.items():
        rel = name.replace("\\", "/").lstrip("/")
        low = rel.lower()
        if not low.endswith((".vtf", ".vmt")):
            continue
        if not low.startswith("materials/"):
            rel = "materials/" + rel
        dest = root / Path(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        written += 1
    return written


def write_vpk(path: str | Path, files: dict[str, bytes]) -> None:
    """Write a single-file VPK v1. Keys are slash-separated paths."""
    path = Path(path)
    tree = bytearray()
    payload = bytearray()
    grouped: dict[str, dict[str, list[tuple[str, bytes]]]] = {}
    for name, data in files.items():
        name = name.replace("\\", "/").lstrip("/")
        folder, _, filename = name.rpartition("/")
        stem, dot, ext = filename.rpartition(".")
        if not dot:
            stem, ext = filename, " "
        grouped.setdefault(ext, {}).setdefault(folder or " ", []).append((stem, data))
    for ext in sorted(grouped):
        tree += ext.encode("utf-8") + b"\x00"
        for folder in sorted(grouped[ext]):
            tree += folder.encode("utf-8") + b"\x00"
            for stem, data in sorted(grouped[ext][folder]):
                tree += stem.encode("utf-8") + b"\x00"
                tree += struct.pack("<IHHIIH", 0, 0, _DIR_ARCHIVE, len(payload), len(data), 0xFFFF)
                payload += data
            tree += b"\x00"
        tree += b"\x00"
    tree += b"\x00"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", _SIG, 1, len(tree)) + tree + payload)
