"""Build a Left 4 Dead 2 addon that replaces Rochelle with the Endfield Si PMX."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from ptools.fo4_mod.pmx import PMX
from ptools.l4d2_mod.smd import bone_matrices
from ptools.l4d2_mod.vpk import VPKArchive, install_loose_materials, write_vpk
from ptools.l4d2_mod.vtf import alpha_mode, write_vtf


GAME = Path(r"G:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2")
STUDIOMDL = Path(r"G:\SteamLibrary\steamapps\common\Left 4 Dead 2\bin\studiomdl.exe")
BLENDER = Path(r"D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe")
TEXCONV = Path(r"C:\modemake\fo4_suoming\tools\texconv.exe")
PMX_PATH = Path(r"E:\mod_make\【明日方舟：终末地】祀_by_茶叶味香皂_ea803c2429de15a49d2b457b9cea9738\祀.pmx")
WORK = Path(r"C:\modemake\l4d2_si")
MAT = "si"
EXPORT = Path(__file__).with_name("export_body.py")


def scrub_face_blush(source: Path, dest: Path) -> Path:
    """Remove baked cheek rouge from Si's face atlas."""
    from PIL import Image, ImageFilter

    image = Image.open(source).convert("RGBA")
    pixels = image.load()
    width, height = image.size
    # Sample forehead skin as the neutral target.
    sx, sy = int(width * 0.5), int(height * 0.22)
    skin_r, skin_g, skin_b, _ = pixels[sx, sy]
    for y in range(int(height * 0.18), int(height * 0.58)):
        for x in range(int(width * 0.12), int(width * 0.88)):
            r, g, b, a = pixels[x, y]
            if a < 8 or r + g + b < 120:
                continue
            # White eye blanks stay; only knock pink/red cheek shading.
            if r > 245 and g > 245 and b > 245:
                continue
            redness = r - (g + b) * 0.5
            if redness < 8:
                continue
            blend = min(1.0, redness / 18.0)
            pixels[x, y] = (
                int(r * (1 - blend) + skin_r * blend),
                int(g * (1 - blend) + skin_g * blend),
                int(b * (1 - blend) + skin_b * blend),
                a,
            )
    image = image.filter(ImageFilter.SMOOTH)
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest)
    return dest


def find_texture(pmx_dir: Path, relative: str) -> Path | None:
    relative = relative.replace("/", "\\").lstrip("\\")
    name = Path(relative).name.lower()
    direct = pmx_dir / relative
    if direct.is_file():
        return direct
    matches = sorted(p for p in pmx_dir.rglob("*") if p.is_file() and p.name.lower() == name)
    if len(matches) > 1:
        raise ValueError(f"ambiguous texture {relative}: {matches}")
    return matches[0] if matches else None


