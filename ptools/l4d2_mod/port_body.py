"""Retarget a decompiled Source mesh onto another survivor's bind pose.

Both SMDs are decompiled reference meshes: each carries a nodes block and a
first skeleton frame with the full bind pose.  For every bone name present in
both skeletons the exact bind transfer is

    v' = sum_i  w_i · (W_dst_i · W_src_i^-1) · v

so the source mesh, authored against its own rig, lands exactly where the
target rig's animations expect it.  Weight on bones absent from the target is
dropped and reported; a vertex left without weights falls back to the pelvis.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from ptools.l4d2_mod.smd import bone_matrices, parse_smd


def _mat_mul(a, b):
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4))
        for i in range(4)
    )


def _mat_inv(m):
    aug = [list(m[i]) + [1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-10:
            raise ValueError("singular bind matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [value / scale for value in aug[col]]
        for row in range(4):
            if row == col:
                continue
            factor = aug[row][col]
            if factor:
                aug[row] = [value - factor * pivot_value for value, pivot_value in zip(aug[row], aug[col])]
    return tuple(tuple(row[4:]) for row in aug)


def _mat_apply(m, v):
    x, y, z = v
    return tuple(m[i][0] * x + m[i][1] * y + m[i][2] * z + m[i][3] for i in range(3))


def read_triangles(path: str | Path):
    """Return [(material, [corner x3])], corner = (parent, pos, normal, u, v, weights)."""
    tris: list[tuple[str, list]] = []
    mode = None
    material = None
    corners: list = []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped == "triangles":
            mode = "tri"
            continue
        if stripped == "end":
            mode = None
            continue
        if mode != "tri" or not stripped:
            continue
        parts = stripped.split()
        if material is not None and len(corners) < 3 and len(parts) >= 10:
            pos = tuple(float(x) for x in parts[1:4])
            normal = tuple(float(x) for x in parts[4:7])
            u, v = float(parts[7]), float(parts[8])
            count = int(parts[9])
            weights = [(int(parts[10 + 2 * i]), float(parts[11 + 2 * i])) for i in range(count)]
            corners.append((int(parts[0]), pos, normal, u, v, weights))
            if len(corners) == 3:
                tris.append((material, corners))
                corners = []
        else:
            material = stripped
            corners = []
    return tris


def src_node_names(path: str | Path) -> dict[int, str]:
    names: dict[int, str] = {}
    mode = None
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped == "triangles":
            break
        if stripped == "nodes":
            mode = "nodes"
            continue
        if stripped == "end":
            mode = None
            continue
        if mode == "nodes":
            index, rest = stripped.split(None, 1)
            name, _parent = rest.rsplit(None, 1)
            names[int(index)] = name.strip('"')
    return names


def retarget(src_smd: Path, ref_smd: Path, dst_smd: Path) -> dict:
    """Rewrite src mesh onto ref's bind pose; write with ref's header."""
    header, nodes, _frame = parse_smd(ref_smd)
    _src_header, src_nodes, _src_frame = parse_smd(src_smd)
    src_world = {name: _to_plain(item) for name, item in bone_matrices(src_smd).items()}
    dst_world = {name: _to_plain(item) for name, item in bone_matrices(ref_smd).items()}
    names = src_node_names(src_smd)
    src_parent = {name: (src_nodes[p][0] if p >= 0 else None) for name, p in src_nodes.values()}
    name_to_dst_index = {name: index for index, (name, _parent) in nodes.items()}

    shared = set(src_world) & set(dst_world)
    delta = {name: _mat_mul(dst_world[name], _mat_inv(src_world[name])) for name in shared}
    attached: dict[str, str] = {}

    def anchor(name: str) -> str | None:
        """Nearest ancestor present in the target skeleton, else None."""
        if name in shared:
            return name
        if name in attached:
            return attached[name]
        seen = set()
        current = name
        while current is not None and current not in seen:
            seen.add(current)
            parent = src_parent.get(current)
            if parent is not None and parent in shared:
                attached[name] = parent
                return parent
            current = parent
        return None

    tris = read_triangles(src_smd)
    weight_total = 0.0
    weight_dropped = 0.0
    dropped_by: dict[str, float] = {}
    body: list[str] = []
    for material, corners in tris:
        body.append(material)
        for parent, pos, normal, u, v, weights in corners:
            acc_p = [0.0, 0.0, 0.0]
            acc_n = [0.0, 0.0, 0.0]
            pairs = []
            for bone_index, weight in weights:
                name = names.get(bone_index)
                if name is None:
                    continue
                weight_total += weight
                target = anchor(name)
                if target is None:
                    weight_dropped += weight
                    dropped_by[name] = dropped_by.get(name, 0.0) + weight
                    continue
                # source bone space -> target anchor space (rigid when name == target)
                transfer = _mat_mul(dst_world[target], _mat_inv(src_world[name]))
                moved_p = _mat_apply(transfer, pos)
                moved_n = _mat_apply(transfer, normal)
                for i in range(3):
                    acc_p[i] += weight * moved_p[i]
                    acc_n[i] += weight * moved_n[i]
                pairs.append((name_to_dst_index[target], weight))
            if not pairs:
                pairs = [(name_to_dst_index.get("ValveBiped.Bip01_Pelvis", 0), 1.0)]
                acc_p = list(pos)
                acc_n = list(normal)
            norm = sum(weight for _index, weight in pairs) or 1.0
            pairs = sorted(pairs, key=lambda item: -item[1])[:3]
            nlen = math.sqrt(sum(x * x for x in acc_n)) or 1.0
            text = " ".join(f"{index} {weight / norm:.6f}" for index, weight in pairs)
            body.append(
                f"{pairs[0][0]} {acc_p[0]:.6f} {acc_p[1]:.6f} {acc_p[2]:.6f} "
                f"{acc_n[0] / nlen:.6f} {acc_n[1] / nlen:.6f} {acc_n[2] / nlen:.6f} "
                f"{u:.6f} {v:.6f} {len(pairs)} {text}"
            )
    dst_smd.parent.mkdir(parents=True, exist_ok=True)
    with open(dst_smd, "w", encoding="utf-8", newline="\n") as handle:
        for line in header:
            handle.write(line.rstrip("\n") + "\n")
        handle.write("triangles\n")
        handle.write("\n".join(body) + "\n")
        handle.write("end\n")
    return {
        "triangles": len(tris),
        "src_bones": len(src_world),
        "dst_bones": len(dst_world),
        "shared_bones": len(shared),
        "attached_bones": len(attached),
        "dropped_weight": round(weight_dropped, 4),
        "dropped_by": sorted(dropped_by, key=dropped_by.get, reverse=True)[:8],
    }


def _to_plain(rot_and_pos):
    """smd.py matrix form (3x3 rows + separate pos) -> 4x4."""
    rot = rot_and_pos["m"]
    px, py, pz = rot_and_pos["head"]
    return (
        (rot[0][0], rot[0][1], rot[0][2], px),
        (rot[1][0], rot[1][1], rot[1][2], py),
        (rot[2][0], rot[2][1], rot[2][2], pz),
        (0.0, 0.0, 0.0, 1.0),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path, help="mesh to move (its own bind pose)")
    parser.add_argument("ref", type=Path, help="target survivor reference SMD")
    parser.add_argument("out", type=Path, help="output SMD path")
    parser.add_argument("--max-drop", type=float, default=0.5, help="fail if more weight than this is dropped")
    args = parser.parse_args()
    report = retarget(args.src, args.ref, args.out)
    print(report)
    if report["dropped_weight"] > args.max_drop:
        sys.exit(1)


if __name__ == "__main__":
    main()
