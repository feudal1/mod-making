"""Pull selected files out of an Iceborne chunkG*.bin.

Walks the file catalog, then decompresses only the subchunks those files
touch. Does not write the rest of the archive.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import struct
import sys

CHUNK = 0x40000
KEYS = [
    bytes.fromhex(h)
    for h in (
        "ac76cb97ec7500133a81038e7a82c80a",
        "6bb5c956e44d00bc305233cfbfaafa25",
        "8f021dccb0f2787206fbdee2390bbb5c",
        "da5c1e531d8359157875bd63bfaafa25",
        "1f6d31c883dd716d7e8f598ce23f1929",
        "4bb0de04e4e0856980ccb2942f9ce9f9",
        "8bce54dc4c11139a7875bd63bfaafa25",
        "ec13345966ce7312440089a2ceddcee9",
        "e4662c709c753a039a2c0f5ae23f1929",
        "a492fc9033949c15a033ac223735cca7",
        "25099c1f911a26e5ce9172f07a82c80a",
        "d1d29d7446d4fdf1a033ac223735cca7",
        "7eb268373b5d361ed6d313e2933c4dcb",
        "a1c7d2ea661895ac7875bd63bfaafa25",
        "82a43b2108797c6a440089a2ceddcee9",
        "41d055b3dd6015167e8f598ce23f1929",
    )
]


def _oodle(dll_path: str):
    dll = ctypes.WinDLL(dll_path)
    fn = dll.OodleLZ_Decompress
    fn.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int64,
        ctypes.c_void_p,
        ctypes.c_int64,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_int64,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int64,
        ctypes.c_int,
    ]
    fn.restype = ctypes.c_int64
    return fn


def _parse_index(f):
    magic = f.read(4)
    if magic != b"CMP\x00":
        raise SystemExit(f"not a chunk: {magic!r}")
    count = struct.unpack("<I", f.read(4))[0]
    entries = []
    for _ in range(count):
        raw = f.read(3)
        high = raw[0] >> 4
        size = int.from_bytes(bytes([high]) + raw[1:] + b"\x00" * 5, "little")
        size = (size >> 4) + (size & 0xF)
        off = int.from_bytes(f.read(5) + b"\x00" * 3, "little")
        entries.append((off, size))
    return entries


class ChunkFile:
    def __init__(self, path, oodle, keyseq):
        self.path = path
        self.f = open(path, "rb")
        self.entries = _parse_index(self.f)
        self.oodle = oodle
        self.keyseq = keyseq
        self.cache = {}

    def close(self):
        self.f.close()

    def subchunk(self, index: int) -> bytes:
        hit = self.cache.get(index)
        if hit is not None:
            return hit
        if index < 0 or index >= len(self.entries):
            return b""
        off, size = self.entries[index]
        self.f.seek(off)
        if size:
            comp = self.f.read(size)
            out = ctypes.create_string_buffer(CHUNK)
            n = self.oodle(comp, len(comp), out, CHUNK, 0, 0, 0, None, 0, None, None, None, 0, 3)
            if n <= 0:
                raise RuntimeError(f"oodle failed on subchunk {index}")
            raw = out.raw[:n]
            if n < CHUNK:
                raw = raw + b"\x00" * (CHUNK - n)
        else:
            raw = self.f.read(CHUNK)
        key = KEYS[self.keyseq[index + 8]]
        dec = bytes(b ^ key[i % 16] for i, b in enumerate(raw))
        if len(self.cache) > 24:
            self.cache.clear()
        self.cache[index] = dec
        return dec

    def read_at(self, abs_off: int, length: int) -> bytes:
        if length <= 0:
            return b""
        parts = []
        left = length
        pos = abs_off
        while left:
            idx = pos // CHUNK
            inner = pos % CHUNK
            block = self.subchunk(idx)
            take = min(left, CHUNK - inner)
            parts.append(block[inner : inner + take])
            pos += take
            left -= take
        return b"".join(parts)


class Catalog:
    def __init__(self, chunk: ChunkFile):
        self.chunk = chunk
        self.index = 0
        self.buf = chunk.subchunk(0)
        self.pos = 0

    def _pull(self, n: int) -> bytes:
        out = bytearray()
        while n:
            if self.pos >= CHUNK:
                self.index += 1
                self.buf = self.chunk.subchunk(self.index)
                self.pos = 0
            take = min(n, CHUNK - self.pos)
            out += self.buf[self.pos : self.pos + take]
            self.pos += take
            n -= take
        return bytes(out)

    def _name(self, n: int) -> str:
        raw = self._pull(n)
        return raw.split(b"\x00", 1)[0].decode("ascii", "replace")

    def _u32(self) -> int:
        return struct.unpack("<I", self._pull(4))[0]

    def _u64(self) -> int:
        return struct.unpack("<Q", self._pull(8))[0]

    def walk(self, needle: str):
        self.pos = 0x0C
        parents = self._u32()
        children_hint = self._u32()
        print(f"catalog parents={parents} children_hint={children_hint}", flush=True)
        self.pos = 0x100
        needle_l = needle.lower()
        hits = []
        seen = 0
        for i in range(parents):
            self._name(0x3C)
            self._u64()
            self._u64()
            self._u32()
            count = self._u32()
            for _ in range(count):
                origin_index, origin_pos = self.index, self.pos
                name = self._name(0xA0)
                size = self._u64()
                offset = self._u64()
                entry_type = self._u32()
                self._u32()
                if entry_type == 0x02:
                    self.index, self.pos = origin_index, origin_pos
                    self.buf = self.chunk.subchunk(self.index)
                    name = self._name(0x50)
                    self._pull(0x68)
                seen += 1
                if needle_l in name.lower():
                    hits.append((name, size, offset, entry_type))
            if i % 200 == 0:
                print(f"  parent {i}/{parents} files {seen} hits {len(hits)} chunk {self.index}", flush=True)
        print(f"catalog done files={seen} hits={len(hits)}", flush=True)
        return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--needle", default="pl001_0000")
    ap.add_argument("--dll", required=True)
    ap.add_argument("--keyseq", required=True)
    args = ap.parse_args()
    keyseq = open(args.keyseq, "rb").read()
    oodle = _oodle(args.dll)
    cf = ChunkFile(args.chunk, oodle, keyseq)
    try:
        hits = Catalog(cf).walk(args.needle)
        os.makedirs(args.out, exist_ok=True)
        for name, size, offset, entry_type in hits:
            rel = name.replace("/", "\\").lstrip("\\")
            dest = os.path.join(args.out, *rel.split("\\"))
            print(f"extract {rel} size={size} off={offset} type={entry_type}", flush=True)
            if entry_type not in (0, 2) or size > 200_000_000:
                print("  skip", flush=True)
                continue
            data = cf.read_at(offset, size)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "wb").write(data)
    finally:
        cf.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
