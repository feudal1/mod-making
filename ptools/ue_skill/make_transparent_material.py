# 在 UE 4.26 Python (8070) 里执行：
# 1) 忠实复刻 M_Chara_Childs_Hair（Masked+TwoSided+Albedo/AlphaMap/Opacity_Value/Hair_ColorMul/Roughness/Metallic）
# 2) 工作版 M_Mod_Veil（同图，TwoSided=False，配合已手工补背面的 touming 几何）
# 3) 建 touming 槽的 MI（Albedo=裙子贴图 bai，AlphaMap=平色全不透明）并重绑网格槽位
import unreal
import traceback

ml = unreal.MaterialEditingLibrary
mat_folder = '/Game/Characters/MainChar/W/Materials'
tex_folder = '/Game/Characters/MainChar/W/Textures'
mesh_path = '/Game/Characters/MainChar/W/Meshes/SK_W_MainChar_01'
TOUMING_SLOTS = ['T_slot_07', 'T_slot_08', 'T_slot_11', 'T_slot_12', 'T_slot_13',
                 'T_slot_15', 'T_slot_16', 'T_slot_17', 'T_slot_18', 'T_slot_19']
out = {}

try:
    default_tex = unreal.EditorAssetLibrary.load_asset(tex_folder + '/T_slot_06')  # bai 裙子贴图
    flat_tex = unreal.EditorAssetLibrary.load_asset(tex_folder + '/T_slot_07')    # 平色（alpha=1）
    if not default_tex or not flat_tex:
        raise RuntimeError('缺默认贴图 T_slot_06/T_slot_07')

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

    def build_material(name, two_sided):
        for cand in (mat_folder + '/' + name,):
            if unreal.EditorAssetLibrary.does_asset_exist(cand):
                unreal.EditorAssetLibrary.delete_asset(cand)
        mat = asset_tools.create_asset(name, mat_folder, unreal.Material, unreal.MaterialFactoryNew())
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property('two_sided', two_sided)
        mat.set_editor_property('opacity_mask_clip_value', 0.3333)

        albedo = ml.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0)
        albedo.set_editor_property('parameter_name', 'Albedo')
        albedo.set_editor_property('texture', default_tex)
        alpha_map = ml.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 500)
        alpha_map.set_editor_property('parameter_name', 'AlphaMap')
        alpha_map.set_editor_property('texture', flat_tex)
        color_mul = ml.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -600, 0)
        color_mul.set_editor_property('parameter_name', 'Hair_ColorMul')
        color_mul.set_editor_property('default_value', unreal.LinearColor(1, 1, 1, 1))
        opacity_value = ml.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 700)
        opacity_value.set_editor_property('parameter_name', 'Opacity_Value')
        opacity_value.set_editor_property('default_value', 1.0)
        mul_rgb = ml.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 100)
        mul_a = ml.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 550)
        rough = ml.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -300, 300)
        rough.set_editor_property('parameter_name', 'Roughness')
        rough.set_editor_property('default_value', 0.5)
        metal = ml.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -300, 400)
        metal.set_editor_property('parameter_name', 'Metallic')
        metal.set_editor_property('default_value', 0.0)

        # 4.26 API: connect_material_expressions(表达式, 输出名, 表达式, 输名)；空名=第一个脚
        ml.connect_material_expressions(albedo, '', mul_rgb, '')
        ml.connect_material_expressions(color_mul, '', mul_rgb, 'B')
        ml.connect_material_expressions(alpha_map, 'A', mul_a, '')
        ml.connect_material_expressions(opacity_value, '', mul_a, 'B')
        ml.connect_material_property(mul_rgb, '', unreal.MaterialProperty.MP_BASE_COLOR)
        ml.connect_material_property(mul_a, '', unreal.MaterialProperty.MP_OPACITY_MASK)
        ml.connect_material_property(rough, '', unreal.MaterialProperty.MP_ROUGHNESS)
        ml.connect_material_property(metal, '', unreal.MaterialProperty.MP_METALLIC)
        ml.recompile_material(mat)
        unreal.EditorAssetLibrary.save_asset(mat_folder + '/' + name, only_if_is_dirty=False)
        return mat

    if unreal.EditorAssetLibrary.does_asset_exist(mat_folder + '/ProbeMat'):
        unreal.EditorAssetLibrary.delete_asset(mat_folder + '/ProbeMat')

    replica = build_material('M_Chara_Childs_Hair_Replica', True)
    veil = build_material('M_Mod_Veil', False)

    def set_mi_params(mi, parent, tex_pairs, scalars):
        mi.set_editor_property('parent', parent)
        tpvs = []
        for param, tex in tex_pairs:
            info = unreal.MaterialParameterInfo()
            info.set_editor_property('name', param)
            tpv = unreal.TextureParameterValue()
            tpv.set_editor_property('parameter_info', info)
            tpv.set_editor_property('parameter_value', tex)
            tpvs.append(tpv)
        mi.set_editor_property('texture_parameter_values', tpvs)
        spvs = []
        for param, val in scalars:
            info = unreal.MaterialParameterInfo()
            info.set_editor_property('name', param)
            spv = unreal.ScalarParameterValue()
            spv.set_editor_property('parameter_info', info)
            spv.set_editor_property('parameter_value', val)
            spvs.append(spv)
        mi.set_editor_property('scalar_parameter_values', spvs)

    created_mis = []
    for slot in TOUMING_SLOTS:
        mi_path = mat_folder + '/' + slot + '_veil'
        if unreal.EditorAssetLibrary.does_asset_exist(mi_path):
            unreal.EditorAssetLibrary.delete_asset(mi_path)
        mi = asset_tools.create_asset(slot + '_veil', mat_folder,
                                      unreal.MaterialInstanceConstant,
                                      unreal.MaterialInstanceConstantFactoryNew())
        set_mi_params(mi, veil, [('Albedo', default_tex), ('AlphaMap', flat_tex)],
                      [('Opacity_Value', 1.0), ('Roughness', 0.6), ('Metallic', 0.0)])
        unreal.EditorAssetLibrary.save_asset(mi_path, only_if_is_dirty=False)
        created_mis.append(slot + '_veil')

    mesh = unreal.EditorAssetLibrary.load_asset(mesh_path)
    slots = list(mesh.get_editor_property('materials'))
    new_slots = []
    rebound = []
    for slot in slots:
        name = str(slot.get_editor_property('material_slot_name'))
        sm = unreal.SkeletalMaterial()
        sm.set_editor_property('material_slot_name', slot.get_editor_property('material_slot_name'))
        mi = unreal.EditorAssetLibrary.load_asset(mat_folder + '/' + name + '_veil')
        if name in TOUMING_SLOTS and mi:
            sm.set_editor_property('material_interface', mi)
            rebound.append(name)
        else:
            sm.set_editor_property('material_interface', slot.get_editor_property('material_interface'))
        new_slots.append(sm)
    mesh.set_editor_property('materials', new_slots)
    back = list(mesh.get_editor_property('materials'))
    if len(back) == len(new_slots):
        unreal.EditorAssetLibrary.save_asset(mesh_path, only_if_is_dirty=False)
    out = {'status': 'success', 'materials': ['M_Chara_Childs_Hair_Replica', 'M_Mod_Veil'],
           'mis': created_mis, 'rebound_slots': rebound, 'slot_count': len(back)}
except Exception:
    out = {'status': 'error', 'traceback': traceback.format_exc()}
result = out
