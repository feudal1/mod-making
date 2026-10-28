"""Check exported Alice facial motion, optionally rejecting a build50 baseline.

Run with Blender --background --factory-startup --python-exit-code 1 --python
this_file -- --root C:/modemake/mhw_alice/build51/nativePC/pl/f_equip
--baseline C:/modemake/mhw_alice/build50/nativePC/pl/f_equip
"""
import argparse
import os
import sys
from math import radians

import bpy
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_back_alice as alice


def face_motion(root):
    """Measure deviation from rigid head motion at the nose, mouth and chin.

    These bounds cover the visible central lower face in grounded build50/51
    coordinates, independently of the builder's connected-shell selection.
    """
    results = {}
    for folder, suffix in alice.FOLDERS:
        path = os.path.join(root, folder, "body", "mod", f"f_body{suffix}.mod3")
        objects = alice.wb.import_mod3(path, clear=True)
        arm = next(o for o in objects if o.type == "ARMATURE")
        meshes = [o for o in objects if o.type == "MESH"]
        selected = {}
        for mesh in meshes:
            selected[mesh] = [v.index for v in mesh.data.vertices
                              if abs(v.co.x) < 0.14 and v.co.y < -0.145
                              and -0.13 < v.co.z < 0.02]
        count = sum(len(ids) for ids in selected.values())
        if count < 30:
            raise RuntimeError(f"lower face selection missing in {folder}: {count}")
        maximum = 0.0
        for nod, turn in ((28, 0), (-25, 0), (0, 40), (0, -40), (20, 30)):
            head = arm.pose.bones["MhBone_004"]
            head.rotation_mode = "XYZ"
            head.rotation_euler = (radians(nod), radians(turn), 0)
            bpy.context.view_layer.update()
            transform = head.matrix @ head.bone.matrix_local.inverted()
            depsgraph = bpy.context.evaluated_depsgraph_get()
            error = 0.0
            for mesh, ids in selected.items():
                evaluated = mesh.evaluated_get(depsgraph)
                posed = evaluated.to_mesh()
                for index in ids:
                    expected = transform @ mesh.data.vertices[index].co
                    error = max(error, (posed.vertices[index].co - expected).length)
                evaluated.to_mesh_clear()
            maximum = max(maximum, error)
            print(f"{folder} nose/mouth/chin n={count} nod={nod} turn={turn} "
                  f"rigid-motion error={error:.8f}", flush=True)
        results[folder] = maximum
    return results


def unchanged_geometry(root, baseline):
    for folder, suffix in alice.FOLDERS:
        rel = os.path.join(folder, "body", "mod", f"f_body{suffix}.mod3")
        objects = alice.wb.import_mod3(os.path.join(baseline, rel), clear=True)
        arm = next(o for o in objects if o.type == "ARMATURE")
        bones = {b.name: b.matrix_local.copy() for b in arm.data.bones}
        coords = [v.co.copy() for o in objects if o.type == "MESH" for v in o.data.vertices]
        tree = KDTree(len(coords))
        for i, co in enumerate(coords):
            tree.insert(co, i)
        tree.balance()
        objects = alice.wb.import_mod3(os.path.join(root, rel), clear=True)
        arm = next(o for o in objects if o.type == "ARMATURE")
        if len(arm.data.bones) != len(bones):
            raise RuntimeError("bone count changed")
        for bone in arm.data.bones:
            if max(abs(bone.matrix_local[r][c] - bones[bone.name][r][c])
                   for r in range(4) for c in range(4)) > 1e-6:
                raise RuntimeError(f"face fix changed rest skeleton: {bone.name}")
        actual = [v.co.copy() for o in objects if o.type == "MESH" for v in o.data.vertices]
        if len(actual) != len(coords) or max(tree.find(co)[2] for co in actual) > 1e-6:
            raise RuntimeError("face fix changed fitted geometry")
        print(f"PASS {folder}: build50 geometry and rest skeleton preserved", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--baseline")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    if args.baseline:
        old = face_motion(args.baseline)
        if any(error < 0.005 for error in old.values()):
            raise RuntimeError("baseline did not reproduce facial splitting")
        unchanged_geometry(args.root, args.baseline)
    results = face_motion(args.root)
    if any(error > 1e-5 for error in results.values()):
        raise RuntimeError(f"face/chin deform independently of head: {results}")
    print("PASS: both exported faces follow the head rigidly in five poses", flush=True)


if __name__ == "__main__":
    main()
