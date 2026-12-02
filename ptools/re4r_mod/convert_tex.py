import bpy, os, sys, json

bpy.ops.preferences.addon_enable(module="Modding_Toolkit")
manifest_path, out_dir = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(out_dir, exist_ok=True)
with open(manifest_path, encoding="utf-8") as f:
    manifest = json.load(f)

white = os.path.join(out_dir, "_white.png")
if not os.path.isfile(white):
    img = bpy.data.images.new("white", 64, 64, alpha=True)
    img.filepath_raw = white
    img.file_format = "PNG"
    img.pixels = [1.0, 1.0, 1.0, 1.0] * (64 * 64)
    img.save()

def next_pot(v, cap=2048):
    p = 1
    while p < v and p < cap:
        p *= 2
    return p

s = bpy.context.scene.tex_convert_tool
for entry in manifest:
    png = entry["png"] if entry["png"] and os.path.isfile(entry["png"]) else white
    img = bpy.data.images.load(png, check_existing=True)
    w, h = img.size[0], img.size[1]
    ow, oh = next_pot(w), next_pot(h)
    out = os.path.join(out_dir, entry["name"] + "_ALBD.tex.143221013")
    s.target = "RE4"
    s.preset = "COLOR"
    s.format = "BC7_UNORM_SRGB"
    s.generate_mipmaps = True
    s.channel_mode = "SINGLE"
    s.src_a = png
    s.output_path = out
    s.resize_enabled = (ow != w or oh != h)
    s.out_width = ow
    s.out_height = oh
    s.detail_enabled = False
    s.color_adjust_enabled = False
    res = bpy.ops.mt.tex_convert_dialog("EXEC_DEFAULT")
    ok = os.path.isfile(out)
    print("TEX", entry["name"], res, ok, os.path.getsize(out) if ok else 0, f"{w}x{h}->{ow}x{oh}")
