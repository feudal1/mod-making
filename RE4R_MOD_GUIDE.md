# 生化危机 4 重制版：PMX 换人 mod 指南（给 AI）

奥黛塔替换里昂这条线已经走通。以后做 RE4R 角色替换，先按本文做，不要从「自己写 mdf / 打 pak / 把骨架缩进网格」重新试。

当前成品脚本在仓库 `my_python/ptools/re4r_mod/`，入口是 `build_retarget.py`。它是事实来源。本文和脚本冲突时，以脚本里仍在调用的函数为准，并先看脚本顶部有没有把旧函数重新打开。奥黛塔这次的运行输出仍在 `C:\modemake\odette_re4\run_20261005_2030`，那里的同名文件是旧副本，不要改那份。

## 用户要的结果

- 只换默认服装的身体网格。头发槽保持空壳，不要把夕的头发装回去。
- 普通夕是黑发、白衬衫、黑裙、蓝腰带、角和尾巴。不要把能用的夕 mod 说成白发红衣。
- 模型要贴在游戏那套骨架上，手臂是 T 字。不要把骨架缩矮，也不要让游戏再把人拉长一次。
- 身体、裙子、衣服、头发、脸、眼睛都要有自己的颜色。眼睛不能采样脸的贴图。

## 绝对不要做

- 不要打未加密的 feature-0 pak。游戏不读。
- 不要运行或安装 `build_mdf.py`。它生成过 117112 字节和 25160 字节的 mdf，都没绑上贴图。
- 不要改 `cha000.skeleton.5`。游戏蒙皮用的是这份外部骨架。
- 不要在导出前留下 `arm.scale != 1`。导出器把 `armature.matrix_world` 写进网格骨架，和外部骨架不一致时，游戏会把整个人再拉长。
- 不要调用 `upright_torso()`、`tuck_chest()`、`bring_level()`。压过胸，也把身体拽过后。
- 不要重新打开脖子重绑。会撕下巴和喉咙。`Neck` 修复保持 `continue`。
- 不要重新打开按半径抢大腿的 `LEG_FIX`。会撕裙子或胯。
- 不要加顶点色。能显示贴图的夕网格顶点色数量是 0。
- 不要把 `mmd_edge_scale`、`mmd_vertex_order` 当蒙皮权重。
- 不要导出没有顶点组的物体。预览球就是这样变成不跟骨架走的脖子球。
- 不要用 PowerShell `Set-Content` 改含中文路径的 Python。会把 `体.png` 写成乱码，Blender 就打不开贴图。用编辑器写文件。
- 不要在 `re4` 进程还在时覆盖 loose 文件。必须完全退出游戏，新文件才会出现。
- 不要删掉 `DuskJianghu` 原 mod 目录。它是捐赠网格和唯一可用 mdf 的来源。
- 不要只换一半服装槽。`cha000` 到 `cha003` 的 `*_00` 身体要一起换。

## 路径

游戏目录名在 `EVIL 4` 和 `BIOHAZARD` 之间是两个空格：

```
C:\Program Files (x86)\Steam\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4
```

进程名 `re4`。REFramework v1.5.9，`LooseFileLoader_Enabled=true`。

