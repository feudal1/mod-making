"""Which Agent materials are weighted to the leg bones."""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")

PMX = r"C:\modemake\_Agent_代理人原皮_by_少女前线2：追放_51a75a405578a9940aed776272383a84\_Agent_代理人原皮\GirlsFrontline AgentSSR01.pmx"
LEG = ("足", "ひざ", "足首", "足先")

bpy.ops.preferences.addon_enable(module="mmd_tools")
before = set(bpy.data.objects)
bpy.ops.mmd_tools.import_model(filepath=PMX, scale=1.0, types={"MESH", "ARMATURE"})
mesh = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")

def dominant(vert):
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = g.group
    return mesh.vertex_groups[best].name if best is not None else ""

arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
out = open(r"C:\modemake\mhw_agent\agent_leg_groups.txt", "w", encoding="utf-8")
for name in ("Skirt_0_0", "Skirt_0_20", "Skirt_10_0"):
    bone = arm.data.bones.get(name)
    chain = []
    while bone is not None and len(chain) < 8:
        chain.append(bone.name)
        bone = bone.parent
    out.write(name + " -> " + " / ".join(chain) + "\n")

leg_keys = ("\u8db3", "\u3072\u3056")
counts = {}
for vert in mesh.data.vertices:
    best = None
    weight = 0.0
    for g in vert.groups:
        if g.weight > weight:
            weight = g.weight
            best = g.group
    name = mesh.vertex_groups[best].name if best is not None else ""
    if name.startswith("Skirt"):
        key = "Skirt"
    elif any(k in name for k in leg_keys):
        key = "leg"
    else:
        continue
    counts[key] = counts.get(key, 0) + 1
for key, n in counts.items():
    out.write(f"{key} dominant {n}\n")
out.close()
