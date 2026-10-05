# RE4 里昂←奥黛塔换模：全案交接总结（给下一个 AI）

日期：2026-10-06。目标：把 `C:\modemake\【奥黛塔】_by_原神_57404140f0067f5fef7860a9539de39f\奥黛塔.pmx`（MMD 模型，约 1.55m）替换进《生化危机4 重制版》Steam 版的主角里昂。**用户要求保持奥黛塔原始身高（不要拉高到里昂的 1.81m）。**

## 一、环境与资产（全部在本机）

- 游戏：`C:\Program Files (x86)\Steam\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4\`（re_chunk_000.pak 57.8GB + patch_001~006）
- 工具：`C:\my_data\re4_modding\tools\` — REE.Unpacker.exe / REE.Packer.exe（Ekey，配 Projects/*.list 清单）、Blender 自带 python
- Blender 4.2.23 LTS（`C:\Program Files\Blender Foundation\Blender 4.2`），已装扩展/插件：MMD Tools v4.5.14（bl4.2 版）、RE Mesh Editor **V0.61**（打了 3 处 headless 补丁，见下）、Modding-Toolkit v2.8.2
- 运行目录：`C:\modemake\odette_re4\run_20261005_2030\` — 全部脚本 + 84GB 按哈希命名的全量提取 `game_extract\__Unknown\` + 按清单命名的 `game_named\`（stm 清单覆盖的部分）
- 游戏内已装：`re_chunk_000.pak.patch_007.pak`（我们的测试包）、REFramework v1.5.9.1（dinput8.dll + reframework/ 目录，用户已启用 Loose File Loader）
- **恢复原版**：删 patch_007.pak（可留 REFramework）

## 二、管线（已全部建成并可用）

`build_swap.py`：PMX 导入(MMD Tools, scale=0.08) → 与里昂 donor mesh 对齐（脚底/XY，scale=1.0 保持原身高）→ Data Transfer 权重迁移（**必须先按里昂 123 根骨骼在目标网格上预建同名顶点组，NAME 映射不会新建组**）→ 权重快照重建（只留里昂骨骼名、每部件 top-32、归一化、无权重顶点就近骨骼兜底）→ 49 材质合单材质 + 4096 UV 图集 → 按 49 个原版子网格名 1:1 命名 → `re_mesh.exportfile`。
`build_blanks.py`（隐形件：几何缩至髋部点）、`make_tex_surgery.py`（按原版 mip 结构重组贴图载荷）、`patch_f1c.py`、`build_roundtrip.py`（纯往返+缩放标记）、`build_stepB.py`（权重僵直测试）。
tex 生成：Modding-Toolkit `texconv_native.convert_to_dds` + `tex_file.write_tex_from_dds`（RE4 tex 版本 143221013）。

## 三、游戏资产结构（实证）

- 里昂（当前版本）= `natives/stm/_chainsaw/character/ch/cha0/cha000/`：`00/cha000_00.mesh.221108797`=身体衣裤基底（无头，49 子网格，8.7MB）、`10/cha000_10.mesh`=头脸、`20/cha000_20.mesh`=长发、`11/12/21/50`=手脚件、`cha003/00`=夹克、另有 cha001/002/1a 变体；每 mesh 配多个 mdf2 变体（00,00b~00f=损伤/状态）。**注意 cha0≠玩家已 100% 实证（隐形件实验），早期网上资料说 chc0 是错的（那是触手怪）**。
- 2024 年的 mod 用 `natives/STM/sectionroot/character/player/pl0000/` 路径 + tex v34/v10 —— 当前游戏 pak 里 33,763 张 tex 全是 v143221013、零 v34 → **旧版布局已失效，那些老 mod 在当前版本不工作**（夕·浮生听风 mod、RPD 贴图 mod 实测均不生效）。
- `RE4_STM_Release.list`（Ekey 清单）只覆盖 stm 段、**不覆盖 sectionroot**；全量提取时非清单条目进 `__Unknown\<哈希>`。4,152 个 v220822879 的 mesh 和 33,763 张 tex 在其中未命名（**是否与玩家相关未定，注意 tex 魔数是 `TEX\0` 不是 `TEX_`**）。
- mdf2 不内嵌贴图路径字符串（哈希引用）；mesh 内嵌材质名（Group_N_Sub_M__材质名 的命名来源）。

## 四、实验结果（按时间序，全部经过游戏内验证）

| 实验 | 结果 |
| --- | --- |
| patch_007 v1（79,598 顶点单网格身体 + 隐形件 + tex） | 里昂身体在、**头没了**、发型变化 |
| 移除头隐形件 | 头回来（短发——长发件隐形所致）|
| 50 个头部贴图路径全部品红（普通+streaming） | **配色完全不变** |
| 夹克贴图品红（含 streaming） | 不变 |
| 夕 mod 原大写路径打包 patch_009 | 不生效 |
| 夕 mod 小写化重打包 | 不生效 |
| 夕 mod 仅两个 mesh 打包 | 不生效 |
| RPD 贴图 mod（2024，sectionroot/v34）打包 patch_008 | 不生效 |
| REFramework LFL 启用 + 37 个松散文件 | LooseFileLoader 构造但**拦截数为零**（RE4R 不走它的钩子）|
| **纯往返 + 1.05×缩放**（唯一改动=几何位置） | 用户称"好像大一点"（弱信号）|
| 纯往返 + 1.5× | 用户只报告"变长发"（因移除了长发隐形件），**未报告变大** |
| **纯往返 + 2.0×缩放**（pak 里只有这一个文件） | **"没有变大" —— 几何修改被拒！** |

## 五、关键矛盾（下一个 AI 的切入点）

隐形件（原版 mesh 经导出器重写+缩放）**能生效**，而纯往返放大 2 倍的**同管线产物不生效**。两者差异只剩：
1. 隐形件缩到极小（视觉不可见）——**有没有可能"生效"是假象**：如果导出器**根本没把 matrix_world 烘进顶点**，隐形件=原样文件，则"无头/短发"另有原因（最大嫌疑：当时包里的**无效 tex 破坏了角色材质链**，或 LOD0-only 重写破坏流式 LOD 结构）；
2. 若隐形件确实生效（缩放烘进去了），则 2× 不生效与之一致矛盾，需检查 cha000_00（49 子网格）与 cha000_10/20（1~2 子网格）在引擎处理上的差异。

**建议的第一个实验**：把隐形件改为"放大 2 倍"而非缩小（cha000_20 长发放大 2 倍）——如果头发变大 = 缩放可烘、几何修改可用（与 2× 身体不生效矛盾→查 49 子网格 vs 1 子网格差异）；如果头发无变化 = 隐形件从来只是"原样文件"，一切"生效"证据要重新解释，重点转向 **tex 破坏材质链**假说和 **LOD 结构**假说。
**第二个实验**：原版文件 vs 导出文件二进制 diff（导出时 `exportAllLODs=False`，原版 8.7MB→往返 6.4MB，**先试 `exportAllLODs=True`** 且用"导入时 importAllLODs=True"拿全 LOD）。
**第三个实验**：REE.Packer 自回读已验证 mesh 条目在 pak 内正确；对 tex 条目做同样自回读；再对照一个"当前版本可用"的 mod（Nexus 上 2025/2026 年更新的、明确标注支持当前游戏版本的）——2024 年的 mod 全部不可作为参照。

## 六、其他要点

- RE Mesh Editor headless 三补丁：`__init__.py` 4 处 `console_toggle` 加 `if not bpy.app.background` 守卫（否则段错误）；`modules/mesh/blender_re_mesh.py` NoWeightsOnMesh 检查降级为警告（`[MT-PATCH]` 标记，克隆对象丢组误报）。
- tex 头字段表：0x08=w、0x0A=h(u16)、0x0E=imageCount、0x0F=imageMipHeaderSize(mip数×16)、0x10=format(**RE4 实测=99，两边一致**)、0x1C=未知标志(原版 0x501 普通槽/0x500 streaming 槽，已复制仍不生效)。原版载荷=裸 BC7 无压缩魔数，尺寸账精确对平（1024²+512²=1,310,720+72 头）。
- 用户偏好：奥黛塔保持原始身高 1.55m（明确要求过"不要变高"）。
