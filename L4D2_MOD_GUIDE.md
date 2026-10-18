# 求生之路 2：成品 mod 移植 / PMX 换人指南（给 AI）

美咲（DOAXVV，3DM 下载的 bill.vpk 成品 mod）替换 Nick 这条线已经走通。以后做 L4D2 角色替换，
按本文做，不要从「找 studiomdl / 猜 Crowbar 命令行 / PMX 重绑」重新试。
事实来源是仓库 `ptools/l4d2_mod/`：`port_body.py`（SMD→SMD 绑定迁移）、`crowbar_decompile.py`
（pywinauto 驱动 Crowbar 界面）、`build_misaki_nick.py`（本次装机驱动，路径是机器本地的，改常量复用）。
仓库里另有 `build.py`（另一台机器的 PMX→Rochelle 流程），思路一致：SMD 参考 + 改 QC + studiomdl + VPK。

## 用户要的结果

- 用现成 L4D2 成品 mod（vpk）里的模型，从原槽位（如 Bill/survivor_namvet）移植到目标槽位（Nick/survivor_gambler）。
- 材质用原 mod 自带的 VTF/VMT，不重做贴图。
- 动画、物理、第一人称手臂全部沿用目标槽位原生文件，只换网格。

## 绝对不要做

- 不要找 Crowbar 的无头命令行——0.74 根本没有。`App.vb`/`MainForm.vb` 里只有「把文件拖进窗口」
  和 `/settings=`。反编译用 `crowbar_decompile.py`（pywinauto 点 UI）。
