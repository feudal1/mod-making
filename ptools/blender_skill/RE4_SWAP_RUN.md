# RE4 里昂 ← 奥黛塔 PMX 换模运行报告（2026-10-05）

**本文件是当晚前半段记录，结论已被推翻。** 最终状态、实验矩阵和下一步见 [`RE4_HANDOFF.md`](RE4_HANDOFF.md)（2026-10-06）。不要按下面「mod 已安装 / chc0 / zzz_ 前缀 pak」去装游戏：任意命名 pak 不加载；里昂是 `cha0` 不是 `chc0`；2× 几何往返未被引擎采用，换模未通关。

**mod 已安装**：游戏根目录 `zzz_odette_leon.pak`（27MB，23 文件）。启动游戏选里昂默认装束即可看到奥黛塔。卸载 = 删该 pak。

## 成品内容

- `chc000_00_00.mesh`（里昂裸体基底+剧情变异态）→ 整体替换为奥黛塔全身（79,598 顶点，含衣服头发，单材质 Body_Mat + 4096 图集）
- 头（10_71/70/72）、发型（10_00..03、90、99）、默认夹克（40_00..72）、00_71/72 共 **19 个 mesh 几何体缩至髋部一点**（保留原结构/权重/材质，引擎兼容且不可见）
- 贴图同路径覆盖 3 个：`chc000_00_00_body_albd/atoc/nrmr.tex.143221013`（albd=奥黛塔图集 BC7+mip；atoc=白；nrmr=平坦法线）
- **mdf2 完全不动**（社区标准做法：材质槽绑定原名，贴图按原路径覆盖）

## 关键结论（踩坑记录）

1. **RE4R 角色文件结构**：`natives/stm/_chainsaw/character/ch/chc0/chc000/`，`chc0`=里昂，文件夹 `00`=裸体基底（自带剧情触手/破损状态子网格），`10`=头/发，`30/40/50`=服装（40=默认夹克），`chc001..004/070/0z1`=特殊模型。
2. **基础 pak（57.8GB re_chunk_000.pak）不含 DLC 服装**——40/10 系列在补丁 pak 里；REE.Unpacker 用完整 `RE4_STM_Release.list` 才能把全部条目按名字提出（自定义过滤清单会导致其余文件变 `__Unknown/<hash>` 堆）。
3. **Blender headless 调 RE Mesh Editor 必须禁 console_toggle**：该插件在导入/导出前后调 `wm.console_toggle`，`--background` 下 GHOST 空指针段错误且 try/except 拦不住（C 层崩溃）。已给 `RE_Mesh_Editor/__init__.py` 4 处调用打后台守卫补丁；`showConsole` 偏好关掉不够保险（read_homefile 等会重置）。
4. **模块级 `next()` 的 StopIteration 会让 Blender 静默退出**（无 traceback 无 crash dump）——headless 脚本里所有 `next()` 必须 try/except。
5. **RE Mesh Editor 脚本化调用约定**：
   - 导入：`bpy.ops.re_mesh.importfile(filepath=…, directory=…, files=[{"name":…}])`——只传 filepath 会静默导入 0 个物体。
   - 导出：mesh 物体放进**导入时自建的 `.mesh` 集合**（骨架也要链进去），物体名 `LOD_0_Group_N_Sub_M__材质名` 决定材质绑定；`targetCollection=集合名`。
   - 空部件不要删成空集合（"No Meshes In Collection" 报错），把几何缩成点最稳。
6. **贴图转换**：Modding-Toolkit `core.texconv_native.convert_to_dds(png, "BC7_UNORM_SRGB", outdir)` + `core.tex_file.write_tex_from_dds(dds, 143221013, out)`（RE4 tex 版本 143221013）；RE Mesh Editor 自带 Texconv 类只支持 tex→图片方向。这些模块 import bpy，必须在 Blender 内跑。
7. MMD Tools（bl4.2 扩展版）导入 PMX：`bpy.ops.mmd_tools.import_model(filepath, scale=0.08)`；对象在隐藏集合里，join 前要先全部 link 到场景根集合并 unhide。
8. 对齐：PMX ×0.08 后按身高比例 1.1167 缩放、足底/XY 对齐 donor；权重用 Data Transfer（VERT 域 VGROUP_WEIGHTS，POLYINTERP_NEAREST）从里昂合并体迁移；未加权顶点按最近骨骼兜底。

## 局限（v1）

- 手臂姿态旋转未生效（PMX 顶点组名与骨架名不一致，选择 0 顶点）——站姿相近影响不大，后续可修
- 只换了默认装束链路；游戏内切换其他服装（休闲/英雄/反派等）会显示里昂原装
- 面部无表情动画；裙摆无物理（绑腿部骨骼）
- 若游戏内贴图/材质异常，需解析 `chc000_00_00_00.mdf2.32` 确认 Body_Mat 实际采样器

## 攻坚补记（2026-10-05 深夜，未通关）

