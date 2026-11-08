# gatamodmake：PMX → GTA5 Legacy 陪玩人物

首个项目：用户本机 Rice 4.5（米浴）PMX → `rice_buddy` 独立附加人物。游戏端 AI 仍在 `E:\code\game-dev\gta5-story`，大脑仍在 game-buddy。本目录只负责模型工具链、转换、打包与安装。

## 重建

使用 Blender 4.5 / Python 3.11，项目工具隔离在 ignored `vendor/`。不调用其他游戏的 Blender 2.93 服务，不更改用户 Blender 启动配置。

```powershell
python gatamodmake/setup.py --blender 'D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe'
python gatamodmake/build.py --source 'E:\edge下载\Rice 4.5_by_bili_6888704929_b484ea9a182429b630fabd6244d75cf3\Rice 4.5\1030_Rice Shower MMD avaliable FINAL.pmx'
```

`--model` / `--pack` 指定 ped 模型名与 DLC 包名（默认 `rice_buddy`/`ricebuddy`）。第二个人物：1085_ダイイチルビー（英文骨架 rig）→ `mike`：

```powershell
python gatamodmake/build.py --model mike --pack mike --source 'E:\edge下载\1085.2_by_Funtime_ff8dfbecd84d600840955907dff23313\1085.2\1085_ダイイチルビー.pmx'
```

可通过 `--game` 指定含 GTA5.exe 的 Legacy 目录。第一次 setup 下载固定版本并校验 SHA-256；不提交下载工具、模型、游戏资源、blend、日志或生成物。

产物：`dist/ricebuddy/dlc.rpf`；中间文件与预览：`work/rice_buddy.blend`、`work/rice_preview.png`。`work/verification.json` 记录实际打包二进制的权重、索引、UV、贴图、组件和骨架检查。

DLC 按 Legacy AddonPeds 实际格式打包：`setup2.xml` 指向 `appdata.xml`，根目录 `peds.rpf` 以 `PEDSTREAM_FILE` 注册；`PED_METADATA_FILE` 使用 AddonPeds Editor 相同的 `user:/UserMods/ap_m.xml` 路径。安装器将注册文件写入 Windows“文档”目录下的 `Rockstar Games/GTA V/UserMods/ap_m.xml`，只合并/替换 `rice_buddy` 条目并将该外部文件纳入备份与回退。内层 RPF 用公开 AddonPeds 样例作格式种子，保留游戏可识别的版本字段；从空 archive 新建得到的低版本 RPF 可能被游戏忽略，即使第三方解析器能读回。

## 转换策略与限制

- MMD Tools 导入比例 0.08，保留原始文件。筛除 MMD 边缘/顶点顺序辅助组，只使用变形骨骼权重；辅助骨按最近映射祖先归并，最多四权重并归一化。骨名映射同时支持日文标准骨架（下半身/上半身/…）和英文 rig（Hip/Waist/Spine/Chest、Shoulder/Arm/Elbow/Wrist、Thigh/Knee/Ankle/Toe、Thumb/Index/Middle/Ring/Pinky_0N_侧）。
- 保留 PMX 原网格比例和静止姿态，导入后的顶点只整体平移到 GTA 骨盆原点，不按身体部位缩放、旋转或混合变形。以本机 `a_f_y_hipster_02` 的骨骼标签、层级和动画轴为基准；**骨架保持 stock 不动**（GTA 动画按 stock 骨架制作，改动 rest 关节会让所有动画变形=草人），网格顶点按权重映射贴到 GTA 关节位置。
- 清除 PMX shape keys，避免求值时恢复原始顶点。裙摆、头发、尾巴先刚性跟随映射祖先，未迁移 MMD 物理/表情。
- 使用 ped_default_cutout.sps，生成中性法线/高光贴图；texconv 输出带 mipmap 的 BC3 DDS 并嵌入 YDD。
- 保留原 YMT 的八个组件哈希；两个上衣选项承载完整人物，其他组件使用退化三角形隐藏。各 LOD 暂时使用同一网格，尚未优化远景。退化组件在游戏内的处理仍需验收。
- **每个组件 drawable 必须是骨架对象**：Sollumz 只在 `child.type == "ARMATURE"` 时写 `drawable.skeleton`（yddexport），empty 组件导出的 .ydd 没有内嵌骨架，游戏拿不到蒙皮映射 → 渲染成草人。卡提希娅参考包每个 drawable 都有内嵌骨架，本流程已对照补齐并加 verify 断言（内嵌骨架逐骨匹配 .yft）。
- YMT/YTD 从本机模板复制，仅留本地产物；YFT 在原生模板上更新外部骨架，保留模板不透明材质与物理数据，打包禁止再复制旧 YFT。模板碰撞/布料数据尚未按新比例重制，需要游戏内检查。自定义 YDD 不含原 NPC 的身体网格。核心 peds 元数据在本机是二进制，因此附加人物 peds.meta 根据固定公开示例配置女性动作。