def prepare(pmx_path: Path) -> Path:
    model = PMX(pmx_path)
    tex_dir = WORK / "install" / "materials" / "models" / "survivors" / MAT
    if tex_dir.exists():
        shutil.rmtree(tex_dir)
    tex_dir.mkdir(parents=True, exist_ok=True)
    cache: dict[tuple[str, str], str] = {}
    materials = []
    skip_names = {"表情", "口内", "目影", "发影", "睫眉", "目白"}
    for index, mat in enumerate(model.materials):
        if mat["name"] in skip_names:
            materials.append({"name": mat["name"], "smd": "skip", "alpha": "skip"})
            continue
        relative = model.textures[mat["texture"]] if mat["texture"] >= 0 else ""
        source = find_texture(pmx_path.parent, relative) if relative else None
        if relative and source is None:
            raise FileNotFoundError(f"missing texture for {mat['name']}: {relative}")
        mode = alpha_mode(source) if source else "opaque"
        # Shadow shells sometimes cite a normal map as their only texture.
        # Drawing that as color paints a blue patch. Hide them.
        if source is not None and source.stem.endswith("_N"):
            source = WORK / "tex_stage" / "clear.png"
            source.parent.mkdir(parents=True, exist_ok=True)
            if not source.is_file():
                from PIL import Image

                Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(source)
            mode = "test"
        # Source marks the whole model translucent once any material is
        # $translucent, which hollows the body. Keep Si opaque; only iris may
        # use alphatest for the pupil cutout.
        if mode == "blend":
            mode = "test" if "目" in mat["name"] or "iris" in mat["name"].lower() else "opaque"
        if mat["name"] in {"体", "发", "Cloth1", "Cloth2", "Cloth1Alpha", "面"}:
            mode = "opaque"
        if mat["name"] == "面" and source is not None:
            scrubbed = WORK / "tex_stage" / "face_noblush.png"
            source = scrub_face_blush(source, scrubbed)
            mode = "opaque"
        key = (str(source).lower() if source else "__white__", mode)
        if key not in cache:
            stem = f"m{len(cache):02d}"
            if source is None:
                from PIL import Image

                source = WORK / "tex_stage" / "white.png"
                source.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (4, 4), (255, 255, 255)).save(source)
                mode = "opaque"
            fmt = "BC1_UNORM" if mode == "opaque" else "BC3_UNORM"
            try:
                write_vtf(TEXCONV, source, tex_dir / f"{stem}.vtf", fmt)
            except subprocess.CalledProcessError as exc:
                print(exc.stderr)
                raise
            vmt = [
                "VertexLitGeneric",
                "{",
                f'\t$basetexture "models/survivors/{MAT}/{stem}"',
                "\t$model 1",
                "\t$nocull 1",
                "\t$halflambert 1",
            ]
            if mode == "blend":
                vmt.append("\t$translucent 1")
            elif mode == "test":
                vmt.append("\t$alphatest 1")
                vmt.append("\t$allowalphatocoverage 1")
            vmt.append("}")
            (tex_dir / f"{stem}.vmt").write_text("\n".join(vmt) + "\n", encoding="utf-8")
            cache[key] = stem
            print(f"{stem} {mode:6} {source.name}")
        materials.append({"name": mat["name"], "smd": cache[key], "alpha": mode, "source": str(source) if source else None})
    manifest = WORK / "manifest.json"
    manifest.write_text(json.dumps({"materials": materials, "body_binding": "source_proportions"}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("materials", len(materials), "unique", len(cache))
    return manifest


def write_bones() -> Path:
    body = bone_matrices(WORK / "decompile" / "producer_model_merged_patch.smd")
    arms = bone_matrices(WORK / "decompile_arms" / "v_arms_producer_new.smd")
    head_z = body["ValveBiped.Bip01_Head1"]["head"][2]
    if not 50 < head_z < 70:
        raise RuntimeError(f"body head height looks wrong: {head_z}")
    path = WORK / "bones.json"
    path.write_text(json.dumps({"body": body, "arms": arms}), encoding="utf-8")
    print("head", round(head_z, 2), "bones", len(body), len(arms))
    return path


def export_mesh(manifest: Path, bones: Path) -> None:
    cmd = [
        str(BLENDER),
        "--background",
        "--python",
        str(EXPORT),
        "--",
        str(manifest),
        str(bones),
        str(PMX_PATH),
        str(WORK / "decompile" / "producer_model_merged_patch.smd"),
        str(WORK / "decompile" / "si.smd"),
        str(WORK / "decompile_arms" / "v_arms_producer_new.smd"),
        str(WORK / "decompile_arms" / "si_arms.smd"),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = WORK / "blender_log.txt"
    log.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    export_log = WORK / "decompile" / "export_log.txt"
    log_text = export_log.read_text(encoding="utf-8") if export_log.exists() else ""
    print(log_text)
    failed = proc.returncode != 0 or "Traceback" in log_text or "Traceback" in (proc.stdout or "")
    if failed or not (WORK / "decompile" / "si.smd").exists():
        tail = (proc.stdout + proc.stderr)[-2000:]
        raise RuntimeError(f"blender export failed\n{tail}")


def _skip_block(lines: list[str], index: int) -> int:
    depth = lines[index].count("{") - lines[index].count("}")
    started = "{" in lines[index]
    index += 1
    if not started:
        if index < len(lines) and "{" in lines[index]:
            depth += lines[index].count("{") - lines[index].count("}")
            started = True
            index += 1
        else:
            return index
    while started and depth > 0 and index < len(lines):
        depth += lines[index].count("{") - lines[index].count("}")
        index += 1
    return index


def excise(lines: list[str], prefixes: tuple[str, ...]) -> list[str]:
    kept = []
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if any(stripped.startswith(prefix) for prefix in prefixes):
            index = _skip_block(lines, index)
            continue
        kept.append(lines[index])
        index += 1
    return kept


def insert_materials(lines: list[str]) -> list[str]:
    out = []
    inserted = False
    for line in lines:
        if not inserted and line.strip().startswith("$cdmaterials"):
            out.append(f'$cdmaterials "models\\survivors\\{MAT}\\"')
            inserted = True
        out.append(line)
    return out


def patch_body_qc() -> Path:
    from ptools.l4d2_mod.proportions import patch_proportion_qc
    source = (WORK / "decompile" / "survivor_producer.qc").read_text(encoding="utf-8", errors="replace").splitlines()
    lines = excise(source, ('$model ', "$lod ", "$texturegroup ", "$forcephonemecrossfade"))
    patched = []
    for line in lines:
        patched.append(line)
        if line.strip().startswith("$modelname"):
            patched.append('$body "producer" "si.smd"')
            patched.append("$mostlyopaque")
    patched = insert_materials(patched)
    patched = patch_proportion_qc(patched, WORK / "decompile")
    dest = WORK / "decompile" / "si.qc"
    dest.write_text("\n".join(patched) + "\n", encoding="utf-8")
    return dest


def patch_arms_qc() -> Path:
    text = (WORK / "decompile_arms" / "v_arms_producer_new.qc").read_text(encoding="utf-8", errors="replace")
    text = text.replace('studio "v_arms_producer_new.smd"', 'studio "si_arms.smd"')
    lines = excise(text.splitlines(), ("$texturegroup ",))
    lines = insert_materials(lines)
    dest = WORK / "decompile_arms" / "si_arms.qc"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest


def compile_qc(qc: Path) -> str:
    proc = subprocess.run(
        [str(STUDIOMDL), "-game", str(GAME), "-nop4", str(qc)],
        cwd=str(STUDIOMDL.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    log = proc.stdout + "\n" + proc.stderr
    qc.with_suffix(".compile.txt").write_text(log, encoding="utf-8")
    print(log[-2500:])
    if proc.returncode != 0 or "ERROR:" in log:
        raise RuntimeError(f"studiomdl failed for {qc.name}")
    return log


def gather(relative: str) -> list[tuple[str, Path]]:
    path = GAME / relative
    found = []
    for item in path.parent.iterdir():
        if not item.is_file() or not item.name.startswith(path.name + "."):
            continue
        rest = item.name[len(path.name) :]
        if rest == ".mdl" or rest in {".vvd", ".phy", ".ani"} or rest.endswith(".vtx"):
            arc = (Path(relative).parent / item.name).as_posix()
            found.append((arc, item))
    if not any(name.endswith(".mdl") for name, _item in found):
        raise RuntimeError(f"missing compiled model {relative}")
    return found


def stage_includes() -> list[Path]:
    wanted = {
        "models/survivors/anim_producer.mdl",
        "models/survivors/anim_producer.ani",
        "models/survivors/gestures_producer.mdl",
        "models/survivors/gestures_producer.ani",
    }
    arch = VPKArchive(GAME.parent / "update" / "pak01_dir.vpk")
    by_name = {item.name.lower(): item for item in arch.files}
    created = []
    for name in wanted:
        dest = GAME / name
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(arch.extract(by_name[name]))
        created.append(dest)
        print("staged", dest.name)
    return created


def install(models: list[tuple[str, Path]]) -> Path:
    files: dict[str, bytes] = {}
    info = """\"AddonInfo\"
{
\taddonSteamAppID 550
\taddontitle \"Si\"
\taddonversion 1
\taddonauthor \"mod-making\"
\taddonDescription \"Replace Rochelle with Endfield Si\"
}
"""
    files["addoninfo.txt"] = info.encode("ascii")
    for relative, path in models:
        files[relative.replace("\\", "/")] = path.read_bytes()
    mat_root = WORK / "install" / "materials" / "models" / "survivors" / MAT
    for item in mat_root.iterdir():
        if item.suffix.lower() in {".vtf", ".vmt"}:
            files[f"materials/models/survivors/{MAT}/{item.name}"] = item.read_bytes()
    addon = GAME / "addons" / "si_rochelle.vpk"
    print("loose materials", install_loose_materials(GAME, files))
    write_vpk(addon, files)
    listed = VPKArchive(addon)
    print("vpk", addon, "files", len(listed.files), "bytes", addon.stat().st_size)
    addonlist = GAME / "addons" / "addonlist.txt"
    if addonlist.exists():
        current = addonlist.read_text(encoding="utf-8", errors="replace")
    else:
        current = '"AddonList"\n{\n}\n'
    for older in ("suoming_rochelle.vpk", "cat_producer.vpk"):
        current = current.replace(f'"{older}"\t\t"1"', f'"{older}"\t\t"0"')
        current = current.replace(f'"{older}" "1"', f'"{older}" "0"')
    if "si_rochelle.vpk" not in current:
        current = current.rstrip()
        if current.endswith("}"):
            current = current[:-1] + '\t"si_rochelle.vpk"\t\t"1"\n}\n'
    addonlist.write_text(current, encoding="utf-8")
    for _relative, path in models:
        path.unlink(missing_ok=True)
    return addon


def main() -> None:
    manifest = prepare(PMX_PATH)
    bones = write_bones()
    export_mesh(manifest, bones)
    staged = stage_includes()
    try:
        compile_qc(patch_body_qc())
        compile_qc(patch_arms_qc())
        from ptools.l4d2_mod.proportions import validate_compiled_bind

        print(validate_compiled_bind(GAME / "models/survivors/survivor_producer.mdl", WORK / "decompile"))
        models = gather("models/survivors/survivor_producer") + gather("models/weapons/arms/v_arms_producer_new")
        install(models)
    finally:
        for path in staged:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc)
        sys.exit(1)
