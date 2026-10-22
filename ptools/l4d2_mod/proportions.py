"""Source proportion pose: fit the rig to a mesh without reshaping the mesh."""
from __future__ import annotations

import json
import hashlib
import math
import re
import struct
from pathlib import Path

from ptools.l4d2_mod.smd import bone_matrices, parse_smd


def patch_proportion_qc(lines: list[str], folder: Path) -> list[str]:
    header, nodes, custom = parse_smd(folder / "si_proportions.smd")
    _, native_nodes, native = parse_smd(folder / "si_native_reference.smd")
    if nodes != native_nodes:
        raise ValueError("proportion pose must retain native bone order and hierarchy")
    for index in nodes:
        if custom[index][3:] != native[index][3:]:
            raise ValueError("survivor proportion delta must be position-only")
    bind_path = folder / "si_bind.smd"
    bind_header, bind_nodes, bind = parse_smd(bind_path) if bind_path.exists() else (header, nodes, custom)
    if bind_nodes != nodes:
        raise ValueError("grip bind skeleton must retain native hierarchy")
    locals_by_name = {name: bind[index] for index, (name, _) in nodes.items()}
    rewritten = []
    for line in lines:
        match = re.match(r'(\s*\$definebone\s+"([^"]+)"\s+"[^"]*"\s+)(.*)', line)
        if match:
            if match[2] not in locals_by_name:
                raise ValueError(f"definebone absent from fitted skeleton: {match[2]}")
            fields = match[3].split()
            values = locals_by_name[match[2]]
            fields[:3] = [f"{v:.9f}" for v in values[:3]]
            index = next(i for i, pair in nodes.items() if pair[0] == match[2])
            if values[3:] != native[index][3:]:
                # QC uses pitch/yaw/roll; SMD uses rx/ry/rz radians.
                fields[3:6] = [f"{math.degrees(values[i]):.9f}" for i in (4, 5, 3)]
            line = match[1] + " ".join(fields)
        # Vanilla helper drivers were authored for different joint locations.
        if line.strip().startswith("$proceduralbones"):
            continue
        line = re.sub(r'"[^"]*ragdoll\.smd"', '"si_proportions.smd"', line)
        line = re.sub(r'"[^"]*physics\.smd"', '"si_physics.smd"', line)
        rewritten.append(line)
    rewritten.extend([
        '',
        '// Position-only offsets preserve authored proportions under shared animations.',
        '$sequence "si_native_reference" "si_native_reference.smd" fps 1',
        '$animation "a_si_proportions" "si_proportions.smd" subtract "si_native_reference" 0',
        # Survivor animations replace bone positions. predelta is applied first and then
        # overwritten, which stretches the player back to the original skeleton.
        # A post delta keeps the fitted bone lengths after that replacement.
        '$sequence "si_proportions" "a_si_proportions" delta autoplay',
    ])
    fit_physics(folder, bind_header, nodes)
    return rewritten


def fit_physics(folder: Path, header: list[str], nodes: dict) -> None:
    """Translate each collider onto the corresponding fitted joint."""
    named = folder / "survivor_producer_physics.smd"
    if named.exists():
        source = named
    else:
        matches = [path for path in folder.glob("*physics.smd") if path.name != "si_physics.smd"]
        if len(matches) != 1:
            raise ValueError(f"expected one collision SMD, found {matches}")
        source = matches[0]
    _, physics_nodes, _ = parse_smd(source)
    old = bone_matrices(source)
    bind_path = folder / "si_bind.smd"
    fitted = bone_matrices(bind_path if bind_path.exists() else folder / "si_proportions.smd")
    node_of = {name: index for index, (name, _) in nodes.items()}
    output = list(header) + ["triangles"]
    # Crowbar physics SMDs use rigid v1 vertex lines (nine fields, no links).
    payload = source.read_text(encoding="utf-8").split("triangles", 1)[1].strip().splitlines()
    triangles = []
    cursor = 0
    while cursor < len(payload) and payload[cursor].strip() != "end":
        material = payload[cursor].strip()
        corners = []
        for line in payload[cursor + 1:cursor + 4]:
            fields = line.split()
            parent = int(fields[0])
            values = list(map(float, fields[1:9]))
            weights = [(parent, 1.0)]
            if len(fields) > 9:
                weights = [(int(fields[10 + i * 2]), float(fields[11 + i * 2])) for i in range(int(fields[9]))] or weights
            corners.append((parent, values[:3], values[3:6], values[6], values[7], weights))
        if len(corners) != 3:
            raise ValueError("incomplete physics triangle")
        triangles.append((material, corners))
        cursor += 4
    if not triangles:
        raise ValueError("empty fitted collision mesh")
    for material, corners in triangles:
        output.append(material)
        for parent, point, normal, u, v, weights in corners:
            weights = weights or [(parent, 1.0)]
            moved = [0.0, 0.0, 0.0]
            moved_normal = [0.0, 0.0, 0.0]
            for index, weight in weights:
                name = physics_nodes[index][0]
                a, b = old[name]["m"], fitted[name]["m"]
                local = [sum(a[k][axis] * (point[k] - a[k][3]) for k in range(3)) for axis in range(3)]
                local_n = [sum(a[k][axis] * normal[k] for k in range(3)) for axis in range(3)]
                for axis in range(3):
                    moved[axis] += weight * (b[axis][3] + sum(b[axis][k] * local[k] for k in range(3)))
                    moved_normal[axis] += weight * sum(b[axis][k] * local_n[k] for k in range(3))
            links = [(node_of[physics_nodes[index][0]], weight) for index, weight in weights]
            values = [str(links[0][0])] + [f"{v:.9f}" for v in (*moved, *moved_normal, u, v)]
            values += [str(len(links))] + [f"{index} {weight:.9f}" for index, weight in links]
            output.append(" ".join(values))
    output.append("end")
    (folder / "si_physics.smd").write_text("\n".join(output) + "\n", encoding="utf-8")


