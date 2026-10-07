"""Open the exported Odette mesh in the Blender GUI with Leon's skeleton."""
import bpy, os, json

MESH = r"C:\modemake\odette_re4\run_20261005_2030\out_retarget\cha000_00.mesh.221108797"
MANIFEST = r"C:\modemake\odette_re4\run_20261005_2030\out_full\manifest.json"
LOG = r"C:\modemake\odette_re4\run_20261005_2030\open_view.log"


def setup():
    log = open(LOG, "w", encoding="utf-8")
    try:
        _setup(log)
        log.write("OK\n")
    except Exception:
        import traceback
        log.write(traceback.format_exc())
    finally:
        log.close()
    return None


def _setup(log):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.re_mesh.importfile(
        filepath=MESH, directory=os.path.dirname(MESH),
        files=[{"name": os.path.basename(MESH)}], loadMaterials=False)
    with open(MANIFEST, encoding="utf-8") as f:
        manifest = json.load(f)
    by_base = {}
    for entry in manifest:
        png = entry.get("png") or ""
        if png and os.path.isfile(png):
            by_base[os.path.basename(png)] = png
    want = {
        "body": "体.png",
        "dress2": "裙.png",
        "yifu": "肌.png",
        "hei": "髮.png",
        "jin": "颜.png",
    }
    mats = {}
    for key, base in want.items():
        img = bpy.data.images.load(by_base[base])
        img.colorspace_settings.name = "sRGB"
        mat = bpy.data.materials.new(key)
        mat.use_nodes = True
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        emit = nt.nodes.new("ShaderNodeEmission")
        out = nt.nodes.get("Material Output")
        nt.links.new(node.outputs["Color"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
        mats[key] = mat
        log.write(f"TEX {key} {base}\n")
    meshes = []
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        if "BBOX" in obj.name or obj.name == "Cube":
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        key = obj.name.split("__")[-1]
        obj.data.materials.clear()
        obj.data.materials.append(mats.get(key, mats["body"]))
        for mod in obj.modifiers:
            if mod.type == "ARMATURE":
                mod.show_viewport = False
        meshes.append(obj)
        log.write(f"MESH {obj.name} {len(obj.data.vertices)}\n")
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm:
        arm.show_in_front = True
        arm.data.display_type = "OCTAHEDRAL"
        bpy.context.view_layer.update()
        for obj in meshes:
            if obj.parent is not None:
                kept = obj.matrix_world.copy()
                obj.parent = None
                obj.matrix_world = kept
        bpy.context.view_layer.update()
        arm.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        head = arm.data.bones.get("Head")
        bone_z = (arm.matrix_world @ head.head_local).z if head else 0.0
        weighted = []
        for obj in meshes:
            vg = obj.vertex_groups.get("Head")
            if vg is None:
                continue
            for v in obj.data.vertices:
                if any(g.group == vg.index and g.weight > 0.5 for g in v.groups):
                    weighted.append((obj.matrix_world @ v.co).z)
        mesh_z = sum(weighted) / len(weighted) if weighted else 0.0
        log.write(f"ARM {arm.name} bones {len(arm.data.bones)} scale {tuple(round(x, 3) for x in arm.scale)} head_bone {bone_z:.3f} head_mesh {mesh_z:.3f}\n")
    xs, ys, zs = [], [], []
    for obj in meshes:
        for v in obj.data.vertices:
            w = obj.matrix_world @ v.co
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    dist = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1.0) * 1.35
    log.write(f"FRAME {center[0]:.3f} {center[1]:.3f} {center[2]:.3f} dist {dist:.3f}\n")
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next(r for r in area.regions if r.type == "WINDOW")
            space = next(s for s in area.spaces if s.type == "VIEW_3D")
            space.shading.type = "MATERIAL"
            with bpy.context.temp_override(window=window, area=area, region=region):
                bpy.ops.view3d.view_axis(type="RIGHT")
            space.region_3d.view_perspective = "ORTHO"
            space.region_3d.view_location = center
            space.region_3d.view_distance = dist


def frame_later():
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and "BBOX" not in o.name and o.name != "Cube"]
    if not meshes:
        return None
    xs, ys, zs = [], [], []
    for obj in meshes:
        for corner in obj.bound_box:
            w = obj.matrix_world @ __import__("mathutils").Vector(corner)
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    dist = max(max(xs) - min(xs), max(zs) - min(zs), 1.0) * 1.15
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = next(s for s in area.spaces if s.type == "VIEW_3D")
            space.shading.type = "MATERIAL"
            space.region_3d.view_perspective = "ORTHO"
            space.region_3d.view_rotation = __import__("mathutils").Quaternion((0.7071, 0.7071, 0.0, 0.0))
            space.region_3d.view_location = center
            space.region_3d.view_distance = dist
    if arm:
        arm.select_set(True)
    return None


bpy.app.timers.register(setup, first_interval=0.8)
bpy.app.timers.register(frame_later, first_interval=2.5)
