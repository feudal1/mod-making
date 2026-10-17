"""Build a Left 4 Dead 2 addon: Misaki (decompiled from bill.vpk) onto Nick.

Pipeline:
  1. merge the decompiled Misaki body meshes (head + shenti)
  2. retarget merged mesh and first-person arms onto Nick's decompiled binds
  3. patch Nick's QCs to use the retargeted SMDs and Misaki's materials
  4. compile with the game's studiomdl, pack a VPK, register it in addonlist.txt
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from ptools.l4d2_mod.port_body import mdl_bones, retarget
from ptools.l4d2_mod.vpk import VPKArchive, write_vpk


GAME = Path(r"F:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2")
GAME_ROOT = GAME.parent
STUDIOMDL = GAME_ROOT / "bin" / "studiomdl.exe"

WORK = Path(r"C:\modemake\l4d2_nick")
MISAKI = WORK / "misaki_decompile"
MISAKI_ARMS = WORK / "misaki_decompile_arms"
GAMBLER = WORK / "gambler_decompile"
GAMBLER_ARMS = WORK / "gambler_decompile_arms"
MISAKI_MDL = WORK / "misaki" / "models" / "survivors" / "survivor_namvet.mdl"
MISAKI_ARMS_MDL = WORK / "misaki" / "models" / "weapons" / "arms" / "v_arms_bill.mdl"
GAMBLER_MDL = WORK / "extract" / "models" / "survivors" / "survivor_gambler.mdl"
GAMBLER_ARMS_MDL = WORK / "extract" / "models" / "weapons" / "arms" / "v_arms_gambler_new.mdl"

OUT = WORK / "out"
MISAKI_MATS = "mlui2022\\doaxvv\\Misaki\\Twilight_Time\\"
ADDON_NAME = "misaki_nick"
ADDON_TITLE = "Misaki (Nick)"


def merge_bodies(dest: Path) -> None:
    """head.smd + shenti.smd share one skeleton; concatenate their triangles."""
    head = (MISAKI / "head.smd").read_text(encoding="utf-8", errors="replace").splitlines()
    shenti = (MISAKI / "shenti.smd").read_text(encoding="utf-8", errors="replace").splitlines()

    def triangle_span(lines):
        start = lines.index("triangles") + 1
        end = start
        while lines[end].strip() != "end":
            end += 1
        return start, end

    h_start, h_end = triangle_span(head)
    s_start, s_end = triangle_span(shenti)
    merged = head[:h_end] + shenti[s_start:s_end] + ["end"]
    dest.write_text("\n".join(merged) + "\n", encoding="utf-8", newline="\n")
    print("merged", dest.name, (h_end - h_start) // 4, "+", (s_end - s_start) // 4, "tris")


def check_bind(name: str, mdl: Path) -> None:
    bones = mdl_bones(mdl)
    head = tuple(bones["ValveBiped.Bip01_Head1"][i][3] for i in range(3))
    print(f"{name}: bones {len(bones)} head {tuple(round(v, 1) for v in head)}")
    if not 40 < head[2] < 90:
        raise RuntimeError(f"{name} head height looks wrong: {head}")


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


def patch_body_qc() -> Path:
    source = (GAMBLER / "survivor_gambler.qc").read_text(encoding="utf-8", errors="replace").splitlines()
    lines = excise(source, ("$model ", "$bodygroup", "$lod ", "$texturegroup ", "$mostlyopaque", "$forcephonemecrossfade"))
    patched = []
    cd_done = False
    for line in lines:
        if line.strip().startswith("$cdmaterials"):
            if not cd_done:
                patched.append(f'$cdmaterials "{MISAKI_MATS}"')
                cd_done = True
            continue
        patched.append(line)
        if line.strip().startswith("$modelname"):
            patched.append('$body "survivor" "misaki_nick.smd"')
    dest = GAMBLER / "misaki_nick.qc"
    dest.write_text("\n".join(patched) + "\n", encoding="utf-8")
    return dest


def patch_arms_qc() -> Path:
    text = (GAMBLER_ARMS / "v_arms_gambler_new.qc").read_text(encoding="utf-8", errors="replace")
    lines = excise(text.splitlines(), ("$texturegroup ",))
    patched = []
    for line in lines:
        if line.strip().startswith("studio"):
            patched.append('studio "misaki_nick_arms.smd"')
            continue
        if line.strip().startswith("$cdmaterials"):
            patched.append(f'$cdmaterials "{MISAKI_MATS}"')
            continue
        patched.append(line)
    dest = GAMBLER_ARMS / "misaki_nick_arms.qc"
    dest.write_text("\n".join(patched) + "\n", encoding="utf-8")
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
    print(log[-2000:])
    if proc.returncode != 0 or "ERROR:" in log:
        raise RuntimeError(f"studiomdl failed for {qc.name}")
    return log


def gather(relative: str) -> list[tuple[str, Path]]:
    path = GAME / relative
    found = []
    for item in path.parent.iterdir():
        if not item.is_file() or not item.name.startswith(path.name + "."):
            continue
        rest = item.name[len(path.name):]
        if rest == ".mdl" or rest in {".vvd", ".phy", ".ani"} or rest.endswith(".vtx"):
            arc = (Path(relative).parent / item.name).as_posix()
            found.append((arc, item))
    if not any(name.endswith(".mdl") for name, _item in found):
        raise RuntimeError(f"missing compiled model {relative}")
    return found


def stage_includes() -> list[Path]:
    wanted = [
        "models/survivors/anim_gambler.mdl",
        "models/survivors/anim_gambler.ani",
        "models/survivors/anim_gestures.mdl",
        "models/survivors/anim_gestures.ani",
    ]
    archives = [VPKArchive(GAME / "pak01_dir.vpk"), VPKArchive(GAME_ROOT / "update" / "pak01_dir.vpk")]
    created = []
    for name in wanted:
        dest = GAME / name
        if dest.exists():
            continue
        for arch in archives:
            hit = next((item for item in arch.files if item.name.lower() == name), None)
            if hit is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(arch.extract(hit))
                created.append(dest)
                print("staged", dest.name, "from", arch.path.parent.name)
                break
        else:
            raise RuntimeError(f"not found in any pak: {name}")
    return created


def install(models: list[tuple[str, Path]]) -> Path:
    files: dict[str, bytes] = {}
    info = (
        '"AddonInfo"\n{\n'
        '\taddonSteamAppID 550\n'
        f'\taddontitle "{ADDON_TITLE}"\n'
        '\taddonversion 1\n'
        '\taddonauthor "mod-making"\n'
        '\taddonDescription "DOAXVV Misaki replacing Nick"\n'
        '}\n'
    )
    files["addoninfo.txt"] = info.encode("ascii")
    for relative, path in models:
        files[relative.replace("\\", "/")] = path.read_bytes()
    misaki_src = WORK / "misaki" / "materials"
    for item in sorted(misaki_src.rglob("*")):
        if item.is_file() and item.suffix.lower() in {".vtf", ".vmt"}:
            arc = item.relative_to(misaki_src).as_posix()
            files[arc] = item.read_bytes()
    addon = GAME / "addons" / f"{ADDON_NAME}.vpk"
    addon.parent.mkdir(parents=True, exist_ok=True)
    write_vpk(addon, files)
    listed = VPKArchive(addon)
    print("vpk", addon, "files", len(listed.files), "bytes", addon.stat().st_size)
    addonlist = GAME / "addons" / "addonlist.txt"
    if addonlist.exists():
        current = addonlist.read_text(encoding="utf-8", errors="replace")
    else:
        current = '"AddonList"\n{\n}\n'
    if f"{ADDON_NAME}.vpk" not in current:
        current = current.rstrip()
        if current.endswith("}"):
            current = current[:-1] + f'\t"{ADDON_NAME}.vpk"\t\t"1"\n}}\n'
        addonlist.write_text(current, encoding="utf-8")
    return addon


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    merged = WORK / "misaki_merged.smd"
    if not merged.exists():
        merge_bodies(merged)
    check_bind("misaki bind", MISAKI_MDL)
    check_bind("gambler bind", GAMBLER_MDL)

    body = retarget(
        merged,
        GAMBLER / "gambler_model_merged.smd",
        GAMBLER / "misaki_nick.smd",
        src_mdl=MISAKI_MDL,
        ref_mdl=GAMBLER_MDL,
    )
    print("body", body)
    if body["dropped_weight"] > 0.5:
        raise RuntimeError("body retarget dropped too much weight")
    arms = retarget(
        MISAKI_ARMS / "arms.smd",
        GAMBLER_ARMS / "v_arms_gambler_new.smd",
        GAMBLER_ARMS / "misaki_nick_arms.smd",
        src_mdl=MISAKI_ARMS_MDL,
        ref_mdl=GAMBLER_ARMS_MDL,
    )
    print("arms", arms)
    if arms["dropped_weight"] > 0.5:
        raise RuntimeError("arms retarget dropped too much weight")

    staged = stage_includes()
    try:
        compile_qc(patch_body_qc())
        compile_qc(patch_arms_qc())
        models = gather("models/survivors/survivor_gambler") + gather("models/weapons/arms/v_arms_gambler_new")
        addon = install(models)
        for _relative, path in models:
            path.unlink(missing_ok=True)
        print("INSTALLED", addon)
    finally:
        for path in staged:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc)
        sys.exit(1)