## 安装 / 回退

先构建 game-dev 的 ASI 并运行其 `tests/run.py`。退出 GTA5 后，用 Blender 自带 Python 执行：

```powershell
& 'D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\4.5\python\bin\python.exe' gatamodmake/install.py --asi E:\code\game-dev\gta5-story\build\GameBuddyStory.asi
```

安装使用 RageOpenV 的 `newmods` 设备：`newmods/common/data/dlclist.xml` 增加 `dlcpacks:/ricebuddy/`，包在 `newmods/dlcpacks/ricebuddy/dlc.rpf`；基础游戏 RPF 不写入。既有 newmods dlclist 保留；有 mods/update/update.rpf 时以其中 dlclist 为基准。发现其他 RPF 加载器则停止，避免叠加。

`GameBuddyStory.ini` 的 `[Companion] Model=rice_buddy` 选择新人物。新模型未注册时插件回退原女角色。已有文件备份到 `E:\my_data\gta5-mod-backups\ricebuddy-*`，记录 SHA-256；回退：用同一 Python 执行 `gatamodmake/restore.py <备份目录>`。回退会拒绝覆盖安装后再次改过的文件。

## 当前证据（2026-11-05）

已完成本机源模型转换、Blender 外观预览、Legacy 原生 YDD 导出、DLC 嵌套 RPF 回读与结构校验；插件 build、原生策略和真实 WinHTTP 自测通过；已安装并比较写入哈希。

原比例修正版：Blender 静止蒙皮与源网格比较误差约 `1.2e-7 m`；打包顶点回读匹配源顶点，浮点舍入边界处最大差约 `6.1e-8 m`。逐骨核对最终 YFT 的标签、父索引、局部平移与旋转，确认是拟合骨架且不同于原 NPC 骨架。该证据仅覆盖静止外观和二进制，不能证明游戏动画不会重新缩放或平移骨骼。

**尚未游戏内验收**：当前游戏版本上的 RageOpenV 加载、附加人物注册、组件显示、行走/上车/开火、脚底高度、手指和裙摆穿模。进入故事模式后 F11/F10 重生，检查 `RageOpenV` 日志及 `GameBuddyStory.log`；出现 `model unavailable` 说明回退原角色，不能算米浴成功加载。第三方 pymateria 在进程退出时输出 nanobind 引用泄漏诊断，保存在本地日志；不能用进程退出码代替二进制与游戏验收。

原比例修正版安装备份：`E:\my_data\gta5-mod-backups\ricebuddy-20261105-101951`（回退到上一版米浴）。首次安装备份：`E:\my_data\gta5-mod-backups\ricebuddy-20261105-100149`；需要完全卸载时，先回退修正版，再按首次备份回退。

## 已查阅的上游资料

- [MMD Tools：兼容与 PMX 导入](https://github.com/MMD-Blender/blender_mmd_tools)，固定 v4.5.14。
- [Sollumz：GTA 模型、骨骼、材质与 YTD 支持](https://github.com/Sollumz/Sollumz)，固定 v2.9.0；[文档](https://docs.sollumz.org/)。已检查实际 yddimport/yddexport 和材质实现。
- [CodeWalker：RPF 与资源查看](https://github.com/dexyfex/CodeWalker)，作为格式与查看工具参考；本流程不依赖 GUI。
- [DirectXTex texconv](https://github.com/microsoft/DirectXTex)，固定 may2026。
- [附加人物 peds.meta 示例](https://github.com/Infronixinteractive/fxmanifest-metafile-peds/blob/abc7eaeb0914f169c15ed8c2781422bf56015c7f/peds.meta)，只下载本地参考并生成配置。
- [RageOpenV](https://github.com/Chiheb-Bacha/RageOpenV)，固定 v1.0；[newmods 设备实现与示例](https://github.com/Chiheb-Bacha/RageOpenV/blob/master/src/hooks/CustomDevice.cpp)。其发布包禁止再分发，本仓库只提供官方链接和校验下载脚本。
- [Vint0x/GTA-5-Addon-Peds](https://github.com/Vint0x/GTA-5-Addon-Peds)：提交的 `addonpeds/dlc.rpf` 实包用 `PEDSTREAM_FILE` 注册内层 `peds.rpf`，并由 startup changeset 启用；用于核对 Legacy AddonPeds 的实际 DLC 结构。
