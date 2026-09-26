from pathlib import Path

from ptools.ue_skill.fbx_import import send_fbx_import_request
from ptools.ue_skill.mat_instance import import_pngs_and_bind_slots
from ptools.ue_skill.skeleton_ops import move_and_rename_skeleton

def import_fbx_and_create_material_instances(fbx_path=""):
    send_fbx_import_request(fbx_path)
    move_and_rename_skeleton()
    tex_dir = ""
    if fbx_path:
        cand = Path(fbx_path).resolve().parent / "tex_ascii"
        if cand.is_dir():
            tex_dir = str(cand)
    import_pngs_and_bind_slots(tex_dir)
    return "导入fbx并创建材质实例完成"

if __name__=="__main__":
    import_fbx_and_create_material_instances()
