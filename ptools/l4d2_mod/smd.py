"""Parse a reference SMD and rebuild Source-space bone matrices.

The ZYX euler order matches Left 4 Dead 2 bind poses: the head sits above the
pelvis and the hands are symmetric.
"""
from __future__ import annotations

import math
from pathlib import Path


def _euler_zyx(rx: float, ry: float, rz: float):
    def rxm(a):
        c, s = math.cos(a), math.sin(a)
        return ((1, 0, 0), (0, c, -s), (0, s, c))

    def rym(a):
        c, s = math.cos(a), math.sin(a)
        return ((c, 0, s), (0, 1, 0), (-s, 0, c))

    def rzm(a):
        c, s = math.cos(a), math.sin(a)
        return ((c, -s, 0), (s, c, 0), (0, 0, 1))

    acc = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    for mat in (rzm(rz), rym(ry), rxm(rx)):
        acc = tuple(
            tuple(sum(acc[i][k] * mat[k][j] for k in range(3)) for j in range(3))
            for i in range(3)
        )
    return acc


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _apply(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def parse_smd(path: str | Path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    nodes: dict[int, tuple[str, int]] = {}
    frame: dict[int, tuple[float, float, float, float, float, float]] = {}
    header: list[str] = []
    mode = None
    for line in lines:
        stripped = line.strip()
        if stripped == "triangles":
            break
        header.append(line)
        if stripped == "nodes":
            mode = "nodes"
            continue
        if stripped == "skeleton":
            mode = "sk"
            continue
        if stripped.startswith("time"):
            mode = "frame"
            continue
        if stripped == "end":
            mode = None
            continue
        if mode == "nodes":
            index, rest = stripped.split(None, 1)
            name, parent = rest.rsplit(None, 1)
            nodes[int(index)] = (name.strip('"'), int(parent))
        elif mode == "frame":
            parts = stripped.split()
            frame[int(parts[0])] = tuple(map(float, parts[1:7]))
    return header, nodes, frame


def bone_matrices(path: str | Path) -> dict[str, dict]:
    _header, nodes, frame = parse_smd(path)
    world_m: dict[int, tuple] = {}
    world_p: dict[int, tuple[float, float, float]] = {}
    for index in range(len(nodes)):
        px, py, pz, rx, ry, rz = frame[index]
        local = _euler_zyx(rx, ry, rz)
        parent = nodes[index][1]
        if parent < 0:
            world_m[index] = local
            world_p[index] = (px, py, pz)
        else:
            world_m[index] = _mul(world_m[parent], local)
            rotated = _apply(world_m[parent], (px, py, pz))
            origin = world_p[parent]
            world_p[index] = (origin[0] + rotated[0], origin[1] + rotated[1], origin[2] + rotated[2])
    bones = {}
    for index, (name, _parent) in nodes.items():
        rot = world_m[index]
        px, py, pz = world_p[index]
        bones[name] = {
            "head": [px, py, pz],
            "m": [
                [rot[0][0], rot[0][1], rot[0][2], px],
                [rot[1][0], rot[1][1], rot[1][2], py],
                [rot[2][0], rot[2][1], rot[2][2], pz],
                [0.0, 0.0, 0.0, 1.0],
            ],
        }
    return bones
