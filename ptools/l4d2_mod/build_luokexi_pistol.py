"""Replace the default pistol mesh with Luokexi's weapon.

The long axis lies along the barrel, tip toward the muzzle, so aim and the
muzzle flash stay on the weapon. It is weighted to ValveBiped.weapon_bone.
"""
from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

from ptools.l4d2_mod.build_si_producer import GAME, STUDIOMDL, TEXCONV
from ptools.l4d2_mod.smd import bone_matrices
from ptools.l4d2_mod.vpk import VPKArchive, install_loose_materials, write_vpk
from ptools.l4d2_mod.vtf import write_vtf


PMX = Path(r"E:\edge下载\洛克茜_by_杏子酱Kyouko_48c1a49c09195cbd39b3c872ad2c96bb\武器.pmx")
WEAPON_TEX = PMX.parent / "tex" / "武器.png"
WORK = Path(r"C:\modemake\l4d2_luokexi\pistol")
DECOMPILER = Path(r"C:\modemake\l4d2_suoming\tools\CrowbarDecompiler\CrowbarDecompiler(1.1).exe")
UPDATE_VPK = GAME.parent / "update" / "pak01_dir.vpk"
BASE_VPK = GAME.parent / "left4dead2" / "pak01_dir.vpk"
ADDON = GAME / "addons" / "luokexi_rochelle.vpk"
LENGTH = 20.0
# Slide the weapon off the grip so it sits beside the hand.
SIDE = -5.0

JOBS = (
    {
        "mdl": "models/v_models/v_pistola.mdl",
        "modelname": r"v_models\v_pistola.mdl",
        "pack": "models/v_models/v_pistola",
        "work": WORK / "decompile_v",
        "vpk": UPDATE_VPK,
    },
    {
        "mdl": "models/w_models/weapons/w_pistol_a.mdl",
        "modelname": r"w_models\weapons\w_pistol_a.mdl",
        "pack": "models/w_models/weapons/w_pistol_a",
        "work": WORK / "decompile_w",
        "vpk": UPDATE_VPK,
    },
    {
        "mdl": "models/w_models/weapons/w_pistol_b.mdl",
        "modelname": r"w_models\weapons\w_pistol_b.mdl",
        "pack": "models/w_models/weapons/w_pistol_b",
        "work": WORK / "decompile_wb",
        "vpk": UPDATE_VPK,
    },
)


def _text(blob: bytes, cursor: list[int], encoding: str) -> str:
    (length,) = struct.unpack_from("<i", blob, cursor[0])
    cursor[0] += 4
    raw = blob[cursor[0] : cursor[0] + length]
    cursor[0] += length
    return raw.decode(encoding, "replace")


def _index(blob: bytes, cursor: list[int], size: int) -> int:
    fmt = {1: "<b", 2: "<h", 4: "<i"}[size]
    value = struct.unpack_from(fmt, blob, cursor[0])[0]
    cursor[0] += size
    return value


