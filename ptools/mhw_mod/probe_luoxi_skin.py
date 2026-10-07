"""How the Luoxi leg is skinned: blends, bone-local offsets, and whether the body has legs."""
import os
import sys
from collections import defaultdict

import bpy
from mathutils import Vector

sys.stdout.reconfigure(encoding="utf-8")

ROOT = next(
    os.path.join(r"C:\baidunetdiskdownload", name)
    for name in os.listdir(r"C:\baidunetdiskdownload")
    if name.startswith("[MHWI]") and os.path.isdir(os.path.join(r"C:\baidunetdiskdownload", name))
)
LEG = os.path.join(ROOT, r"Sakura\nativePC\pl\f_equip\pl070_0000\leg\mod\f_leg070_0000.mod3")
BODY = os.path.join(ROOT, r"Sakura\nativePC\pl\f_equip\pl070_0000\body\mod\f_body070_0000.mod3")


def log(msg):
    print(msg, flush=True)


def load(path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        directory=os.path.dirname(path) + os.sep,
        files=[{"name": os.path.basename(path)}],
        clearScene=True,
        loadMaterials=False,
        loadMrl3Data=False,
        loadPhysics=False,
        importAllLODs=False,
    )
    created = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in created if o.type == "MESH"]
    arm = next(o for o in created if o.type == "ARMATURE")
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    return mesh, arm, len(meshes)


def weights(mesh, vert):
    pairs = []
    for g in vert.groups:
        if g.weight > 0.01:
            pairs.append((mesh.vertex_groups[g.group].name, g.weight))
    pairs.sort(key=lambda item: -item[1])
    return pairs


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    mesh, arm, nmesh = load(LEG)
    log(f"leg meshes {nmesh} verts {len(mesh.data.vertices)} bones {len(arm.data.bones)}")
    influence = defaultdict(int)
    bones = defaultdict(lambda: [0, Vector(), Vector((9, 9, 9)), Vector((-9, -9, -9))])
    blends = defaultdict(int)
    for vert in mesh.data.vertices:
        w = weights(mesh, vert)
        influence[min(len(w), 4)] += 1
        if not w:
            continue
        name = w[0][0]
        slot = bones[name]
        slot[0] += 1
        slot[1] += vert.co
        for i in range(3):
            slot[2][i] = min(slot[2][i], vert.co[i])
            slot[3][i] = max(slot[3][i], vert.co[i])
        if len(w) >= 2 and w[1][1] > 0.15:
            blends[tuple(sorted((w[0][0], w[1][0])))] += 1
    log("influences " + " ".join(f"{k}:{v}" for k, v in sorted(influence.items())))
    for name, (n, acc, lo, hi) in sorted(bones.items(), key=lambda item: -item[1][0]):
        if n < 5:
            continue
        center = acc / n
        bone = arm.data.bones.get(name)
        if bone is None:
            log(f"{name} n={n} no bone")
            continue
        local = bone.matrix_local.inverted() @ center
        log(
            f"{name} n={n} head {tuple(round(c, 3) for c in bone.head_local)} "
            f"center {tuple(round(c, 3) for c in center)} "
            f"local {tuple(round(c, 3) for c in local)} "
            f"z {lo.z:.3f}..{hi.z:.3f}"
        )
    log("blends " + " ".join(f"{a}+{b}:{n}" for (a, b), n in sorted(blends.items(), key=lambda item: -item[1])[:12]))

    mesh, arm, nmesh = load(BODY)
    leg = {"MhBone_014", "MhBone_015", "MhBone_016", "MhBone_017", "MhBone_018", "MhBone_019", "MhBone_020", "MhBone_021"}
    n = 0
    for vert in mesh.data.vertices:
        w = weights(mesh, vert)
        if w and w[0][0] in leg:
            n += 1
    log(f"body meshes {nmesh} verts {len(mesh.data.vertices)} leg-dominant {n}")


if __name__ == "__main__":
    main()
