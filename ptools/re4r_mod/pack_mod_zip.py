"""把 mod 的 natives 目录打成 Fluffy Mod Manager 能直接装的 zip。

只做一件事：整个目录树按「只有文件条目、`/` 分隔、无目录条目」写进 zip，
写完回读自检（条目数、无反斜杠、无目录条目、逐文件 SHA-256 与源一致）。

为什么必须这样：PowerShell 的 `Compress-Archive`（Windows PowerShell 5.1）写出的 zip
条目名用 `\\` 分隔，还会额外写 9 个以 `\\` 结尾的目录条目；Fluffy 把这类目录条目当
普通文件去 CopyFile，于是 2026-12 莉莉包出现 9 行 `Error: CopyFile failed with`，
末行 `Installed mod with errors: ... (9 files failed to copy)`（74 个真文件其实都复制成功）。

用法：
    python -m ptools.re4r_mod.pack_mod_zip <源目录> <输出.zip> [--prefix natives]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pack(src: Path, out: Path, prefix: str = "") -> int:
    files = sorted(p for p in src.rglob("*") if p.is_file())
    if not files:
        sys.exit(f"源目录没有文件: {src}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    total = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            rel = p.relative_to(src).as_posix()
            name = f"{prefix.strip('/')}/{rel}" if prefix else rel
            data = p.read_bytes()
            total += len(data)
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
            print(f"  + {name} ({len(data)})")
    print(f"zip {out}  {out.stat().st_size} bytes  ({len(files)} 文件 / {total} 字节原文)")
    return len(files)


def verify(src: Path, out: Path, prefix: str = "") -> None:
    with zipfile.ZipFile(out) as z:
        infos = z.infolist()
        bad_slash = [i.filename for i in infos if "\\" in i.filename]
        dirs = [i.filename for i in infos if i.filename.endswith("/")]
        assert not bad_slash, f"有反斜杠条目: {bad_slash[:3]}"
        assert not dirs, f"有目录条目: {dirs[:3]}"
        assert all(i.filename.startswith(prefix.strip("/") + "/") for i in infos) if prefix else True
        expect = {}
        for p in src.rglob("*"):
            if p.is_file():
                rel = p.relative_to(src).as_posix()
                expect[f"{prefix.strip('/')}/{rel}" if prefix else rel] = sha256_bytes(p.read_bytes())
        got = {i.filename: sha256_bytes(z.read(i.filename)) for i in infos}
        assert set(expect) == set(got), (
            f"条目不一致：缺 {sorted(set(expect) - set(got))[:3]} 多 {sorted(set(got) - set(expect))[:3]}"
        )
        diff = [k for k in expect if expect[k] != got[k]]
        assert not diff, f"内容不一致: {diff[:3]}"
        print(f"自检通过: {len(got)} 条目, 无反斜杠, 无目录条目, 逐文件 SHA-256 一致")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="源目录（通常是 pkg/natives 的上一级或 natives 本身）")
    ap.add_argument("out", help="输出 zip")
    ap.add_argument("--prefix", default="", help="给条目加的顶层前缀，如 natives")
    args = ap.parse_args()
    src = Path(args.src)
    out = Path(args.out)
    if not src.is_dir():
        sys.exit(f"源目录不存在: {src}")
    pack(src, out, args.prefix)
    verify(src, out, args.prefix)
    print(f"zip SHA256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