- 不要用 steamcmd 匿名装 L4D2 Authoring Tools（appid **563**，563520 是个恋爱小说游戏）。
  匿名 + `app_license_request` 都会 No subscription。让用户在 Steam 客户端点一次安装，
  `studiomdl.exe` 会出现在 `Left 4 Dead 2\bin\`。
- 不要把 `left4dead2\pak01_dir.vpk` 当唯一资源包。`anim_gestures.mdl/.ani` 在 `update\pak01_dir.vpk`
  里，`anim_gambler` 两个包都有。QC 的 `$includemodel` 写什么就去找什么。
- 不要把编译产物留在游戏目录。studiomdl 按 `$modelname` 直接写 `left4dead2\models\...` 的松散文件，
  会盖住 VPK 原版。流程必须是：编译 → gather → 打进 addons vpk → 删松散文件（含 staged 动画）。
- 不要漏掉 vpk 里材质的 `mlui2022` 前缀层。打包路径 = 相对 `materials\` 的完整相对路径，
  少一层进游戏就是无贴图。
- 不要按顶点坐标猜网格合并。同一反编译里的多个 body SMD（head.smd + shenti.smd）共用一套 nodes，
  直接拼三角形块，且必须拼在第一个 `end` 之前。
- 两边 SMD 顶点行都能解析出 0 个三角形时，先查合并/解析，不要怀疑骨骼。

## 路径（本机）

| 用途 | 路径 |
|---|---|
| 游戏 | `F:\SteamLibrary\steamapps\common\Left 4 Dead 2`，本体在 `left4dead2\` |
| studiomdl | `Left 4 Dead 2\bin\studiomdl.exe`（Authoring Tools 装完出现） |
| Blender 4.2.23（本管线其实用不到，PMX 流程才要） | `C:\modemake\tools\blender-4.2.23-windows-x64\`，BST + mmd_tools 已装进 `%APPDATA%\Blender Foundation\Blender\4.2\scripts\addons\` |
| Crowbar 0.74 | `C:\modemake\tools\Crowbar_0.74\Crowbar.exe` |
| texconv（PMX 流程转 VTF 用） | `C:\modemake\tools\texconv.exe` |
| steamcmd | `C:\modemake\tools\steamcmd\` |
| 项目工作目录 | `C:\modemake\l4d2_nick\` |

网络注意：GitHub API/raw 会间歇被重置，git clone github 基本必挂；
`codeload.github.com` 的 zip、jsdelivr、TUNA 镜像可用。7z 解压用 `tools\7zr.exe`。

## 流程（成品 mod 移植线）

1. **解 vpk**：`vpk` 库（Blender 自带 python 里已 pip install）。`p.read_index()` 后按前缀
   `p.get_file(k)` 解到工作目录。目标 mod（bill.vpk）里有 `models/survivors/survivor_namvet.*`、
   `models/weapons/arms/v_arms_bill.*`、材质、addoninfo。
2. **取原生参考**：从游戏 `left4dead2\pak01_dir.vpk` 解出目标槽位模型（survivor_gambler.*、
   v_arms_gambler_new.*）+ 材质目录留档。
3. **Crowbar 反编译 4 个模型**（美咲身体/手臂 + 原生身体/手臂）。输出命名规律：
   反编译目录下 `<名字>_model_merged.smd`（或拆件的 `head.smd`+`shenti.smd` 等）、原 QC、
   `_physics.smd`/`ragdoll.smd`。GUI 自动化控件：`DecompileTabItem` →
   `MdlPathFileNameTextBox`/`OutputPathTextBox` → `DecompileButton`，完成判断轮询
   `DecompilerLogTextBox` 文本稳定。
4. **合并拆件**：`build_misaki_nick.py: merge_bodies()`，拼进 head 的 triangles 块内。
5. **绑定迁移**：`port_body.py retarget(src, ref, out)`。原理：两个反编译 SMD 都带完整绑定姿态，
   对每个同名骨算 `W_dst·W_src⁻¹` 精确变换顶点；源独有骨（美咲 54 根头发/裙子/辅助骨）沿父链
   挂到最近的可动祖先（发骨→Head1 等），报告 `attached_bones`；零丢权重才算过。
   美咲(117 骨) → Nick(78 骨) 共享 61；手臂 53/53 全共享。
6. **改 QC**：以目标槽位原生 QC 为底，excise `$model`（含眼球/flex 块）、`$bodygroup`、`$lod`、
   `$texturegroup`、`$mostlyopaque`、`$forcephonemecrossfade`；`$modelname` 后插
   `$body "survivor" "<移植.smd>"`；多条 `$cdmaterials` 只留一条换成原 mod 材质路径
   （保留原 mod 的大小写风格没问题，引擎查找不分大小写）。`$definebone`、`$includemodel`、
   `$collisionjoints` 全部保留——动画和碰撞都是 Nick 自己的。
7. **studiomdl 编译**：`studiomdl -game <left4dead2> -nop4 <qc>`，cwd 设在 studiomdl 所在 bin。
   编译前把 `$includemodel` 引用的 anim/gestures mdl+ani 从 vpk 解到 `left4dead2\models\survivors\`
   临时放着，编完删。
8. **打包装机**：模型 7 件（身体 mdl/vvd/vtx/phy + 手臂 mdl/vvd/vtx）+ 材质（相对 materials\ 的
   全路径）+ addoninfo.txt 打成单个 vpk 写进 `left4dead2\addons\<名>.vpk`，并在
   `addons\addonlist.txt` 里追加一行 `"<名>.vpk" "1"`。删松散模型。

## 校验清单

- 移植报告：`dropped_weight == 0`，`shared_bones` 数量符合预期。
- 移植后 bbox 要贴合目标骨架（美咲 → x ±18.8 / z -0.5~72.1，Nick 原版 x ±19 / z 0~73）。
- **网格形状拿 Blender 导 SMD 渲一张图确认**（`render_smd.py` 思路：BST 导入 + Workbench 相机渲染）。
  美咲最终渲染 = 女性、马尾、短上衣短裤，才是对的。
- 编译日志：两个 QC 都 `Completed`，身体 mdl 约 43 万字节；原版 Nick mdl 40 万字节、版本 49，
  自己编的也是 49（`studiomdl` 来自 Authoring Tools，版本自动一致）。
- 进游戏前让用户完全退出再开 L4D2（和 RE4R 一个道理，文件被占用读的是旧的）。

## 已确认的事实（2026-10-17 美咲联机调试）

- **SMD 骨架帧 == 编译 mdl 绑定，逐骨差 0.0000**。`smd.py` 的 ZYX 约定是对的；
  反倒是 `$definebone` 的欧拉轴映射不可靠（对 4 根骨吻合、全链不吻合），别用它推绑定。
  `port_body.retarget(src, ref, out, src_mdl, ref_mdl)` 用编译 mdl 解析绑定（`mdl_bones`），
  `bone_matrices` 的帧做备胎也完全等价。
- 引擎里「粉黑棋盘格假人」= **模型没加载**，不是贴图问题；假人偏瘦、看着像男的，别被它带偏。
- **L4D2 不读松散模型文件**（materials 松散可以）。模型必须进 vpk；
  自研 `vpk.py` 打的 vpk：模型能加载、材质条目引擎不认（原因未查清，Valve 系工具没有无头替代）。
- **当前装机组合（经游戏内截图确认能出完整带贴图美咲）**：addons\misaki_nick.vpk（自研打包）
  ＋ left4dead2\materials\mlui2022\ 松散材质 ＋ left4dead2\models\ 松散模型。
  用户提供的状态报告在不同时机会互相矛盾（棋盘假人 / 贴图变了模型没变 / 有贴图没模型），
  复现和归因见「待查」。
- **换模型与换衣服贴图是同一次安装。** 网格进 addon vpk（`build_misaki_nick.py` 的移植网格、
  `build.py` 的 PMX 网格、`build_cat_producer.py` 的低模）。衣服 VTF/VMT 由
  `vpk.install_loose_materials` 写到 `left4dead2\materials\`。三条打包脚本都会打 vpk，
  并顺手把贴图松散装上；只打进 vpk 的材质引擎不认。

## 待查

- 用户报「有贴图没模型」：组合状态下第一人称手臂/身体的可见性尚无截图定位。
  下一步：自己开 `+map c1m1_hotel +sv_cheats 1 +thirdperson` 截第三人称和第一人称各一张，
  区分「身体网格缺失子集」还是「视点问题」；Crowbar Pack 的 GUI（Pack 页
  InputPathFileNameTextBox/OutputParentPathTextBox + PackButton）可作为打包备胎，
  但键盘输入填充在 WinForms 上不稳定。

## 症状对照

| 看到的 | 原因 | 处理 |
|---|---|---|
| 解析出 0 三角形 | 拼接块在 `end` 之后，或 `read_triangles` 的状态分支写反 | 材料行判断用 `len(parts)>=10`，拼块放进第一个 `end` 前 |
| 全身缩成一团 / z 只有几十 | 只读到了 head 件，shenti 被丢在 `end` 后 | 同上，修合并 |
| 头发/裙子掉到骨盆 | 源独有骨权重被丢 | 用 port_body 的祖先回退（anchor），别直接 drop |
| 编译报缺 anim/gestures | `$includemodel` 引用的文件不在搜索的 vpk 里 | gestures 在 `update\pak01_dir.vpk`；两个包都搜 |
| 粉黑棋盘格假人 | 模型文件没被引擎加载（不是贴图问题） | 确认 vpk 挂载（addonlist）＋文件齐全；松散模型 L4D2 不认 |
| 材质全错但模型形状对 | vpk 材质条目引擎不读（自研 vpk.py 的坑） | 打包脚本已调用 `install_loose_materials`；缺了就再跑一遍对应的 build |
| steamcmd No subscription | 免费工具也要账号 license | 让用户在 Steam 客户端点装 Authoring Tools（appid 563） |
| Crowbar 跑了没产物 | 指望命令行反编译 | pywinauto 走 GUI，脚本在 `ptools/l4d2_mod/crowbar_decompile.py` |
| HLMV 报找不到 gameinfo.txt | -game 参数没带引号（路径含空格被截断） | Start-Process 的 ArgumentList 每项自带引号 |

## 和另一台机器 PMX 流程的关系

`build.py` 那条线：PMX → Blender（mmd_tools）自动对位 → SMD → texconv 转 VTF → 同样的
QC/studiomdl/VPK 尾巴，目标 Rochelle，路径是那台机器的（G:\SteamLibrary、D:\blender）。
如果以后做「MMD 模型 → L4D2」，把它的 `prepare()`（PMX 材质→VTF/VMT）接上本线的
`port_body` 之后的尾巴即可，骨架映射表在 `fo4_mod/pmx.py` + `l4d2_mod/export_body.py`。


## 2026-10-18 祀 / Rochelle 绑定与贴图修复

- 入口：`python -m ptools.l4d2_mod.build_si_producer`；本机源 PMX 在 E:\mod_make，游戏在 G:\SteamLibrary，工作目录 C:\modemake\l4d2_si。
- PMX 贴图优先按模型内相对路径精确查找，不得让 other tex 的同名图片覆盖 textures；缺失或歧义立即报错。manifest 记录真实来源。
- mmd_tools 已将 PMX UV 转成 Blender 坐标；写 SMD 直接输出 UV，不能再翻转 V。Blender Source Tools 的 SMD exporter 同样直接写入 loop UV。
- 保留最多三骨混合权重及手指映射。禁止把全身压成单骨权重，禁止只给上臂做平移。
- **后续用户纠正：身体必须保留祀原始身形，骨架适配网格。旧版按 Rochelle 肢段长度变形身体的方案被否决。** 第三人称使用下述 source_proportions 模式；第一人称独立适配。
- 本次身体 60,586 三角形、手臂 20,727 三角形；两份 QC 编译完成。检查绑定起终点、混合权重归一化、手指权重、有限坐标及材质路径，并查看正侧面渲染。游戏里的持枪、跑动和蹲伏仍须实测。


### 祀原比例骨架（替代上一版身体拉伸方案）

- `build_si_producer.py` manifest 设置 `body_binding: source_proportions`。身体顶点只做统一缩放、转向和整体落地，不按骨骼缩放、旋转或平移顶点。
- `export_body.fit_skeleton_to_mesh` 把原生 Source 骨骼关节点移到祀的关节点；保留躯干/四肢原生旋转轴、骨名、层级、顺序；手掌与手指的 bind 旋转需按祀手型调整（见下）。中间 Spine2 插值，辅助骨随父关节移动。
- 导出 `si_native_reference.smd` 和 `si_proportions.smd`，两者只允许位置不同，旋转必须相同。`proportions.patch_proportion_qc` 同步 `$definebone` 位置，并添加 subtract 原生参考、predelta autoplay 的位置补偿。不能只改 SMD 头，否则 QC 锁定的 definebone 会覆盖它；也不能缺省动画补偿。
- 碰撞网格的刚性 v1 SMD 顶点无 links 字段，须按单骨权重解析。空碰撞网格立即报错。碰撞形状按关节位置迁移；ragdoll 使用祀骨架参考。
- 验收：三项 unittest 覆盖碰撞迁移、空碰撞拒绝、旋转差值拒绝；源顶点与输出位置哈希一致、网格变形量为 0；编译后 79 骨关节位置误差不超过 0.002；编译模型的 proportion sequence 具备 autoplay/delta 标志；VPK 含 phy。每次构建安装前自动核查。
- 原始身形指 PMX 经既有简化流程后的形状；本次不更改之前的减面设置。静态预览已检查，真实持枪、跑动、蹲伏、脚底 IK 仍以游戏实测为准。


### 握枪修复：绑定朝向与比例动画必须分开

- 上版只适配关节点而保留所有原生骨轴，祀的掌向相对原生手掌有约 39.63 度偏差，导致枪柄与手掌错位。`fit_grip_axes` 由手腕→中指根及食指根→小指根建立掌面，分别适配左右手和手指关节轴，不改变网格、体型或肢段长度。
- `si_bind.smd` / 身体 SMD 保存按祀手型调整的绑定朝向；`si_proportions.smd` 取相同的本地位置、保持原生旋转，以维持位置补偿动画的旋转差值为零。不能再把这两种参考骨架合用。QC definebone 位置/旋转以 bind 为准。
- 武器、弹匣、枪栓子骨骼按新手掌矩阵整体迁移，保留原生手掌局部的握持变换。碰撞骨架同步刚体旋转。
- 验证：4 项 unittest；编译 79 骨位置及旋转矩阵；包内武器骨相对手掌矩阵；参考姿态双手掌向对齐；身体顶点位置哈希不变。原版动画的运行时结果仍需进游戏实测。
