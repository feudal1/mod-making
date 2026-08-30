#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import subprocess
import time
import sys
import socket
import json
import shutil
from pathlib import Path

from .ue_api import send_python_code_request

_SCRIPT_DIR = Path(__file__).resolve().parent
_PATHS_CONFIG_FILE = _SCRIPT_DIR / "file_ops_paths.json"


def _load_paths_config() -> dict:
    try:
        with open(_PATHS_CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"读取路径配置失败: {e}")
        return {}


def ensure_asset_from_sample(asset_path: str) -> bool:
    """工程缺少 /Game/... 资产时，从样例 Content 的相同相对路径创建目录并拷贝 .uasset。

    样例 Content 目录（file_ops_paths.json 的 sifu_sample_content_dir）与 /Game 同构，
    例如 /Game/Characters/_Shared/... 对应 样例\\Content\\Characters\\_Shared\\...。
    """
    cfg = _load_paths_config()
    project_dir = (cfg.get("ue_project_dir") or "").strip()
    sample_content_dir = (cfg.get("sifu_sample_content_dir") or "").strip()
    if not project_dir or not sample_content_dir:
        print("配置缺少 ue_project_dir / sifu_sample_content_dir，跳过样例资产拷贝")
        return False

    parts = asset_path.split("/Game/", 1)[-1].strip("/").split("/")
    dst = Path(project_dir, "Content", *parts).with_name(parts[-1] + ".uasset")
    if dst.exists():
        return True
    src = Path(sample_content_dir, *parts).with_name(parts[-1] + ".uasset")
    if not src.exists():
        print(f"样例 Content 中没有对应资产，无法自动拷贝: {src}")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print(f"资产缺失，已从样例拷贝: {src} -> {dst}")
    return True


def sync_sample_content() -> list:
    """把所有素材源 Content 树里的 .uasset/.umap 镜像同步到工程（已存在的跳过）。

    素材源（按顺序）：
    1. 仓库自带 ue_skill/ue_assets/Content（随代码版本管理，必备素材优先从这里取）；
    2. file_ops_paths.json 里可选的 sifu_sample_content_dir（Sifu MOD-TOOL 样例）。

    主材质引用的贴图等依赖可能分散在素材树的其他目录（如 Enironments/_Shared/Textures），
    单拷一个 uasset 会缺依赖，所以按相对路径全量镜像。
    """
    cfg = _load_paths_config()
    project_dir = (cfg.get("ue_project_dir") or "").strip()
    if not project_dir:
        print("配置缺少 ue_project_dir，跳过素材同步")
        return []

    sources = [Path(__file__).resolve().parent / "ue_assets" / "Content"]
    sample_content_dir = (cfg.get("sifu_sample_content_dir") or "").strip()
    if sample_content_dir:
        sources.append(Path(sample_content_dir))

    copied = []
    for source in sources:
        if not source.is_dir():
            continue
        for root, _dirs, files in os.walk(source):
            for name in files:
                if not name.lower().endswith((".uasset", ".umap")):
                    continue
                src = os.path.join(root, name)
                rel = os.path.relpath(src, source)
                dst = os.path.join(project_dir, "Content", rel)
                if os.path.exists(dst):
                    continue
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                copied.append(rel)
    if copied:
        print("已同步素材到工程:\n  " + "\n  ".join(copied))
    else:
        print("素材均已同步，无新增")
    return copied





