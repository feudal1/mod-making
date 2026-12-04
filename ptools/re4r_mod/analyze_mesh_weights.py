import bpy, os, sys, collections, json

MESH = r"E:\mod_make\RE4_Aha\run\out\cha000_00.mesh.221108797"
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.re_mesh.importfile(filepath=MESH, directory=os.path.dirname(MESH), files=[{"name": os.path.basename(MESH)}])
out = {}
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    vg_names = [g.name for g in obj.vertex_groups]
    mw = obj.matrix_world
    usage = collections.Counter()
    chest = collections.Counter()
    zlow_usage = collections.Counter()
    for v in obj.data.vertices:
        best, bw = None, 0.0
        for ge in v.groups:
            gi = getattr(ge, 'group', 0)
            w = ge.weight
            if w > bw and gi < len(vg_names):
                bw, best = w, vg_names[gi]
        if not best:
            continue
        usage[best] += 1
        co = mw @ v.co
        if obj.name.endswith('dress2') and co.z < 1.05 and not best.startswith('Pc'):
            zlow_usage[best] += 1
        if obj.name.endswith('body') and 1.18 < co.z < 1.42 and abs(co.x) < 0.25 and co.y > 0.0:
            chest[best] += 1
    out[obj.name] = {"verts": len(obj.data.vertices), "usage": usage.most_common(40),
                     "chest_pred": chest.most_common(15), "dress_low_rigid": zlow_usage.most_common(15)}
with open(r"E:\mod_make\RE4_Aha\run\mesh_weights.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
print("WROTE_JSON", len(out))
