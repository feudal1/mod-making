"""Retarget a decompiled Source mesh onto another survivor's bind pose.

The bind-pose ground truth is the COMPILED .mdl of each character: it stores
per-bone local pos + quaternion, and composing them up the parent chain gives
the exact bind the engine animates against.  Do NOT derive binds from the QC
$definebone euler angles (their axis mapping does not generalize) or from the
decompiled SMD skeleton frame (a different convention entirely).

For every bone name present in both skeletons the exact bind transfer is

    v' = sum_i  w_i · (W_dst_i · W_src_i^-1) · v

so the source mesh, authored against its own rig, lands exactly where the
target rig's animations expect it.  Weight on bones absent from the target is
attached to the nearest ancestor that exists there; anything left is dropped
and reported, and a vertex without weights falls back to the pelvis.
"""
from __future__ import annotations

import argparse
import math
import struct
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


def _quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _quat_to_mat3(q):
    x, y, z, w = q
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
        (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
        (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
    )


def _to_plain(rot3, pos):
    return (
        (rot3[0][0], rot3[0][1], rot3[0][2], pos[0]),
        (rot3[1][0], rot3[1][1], rot3[1][2], pos[1]),
        (rot3[2][0], rot3[2][1], rot3[2][2], pos[2]),
        (0.0, 0.0, 0.0, 1.0),
    )


def mdl_bones(path: str | Path) -> dict[str, tuple]:
    """Bone name -> 4x4 world bind matrix, from a compiled Source .mdl.

    Parses studiohdr_t (numbones at 156, boneindex at 160) and the
    mstudiobone_t array (sznameindex, parent, pos at +32, quat at +44,
    stride 216), then composes local pos/quat down the parent chain.
    """
    data = Path(path).read_bytes()
    numbones, boneindex = struct.unpack_from("<ii", data, 156)
    raw = []
    for i in range(numbones):
        off = boneindex + i * 216
        sznameindex, parent = struct.unpack_from("<ii", data, off)
        pos = struct.unpack_from("<fff", data, off + 32)
        quat = struct.unpack_from("<ffff", data, off + 44)
        end = data.find(b"\x00", off + sznameindex)
        name = data[off + sznameindex : end].decode("ascii", "replace")
        raw.append((name, parent, pos, quat))
    by_name = {name: (parent, pos, quat) for name, parent, pos, quat in raw}
    worlds: dict[str, tuple] = {}

    def world_of(name):
        if name in worlds:
            return worlds[name]
        parent, pos, quat = by_name[name]
        if parent < 0:
            w = _to_plain(_quat_to_mat3(quat), pos)
        else:
            pworld = world_of(raw[parent][0])
            pr = tuple(tuple(pworld[i][k] for k in range(3)) for i in range(3))
            pp = tuple(pworld[i][3] for i in range(3))
            local3 = _quat_to_mat3(quat)
            rot = tuple(tuple(sum(pr[i][k] * local3[k][j] for k in range(3)) for j in range(3)) for i in range(3))
            w = _to_plain(rot, tuple(pp[i] + sum(pr[i][k] * pos[k] for k in range(3)) for i in range(3)))
        worlds[name] = w
        return w

    for entry in raw:
        world_of(entry[0])
    return worlds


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


def retarget(src_smd: Path, ref_smd: Path, dst_smd: Path, src_mdl: Path | None = None, ref_mdl: Path | None = None) -> dict:
    """Rewrite src mesh onto ref's bind pose; write with ref's header.

    Pass the two COMPILED .mdl files (source character and target survivor)
    so binds come from real bone data.  Without them the SMD skeleton frame is
    used, which does NOT match the compiled bind for L4D2 survivors — only
    useful for self-consistent roundtrips, not for cross-rig ports.
    """
    header, nodes, _frame = parse_smd(ref_smd)
    _src_header, src_nodes, _src_frame = parse_smd(src_smd)
    if src_mdl is not None and ref_mdl is not None:
        src_world = mdl_bones(src_mdl)
        dst_world = mdl_bones(ref_mdl)
    else:
        def frame_world(path):
            return {
                name: _to_plain(tuple(item["m"][i][:3] for i in range(3)), tuple(item["head"]))
                for name, item in bone_matrices(path).items()
            }

        src_world = frame_world(src_smd)
        dst_world = frame_world(ref_smd)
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path, help="mesh to move (its own bind pose)")
    parser.add_argument("ref", type=Path, help="target survivor reference SMD")
    parser.add_argument("out", type=Path, help="output SMD path")
    parser.add_argument("--src-mdl", type=Path, help="compiled mdl of the source character (true bind)")
    parser.add_argument("--ref-mdl", type=Path, help="compiled mdl of the target survivor (true bind)")
    parser.add_argument("--max-drop", type=float, default=0.5, help="fail if more weight than this is dropped")
    args = parser.parse_args()
    if not args.src_mdl or not args.ref_mdl:
        sys.exit("refusing frame-based retarget: pass --src-mdl and --ref-mdl")
    report = retarget(args.src, args.ref, args.out, args.src_mdl, args.ref_mdl)
    print(report)
    if report["dropped_weight"] > args.max_drop:
        sys.exit(1)


if __name__ == "__main__":
    main()