1. **里昂是 `cha0/cha000` 不是 `chc0`**（chc0=触手怪；依据：RE Mesh Editor 作者源码测试注释 + face/eye 贴图）。部件：`cha000_00`=身体衣裤基底（无头，49 子网格）、`10`=头脸、`20`=长发、`11/12/21/50`=手脚件、`cha003`=夹克（ jacket 贴图）。
2. **RE4R 只认 `re_chunk_000.pak.patch_00N.pak` 补丁链**：任意命名 pak 和松散 natives 都不加载。把 mod 包命名为 `patch_007.pak` 后 mesh 覆盖立即生效（隐形件测试通过：无头/短发）。
3. **自制身体 mesh + 自制 tex 始终被引擎整体回退**（官方贴图+官方身体），已排除：顶点超限（拆 49 子网格）、材质重名（复用原版材质序列）、组号重编（1:1 原版子网格名）、tex 未压缩/尺寸/mip 结构（字节级复刻原版 2mip/4mip streaming 配对）、路径大小写。mesh 文件回读验证完全有效。**下一步**：下载 Fluffy Mod Manager 装一个已知可用的 RE4R mod，diff 其安装产物（pak 格式/文件布局）找差异；或解析 mdf2 精确材质绑定。
4. **DataTransfer 坑**：`layers_vgroup_select_dst="NAME"` 只映射已存在组、不新建——迁移权重前必须先按目标骨骼在目标网格上建全顶点组，否则迁移是空操作。
5. **导出器 headless 补丁**：`RE_Mesh_Editor/modules/mesh/blender_re_mesh.py` 的 NoWeightsOnMesh 检查已降级为警告（`[MT-PATCH]` 标记；其克隆对象 `new_from_object(evaluated)` 路径丢顶点组导致误报，实际权重都在）。
6. 本机 tex 生成两个工具都产未压缩全 mip 链；原版 tex 是 streaming 分片（普通槽=低 mip 如 [1024,512]，streaming 槽=高 mip 如 [4096,2048,1024,512]，字节账精确对平）。`make_tex_surgery.py` 可按原版 mip 结构重组载荷。
7. **REFramework 实测（v1.5.9.1 RE4.zip）**：注入成功（dinput8.dll 方式），Loose File Loader 勾选 Enable 后 `reframework_loose_files.txt` 只有 constructed 一行、**拦截数为零**——RE4R 的 IO 没走 REFramework 钩的路径，松散加载在 RE4R 上此路不通。REFramework 的价值在 `re2_framework_log.txt`（77k 行运行日志）和后续版 LooseFileLoader 兼容性。
8. tex 头字段表（file_re_tex.py TexHeader）：0x08=w u16、0x0A=h u16、0x0C=depth、0x0E=imageCount、0x0F=imageMipHeaderSize(mip数×16)、0x10=format(RE4 实测=99，非标准 DXGI，两边一致)、0x1C=未知标志（原版 0x501/0x500，已复制仍不生效）。
9. **下一步候选**：①让用户从 Nexus 下载任一个小型 RE4R 里昂 tex mod（有账号即可），diff 其 pak/tex 与我们的产物；②解析 mdf2（RE Mesh Editor 的 mdf 导入把数据存场景属性组，需读其源码取引用表）确认材质→贴图引用方式；③查 REFramework issue 区 RE4 LFL 兼容性/换 nightly 版。
10. **★决定性突破（对照样本 diff）**：用户提供的 `Leon RPD - 4K Textures` mod 揭示 RE4R 玩家资产真身路径 = `natives/STM/sectionroot/character/player/pl0000/pl0000/`（还有 x64 段变体）——**RE4_STM_Release.list 完全不覆盖 sectionroot 树（grep=0）**，之前所有 cha0/chc0 路径都是弯路。玩家 tex mod 名 = `pl0000_body_albm.tex`（albm 不是 albd！）；该 2024-08 mod 用 tex v34/x64 v10，但当前游戏 pak 里 33,763 张 tex 全是 v143221013 → 玩家资产就在 `game_extract\__Unknown\`（83GB 按哈希命名的堆）里：4,152 个 mesh 全是 v220822879（=RE4 实机版，区别于 _chainsaw 的 v221108797）、33,763 张 v143221013 tex。**下一步 = 用 RE Engine 公开哈希算法（CRC64 系，RE-Tool 等开源实现）把候选路径（pl0000_XX.mesh.220822879 等）算哈希对上 __Unknown 文件名反查真名**。mdf2 不内嵌贴图路径字符串（哈希引用）。Fluffy 的 RE4R mod = 松散 natives 结构 + modinfo.ini（NameAsBundle）。

## 产物位置

- mod 包：`C:\modemake\odette_re4\run_20261005_2030\zzz_odette_leon.pak`
- 脚本：同目录 `build_swap.py`（换模）、`build_blanks.py`（隐形件）、`make_textures.py`（tex 转换）、`inspect_*.py`/`render_*.py`（侦查）
- 命名提取的游戏资源：`game_named\`（84GB，后续做 RE4 mod 直接用，勿删）；`game_extract\`（哈希名堆，84GB，可删）
- 工具：`C:\my_data\re4_modding\tools\`（REE.Unpacker/Packer + Projects 清单）、Blender 扩展 MMD Tools + RE Mesh Editor(0.61 打补丁) + Modding-Toolkit