def validate_compiled_bind(mdl: Path, folder: Path) -> dict:
    from ptools.l4d2_mod.port_body import mdl_bones, read_triangles

    shape_audit = json.loads((folder / "si_bind_audit.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    for _, corners in read_triangles(folder / "si.smd"):
        for corner in corners:
            digest.update((" ".join(f"{v:.6f}" for v in corner[1]) + "\n").encode("ascii"))
    if shape_audit["mesh_deformation_max"] > 1e-7 or digest.hexdigest() != shape_audit["source_corner_position_sha256"]:
        raise ValueError("body export changed authored mesh positions")
    expected = bone_matrices(folder / "si_bind.smd")
    actual = mdl_bones(mdl)
    errors = {}
    max_error = 0.0
    max_rotation_error = 0.0
    for name, item in expected.items():
        if name not in actual:
            raise ValueError(f"compiled skeleton missing {name}")
        error = math.dist(item["head"], [actual[name][axis][3] for axis in range(3)])
        max_error = max(max_error, error)
        rotation_error = max(abs(item["m"][r][c] - actual[name][r][c]) for r in range(3) for c in range(3))
        max_rotation_error = max(max_rotation_error, rotation_error)
        if rotation_error > 0.002:
            raise ValueError(f"compiler changed fitted grip axes: {name} ({rotation_error})")
        if error > 0.002:
            errors[name] = error
    if errors:
        raise ValueError(f"compiler changed fitted joints: {errors}")
    native = bone_matrices(folder / "si_native_reference.smd")

    def hand_local(hand, child):
        # Bind frames are rigid: R inverse is its transpose.
        return [[sum(hand[k][r] * child[k][c] for k in range(3)) for c in range(3)] +
                [sum(hand[k][r] * (child[k][3] - hand[k][3]) for k in range(3))]
                for r in range(3)]

    max_grip_error = 0.0
    for side, weapon in (("L", "ValveBiped.L_weapon_bone"), ("R", "ValveBiped.weapon_bone")):
        hand = f"ValveBiped.Bip01_{side}_Hand"
        old = hand_local(native[hand]["m"], native[weapon]["m"])
        new = hand_local(actual[hand], actual[weapon])
        error = max(abs(old[r][c] - new[r][c]) for r in range(3) for c in range(4))
        max_grip_error = max(max_grip_error, error)
        if error > 0.002:
            raise ValueError(f"compiled weapon grip transform changed: {side} ({error})")
    data = mdl.read_bytes()
    count, offset = struct.unpack_from("<ii", data, 188)
    found = False
    for index in range(count):
        start = offset + index * 212
        label = start + struct.unpack_from("<i", data, start + 4)[0]
        name = data[label:data.index(b"\0", label)].decode("ascii")
        flags = struct.unpack_from("<i", data, start + 12)[0]
        if name == "si_proportions" and flags & 0xC == 0xC:
            found = True
    if not found:
        raise ValueError("compiled model has no autoplay proportion delta")
    report = {"bones_checked": len(expected), "max_position_error": max_error,
              "max_rotation_matrix_error": max_rotation_error,
              "max_weapon_hand_local_error": max_grip_error,
              "mesh_deformation_max": shape_audit["mesh_deformation_max"],
              "autoplay_delta": True, "status": "pass"}
    (folder / "si_compiled_bind_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
