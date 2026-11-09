# GTA5 传承版 AI 同伴 ped mod — 交接文档

日期：2026-11-06。状态：**基础设施已打通，卡在 ped 模型文件内容**。

## 目标

把 MMD PMX 角色做成 GTA5 Legacy（传承版）的 add-on ped，供 Story Mode ScriptHookV 插件 `GameBuddyStory.asi` 当 AI 同伴使用。要求：不改基础游戏 RPF、保留 PMX 原比例、GTA5 退出后安装、保留备份。

## 环境

- 游戏：`G:\SteamLibrary\steamapps\common\Grand Theft Auto V`，**Legacy 1.0.3889.0**（GTA5.exe；GTA5_BE.exe 只是 BattlEye 启动器，非增强版）
- 加载器：`RageOpenV.asi`（源码在 `work/RageOpenV-source`）+ `ScriptHookV.dll` 1.0.3889.0 + `GameBuddyStory.asi`
- 同伴配置：`GameBuddyStory.ini` → `[Companion] model = makima`；日志 `GameBuddyStory.log`
- RageOpenV 日志：`RageOpenV.log`（关键诊断源）
- 自定义 DLC：`newmods/dlcpacks/<pack>/dlc.rpf`，注册表 `newmods/common/data/dlclist.xml`
- 用户元数据（备用）：`Documents\Rockstar Games\GTA V\UserMods\ap_m.xml`

## 已确认的架构事实

1. **RageOpenV 只是文件重定向器**，不是 DLC 加载器。它把 `newmods/` 挂成 `mods:/`，并把 `mods:/dlcpacks/` 挂成 `dlcpacks:/`。dlclist.xml 条目 `dlcpacks:/<pack>/` 由**游戏原生 DLC 系统**处理：打开 dlc.rpf → 读 setup2.xml → 按 contentChangeSetGroups 注册 → 挂载 PEDSTREAM/PED_METADATA。
2. **RageOpenV.log 两遍处理**：第一遍（约开机 +15s）对所有 dlclist 包 GetAttributes+OpenArchive 探测；第二遍才是真正挂载。未加密/不合格的包只出现在第一遍。
3. **零售 DLC 格式**（以 `update/x64/dlcpacks/mp2025_01`、`mpheist` 为准）：
   - `dlc.rpf` 根：`setup2.xml` + `content.xml` + `common/data/peds.meta` + `x64/models/cdimages/peds/<pack>_streamedpeds.rpf`
   - setup2.xml：`<deviceName>dlc_<PACK大写></deviceName>`、`<datFile>content.xml</datFile>`、`<nameHash>`、GROUP_STARTUP → `<PACK>_AUTOGEN`
   - content.xml：`PEDSTREAM_FILE` 指向 `<dev>:/%PLATFORM%/models/cdimages/peds/<pack>_streamedpeds.rpf`（persistent=true, disabled=true）；`PED_METADATA_FILE` 指向 `<dev>:/common/data/peds.meta`（persistent=false）；changeSet `filesToEnable` 列同两路径。文件名里设备前缀用小写 `dlc_<pack>:`，setup2 deviceName 用大写——零售就这样，大小写不敏感。
   - peds.meta = `CPedModelInfo__InitDataList`，**必须 70 个字段全**（从 mpheist `A_F_Y_FemaleAgent`/`IG_Agent` 克隆，模板在 `work/template/ped_item_{female,male}.xml`）。36 字段的旧 peds-example.meta 不够。
   - 内层 streamedpeds.rpf 是普通 ped 目录：`<model>.ydd/.yft/.ymt/.ytd` 平铺，或 `<model>.yft/.ymt` + `<model>/` 组件文件夹（streamed ped）。条目类型 RESOURCE，目录 DIRECTORY。
