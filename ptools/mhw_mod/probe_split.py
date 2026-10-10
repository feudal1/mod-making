# -*- coding: utf-8 -*-
"""诊断：切分子网格后是否丢 UV / 产生孤立顶点。"""
import os
import sys

import bpy

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\code\code\my_python\ptools\mhw_mod")
import write_back as wb  # noqa: E402

FBX = r"E:\edge下载\花盛百杏_by_mseryu_d74385531ed7cbea01067c787d6ecb91\CH10027_01_Rigged.fbx"
VANILLA_001 = r"D:\mhw_huasheng\old_machine\vanilla\pl\f_equip\pl001_0000"


def report(tag, obj):
    mesh = obj.data
    linked = set()
    for poly in mesh.polygons:
        linked.update(poly.vertices)
    loose = len(mesh.vertices) - len(linked)
    uv_layers = [l.name for l in mesh.uv_layers]
    print(f"{tag}: verts {len(mesh.vertices)} polys {len(mesh.polygons)} "
          f"loose {loose} uv {uv_layers} vgroups {len(obj.vertex_groups)}", flush=True)
    if mesh.uv_layers:
        uv = mesh.uv_layers[0]
        zeros = sum(1 for d in uv.data if d.uv.length < 1e-9)
        print(f"   uv0 data {len(uv.data)} zero-uv {zeros}", flush=True)


def main():
    bpy.ops.preferences.addon_enable(module="MHW_Model_Editor")
    bpy.context.preferences.addons["MHW_Model_Editor"].preferences.showConsole = False
    created = wb.import_mod3(os.path.join(VANILLA_001, "body", "mod", "f_body001_0000.mod3"), clear=True)
    col = wb.mod3_collection(created)

    bpy.ops.import_scene.fbx(filepath=FBX)
    joined = bpy.data.objects.get("Body")
    for name in ("Face", "Rose", "Arti10027"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        ob.select_set(True)
        bpy.context.view_layer.objects.active = joined
        joined.select_set(True)
        bpy.ops.object.join()
    report("joined(raw)", joined)

    wb.bake_armature(joined)
    atlas = wb.pack_atlas(joined)
    print("atlas " + str(atlas.size[:] if atlas else None), flush=True)
    report("joined(atlas)", joined)

    # 复刻切分
    import bmesh

    polys = list(joined.data.polygons)
    order = sorted(range(len(polys)), key=lambda i: polys[i].center.z)
    chunks, cur, used = [], [], 0
    for i in order:
        cost = len(polys[i].vertices)
        if cur and used + cost > 32000:
            chunks.append(cur)
            cur, used = [], 0
        cur.append(i)
        used += cost
    if cur:
        chunks.append(cur)
    for ci, chunk in enumerate(chunks):
        piece = joined.copy()
        piece.data = joined.data.copy()
        col.objects.link(piece)
        bm = bmesh.new()
        bm.from_mesh(piece.data)
        uv_layers_before = len(bm.loops.layers.uv)
        wanted = set(chunk)
        for face_index, face in enumerate(list(bm.faces)):
            if face_index not in wanted:
                bm.faces.remove(face)
        orphans = 0
        for vert in list(bm.verts):
            if not vert.link_faces:
                bm.verts.remove(vert)
                orphans += 1
        bm.to_mesh(piece.data)
        bm.free()
        piece.data.update()
        print(f"chunk{ci} keep {len(chunk)} bmesh_uv_layers {uv_layers_before} orphans_removed {orphans}", flush=True)
        report(f"  chunk{ci}", piece)


if __name__ == "__main__":
    main()
