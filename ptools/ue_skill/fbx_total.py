from pathlib import Path

from ptools.ue_skill.fbx_import import send_fbx_import_request
from ptools.ue_skill.mat_instance import import_pngs_and_bind_slots
from ptools.ue_skill.skeleton_ops import move_and_rename_skeleton

def import_fbx_and_create_material_instances(fbx_path="", char_dir: str = "W",
                                             mesh_name: str = "",
                                             bind_base_skeleton: bool = False):
    send_fbx_import_request(fbx_path, char_dir=char_dir, mesh_name=mesh_name,
                            bind_base_skeleton=bind_base_skeleton)
    if not bind_base_skeleton:
        move_and_rename_skeleton(
            mesh_folder="/Game/Characters/MainChar/%s/Meshes" % char_dir)
    tex_dir = ""
    if fbx_path:
        cand = Path(fbx_path).resolve().parent / "tex_ascii"
        if cand.is_dir():
            tex_dir = str(cand)
    import_pngs_and_bind_slots(tex_dir, char_dir=char_dir, mesh_name=mesh_name)
    return "导入fbx并创建材质实例完成"

if __name__=="__main__":
    import_fbx_and_create_material_instances()
