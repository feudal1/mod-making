"""检查 mod 包里 mdf 引用的贴图是否齐全（RE4R）。

mdf2.32 里的贴图路径是 UTF-16LE 字符串，形如 `_Chainsaw/Character/ch/Dimcirui/body_ALBD.tex`，
对应实际文件 `natives/STM/_Chainsaw/Character/ch/Dimcirui/body_ALBD.tex.143221013`。
少一张被引用的贴图，RE Engine 会在加载场景时卡死（不是崩，是无限读条）——2026-12-14 莉莉包
漏了 `_20` 头纱的 `Nakomi/Alpha_ALBD.tex` 就是这么卡住的。

用法：
    python -m ptools.re4r_mod.check_tex_refs <natives 目录>
    python -m ptools.re4r_mod.check_tex_refs <某个.zip>
"""
from __future__ import annotations

import os
import re
import sys
import zipfile
from pathlib import Path

REF_RE = re.compile(r"[_A-Za-z0-9/.\-]+\.tex")


def _refs_from_mdf(data: bytes) -> set[str]:
    text = data.decode("utf-16-le", "ignore")
    return {m for m in REF_RE.findall(text) if not m.startswith("systems/")}


def check_dir(root: Path) -> list[tuple[str, str]]:
    names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    return _check(sorted(names), lambda n: (root / n).read_bytes())


def check_zip(path: Path) -> list[tuple[str, str]]:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        root = ""
        if names and all(n.startswith("natives/") for n in names):
            root = "natives/"
        return _check(names, z.read, root)


def _check(names, read, root: str = "") -> list[tuple[str, str]]:
    # 统一去掉可选的 `natives/` 前缀再比，否则顶层还放着 README 时根前缀判断会失效
    plain = [n[len("natives/"):] if n.startswith("natives/") else n for n in names]
    missing: list[tuple[str, str]] = []
    for n in names:
        if not n.endswith(".mdf2.32"):
            continue
        for ref in sorted(_refs_from_mdf(read(n))):
            target = "STM/" + ref
            if any(x == target or x.startswith(target + ".") for x in plain):
                continue
            missing.append((n, ref))
    return missing


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    p = Path(sys.argv[1])
    if p.is_dir():
        missing = check_dir(p)
    elif p.is_file() and zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            n = len([x for x in z.namelist() if not x.endswith("/")])
        print(f"检查 {p.name}（{n} 文件）")
        missing = check_zip(p)
    else:
        sys.exit(f"不认识的目标: {p}")

    if not missing:
        print("mdf 引用的贴图全部在包里，没问题")
        return
    for mdf, ref in missing:
        print(f"缺失: {ref}   (被 {mdf} 引用)")
    sys.exit(1)


if __name__ == "__main__":
    main()
