# 独立运行：
#   python make_flat_tex.py <run目录>   无贴图槽补米白平色、jindutiao 槽补浅粉
#   python make_flat_tex.py --hide <输出.png>   生成全黑隐藏遮罩（Sifu Childs_Hair 遮罩读灰度，黑=透明）
# 纯手写 PNG，无依赖。
import os
import sys
import json
import zlib
import struct
import glob


def write_flat_png(path, rgba, size=512):
    def chunk(tag, data):
        raw = tag + data
        return struct.pack('>I', len(data)) + raw + struct.pack('>I', zlib.crc32(raw) & 0xffffffff)

    w = h = size
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    row = bytes(rgba[:3] + [rgba[3]]) * w
    scanlines = b''.join(b'\x00' + row for _ in range(h))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
           + chunk(b'IDAT', zlib.compress(scanlines, 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as handle:
        handle.write(png)


def main(run_dir):
    mapping = json.load(open(os.path.join(run_dir, 'material_name_map.json'), encoding='utf-8'))
    tex_dir = os.path.join(run_dir, 'tex_ascii')
    ivory = [242, 237, 230, 255]
    pink = [244, 193, 201, 255]
    made = []
    for m in mapping:
        token = m['ascii']
        if m.get('image') is None:
            write_flat_png(os.path.join(tex_dir, token + '.png'), ivory)
            made.append([token, 'ivory'])
        elif 'jindutiao' in m.get('old', ''):
            write_flat_png(os.path.join(tex_dir, token + '.png'), pink)
            made.append([token, 'pink'])
    files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(tex_dir, '*.png')))
    print(json.dumps({'status': 'success', 'made': made, 'files': files}, ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--hide':
        write_flat_png(sys.argv[2], [0, 0, 0, 255], size=2048)
        print('hide mask written:', sys.argv[2])
    else:
        main(sys.argv[1])
