"""Prepare textures and a material manifest for the Fallout 4 outfit export."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

from ptools.fo4_mod.bgsm import write_bgsm
from ptools.fo4_mod.pmx import PMX


TEXCONV = Path(r"C:\modemake\fo4_suoming\tools\texconv.exe")
WORK = Path(r"C:\modemake\fo4_suoming")
INSTALL = WORK / "install"


def find_texture(pmx_dir: Path, relative: str) -> Path | None:
    relative = relative.replace("/", "\\").lstrip("\\")
    direct = pmx_dir / relative
    if direct.is_file():
        return direct
    name = Path(relative).name.lower()
    for candidate in pmx_dir.rglob("*"):
        if candidate.is_file() and candidate.name.lower() == name:
            return candidate
    return None


def alpha_mode(path: Path) -> str:
    with Image.open(path) as image:
        if image.mode == "P" and "transparency" in image.info:
            image = image.convert("RGBA")
        if image.mode not in ("RGBA", "LA"):
            return "opaque"
        alpha = image.getchannel("A")
        low, high = alpha.getextrema()
        if low >= 250:
            return "opaque"
        hist = alpha.histogram()
        partial = sum(hist[16:240])
        solid = sum(hist[240:])
        if partial > max(200, int(solid * 0.02)):
            return "blend"
        return "test"


def convert_texture(source: Path, dest_dds: Path, mode: str) -> None:
    dest_dds.parent.mkdir(parents=True, exist_ok=True)
    staging = WORK / "tex_stage"
    staging.mkdir(parents=True, exist_ok=True)
    staged = staging / f"{dest_dds.stem}{source.suffix.lower()}"
    if staged.resolve() != source.resolve():
        shutil.copyfile(source, staged)
    fmt = "BC3_UNORM" if mode != "opaque" else "BC1_UNORM"
    subprocess.run(
        [str(TEXCONV), "-f", fmt, "-pow2", "-y", "-o", str(dest_dds.parent), str(staged)],
        check=True,
    )
    produced = dest_dds.parent / f"{staged.stem}.dds"
    if produced != dest_dds and produced.exists():
        produced.replace(dest_dds)


def prepare(pmx_path: Path) -> Path:
    model = PMX(pmx_path)
    pmx_dir = pmx_path.parent
    tex_dir = INSTALL / "Textures" / "suoming"
    mat_dir = INSTALL / "Materials" / "suoming"
    tex_dir.mkdir(parents=True, exist_ok=True)
    mat_dir.mkdir(parents=True, exist_ok=True)
    cache: dict[tuple[str, str], tuple[str, str]] = {}
    materials = []
    for index, mat in enumerate(model.materials):
        relative = model.textures[mat["texture"]] if mat["texture"] >= 0 else ""
        source = find_texture(pmx_dir, relative) if relative else None
        if source is None:
            mode = "opaque"
            key = ("__white__", mode)
        else:
            mode = alpha_mode(source)
            key = (str(source).lower(), mode)
        if key not in cache:
            stem = f"m{index:02d}"
            dds_name = stem + ".dds"
            bgsm_name = stem + ".bgsm"
            diffuse = f"textures\\suoming\\{dds_name}"
            bgsm = f"materials\\suoming\\{bgsm_name}"
            if source is None:
                white = WORK / "tex_stage" / "white.png"
                white.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (4, 4), (255, 255, 255)).save(white)
                source = white
            convert_texture(source, tex_dir / dds_name, mode)
            write_bgsm(mat_dir / bgsm_name, diffuse, alpha=mode, two_sided=True)
            cache[key] = (bgsm, diffuse)
        bgsm, diffuse = cache[key]
        materials.append(
            {
                "name": mat["name"],
                "bgsm": bgsm,
                "diffuse": diffuse,
                "alpha": mode,
                "source": relative,
            }
        )
        print(f"{index:02d} {mode:6} {mat['name']} -> {diffuse}")
    manifest = INSTALL / "Meshes" / "suoming" / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"materials": materials}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("manifest", manifest)
    return manifest


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