def create_material_instances_from_textures():
    """
    从纹理文件夹中的纹理创建材质实例，绑定到指定的主材质
    
    Returns:
        dict: API响应结果
    """
    master_material_path = "/Game/Characters/_Shared/Materials/Master/M_CharaMaster_Cloth"
    sync_sample_content()
    ensure_asset_from_sample(master_material_path)
    code = '''
import unreal
 
master_material_path = "/Game/Characters/_Shared/Materials/Master/M_CharaMaster_Cloth"
textures_folder = "/Game/Characters/MainChar/W/Textures"
materials_folder = "/Game/Characters/MainChar/W/Materials"
base_color_param_name = "BaseColor"
 
# 材质实例目录只增不删：保留原有材质球，下面创建时同名会自动跳过
existing_assets = unreal.EditorAssetLibrary.list_assets(materials_folder, recursive=True, include_folder=False)
print(f"材质实例目录已有 {len(existing_assets)} 个资产，保留不删除。")
 
master_material = unreal.EditorAssetLibrary.load_asset(master_material_path)
if not master_material:
    raise RuntimeError(f"无法加载主材质: {master_material_path}")
 
texture_paths = unreal.EditorAssetLibrary.list_assets(textures_folder, recursive=True, include_folder=False)
texture_assets = []
for path in texture_paths:
    asset = unreal.EditorAssetLibrary.load_asset(path)
    if asset and isinstance(asset, unreal.Texture):
        texture_assets.append(asset)
print(f"找到 {len(texture_assets)} 个纹理用于创建材质实例。")
 
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
for texture in texture_assets:
    instance_name = texture.get_name()
    instance_path = f"{materials_folder}/{instance_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(instance_path):
        unreal.log(f"已存在材质实例，跳过：{instance_path}")
        continue
 
    mi = asset_tools.create_asset(
        asset_name=instance_name,
        package_path=materials_folder,
        asset_class=unreal.MaterialInstanceConstant,
        factory=unreal.MaterialInstanceConstantFactoryNew()
    )
    if not mi:
        unreal.log_error(f"创建失败：{instance_path}")
        continue
 
    mi.set_editor_property("parent", master_material)
 
    # 设置纹理参数，需使用 FMaterialParameterInfo
    parameter_info = unreal.MaterialParameterInfo()
    parameter_info.name = base_color_param_name
 
    # 用MaterialEditingLibrary接口设置参数更安全
    unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(mi, parameter_info.name, texture) 
    unreal.EditorAssetLibrary.save_asset(instance_path)
    unreal.log(f"已创建材质实例: {instance_path}，BaseColor设置为纹理: {texture.get_path_name()}")
 
unreal.log(f"共创建 {len(texture_assets)} 个材质实例，路径: {materials_folder}")
'''
    return send_python_code_request(code)


