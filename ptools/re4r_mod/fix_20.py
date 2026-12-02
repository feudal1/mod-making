# -*- coding: utf-8 -*-
# cha000_20 旧mod残留: 所有物理骨权重强制改绑Head, 骨骼保留(chain引用不悬空)
import bpy, sys, os, io, collections
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

SRC = r"G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\natives\STM\_Chainsaw\Character\ch\cha0\cha000\20\cha000_20.mesh.221108797"
OUT = r"E:\mod_make\RE4_Aha\run\out_fix20\cha000_20.mesh.221108797"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

def is_phys(nm):
    return nm.startswith(("Hair", "Vl", "Fl", "Slv", "Pc"))

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="RE-Mesh-Editor-main")
bpy.ops.re_mesh.importfile(filepath=SRC, directory=os.path.dirname(SRC),
                           files=[{"name": os.path.basename(SRC)}], loadMaterials=False)
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
total_fixed = 0
for o in meshes:
    idx2name = {vg.index: vg.name for vg in o.vertex_groups}
    if "Head" not in idx2name.values():
        o.vertex_groups.new(name="Head")
    name2vg = {vg.name: vg for vg in o.vertex_groups}
    head_vg = name2vg["Head"]
    n = 0
    for v in o.data.vertices:
        hit = False
        for g in v.groups:
            if is_phys(idx2name.get(g.group, "")) and g.weight > 1e-5:
                hit = True
                break
        if not hit:
            continue
        oldgs = [g.group for g in v.groups]
        for gi in oldgs:
            o.vertex_groups[gi].add([v.index], 0.0, "REPLACE")
        head_vg.add([v.index], 1.0, "REPLACE")
        n += 1
    total_fixed += n
    print("FIX", o.name, n, "of", len(o.data.vertices))
print("TOTAL_FIXED", total_fixed)

coll = next(c for c in bpy.data.collections if c.name.endswith(".mesh"))
bpy.ops.object.select_all(action="DESELECT")
for ob in coll.objects:
    ob.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
res = bpy.ops.re_mesh.exportfile(filepath=OUT, targetCollection=coll.name, exportAllLODs=False, useBlenderMaterialName=False)
print("EXPORT", res, os.path.getsize(OUT) if os.path.isfile(OUT) else 0)
print("DONE")
