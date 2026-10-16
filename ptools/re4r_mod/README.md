# 生化危机 4 重制版角色 mod

用 MMD PMX 替换里昂。合同和已经踩过的坑在仓库根 `RE4R_MOD_GUIDE.md`。

身体网格和 `cha000.skeleton.5` 只跑这一个文件：

```text
D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe --background --python build_retarget.py
```

不传参数时用脚本顶部的菲谢尔路径。游戏没开时，脚本自己把四个 `*_00` 身体和骨架装进游戏目录。

贴图是另一套 Blender 4.2（才有 Modding Toolkit）：`convert_tex.py`、`make_neutral_tex.py`。`open_view.py` 只用来看导出的网格。