4. **加密（本次黑屏/不注册的根因之一）**：
   - 外层 dlc.rpf 必须 **NG 加密**（头部 `ff ff ef 0f`，无 `OPEN` 标记）。pymateria `export_rpf` 只能写未加密（`OPEN`），游戏包发现直接跳过——这是之前所有包 `in_cdimage=false` 的原因。
   - 加密工具：`vendor/gtautil/GTAUtil.exe fixarchive --input <dlc.rpf> --recursive`（RageLib 实现，release 2.2.13，需 stdin 喂游戏路径）。**内层 streamedpeds.rpf 保持未加密**（零售内层也带 OPEN）。
   - install.py 已集成：构建 dist（未加密 canonical）→ verify → fixarchive 临时副本 → 安装。
5. **当前 dlclist 状态**：只剩 `zztest` + `zzstream` 两个探针（4 个真包已移除但文件还在 `newmods/dlcpacks/`）。备份 `dlclist.xml.bak4packs`。

## 探针测试矩阵（每次一轮游戏启动）

| 包 | 内容 | 结果 |
|---|---|---|
| 4 真包（未加密） | 全套 | 游戏正常但 ped 全 `in_cdimage=false`（包被跳过） |
| 4 真包（已加密） | 全套 | **黑屏进不了菜单**，崩在处理 ricebuddy 时 |
| `zztest` | setup2+content+peds.meta，无 PEDSTREAM | ✅ 正常进游戏 |
| `addonpeds`（已加密） | 全套 + 2015 官方 superman/vito 二进制 | ❌ 黑屏 |
| `zzstream` | 全套注册但**空** streamedpeds.rpf | ✅ 正常进游戏，世界正常加载 |

**结论**：dlclist→加密→setup2/content.xml→设备注册→PEDSTREAM/PED_METADATA 挂载机制**全部打通**。黑屏元凶 = **streamedpeds.rpf 里 ped 文件的内容**（.ydd/.yft/.ymt/.ytd），游戏在挂载时会解析 ped 定义，旧资源版本崩解析器。

## 2026-11-06 晚更正

- 上面"zzstream ✅ = 注册打通"不成立：RageOpenV.log 第二遍 zzstream 只读 16 字节头就 Close，没读 TOC/setup2，也没开内层 streamedpeds.rpf。zztest 第二遍才是完整挂载。zzstream 被丢弃的原因仍未查明（pymateria 能正常解密它）。
- 新发现：gtautil fixarchive 后的 mike/ricebuddy/addonpeds 的 NG 密钥与最终文件大小不匹配（密钥 = (文件名哈希 + 大小) % 101），pymateria 按 dlc.rpf 读取直接失败，要补 1024~16384 字节零才可解。游戏读到的是乱码 TOC，很可能就是黑屏原因。makima 恰好匹配。
- 已修：install.py `align_ng_key()` 按 512 字节补零直到解密内容与 dist 未加密版逐文件哈希一致（commit f7e753a）。已对游戏目录 4 个包就地补齐，原文件备份 `E:\my_data\gta5-mod-backups\ngpad-20261106-184737`。
- 当前状态：dlclist 只挂 `mike`（备份 `dlclist.xml.bakzzprobes` / `.bak4packs`），GameBuddyStory.ini `model = mike`。待进游戏验证。

## 模型与产物

