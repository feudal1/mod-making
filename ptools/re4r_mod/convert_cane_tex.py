# -*- coding: utf-8 -*-
# 手杖贴图转换: 器.png -> ALBD, 平法线 -> NRMR
import bpy, os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
bpy.ops.preferences.addon_enable(module="Modding_Toolkit")
OUT = r"E:\mod_make\RE4_Aha\run\out_cane"
os.makedirs(OUT, exist_ok=True)
ATLAS = os.path.join(OUT, "cane_atlas.png")

normal_png = os.path.join(OUT, "_flat_n.png")
if not os.path.isfile(normal_png):
    img = bpy.data.images.new("flatn", 64, 64, alpha=True)
    img.filepath_raw = normal_png
    img.file_format = "PNG"
    img.pixels = [0.5, 0.5, 1.0, 1.0] * (64 * 64)
    img.save()

s = bpy.context.scene.tex_convert_tool

def conv(src, dst, preset, fmt, resize=False):
    s.target = "RE4"
    s.preset = preset
    s.format = fmt
    s.generate_mipmaps = True
    s.channel_mode = "SINGLE"
    s.src_a = src
    s.output_path = dst
    s.resize_enabled = resize
    s.detail_enabled = False
    s.color_adjust_enabled = False
    res = bpy.ops.mt.tex_convert_dialog("EXEC_DEFAULT")
    print("TEX", os.path.basename(dst), res, os.path.getsize(dst) if os.path.isfile(dst) else 0)

conv(ATLAS, os.path.join(OUT, "wp5000_CombatKnife_ALBD.tex.143221013"), "COLOR", "BC7_UNORM_SRGB")
conv(normal_png, os.path.join(OUT, "wp5000_CombatKnife_NRMR.tex.143221013"), "NONCOLOR", "BC7_UNORM")
print("DONE")