def replace_mesh_materials_with_new_instances():
    """
    把 Meshes 中模型的材质槽替换为 Materials 里按贴图新建的材质实例。

    匹配规则：读取旧材质实际引用的贴图（沿材质实例父链找贴图参数，
    或取 Material 的 BaseColor 输入贴图），再用贴图名去 Materials
    文件夹找同名材质实例（create-mat-instances 以贴图名命名）。
    所以旧材质名和贴图名不一致没关系，多个材质槽共用同一贴图时
    会替换为同一个新材质实例。

    Returns:
        dict: API响应结果
    """
    code = '''
import unreal

meshes_folder = "/Game/Characters/MainChar/W/Meshes"
textures_folder = "/Game/Characters/MainChar/W/Textures"
materials_folder = "/Game/Characters/MainChar/W/Materials"

mesh_classes = ("SkeletalMesh", "StaticMesh")
instance_classes = ("MaterialInstanceConstant", "MaterialInstance")

lines = []

asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
asset_registry.scan_paths_synchronous(
    [meshes_folder, materials_folder, textures_folder], force_rescan=True
)

def get_class_name(asset_path):
    asset_name = asset_path.rsplit("/", 1)[-1]
    for candidate in (asset_path, asset_path + "." + asset_name):
        data = asset_registry.get_asset_by_object_path(candidate)
        if data.is_valid():
            try:
                return str(data.asset_class_path.asset_name)
            except Exception:
                return str(data.asset_class)
    loaded = unreal.EditorAssetLibrary.load_asset(asset_path)
    if loaded:
        return loaded.get_class().get_name()
    return "Unknown"

def param_rank(name):
    # 参数名越像 BaseColor 越优先
    s = str(name).lower()
    if "basecolor" in s or "base_color" in s:
        return 0
    if "color" in s or "colour" in s:
        return 1
    if "diffuse" in s or "albedo" in s:
        return 2
    return 3

def texture_from_expression(node, depth):
    if node is None or depth > 6:
        return None
    for prop in ("texture", "texture_2d"):
        try:
            t = node.get_editor_property(prop)
        except Exception:
            t = None
        if isinstance(t, unreal.Texture):
            return t
    try:
        sub = node.get_editor_property("input")
        if sub is not None and hasattr(sub, "get_class"):
            t = texture_from_expression(sub, depth + 1)
            if t:
                return t
    except Exception:
        pass
    return None

def texture_of_material(mat):
    # 找出旧材质实际使用的贴图（优先 BaseColor 类参数）
    obj = mat
    guard = 0
    while obj is not None and guard < 8:
        guard += 1
        cn = obj.get_class().get_name()
        if cn in instance_classes:
            best = None
            # 4.26 没有 get_material_instance_texture_parameter_names，先读自身覆盖列表
            try:
                entries = list(obj.get_editor_property("texture_parameter_values"))
            except Exception:
                entries = []
            for e in entries:
                try:
                    n = str(e.get_editor_property("parameter_info").get_editor_property("name"))
                    t = e.get_editor_property("parameter_value")
                except Exception:
                    continue
                if isinstance(t, unreal.Texture):
                    if best is None or param_rank(n) < param_rank(best[0]):
                        best = (n, t)
            if best is None:
                # 其他引擎版本退回编辑库接口沿链解析
                try:
                    names = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_names(obj)
                except Exception:
                    names = []
                for n in names:
                    try:
                        t = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_value(obj, n)
                    except Exception:
                        t = None
                    if isinstance(t, unreal.Texture):
                        if best is None or param_rank(n) < param_rank(best[0]):
                            best = (n, t)
            if best is not None:
                return best[1], cn + " 参数 " + str(best[0])
            obj = obj.get_editor_property("parent")
        elif cn == "Material":
            try:
                node = unreal.MaterialEditingLibrary.get_material_property_input_node(
                    obj, unreal.MaterialProperty.MP_BASE_COLOR
                )
            except Exception:
                node = None
            t = texture_from_expression(node, 0)
            if t is not None:
                return t, "Material BaseColor"
            return None, "Material 的 BaseColor 没有连接贴图"
        else:
            return None, "未知材质类型 " + cn
    return None, "材质实例父链上没有贴图参数"

def slot_get_material(slot):
    # SkeletalMaterial(4.26) 的属性叫 material_interface，其他版本/StaticMaterial 叫 material
    for prop in ("material_interface", "material"):
        try:
            return slot.get_editor_property(prop)
        except Exception:
            continue
    return None

def slot_set_material(slot, mat):
    for prop in ("material_interface", "material"):
        try:
            slot.set_editor_property(prop, mat)
            return True
        except Exception:
            continue
    return False

def slot_copy(slot):
    # 必须用与原数组无关的副本回写，否则属性数组自赋值会损坏材质槽数组
    try:
        c = slot.copy()
        if c is not None:
            return c
    except Exception:
        pass
    ctor = getattr(unreal, slot.__class__.__name__, None)
    if ctor is None:
        return None
    c = ctor()
    for prop in ("material_slot_name", "material_interface", "material", "uv_channel_data"):
        try:
            c.set_editor_property(prop, slot.get_editor_property(prop))
        except Exception:
            continue
    return c

# 1. 建映射: 贴图名 -> Materials 里同名的新材质实例
new_by_texture = {}
missing_instances = []
for p in unreal.EditorAssetLibrary.list_assets(textures_folder, recursive=True, include_folder=False):
    tex = unreal.EditorAssetLibrary.load_asset(p)
    if not isinstance(tex, unreal.Texture):
        continue
    inst_path = materials_folder + "/" + tex.get_name()
    if unreal.EditorAssetLibrary.does_asset_exist(inst_path):
        inst = unreal.EditorAssetLibrary.load_asset(inst_path)
        if isinstance(inst, unreal.MaterialInterface):
            new_by_texture[tex.get_name()] = inst
        else:
            missing_instances.append(tex.get_name())
    else:
        missing_instances.append(tex.get_name())

# 2. 遍历模型，按贴图替换每个材质槽
new_paths = set(m.get_path_name() for m in new_by_texture.values())
replaced = []
kept = []
skipped = []
for asset_path in unreal.EditorAssetLibrary.list_assets(meshes_folder, recursive=True, include_folder=False):
    cn = get_class_name(asset_path)
    if cn not in mesh_classes:
        continue
    mesh = unreal.EditorAssetLibrary.load_asset(asset_path)
    prop = "materials" if cn == "SkeletalMesh" else "static_materials"
    try:
        slots = [slot_copy(s) for s in mesh.get_editor_property(prop)]
    except Exception as e:
        lines.append("[失败] 读取材质槽 " + asset_path + " : " + str(e))
        continue
    if any(s is None for s in slots):
        lines.append("[失败] 材质槽无法复制，跳过 " + asset_path)
        continue
    lines.append("模型 " + asset_path + " (" + cn + ", " + str(len(slots)) + " 个材质槽)")
    changed = False
    new_slots = []
    for i, slot in enumerate(slots):
        slot_label = str(i)
        try:
            slot_label = str(slot.get_editor_property("material_slot_name"))
        except Exception:
            pass
        try:
            old = slot_get_material(slot)
        except Exception:
            old = None
        if old is None:
            new_slots.append(slot)
            skipped.append(asset_path + " 槽位 " + slot_label + ": 没有材质")
            continue
        if old.get_path_name() in new_paths:
            new_slots.append(slot)
            kept.append(asset_path + " 槽位 " + slot_label + " = " + old.get_name())
            continue
        tex, source = texture_of_material(old)
        if tex is None:
            new_slots.append(slot)
            skipped.append(asset_path + " 槽位 " + slot_label + " " + old.get_name() + ": " + source)
            continue
        inst = new_by_texture.get(tex.get_name())
        if inst is None:
            new_slots.append(slot)
            skipped.append(asset_path + " 槽位 " + slot_label + " " + old.get_name()
                           + ": 贴图 " + tex.get_name() + " 没有对应新材质")
            continue
        if inst.get_path_name() == old.get_path_name():
            new_slots.append(slot)
            kept.append(asset_path + " 槽位 " + slot_label + " = " + inst.get_name())
            continue
        if not slot_set_material(slot, inst):
            new_slots.append(slot)
            skipped.append(asset_path + " 槽位 " + slot_label + ": 写入材质失败")
            continue
        changed = True
        parent_name = ""
        try:
            parent_name = str(inst.get_editor_property("parent").get_name())
        except Exception:
            pass
        replaced.append(asset_path + " 槽位 " + slot_label + ": " + old.get_name()
                        + " -> " + inst.get_name() + " (贴图 " + tex.get_name()
                        + ", 主材质 " + parent_name + ")")
    if changed:
        try:
            mesh.set_editor_property(prop, new_slots)
        except Exception as e:
            lines.append("  [失败] 写回材质槽: " + str(e))
            continue
        back = list(mesh.get_editor_property(prop))
        if len(back) != len(new_slots):
            lines.append("  [失败] 写回后槽数 " + str(len(back))
                         + " 与预期 " + str(len(new_slots)) + " 不一致，不保存")
            continue
        unreal.EditorAssetLibrary.save_asset(asset_path, only_if_is_dirty=False)
        lines.append("  已替换并保存")

# 3. 汇总（放到最前，避免结果过长被截断）
summary = ("替换 " + str(len(replaced)) + " 个槽位，原本已是新材质 " + str(len(kept))
           + " 个，跳过 " + str(len(skipped)) + " 个，缺新实例的贴图 " + str(len(missing_instances)) + " 个")
lines.insert(0, "==== " + summary + " ====")
for r in replaced:
    lines.append("  [替换] " + r)
for k in kept:
    lines.append("  [一致] " + k)
for s in skipped:
    lines.append("  [跳过] " + s)
if missing_instances:
    lines.append("  [缺实例] " + ", ".join(missing_instances))

result = "\\n".join(lines)
if len(result) > 3000:
    result = result[:3000] + "\\n...(结果过长已截断，完整信息见 UE Output Log)"
'''
    return send_python_code_request(code)


if __name__ == "__main__":
    result = create_material_instances_from_textures()
    print(result)