| 用途 | 路径 |
|---|---|
| 玩家身体 | `natives\STM\_Chainsaw\Character\ch\cha0\cha000\00\cha000_00.mesh.221108797` |
| 另外三套默认服装 | 同级 `cha001\00`、`cha002\00`、`cha003\00` 的 `*_00.mesh.221108797` |
| 不要动的头发槽 | `cha000_20`、`cha003_20`，保持单骨空壳 |
| 外部骨架 | `natives\STM\_Chainsaw\Character\ch\cha0\cha000.skeleton.5`，10568 字节，保持原文件 |
| 材质 | `...\cha0\cha000\00\cha000_00.mdf2.32`，保持 14192 字节 |
| 贴图目录 | `natives\STM\_Chainsaw\Character\ch\Dimcirui\` |
| 可用 mod 原件 | `C:\my_data\re4_modding\tools\FluffyModManager\Games\RE4R\Mods\DuskJianghu\` |
| 捐赠网格 | 上面目录里的 `cha000\00\cha000_00.mesh.221108797` |
| 干净解包 | `C:\modemake\odette_re4\run_20261005_2030\ref_mod2\` |
| 本次 PMX | `C:\modemake\【奥黛塔】_by_原神_57404140f0067f5fef7860a9539de39f\奥黛塔.pmx` |
| 构建脚本 | `C:\modemake\odette_re4\run_20261005_2030\build_retarget.py` |
| 导出结果 | `...\run_20261005_2030\out_retarget\` |
| 贴图清单 | `...\run_20261005_2030\out_full\manifest.json` |

玩家路径是 `cha0\cha000`，不是 `chc0`。

Fluffy Mod Manager v3.084 在 `C:\my_data\re4_modding\tools\FluffyModManager\`。loose 文件直接放进游戏 `natives` 才会在当前这套加载方式里生效。Fluffy 里的 `DuskJianghu` 仍是原件；只在需要防止它覆盖眼睛贴图时，才同步 `Dimcirui\metal2_ALBD`。

## 工具

- Blender 4.2.23 LTS：`C:\Program Files\Blender Foundation\Blender 4.2\blender.exe`
- RE Mesh Editor V0.61
- Modding Toolkit v2.8.2（贴图转换 `bpy.ops.mt.tex_convert_dialog`）
- PMX 导入：`bpy.ops.mmd_tools.import_model(filepath, scale=0.08)`
- 网格导入必须带 `files=[{"name": ...}]`
- 导出：物体放进名字以 `.mesh` 结尾的集合；`exportAllLODs=False`；`useBlenderMaterialName=False`
- 材质名取物体名 `Group_N_Sub_M__材质名` 里 `__` 后面的部分。导出器按物体名排序，所以序号必须是 `Sub_0` 到 `Sub_5`
- 顶点位置用网格物体的 `matrix_world`。骨骼用骨架物体的 `matrix_world`。网格物体本身保持 scale 1
- 最多 8 个权重。坐标系 Z 朝上，角色脸朝大约 -Y
- Blender 的 RNA enum 警告是插件噪声，不是失败
- `SystemExit` 不会被 `except Exception` 接住

构建：

```powershell
$bl = "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
$donor = "C:\my_data\re4_modding\tools\FluffyModManager\Games\RE4R\Mods\DuskJianghu\natives\STM\_Chainsaw\Character\ch\cha0\cha000\00\cha000_00.mesh.221108797"
$pmx = (Get-ChildItem -LiteralPath "C:\modemake" -Recurse -Filter "奥黛塔.pmx" | Select-Object -First 1).FullName
$out = "C:\modemake\odette_re4\run_20261005_2030\out_retarget\cha000_00.mesh.221108797"
$man = "C:\modemake\odette_re4\run_20261005_2030\out_full\manifest.json"
$png = "C:\modemake\odette_re4\run_20261005_2030\out_retarget\rest.png"
& $bl --background --python "C:\modemake\odette_re4\run_20261005_2030\build_retarget.py" -- $donor $pmx $out $man $png
```

成功标志：日志里有 `ARM_EXPORT (1.0, 1.0, 1.0)`、`Materials (6):` 且顺序是 body、metal2、hei、dress2、jin、yifu、`EXPORT {'FINISHED'}`、`EYE_TILE 瞳.png`。

## 材质合同

mdf 字符串表顺序就是网格材质顺序：

```
body, metal2, hei, dress2, jin, yifu
```

着色器都是 `_Chainsaw/MasterMaterial/Master/Env_Default_Emissive.mmtr`。贴图路径是 `_Chainsaw/Character/ch/Dimcirui/{名字}_ALBD.tex`，另有对应的 `_NRRC`、`_EMI`。身体材质上有 `BaseAlphaTestEnable=True`、`AlphaTestRef 0.5`。不要改这 14192 字节的 mdf。

少一个材质名时，游戏整个人发灰，不是只丢那一块。删调试球时球是唯一的 `metal2` 面，材质名跟着消失，就是这样没了颜色。六个名字必须都在。没有眼睛网格时，才补一个绑在 `Hip` 上、边长 1 毫米的 `metal2` 三角，不要补可见的球。

物体命名：

```
Group_0_Sub_0__body
Group_0_Sub_1__metal2
Group_0_Sub_2__hei
Group_0_Sub_3__dress2
Group_0_Sub_4__jin
Group_0_Sub_5__yifu
```

PMX 贴图怎么进这些槽：

| 源文件 | 槽 |
|---|---|
| `体.png` | body |
| `裙.png` | dress2 |
| `肌.png` | yifu |
| `髮.png` | hei |
| `颜.png`、`照れ.png` | jin |
| `瞳.png`、`目光.png`、`目光3.png`、`eye_s.png`、`sp2_6.png`、`目2.png` | metal2 图集 |

选贴图时，眼睛文件优先于「最大的那张图」。很多眼睛材质上还挂着更大的脸或皮肤节点，按文件大小选会把虹膜选成 `颜.png`。

这些图丢掉，它们是辅助层或重复层：路径含 `\spa\`、文件名以 `体s` 开头、`sp.png`、`裙sp.png`。`Eye_s.png` 即使在 spa 目录里也要留下。

同位置的多层眼睛不要按顶点坐标去重。`目`（`sp2_6.png`）和 `目2`（`瞳.png`）顶点一样，去重会把虹膜删掉。去重键必须带贴图文件名。

`白目`、`星目` 的 UV 本来就画在 `颜.png` 上，留在 jin。不要把它们放进眼睛图集。

## 眼睛图集

metal2 只有一张反照率。四张眼睛图各占 1024 图的一个象限，UV 先收到 0–1，再乘 0.5 加偏移：

| 文件 | 偏移 (u, v) |
|---|---|
| `瞳.png` | (0.0, 0.5) |
| `目光.png` | (0.5, 0.5) |
| `eye_s.png` | (0.0, 0.0) |
| `sp2_6.png` | (0.5, 0.0) |
| `目光3.png` | (0.5, 0.0)，和 sp2 冲突时以实际用到的那张为准 |

在 Blender UV 空间里改，再走和脸贴图同一套导出翻转。不要只改 PNG 不改 UV。

图集写成 `out_retarget\eye_atlas.png`，再用 Modding Toolkit 转成 RE4、`COLOR`、`BC7_UNORM_SRGB`、带 mip，得到 `metal2_ALBD.tex.143221013`。装进游戏和 Fluffy 的 `Dimcirui`。眼睛这次的文件大约 1401304 字节。

## 贴图格式

- ALBD、EMI：文件头格式字节 `0x63`，BC7_UNORM_SRGB
- NRRC：`0x62`，BC7_UNORM
- 2048、带 mip 的 BC7 是 5595624 字节
- 64×64 的平坦法线或黑自发光是 8600 字节

身体发绿时，先看是不是夕的 NRRC 还在、被奥黛塔的 UV 采到了。法线贴图本身是绿的。平坦法线是 `(0.5, 0.5, 1)` 的 BC7_UNORM，黑自发光是 BC7_UNORM_SRGB。这两张已经铺在 body、dress2 的 NRRC，以及 body、dress2、hei、jin、yifu、metal2 的 EMI 上。颜色仍然只应该来自 ALBD。不要为了消绿去重写 mdf。

转换脚本：`make_neutral_tex.py`、`convert_tex.py`。预设 `NONCOLOR`/`BC7_UNORM` 给 NRRC，`COLOR`/`BC7_UNORM_SRGB` 给 ALBD 和 EMI，目标 RE4。

## 骨架合同

游戏蒙皮用 `cha000.skeleton.5`。网格里那份骨架只在和它一致时，静止姿势才不会被额外缩放。

规则：

1. 导入捐赠骨架后不要改骨骼编辑位置，不要给骨架物体留缩放。
2. `fit_to_skeleton()` 只改顶点：按头到脚的骨骼跨度放大网格，脚对齐脚骨，再按高度把前后位置收到髋、头、脚的 Y。
3. `align_arm()` 只绕世界 Y 转手臂，把前臂抬到和手骨同一高度，再按手骨距离缩放手臂长度。不要用最短弧 `rotation_difference`，那会从胸前绕，手贴在胸口。手部顶点不要再平移或逐节缩放，否则手腕会断开。手掌骨和手掌模型只差一个角度时，绕肘（`Forearm` 头）转动整条前臂骨，让手掌骨落到模型手掌上，网格不动；同一旋转写入 `cha000.skeleton.5` 的前臂骨。手指骨比模型长时，再从手腕把子骨按同一比例缩短到中指指尖，两套骨架用同一个比例。
4. 导出前强制 `arm.scale = (1,1,1)`、`arm.location = (0,0,0)`，并打印 `ARM_EXPORT`。
5. 网格物体如果是骨架的子级，缩放骨架会把网格一起缩放，看起来就像没缩放。要单独看骨架时，先保持世界变换再取消父子关系，并关掉 Armature 修改器的视口显示。

里昂骨架在米制、scale 1 时的参考位置：Hip `(0, -0.034, 1.029)`，Head `(0, -0.002, 1.524)`，L_UpperArm `(0.108, 0.010, 1.393)`，L_Hand `(0.571, 0.016, 1.401)`，L_Foot `(0.055, 0.033, 0.126)`。网格头和头骨的 Z 都应该接近 1.524。髋可以差一两厘米，不要为了这点去非均匀拉腿。

曾经把骨架物体缩到 0.885 再导出，网格内部骨架变矮，外部骨架仍是原高，游戏里整个人被拉长。那不是「变换没应用完」，是两套骨架不一致。

## 权重

只绑这些主骨：Hip、Spine_0/1/2、Neck_0/1、Head、两侧 Shoulder、UpperArm、Forearm、Hand、手指、Thigh、Shin、Foot、Toe。

不要绑 Tie、Tail、Knit、Twist、Help、Breast、Holster、Hip_s、Chain。

左右只看骨骼名后缀 `.L`、`_L`、`.R`、`_R`。不要按顶点找最近的骨头。PMX 名到 RE 骨的长词优先表在 `build_retarget.py` 的 `RULES`。

导入后：删掉没有顶点组的胶囊；`char.data = char.data.copy()` 再 `transform_apply`，否则多用户网格会失败。忽略 `mmd_edge_scale` 和 `mmd_vertex_order`。每个顶点留权重最大的 8 个。

靴子：主导骨是 Thigh 或 Shin、且 `z < 0.16` 的顶点，100% 给同侧 Foot，不给 Toe。不要把这条再改宽。

## 网格文件

和夕网格对齐过的头：1 个 LOD、1 套 UV、蒙皮 18、顶点格式 0。奥黛塔导出是 6 个材质。不要第二套 UV，不要顶点色。

导出前的过滤：

```python
parts = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 0 and o.vertex_groups]
```

`render_pose(view="side")` 会在 Hip、Spine_2、Head、L_UpperArm、L_Hand、L_Thigh、L_Foot 放半径 0.035 的 UV 球，默认 482 顶点，没有顶点组。过滤掉它们。侧视图 PNG 里仍能看到球，那只是预览，不代表进了游戏。游戏里不跟骨架走的球，就是这种球被当成 metal2 导出了。

当前带眼睛的网格大约 2653744 字节。没有眼睛层、只有 3 顶点 metal2 占位时大约 2582384 字节。这两个都能进游戏；眼睛正确的是更大的那份，并且必须配眼睛图集的 `metal2_ALBD`。

## 安装

`Get-Process re4` 有结果就不要复制。

复制网格到四个槽：

```
cha0\cha000\00\cha000_00.mesh.221108797
cha0\cha001\00\cha001_00.mesh.221108797
cha0\cha002\00\cha002_00.mesh.221108797
cha0\cha003\00\cha003_00.mesh.221108797
```

眼睛图集复制到游戏和 Fluffy 的 `Dimcirui\metal2_ALBD.tex.143221013`。

不要覆盖 14192 字节的 mdf。不要覆盖头发 mesh。装完告诉用户完全退出再开。

## 给用户看 Blender

脚本：`open_view.py`。必须是 UTF-8。贴图从 `manifest.json` 按文件名找，不要把中文名写死在被 PowerShell 改过的文件里。

- 导入网格，删掉 BBOX 和 Cube
- 身体、裙子、衣服、头发、脸分别接 `体.png`、`裙.png`、`肌.png`、`髮.png`、`颜.png`
- 用自发光把贴图接进材质输出，视口用 Material，否则用户会说没贴图
- 眼睛在文件里走 metal2 图集；这个预览脚本如果只挂了五张原图，眼睛预览可能仍不对，以游戏里的 `metal2_ALBD` 为准
- 骨架显示在前面，八面体骨
- 取消父子关系并关掉 Armature 修改器后，才能同时看到「未变形的顶点」和「scale 1 的骨架」
- 正面正交，把全身框进视图。启动画面会挡住，点视图再按 Home
- 截 Blender 窗口用 `PrintWindow`。`CopyFromScreen` 会截到最前面的浏览器。控制台窗口标题也含 Blender，不要截它
- 不要在脚本末尾退出 Blender

## 症状对照

| 看到的 | 原因 | 处理 |
|---|---|---|
| 游戏里还是夕，或只有碎片 | loose 没盖住，或游戏没退出；曾经用过打不进去的 pak | 确认四个 `*_00` 身体的大小就是新网格，完全退出再进 |
| 整个模型被拉长 | 网格骨架被缩过，外部 `cha000.skeleton.5` 仍是原高 | 顶点贴到原骨架上，导出时 `arm.scale = 1`，不要改 skeleton.5 |
| 骨架比模型高、没跟着缩放 | 只缩了顶点，或缩放骨架时网格是子物体被一起缩了 | 放大网格去贴骨骼；预览时先解除父子 |
| 脖子有个不跟着动的球 | 侧视 UV 球被导出成没有权重的 metal2 | 导出过滤必须要求 `vertex_groups` |
| 进游戏没颜色、发灰 | 网格材质不是那 6 个名字，或少了 metal2 | 按 mdf 顺序补齐六个名字 |
| 身体发绿 | 夕的 NRRC 还在 | 换平坦 NRRC，不要重写 mdf |
| 眼睛是肉色或脸的图案 | 瞳、目光被并进 jin，采样了 `颜.png` | 眼睛进 metal2 图集并改 UV；同位置多层不要去重 |
| 手臂贴在胸口 | 手臂按最短弧旋转，从身体前方绕过去 | 只绕世界 Y |
| 胸被压扁 | 调用过 `tuck_chest` | 不要再调用 |
| 脖子拉开、下巴破 | 脖子重绑 | 保持关闭 |
| Blender 里没模型或没贴图 | `open_view.py` 的中文路径被 PowerShell 写坏，或停在启动画面 | 用编辑器重写脚本，点进视图 |
| 导出日志有材质但游戏没有 | 游戏仍开着，或只改了 Fluffy 原件没改游戏 `natives` | 退出游戏后复制到游戏目录 |

## 已放弃的脚本

不要再安装这些的产物：`build_weighted.py`、`build_full.py`、`build_auto.py`、`build_segment.py`、`build_mdf.py`。当前只用 `build_retarget.py`。

## 改完要核对的日志

```
FIT scale ... arm (1.0, 1.0, 1.0) head ... bone ... 
ARM L_ ... 
ARM R_ ...
ARM_EXPORT (1.0, 1.0, 1.0)
SLOT metal2 瞳.png
ORDER 0 body
ORDER 1 metal2
ORDER 2 hei
ORDER 3 dress2
ORDER 4 jin
ORDER 5 yifu
Materials (6):
body / metal2 / hei / dress2 / jin / yifu
EXPORT {'FINISHED'}
EYE_TILE 瞳.png
EYE_TEX {'FINISHED'}
```

然后看 `rest.png`：正面 T 字、没有漂在脖子上的球。`eye_atlas.png` 里要能看见紫色虹膜和高光，不只是脸的皮肤。确认 `re4` 没在运行再复制。
