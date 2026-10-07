# 生化危机 4 重制版角色 mod 脚本

用 MMD PMX 替换里昂的身体网格。操作合同、路径和已经踩过的坑在仓库根 `RE4R_MOD_GUIDE.md`。先读那份，再改这里的脚本。

| 文件 | 作用 |
|---|---|
| `build_retarget.py` | 当前成品。把 PMX 绑到里昂骨架、缩短手指骨、转肘、导出身体网格，并写出与网格一致的 `cha000.skeleton.5` |
| `open_view.py` | 用 Blender 打开刚导出的网格，给检查用 |
| `convert_tex.py` | 按 manifest 把贴图转成 RE4 BC7 |
| `make_neutral_tex.py` | 做法线平整贴图和黑自发光，避免身体被法线染绿 |

Blender 4.2：`C:\Program Files\Blender Foundation\Blender 4.2\blender.exe`。脚本在 Blender 里跑，不是系统 Python。

这次奥黛塔的运行目录仍是 `C:\modemake\odette_re4\run_20261005_2030`。`open_view.py` 和 `make_neutral_tex.py` 里写的是这个目录。以后改制作流程，改本目录的脚本，不要改运行目录里的旧副本，也不要捡回 `build_mdf.py`、`build_weighted.py`、`build_full.py`、`build_auto.py`、`build_segment.py`。
