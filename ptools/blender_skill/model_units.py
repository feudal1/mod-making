"""Blender-side unit conversion shared by PMX import and Sifu migration."""
import bpy

MMD_TO_CENTIMETERS = 100.0
CENTIMETER_UNIT_SCALE = 0.01
_CONVERTED = '_ptools_mmd_centimeters'


def convert_mmd_to_centimeters(imported_objects):
    """Scale each imported hierarchy once, leaving child transforms untouched.

    Call immediately after CATS import, before measuring or baking the model.
    Root markers make a repeated call safe; this does not perform height fitting.
    """
    objects = list(imported_objects)
    names = {obj.name for obj in objects}
    roots = [obj for obj in objects if obj.parent is None or obj.parent.name not in names]
    if not roots:
        raise ValueError('No imported MMD roots to convert')
    converted, skipped = [], []
    for root in roots:
        if root.get(_CONVERTED, False):
            skipped.append(root.name)
            continue
        root.scale = tuple(value * MMD_TO_CENTIMETERS for value in root.scale)
        root[_CONVERTED] = True
        converted.append(root.name)
    bpy.context.scene.unit_settings.scale_length = CENTIMETER_UNIT_SCALE
    bpy.context.view_layer.update()
    return {'factor': MMD_TO_CENTIMETERS, 'scaled_roots': converted,
            'already_converted_roots': skipped, 'unit_scale': CENTIMETER_UNIT_SCALE}
