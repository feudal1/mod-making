"""Write a Source reference SMD and joint boxes from a compiled MDL.

Used when Crowbar is unavailable. Bone local positions and RadianEuler values
match the ZYX SMD convention this pipeline already compiles back to the MDL.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

from ptools.l4d2_mod.smd import bone_matrices


def read_bones(mdl: Path) -> list[tuple[str, int, tuple[float, float, float], tuple[float, float, float]]]:
    data = mdl.read_bytes()
    numbones, boneindex = struct.unpack_from("<ii", data, 156)
    bones = []
    for index in range(numbones):
        off = boneindex + index * 216
        name_index, parent = struct.unpack_from("<ii", data, off)
        pos = struct.unpack_from("<fff", data, off + 32)
        rot = struct.unpack_from("<fff", data, off + 60)
        end = data.find(b"\x00", off + name_index)
        name = data[off + name_index : end].decode("ascii")
        bones.append((name, parent, pos, rot))
    return bones


def read_bounds(mdl: Path) -> dict[str, tuple[float, float, float]]:
    data = mdl.read_bytes()
    eye = struct.unpack_from("<fff", data, 80)
    illum = struct.unpack_from("<fff", data, 92)
    hull_min = struct.unpack_from("<fff", data, 104)
    hull_max = struct.unpack_from("<fff", data, 116)
    view_min = struct.unpack_from("<fff", data, 128)
    view_max = struct.unpack_from("<fff", data, 140)
    return {
        "eye": eye,
        "illum": illum,
        "hull_min": hull_min,
        "hull_max": hull_max,
        "view_min": view_min,
        "view_max": view_max,
    }


def write_reference_smd(mdl: Path, dest: Path) -> list[tuple[str, int, tuple, tuple]]:
    bones = read_bones(mdl)
    lines = ["version 1", "nodes"]
    for index, (name, parent, _pos, _rot) in enumerate(bones):
        lines.append(f'{index} "{name}" {parent}')
    lines += ["end", "skeleton", "time 0"]
    for index, (_name, _parent, pos, rot) in enumerate(bones):
        vals = [f"{v:.6f}" for v in (*pos, *rot)]
        lines.append(f"{index} " + " ".join(vals))
    lines += ["end", "triangles", "end"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return bones


def _qc_angles(rot: tuple[float, float, float]) -> str:
    rx, ry, rz = rot
    # Same pitch/yaw/roll order as proportions.patch_proportion_qc.
    return f"{math.degrees(ry):.6f} {math.degrees(rz):.6f} {math.degrees(rx):.6f}"


def definebone_lines(bones: list[tuple]) -> list[str]:
    names = [bone[0] for bone in bones]
    lines = []
    for name, parent, pos, rot in bones:
        parent_name = names[parent] if parent >= 0 else ""
        xyz = " ".join(f"{v:.6f}" for v in pos)
        lines.append(
            f'$definebone "{name}" "{parent_name}" {xyz} {_qc_angles(rot)} 0 0 0 0 0 0'
        )
    return lines


_HULLS = (
    "Pelvis",
    "Spine",
    "Spine1",
    "Spine2",
    "Spine4",
    "Neck1",
    "Head1",
    "Clavicle",
    "UpperArm",
    "Forearm",
    "Hand",
    "Thigh",
    "Calf",
    "Foot",
)


def write_joint_boxes(reference_smd: Path, dest: Path) -> int:
    """One box per major joint, weighted rigidly so the proportion pass can move it."""
    from ptools.l4d2_mod.smd import parse_smd

    _header, nodes, _frame = parse_smd(reference_smd)
    matrices = bone_matrices(reference_smd)
    index_of = {name: index for index, (name, _parent) in nodes.items()}
    # Keep the native bind in this SMD. Zeroing it would detach the boxes from the joints.
    lines = reference_smd.read_text(encoding="utf-8").split("triangles", 1)[0].splitlines()
    lines.append("triangles")
    count = 0
    corners_of = (
        (0, 1, 2), (0, 2, 3),
        (4, 6, 5), (4, 7, 6),
        (0, 4, 5), (0, 5, 1),
        (1, 5, 6), (1, 6, 2),
        (2, 6, 7), (2, 7, 3),
        (3, 7, 4), (3, 4, 0),
    )
    for name, item in matrices.items():
        if not any(name.endswith(suffix) for suffix in _HULLS):
            continue
        center = item["head"]
        radius = 3.5 if name.endswith(("Hand", "Foot", "Head1", "Clavicle")) else 4.5
        if name.endswith("Pelvis"):
            radius = 6.0
        x, y, z = center
        corners = []
        for dx in (-radius, radius):
            for dy in (-radius, radius):
                for dz in (-radius, radius):
                    corners.append((x + dx, y + dy, z + dz))
        bone = index_of[name]
        for tri in corners_of:
            lines.append("default")
            for corner in tri:
                px, py, pz = corners[corner]
                lines.append(
                    f"{bone} {px:.6f} {py:.6f} {pz:.6f} 0 0 1 0 0 1 {bone} 1"
                )
            count += 1
    if count == 0:
        raise ValueError(f"no collision boxes from {reference_smd}")
    lines.append("end")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return count


_JOINTS = """
	$mass 100
	$inertia 10
	$damping 0.05
	$rotdamping 5
	$rootbone "valvebiped.bip01_pelvis"
	$jointrotdamping "ValveBiped.Bip01_Pelvis" 3
	$jointmassbias "ValveBiped.Bip01_Spine1" 8
	$jointconstrain "ValveBiped.Bip01_Spine1" x limit -10 10 0
	$jointconstrain "ValveBiped.Bip01_Spine1" y limit -16 16 0
	$jointconstrain "ValveBiped.Bip01_Spine1" z limit -20 30 0
	$jointmassbias "ValveBiped.Bip01_Spine2" 9
	$jointconstrain "ValveBiped.Bip01_Spine2" x limit -10 10 0
	$jointconstrain "ValveBiped.Bip01_Spine2" y limit -10 10 0
	$jointconstrain "ValveBiped.Bip01_Spine2" z limit -20 20 0
	$jointmassbias "ValveBiped.Bip01_R_Clavicle" 4
	$jointrotdamping "ValveBiped.Bip01_R_Clavicle" 6
	$jointconstrain "ValveBiped.Bip01_R_Clavicle" x limit -15 15 0
	$jointconstrain "ValveBiped.Bip01_R_Clavicle" y limit -10 10 0
	$jointconstrain "ValveBiped.Bip01_R_Clavicle" z limit 0 45 0
	$jointmassbias "ValveBiped.Bip01_L_Clavicle" 4
	$jointrotdamping "ValveBiped.Bip01_L_Clavicle" 6
	$jointconstrain "ValveBiped.Bip01_L_Clavicle" x limit -15 15 0
	$jointconstrain "ValveBiped.Bip01_L_Clavicle" y limit -10 10 0
	$jointconstrain "ValveBiped.Bip01_L_Clavicle" z limit 0 45 0
	$jointmassbias "ValveBiped.Bip01_L_UpperArm" 5
	$jointrotdamping "ValveBiped.Bip01_L_UpperArm" 2
	$jointconstrain "ValveBiped.Bip01_L_UpperArm" x limit -15 20 0
	$jointconstrain "ValveBiped.Bip01_L_UpperArm" y limit -40 32 0
	$jointconstrain "ValveBiped.Bip01_L_UpperArm" z limit -80 25 0
	$jointmassbias "ValveBiped.Bip01_L_Forearm" 4
	$jointrotdamping "ValveBiped.Bip01_L_Forearm" 4
	$jointconstrain "ValveBiped.Bip01_L_Forearm" x limit -40 15 0
	$jointconstrain "ValveBiped.Bip01_L_Forearm" y limit 0 0 0
	$jointconstrain "ValveBiped.Bip01_L_Forearm" z limit -120 10 0
	$jointrotdamping "ValveBiped.Bip01_L_Hand" 1
	$jointconstrain "ValveBiped.Bip01_L_Hand" x limit -25 25 0
	$jointconstrain "ValveBiped.Bip01_L_Hand" y limit -35 35 0
	$jointconstrain "ValveBiped.Bip01_L_Hand" z limit -50 50 0
	$jointmassbias "ValveBiped.Bip01_R_UpperArm" 5
	$jointrotdamping "ValveBiped.Bip01_R_UpperArm" 2
	$jointconstrain "ValveBiped.Bip01_R_UpperArm" x limit -15 20 0
	$jointconstrain "ValveBiped.Bip01_R_UpperArm" y limit -40 32 0
	$jointconstrain "ValveBiped.Bip01_R_UpperArm" z limit -80 25 0
	$jointmassbias "ValveBiped.Bip01_R_Forearm" 4
	$jointrotdamping "ValveBiped.Bip01_R_Forearm" 4
	$jointconstrain "ValveBiped.Bip01_R_Forearm" x limit -40 15 0
	$jointconstrain "ValveBiped.Bip01_R_Forearm" y limit 0 0 0
	$jointconstrain "ValveBiped.Bip01_R_Forearm" z limit -120 10 0
	$jointrotdamping "ValveBiped.Bip01_R_Hand" 1
	$jointconstrain "ValveBiped.Bip01_R_Hand" x limit -25 25 0
	$jointconstrain "ValveBiped.Bip01_R_Hand" y limit -35 35 0
	$jointconstrain "ValveBiped.Bip01_R_Hand" z limit -50 50 0
	$jointmassbias "ValveBiped.Bip01_R_Thigh" 7
	$jointrotdamping "ValveBiped.Bip01_R_Thigh" 7
	$jointconstrain "ValveBiped.Bip01_R_Thigh" x limit -25 25 0
	$jointconstrain "ValveBiped.Bip01_R_Thigh" y limit -10 15 0
	$jointconstrain "ValveBiped.Bip01_R_Thigh" z limit -55 25 0
	$jointmassbias "ValveBiped.Bip01_R_Calf" 4
	$jointconstrain "ValveBiped.Bip01_R_Calf" x limit -10 25 0
	$jointconstrain "ValveBiped.Bip01_R_Calf" y limit -5 5 0
	$jointconstrain "ValveBiped.Bip01_R_Calf" z limit -10 115 0
	$jointrotdamping "ValveBiped.Bip01_R_Foot" 2
	$jointconstrain "ValveBiped.Bip01_R_Foot" x limit -20 30 0
	$jointconstrain "ValveBiped.Bip01_R_Foot" y limit -30 20 0
	$jointconstrain "ValveBiped.Bip01_R_Foot" z limit -30 50 0
	$jointmassbias "ValveBiped.Bip01_L_Thigh" 7
	$jointrotdamping "ValveBiped.Bip01_L_Thigh" 7
	$jointconstrain "ValveBiped.Bip01_L_Thigh" x limit -25 25 0
	$jointconstrain "ValveBiped.Bip01_L_Thigh" y limit -10 15 0
	$jointconstrain "ValveBiped.Bip01_L_Thigh" z limit -55 25 0
	$jointmassbias "ValveBiped.Bip01_L_Calf" 4
	$jointconstrain "ValveBiped.Bip01_L_Calf" x limit -10 25 0
	$jointconstrain "ValveBiped.Bip01_L_Calf" y limit -5 5 0
	$jointconstrain "ValveBiped.Bip01_L_Calf" z limit -10 115 0
	$jointrotdamping "ValveBiped.Bip01_L_Foot" 2
	$jointconstrain "ValveBiped.Bip01_L_Foot" x limit -20 30 0
	$jointconstrain "ValveBiped.Bip01_L_Foot" y limit -30 20 0
	$jointconstrain "ValveBiped.Bip01_L_Foot" z limit -30 50 0
	$jointmassbias "ValveBiped.Bip01_Head1" 4
	$jointrotdamping "ValveBiped.Bip01_Head1" 3
	$jointconstrain "ValveBiped.Bip01_Head1" x limit -50 50 0
	$jointconstrain "ValveBiped.Bip01_Head1" y limit -20 20 0
	$jointconstrain "ValveBiped.Bip01_Head1" z limit -26 30 0