- `mike`：PMX `1085_ダイイチルビー.pmx` → 管线产出 `dist/mike/dlc.rpf`（verify 通过：8 drawables、100 骨、网格误差 1.2e-7m）
- `rice_buddy`：Rice 4.5 → `dist/ricebuddy/dlc.rpf`
- `makima`：第三方成品 `E:\edge下载\348c94-Makima\Makima\`（kazuya4x4）→ `work/package_makima.py`
- `addonpeds`：2015 官方参考包重打包（superman 平铺 + vito_mafia 文件夹格式）→ `work/repack_addonpeds.py`
- 管线：`setup.py → build.py → verify.py → install.py`；`assets.py` 的 `pack_xml()`/`ped_metadata()`/`make_rpf()` 是共享件

## 可疑点 / 下一步

1. **ped 二进制资源版本**：2015 superman/vito 和我们导出的文件可能是旧 RSC7 版本。对比 `RSC7` 头版本字段 vs 零售当前 ped（`mpheist_streamedpeds.rpf` 里 ig_agent 等）。makima 第三方包来源不明，同样可疑。
2. **`.ymt`/`.ytd` 是模板拷贝**：package() 把 `a_f_y_hipster_02.ymt/.ytd` 直接改名当模型的——若 .ymt 内含模型名/组件数据，改名不改内容可能崩。需要确认 .ymt 到底是什么资源类型（szio 解析不了，按字节处理）。
3. **下一步建议**：
   a. 只挂 `mike` 包测一次（我们管线产物，可能兼容性不同于 2015 文件）；
   b. 不行就把**零售原版 streamedpeds.rpf**（如 mpheist 的）塞进我们 dlc.rpf 壳里验证——若零售文件也崩说明包装还有问题，若不崩则确认是文件版本问题；
   c. 确认版本问题后：用 gtautil/Sollumz/CodeWalker 按当前版本重导 ped 文件，或找 2024+ 新 mod 的成品 ped 二进制做壳测试。
4. **备选路线**（若 add-on ped 路线彻底不通）：放弃 DLC 注册，改 ASI 插件直接 `REQUEST_MODEL` 加载 + 用 OpenIV 式替换已有 ped 路径，或把模型塞进 `update.rpf` 已有 ped 的 streamedpeds 里做 replacement。

## 关键路径

- 管线：`E:\code\mod-making\gatamodmake\`（assets/verify/install/build/blender_build）
- 探针脚本：`work/make_zztest.py`、`work/make_zzstream.py`
- 参考仓库：`E:\别人的code\` → `GTA-5-Addon-Peds`、`gtautil`（源码）、`gtautil-bin`（release）、`MenyooSP`、`Sollumz`、`gta5-mods`、`5mods-tutorials`
- 零售参照：`G:\...\update\x64\dlcpacks\{mp2025_01,mpheist,mp2026_01}\dlc.rpf`
- 备份：`E:\my_data\gta5-mod-backups\`
- git：mod-making 分支 `fix/mhw-alice-hair-weights`，最新 `5ab4637`

## 用户偏好

- 登录/进游戏慢，能少启动一次就少一次——优先离线分析和探针设计
- 中文交流；游戏只玩单机故事模式

## 2026-11-08 PMX 米浴 ped 攻坚结论（重要）

- **顶点格式 bug 已修**：`blender_build.py` 退化三角形缺 DIFFUSE/SPECULAR 颜色通道 → 补 `Color 1/2` 属性后 80 几何全部 48B 完整格式。修复后 `.ydd` 单文件覆盖 `a_f_y_hipster_02` **能正常渲染出模型**（贴图不对但不崩）。崩溃地址 `GTA5.exe+0x006AF990`。
- **内嵌贴图不可行**：`texture_properties.embedded=True` 让 `.ydd` 涨到 7.7MB 且**必崩**（顶点修复后仍崩），还引起 Michael 透明副作用。ped `.ydd` 不能内嵌贴图字典。
- **`.ytd` 覆盖必崩（关键）**：`.ydd`+`.ytd` 混合覆盖（`.yft`/`.ymt` 仍用 hipster）**必崩**——连 hipster **原版** `.ytd` 字节放进去都崩。结论：**ped 的 `.ytd` 必须和 `.yft`/`.ymt` 来自同一套自洽四件套**，不能和基座 `.yft`/`.ymt` 混用。能用的 2B/A2/Mai 都是 `.ydd+.yft+.ymt+.ytd` 整体覆盖。
- **米浴要正确贴图 = 必须做完整自洽四件套**：`.ydd`✅ `.yft`✅ `.ytd`✅（`build_ytd.py` 已能按 `sollumz_texture_name`=DDS文件名小写 生成 .ytd），**缺匹配米浴骨架的 `.ymt`**——这是当前唯一硬阻塞。
- 自制 `.ytd`/`build_ytd.py`、外置/内嵌实验脚本在 `E:\edge下载\ricebuddy_repack\`（`build_rice_ydd_ytd.py` 等）。当前活动同伴 = **a2p**（`swap_model.ps1 -Pack a2p` 切换，Swappable 已补 riceydd/doa/milah/socialite）。

## 2026-11-08 深夜二期：根因 = 内嵌骨架版 .ydd 里 **stub 槽带骨架**（已实锤）

- **更正**：上一轮「.yft 是凶手」判错了。只换 stock-yft 那次只是崩点延后（frame 971→24655，仍死在 LOADINGSCREEN），不是修复。逐文件单挂实锤：**our .ydd 单独就崩**（`bisydd` 单挂 → 同址 0x167c785）。
- **真凶**：8 drawable 里 stub 槽（head_000/head_001）带着 armature 导入时自带的骨架一起导出 → **骨架+退化三角形**组合把游戏干崩。修法：stub 槽重建为纯 empty drawable（`sollum_type=DRAWABLE`，无骨架），骨架只留在带真网格的 uppr 对。`blender_build.py` 已改，新版 8 drawable 全部 stub `bones=0`。
- **佐证**：所有崩都是同一 RVA `GTA5.exe+0x167c785`（读空指针，CrashLogs 近两天几十个 dump 全在这）；挂载期崩；与打包器无关。
- **附带结论（保留）**：pymateria `Fragment.export_rsc` 确实丢 ~400B，是否致崩未单独实锤，但 stock .yft 免费且语义相同，blender_build.py 已改直拷模板（带 1e-5 断言）——继续用，不再用 pymateria 写 yft。
- **.ytd 无辜**：82 贴图含全部 50 个 stock hipster 贴图名，.ymt 引用全覆盖。
- **可用 overlay 配置**（待进游戏确认）：`bisydd`(stub去骨架版ydd) + `bisytd` + `bisyftk` + stock ymt。构建器 `work/build_overlay.py`（pymateria fresh PackFile）。
- **pymateria `Fragment.export_rsc` 有损**：stock .yft 不经任何修改 roundtrip 一遍就少 ~410B（13278→12868），缺的部分在模型 API 看不到的区段（fixup/未建模数据）。**任何时候都不要用 `pmg8.Fragment.export_rsc` 产 .yft**。
- **修法**：fitted 骨架 = stock 骨架（fit-mesh-to-stock-skeleton 路线保证），`blender_build.py` 现在直接 `shutil.copy2` 模板 .yft（带 1e-5 一致性断言兜底），`dist/stream/rice_buddy.yft` 已是 stock 副本。
- **次发现（.ydd drawable 清单必须配 .ymt）**：内嵌骨架版 .ydd 曾只剩 2 drawable（uppr 对），stock .ymt 按名字哈希找 8 个组件槽→疑似会崩。已改回**保留全部 8 drawable**：uppr 对 = 米浴网格+内嵌骨架（armature 化），其余 6 槽 = 退化三角形 stub（full vertex format：Color1/Color2+UV+SKEL_Pelvis 权重，缺通道会崩 renderer）。新版已验证：8 drawable、uppr 各 100 骨内嵌、stub 3 顶点全零。
- **可用 overlay 配置**（现在游戏正在跑）：`bisydd`(新8槽ydd) + `bisytd`(69贴图ytd) + `bisyftk`(stock yft) + stock ymt，全走 `update/x64/dlcpacks/bis*` + `RPF_FILE overlay`。构建器 `work/build_overlay.py`（pymateria fresh PackFile，非 szio seed 版）。
- **启动方式**：`PlayGTAV.exe`（直接 GTA5.exe 会静默退出，启动器拉起后才生成 GTA5.exe）。
- **minidump 自助解析**：`%LOCALAPPDATA%\Rockstar Games\GTAV\CrashLogs\*.dmp` + crashcontext.log，MINIDUMP 格式手解可得异常地址/读写方向/模块 RVA，脚本在 work 会话里（下轮可固化成 work/parse_dump.py）。
- **归因方法**：单文件 overlay 包 + dlclist 只换一行，每轮一个变量；同址崩溃史可比对 `CrashLogs` 老 dump 的 RVA。

## 2026-11-08 深夜更正：.ymt 根本不是骨架问题

- **`.ymt` = `CPedVariationInfo`**（ped 部件/贴图变体元数据），**不含任何骨骼数据**。用 `GTAUtil.exe exportmeta -i xxx.ymt` 可导成 XML（结构：`availComp` 12 槽位、`aComponentData3` 贴图变体、`compInfos` CComponentInfo、`propInfo` 道具锚点），`importmeta` 可逆回二进制。
- **米浴 .ydd 与 hipster .ydd 的 8 个 drawable 名（hash）和顺序完全一致**（head_000/001、hair_000/001、uppr_000/001、lowr_000/001）→ **stock `a_f_y_hipster_02.ymt` 本身就是正确的 .ymt**，之前"缺匹配米浴骨架的 .ymt"的判断是错的。
- 米浴 .ydd 的怪异之处（不一定致命）：`diffusesampler` 值是 PMX 原图名小写（`1`/`2`/`3`/`4`/`tex_chr1030_00_face_diff`，均存在于 rice .ytd）；`texturesamplerdiffpal`/`bumpsampler`/`specsamplerdiffpal` 指向 `rice_buddy_*` 贴图（也在 .ytd 里）；head drawable 无内嵌骨架（bones=0，hipster 的有 100）——骨架由 .yft 提供。
- **".ytd 覆盖必崩"结论存疑**：当时测试的 .ydd 可能是内嵌贴图版或顶点 bug 版，变量没隔离。A2 证明同样的四件套 DLC 结构完全可行。
- **当前测试包 `ricefull`** = `build_rice_four.py` 产物：ydd=`work_riceydd.ydd`（非内嵌修复版）+ yft=`dist/stream/rice_buddy.yft` + ymt=stock hipster + ytd=`dist/stream/rice_buddy.ytd`（69 贴图，含全部 hipster 贴图兜底）。已装 `update/x64/dlcpacks/ricefull/`（旧内嵌版备份 `dlc.rpf.bak-embedded-ydd`），dlclist 已切 ricefull。待进游戏验证。

## 2026-11-09 上午三期：真凶翻案 = **addonpeds 老包**，模型已可见

- **翻案**：之前所有 0x167c785 挂载崩都在 `karen + addonpeds` 同挂前提下。把 dlclist 清成只有原版条目 → 干净进世界；再挂我们的全部文件 → 依然正常。`addonpeds`（2015 格式老包，挂 `o_addonpeds:/peds.rpf`）才是全程的崩溃源，`.ydd`/`.yft`/`.ytd` 的「有罪」结论全是冤案（包括 roundtrip 崩——当时也挂着 addonpeds）。已把这两个条目从 dlclist 移除。
- **里程碑**：`bisydd`(全槽米浴 .ydd) + `bisytd`(69 贴图) + `bisyftk`(stock .yft) + stock .ymt，干净进世界，**同伴模型渲染可见**。备份：`E:\edge下载\ricebuddy_repack\backup_20261109_model_visible\`（三个 dlc.rpf + 可用 dlclist.xml）。
- **隐形根因**：stock .ymt 按 hash 从全部 8 槽挑组件，只有 uppr 两槽有真网格 → .ymt 挑空槽 = 隐形。修法：8 槽全部塞米浴网格+骨架（每槽一份完整全身网格，重复 draw 无 z-fight）。
- **遗留**：贴图不对（待查 shader sampler 引用/贴图名映射）；`.yft` 维持 stock 直拷；`gameconfig.xml` 是 `.off`（没启用）+ 无 Heap/Packfile adjuster，目前不需但加多包时可能要。
- **待办**：修贴图 → 合并三个 bis 包回正式单包 → 清理 update/x64/dlcpacks 下 20+ 测试包目录（含 addonpeds、rice* 系列、bis* 系列）。