def load_weapon(path: Path):
    blob = path.read_bytes()
    cursor = [4]
    struct.unpack_from("<f", blob, cursor[0])
    cursor[0] += 4
    (count,) = struct.unpack_from("<B", blob, cursor[0])
    cursor[0] += 1
    globals_ = list(blob[cursor[0] : cursor[0] + count])
    cursor[0] += count
    encoding = "utf-16-le" if globals_[0] == 0 else "utf-8"
    extra, vertex_size, _texture_size, _material_size, bone_size = globals_[1:6]
    for _ in range(4):
        _text(blob, cursor, encoding)
    (vertex_count,) = struct.unpack_from("<i", blob, cursor[0])
    cursor[0] += 4
    verts = []
    for _ in range(vertex_count):
        pos = struct.unpack_from("<fff", blob, cursor[0])
        normal = struct.unpack_from("<fff", blob, cursor[0] + 12)
        uv = struct.unpack_from("<ff", blob, cursor[0] + 24)
        cursor[0] += 32 + 16 * extra
        (deform,) = struct.unpack_from("<B", blob, cursor[0])
        cursor[0] += 1
        if deform == 0:
            _index(blob, cursor, bone_size)
        elif deform == 1:
            _index(blob, cursor, bone_size)
            _index(blob, cursor, bone_size)
            cursor[0] += 4
        elif deform in (2, 4):
            for _bone in range(4):
                _index(blob, cursor, bone_size)
            cursor[0] += 16
        elif deform == 3:
            _index(blob, cursor, bone_size)
            _index(blob, cursor, bone_size)
            cursor[0] += 40
        else:
            raise ValueError(f"unknown deform {deform}")
        cursor[0] += 4
        verts.append((pos, normal, uv))
    (index_count,) = struct.unpack_from("<i", blob, cursor[0])
    cursor[0] += 4
    faces = []
    for _ in range(index_count // 3):
        faces.append(tuple(_index(blob, cursor, vertex_size) for _ in range(3)))
    return verts, faces


def extract_model(archive: VPKArchive, relative: str, dest_root: Path) -> Path:
    by_name = {item.name.lower(): item for item in archive.files}
    stem = relative[:-4].lower()
    written = None
    for item in archive.files:
        name = item.name.lower()
        if name != stem + ".mdl" and not name.startswith(stem + "."):
            continue
        if "dual" in name:
            continue
        dest = dest_root / item.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive.extract(item))
        if name.endswith(".mdl"):
            written = dest
    if written is None:
        raise FileNotFoundError(relative)
    return written


def decompile(mdl: Path, out: Path) -> None:
    if any(out.glob("*.qc")):
        print("reuse", out)
        return
    out.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([str(DECOMPILER), str(mdl), str(out)], capture_output=True, text=True)
    print(proc.stdout)
    if proc.returncode != 0 or not any(out.glob("*.qc")):
        raise RuntimeError(proc.stderr or proc.stdout or f"decompile failed {mdl}")


def reference_smd(folder: Path) -> Path:
    candidates = [
        path
        for path in folder.glob("*.smd")
        if "physics" not in path.name.lower() and path.name != "luokexi_float.smd"
    ]
    if not candidates:
        raise FileNotFoundError(f"no reference smd in {folder}")
    return max(candidates, key=lambda path: path.stat().st_size)