""".strip("\n")


def write_body_qc(mdl: Path, dest: Path, physics_name: str, bones: list[tuple]) -> None:
    bounds = read_bounds(mdl)
    illum = " ".join(f"{v:.4f}" for v in bounds["illum"])
    bbox = " ".join(f"{v:.4f}" for v in (*bounds["view_min"], *bounds["view_max"]))
    lines = [
        f'$modelname "survivors/{mdl.stem}.mdl"',
        "",
        '$surfaceprop "flesh"',
        f"$illumposition {illum}",
        '$cdmaterials ""',
        f"$bbox {bbox}",
        "$cbox -12 -12 0 12 12 72",
        "",
        *definebone_lines(bones),
        "",
        '$poseparameter "body_pitch" -90 90 loop 360',
        '$poseparameter "body_yaw" -90 90 loop 360',
        '$poseparameter "head_pitch" -90 90 loop 360',
        '$poseparameter "head_yaw" -90 90 loop 360',
        "",
        '$ikchain "rhand" "ValveBiped.Bip01_R_Hand" knee 0.707 0.707 0',
        '$ikchain "lhand" "ValveBiped.Bip01_L_Hand" knee 0.707 0.707 0',
        '$ikchain "rfoot" "ValveBiped.Bip01_R_Foot" knee 0.707 -0.707 0',
        '$ikchain "lfoot" "ValveBiped.Bip01_L_Foot" knee 0.707 -0.707 0',
        '$ikautoplaylock "rfoot" 1 0.1',
        '$ikautoplaylock "lfoot" 1 0.1',
        "",
        '$sequence "ragdoll" {',
        f'\t"{mdl.stem}_anims\\ragdoll.smd"',
        '\tactivity "ACT_DIERAGDOLL" 1',
        "\tfps 30",
        "}",
        "",
        f'$includemodel "survivors/anim_{mdl.stem.removeprefix("survivor_")}.mdl"',
        f'$includemodel "survivors/gestures_{mdl.stem.removeprefix("survivor_")}.mdl"',
        "",
        f'$collisionjoints "{physics_name}"',
        "{",
        _JOINTS,
        "}",
        "",
    ]
    dest.write_text("\n".join(lines), encoding="utf-8")


def write_arms_qc(mdl: Path, dest: Path, bones: list[tuple], studio_smd: str) -> None:
    bounds = read_bounds(mdl)
    illum = " ".join(f"{v:.4f}" for v in bounds["illum"])
    bbox = " ".join(f"{v:.4f}" for v in (*bounds["view_min"], *bounds["view_max"]))
    lines = [
        f'$modelname "weapons\\arms\\{mdl.stem}.mdl"',
        "",
        "$bodygroup \"arms\"",
        "{",
        f'\tstudio "{studio_smd}"',
        "}",
        "",
        '$surfaceprop "default"',
        '$contents "solid"',
        f"$illumposition {illum}",
        '$cdmaterials ""',
        f"$bbox {bbox}",
        "$cbox 0 0 0 0 0 0",
        "",
        *definebone_lines(bones),
        "",
        '$sequence "idle" {',
        f'\t"{studio_smd}"',
        "\tfps 1",
        "}",
        "",
    ]
    dest.write_text("\n".join(lines), encoding="utf-8")
