# AGENTS.md（mod-making 游戏 mod 制作）

本仓库 = 原 `E:\code\code` 单体仓库中的游戏角色 mod 制作部分（原 `my_python/ptools` 下的
re4r_mod / mhw_mod / endfield_mod / blender_skill / blender_server / ue_skill / ue_server + 两份指南），
已拆分独立，保留 `ptools/` 包结构（把仓库根加进 PYTHONPATH 即可 `from ptools.xxx import ...`）。

## 生化危机 4 重制版角色 mod

- 用户说的 **生化危机 4 / RE4R** = 用 MMD PMX 替换里昂。细则见 **`RE4R_MOD_GUIDE.md`**。只跑 `ptools/re4r_mod/build_retarget.py` 这一个文件（网格和 `cha000.skeleton.5` 一起写）。不要重写 mdf。不要只缩网格骨架、不缩外部骨架。

## 求生之路 2 角色 mod

- 本机唯一维护目录：`F:\code\mod-making`；当前入口为 `python -m ptools.l4d2_mod.build_si_producer`（祀 PMX → Rochelle），测试为 `python -m unittest ptools.l4d2_mod.test_proportions`。
- 先读 `L4D2_MOD_GUIDE.md`。保留祀原身体比例，骨架适配网格；`si_bind.smd` 与仅位置补偿的 `si_proportions.smd` 必须分开。手掌/手指绑定轴与武器挂点同步。
- 旧锁暝、橘猫、美咲专用构建入口已清理，不再运行或恢复这些旧脚本。保留 `port_body.py` 中当前校验依赖的 MDL/SMD 解析与通用移植工具，以及 Crowbar、VPK、VTF 工具。
- 游戏在 `G:\SteamLibrary\steamapps\common\Left 4 Dead 2`，工作目录 `C:\modemake\l4d2_si`，安装产物 `left4dead2\addons\si_rochelle.vpk`。编译器来自已安装的 Authoring Tools；Crowbar 0.74 反编译使用 GUI 自动化。
- 构建会写入游戏目录。编译、离线校验通过不等于游戏动作验收，最新握枪版本仍需实际持枪/换弹核对。

## 怪猎世界角色 mod

- 用户说的 **怪猎世界 / MHW / 代理人 mod** = 用 MMD PMX 做怪猎世界角色外观。操作细则、路径、绑法和已踩过的坑见 **`MHW_MOD_GUIDE.md`**。动手前先读指南。制作脚本在 `ptools/mhw_mod/`（PMX 入口 `write_back.py`，FBX 源入口 `write_back_fbx.py`）。当前做少女前线代理人原皮。工作目录 `C:\modemake\mhw_agent\run_20261007`。不要解包整个 `chunk`。不要拉长腿骨，不要逆蒙皮手臂，不要把铠甲空壳只缩到原点。
- 现成可用换装包：`C:\baidunetdiskdownload\[MHWI] 洛茜（四合一）`。游戏读 `nativePC` 松散文件，不替换开局皮甲。

## Sifu / PSKX 工作流

- Sifu 流程操作细则见 `ptools/blender_skill/SIFU_WORKFLOW.md`。用户说「做这个 mod」并给 PMX 目录或 **PSKX**（游戏抽取网格，顶替 PMX 生态位，走 `pskx_migrate.py`）时，按手册跑完 Blender 迁移、看预览、再 `ue finish-sifu-mod` 导入 Cook 打包，不要停在 FBX。Blender 用节点指定的 HTTP 服务（blender_server，默认 127.0.0.1:3000 `/exec`）。
- 原 `code` 仓库命令桥的 `blender` / `ue` 命令组已随拆分移除：在 ZCode 会话里直接执行本仓库脚本（如 `ptools/ue_skill/sifu_start.py`），或按手册走 HTTP 服务。

## 改完验收

- mod 产物装进游戏目录（`nativePC` / Sifu pak）后让用户进游戏核对；脚本与指南改动自验后主动 git commit + push，不要 force-push。
