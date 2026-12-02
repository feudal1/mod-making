"""平整法线和黑自发光，避免夕的法线贴图把皮肤染绿。"""
import bpy, os, sys

bpy.ops.preferences.addon_enable(module="Modding_Toolkit")
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else r"C:\modemake\odette_re4\run_20261005_2030\out_retarget"
os.makedirs(OUT, exist_ok=True)

def save_png(path, rgba):
    img = bpy.data.images.new(os.path.basename(path), 64, 64, alpha=True)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.pixels = list(rgba) * (64 * 64)
    img.save()

normal = os.path.join(OUT, "_flat_n.png")
black = os.path.join(OUT, "_black.png")
save_png(normal, (0.5, 0.5, 1.0, 1.0))
save_png(black, (0.0, 0.0, 0.0, 1.0))

s = bpy.context.scene.tex_convert_tool

def conv(src, dst, preset, fmt):
    s.target = "RE4"
    s.preset = preset
    s.format = fmt
    s.generate_mipmaps = True
    s.channel_mode = "SINGLE"
    s.src_a = src
    s.output_path = dst
    s.resize_enabled = False
    s.detail_enabled = False
    s.color_adjust_enabled = False
    res = bpy.ops.mt.tex_convert_dialog("EXEC_DEFAULT")
    print("TEX", os.path.basename(dst), res, os.path.getsize(dst) if os.path.isfile(dst) else 0)

conv(normal, os.path.join(OUT, "flat_NRRC.tex.143221013"), "NONCOLOR", "BC7_UNORM")
conv(black, os.path.join(OUT, "black_EMI.tex.143221013"), "COLOR", "BC7_UNORM_SRGB")