def skeleton_prefix(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for index, line in enumerate(lines):
        if line.strip() == "triangles":
            return lines[:index]
    raise ValueError(f"no triangles in {path}")


def node_index(prefix: list[str], name: str) -> int:
    for line in prefix:
        stripped = line.strip()
        if stripped.startswith("0 ") or stripped[:1].isdigit():
            if f'"{name}"' in stripped:
                return int(stripped.split()[0])
    raise KeyError(name)


def gun_local_bounds(path: Path, matrix: list[list[float]]) -> tuple[list[float], list[float]]:
    text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    mode = None
    lows = [1e9, 1e9, 1e9]
    highs = [-1e9, -1e9, -1e9]
    count = 0
    for line in text:
        stripped = line.strip()
        if stripped == "triangles":
            mode = "tri"
            continue
        if stripped == "end":
            mode = None
            continue
        if mode != "tri":
            continue
        parts = stripped.split()
        if not parts or not parts[0].lstrip("-").isdigit():
            continue
        point = tuple(map(float, parts[1:4]))
        local = to_local(matrix, point)
        for axis, value in enumerate(local):
            lows[axis] = min(lows[axis], value)
            highs[axis] = max(highs[axis], value)
        count += 1
    if count == 0:
        raise RuntimeError(f"no gun vertices in {path}")
    return lows, highs


def to_local(matrix: list[list[float]], point: tuple[float, float, float]) -> tuple[float, float, float]:
    delta = (point[0] - matrix[0][3], point[1] - matrix[1][3], point[2] - matrix[2][3])
    return tuple(
        matrix[0][axis] * delta[0] + matrix[1][axis] * delta[1] + matrix[2][axis] * delta[2]
        for axis in range(3)
    )


def to_world(matrix: list[list[float]], point: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(
        matrix[row][0] * point[0] + matrix[row][1] * point[1] + matrix[row][2] * point[2] + matrix[row][3]
        for row in range(3)
    )


def rotate(matrix: list[list[float]], normal: tuple[float, float, float]) -> tuple[float, float, float]:
    rotated = tuple(
        matrix[row][0] * normal[0] + matrix[row][1] * normal[1] + matrix[row][2] * normal[2]
        for row in range(3)
    )
    length = sum(value * value for value in rotated) ** 0.5 or 1.0
    return tuple(value / length for value in rotated)


def write_float_smd(folder: Path, ref: Path, verts, faces) -> Path:
    prefix = skeleton_prefix(ref)
    bone = node_index(prefix, "ValveBiped.weapon_bone")
    matrices = bone_matrices(ref)
    matrix = matrices["ValveBiped.weapon_bone"]["m"]
    lows, highs = gun_local_bounds(ref, matrix)
    xs = [item[0][0] for item in verts]
    ys = [item[0][1] for item in verts]
    zs = [item[0][2] for item in verts]
    center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    scale = LENGTH / (max(ys) - min(ys))
    shift = (
        (lows[0] + highs[0]) / 2 + SIDE,
        (lows[1] + highs[1]) / 2,
        (lows[2] + highs[2]) / 2,
    )
    placed = []
    for pos, normal, uv in verts:
        local = (
            (pos[2] - center[2]) * scale,
            (pos[0] - center[0]) * scale,
            (pos[1] - center[1]) * scale,
        )
        local = (local[0] + shift[0], local[1] + shift[1], local[2] + shift[2])
        local_normal = (normal[2], normal[0], normal[1])
        placed.append((to_world(matrix, local), rotate(matrix, local_normal), (uv[0], 1.0 - uv[1])))
    lines = list(prefix)
    lines.append("triangles")

    def vert_line(index: int) -> str:
        pos, normal, uv = placed[index]
        return (
            f"  {bone} {pos[0]:.6f} {pos[1]:.6f} {pos[2]:.6f} "
            f"{normal[0]:.6f} {normal[1]:.6f} {normal[2]:.6f} {uv[0]:.6f} {uv[1]:.6f} "
            f"1 {bone} 1.000000"
        )

    kept = 0
    for tri in faces:
        a, b, c = (placed[index][0] for index in tri)
        ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        cross = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        average = tuple(sum(placed[index][1][axis] for index in tri) / 3 for axis in range(3))
        order = tri if sum(cross[axis] * average[axis] for axis in range(3)) >= 0 else (tri[0], tri[2], tri[1])
        lines.append("luokexi_wpn")
        lines.extend(vert_line(index) for index in order)
        kept += 1
    lines.append("end")
    dest = folder / "luokexi_float.smd"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        folder.name,
        "gun",
        [round(value, 2) for value in lows],
        [round(value, 2) for value in highs],
        "along barrel",
        round(LENGTH, 1),
        "tris",
        kept,
    )
    return dest


def patch_qc(source: Path, modelname: str) -> Path:
    lines = source.read_text(encoding="utf-8", errors="replace").splitlines()
    out = []
    index = 0
    materials = False
    body = False
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped.startswith("$modelname"):
            out.append(f'$modelname "{modelname}"')
            index += 1
            continue
        if stripped.startswith("$texturegroup"):
            depth = 0
            started = False
            while index < len(lines):
                depth += lines[index].count("{") - lines[index].count("}")
                started = started or "{" in lines[index]
                index += 1
                if started and depth <= 0:
                    break
            continue
        if stripped.startswith("$cdmaterials") and not materials:
            out.append(r'$cdmaterials "models\weapons\luokexi\"')
            materials = True
            while index < len(lines) and lines[index].strip().startswith("$cdmaterials"):
                index += 1
            continue
        if stripped.startswith("$bodygroup") and not body:
            depth = 0
            started = False
            while index < len(lines):
                line = lines[index]
                if ".smd" in line and "studio" in line:
                    line = '\tstudio "luokexi_float.smd"'
                out.append(line)
                depth += lines[index].count("{") - lines[index].count("}")
                started = started or "{" in lines[index]
                index += 1
                if started and depth <= 0:
                    break
            body = True
            continue
        out.append(lines[index])
        index += 1
    if not body:
        raise RuntimeError(f"no bodygroup in {source}")
    dest = source.with_name("luokexi_pistol.qc")
    dest.write_text("\n".join(out) + "\n", encoding="utf-8")
    return dest


def compile_qc(qc: Path) -> None:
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
    print(log[-1500:])
    if proc.returncode != 0 or "ERROR:" in log or 'Completed "' not in log:
        raise RuntimeError(f"studiomdl failed for {qc}")


def prepare_materials() -> dict[str, bytes]:
    mat_dir = GAME / "materials" / "models" / "weapons" / "luokexi"
    if (mat_dir / "_dds").exists():
        import shutil

        shutil.rmtree(mat_dir / "_dds")
    write_vtf(TEXCONV, WEAPON_TEX, mat_dir / "luokexi_wpn.vtf", "BC1_UNORM")
    weapon_vmt = """VertexLitGeneric
{
\t$basetexture "models/weapons/luokexi/luokexi_wpn"
\t$model 1
\t$nocull 1
\t$halflambert 1
}
"""
    (mat_dir / "luokexi_wpn.vmt").write_text(weapon_vmt, encoding="utf-8")
    for stale in ("v_4pistols.vmt", "v_4pistols.vtf"):
        (mat_dir / stale).unlink(missing_ok=True)
    staging = mat_dir / "_dds"
    if staging.exists():
        import shutil

        shutil.rmtree(staging)
    files = {}
    for item in mat_dir.iterdir():
        if item.suffix.lower() in {".vtf", ".vmt"}:
            files[f"materials/models/weapons/luokexi/{item.name}"] = item.read_bytes()
    return files


def compiled_files(pack_stem: str) -> dict[str, bytes]:
    path = GAME / pack_stem
    found = {}
    for item in path.parent.iterdir():
        if not item.is_file() or not item.name.lower().startswith(path.name.lower()):
            continue
        rest = item.name[len(path.name) :]
        if rest.lower() == ".mdl" or rest.lower() in {".vvd", ".phy"} or rest.lower().endswith(".vtx"):
            found[(Path(pack_stem).parent / item.name).as_posix()] = item.read_bytes()
    if not any(name.lower().endswith(".mdl") for name in found):
        raise RuntimeError(f"missing compiled model {pack_stem}")
    return found


def install(models: dict[str, bytes], materials: dict[str, bytes]) -> None:
    if not ADDON.is_file():
        raise FileNotFoundError(ADDON)
    archive = VPKArchive(ADDON)
    files = {item.name: archive.extract(item) for item in archive.files}
    for name in list(files):
        if "v_4pistols" in name:
            del files[name]
    files.update(models)
    files.update(materials)
    print("loose materials", install_loose_materials(GAME, materials))
    write_vpk(ADDON, files)
    packed = VPKArchive(ADDON)
    print("vpk", ADDON.name, "files", len(packed.files), "bytes", ADDON.stat().st_size)
    for relative in models:
        (GAME / relative).unlink(missing_ok=True)


def build() -> None:
    verts, faces = load_weapon(PMX)
    print("weapon verts", len(verts), "faces", len(faces))
    materials = prepare_materials()
    extract_root = WORK / "extract"
    models: dict[str, bytes] = {}
    for job in JOBS:
        archive = VPKArchive(job["vpk"])
        mdl = extract_model(archive, job["mdl"], extract_root)
        decompile(mdl, job["work"])
        ref = reference_smd(job["work"])
        write_float_smd(job["work"], ref, verts, faces)
        qc_source = next(job["work"].glob("*.qc"))
        if qc_source.name == "luokexi_pistol.qc":
            qc_source = next(path for path in job["work"].glob("*.qc") if path.name != "luokexi_pistol.qc")
        qc = patch_qc(qc_source, job["modelname"])
        compile_qc(qc)
        models.update(compiled_files(job["pack"]))
    install(models, materials)


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc)
        sys.exit(1)
