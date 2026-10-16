# AGENTS.md（mod-making 游戏 mod 制作）

本仓库 = 原 `E:\code\code` 单体仓库中的游戏角色 mod 制作部分（原 `my_python/ptools` 下的
re4r_mod / mhw_mod / endfield_mod / blender_skill / blender_server / ue_skill / ue_server + 两份指南），
已拆分独立，保留 `ptools/` 包结构（把仓库根加进 PYTHONPATH 即可 `from ptools.xxx import ...`）。

## 生化危机 4 重制版角色 mod

- 用户说的 **生化危机 4 / RE4R / 奥黛塔 mod** = 用 MMD PMX 替换里昂。操作细则、路径、材质合同和已踩过的坑见 **`RE4R_MOD_GUIDE.md`**。制作脚本在 `ptools/re4r_mod/`（入口 `build_retarget.py`）。动手前先读指南。不要重写 mdf，不要把网格骨架再缩一次。

## 求生之路 2 角色 mod

- 用户说的 **求生之路2 / L4D2 mod** = 角色替换 vpk。两条线都通：**成品 mod 移植**（美咲 bill.vpk →
  Nick）用 `ptools/l4d2_mod/port_body.py` + `build_misaki_nick.py`；**MMD PMX → Rochelle** 用
  `ptools/l4d2_mod/build.py`（另一台机器的路径，G:\SteamLibrary）。操作细则、路径和坑见
  **`L4D2_MOD_GUIDE.md`**。动手前先读指南。Crowbar 没有无头命令行，反编译走 pywinauto GUI；
  编译器 studiomdl 来自 Steam 的「Left 4 Dead 2 Authoring Tools」（appid 563，匿名装不了）。
- 本次装机产物：`left4dead2\addons\misaki_nick.vpk`（美咲替换 Nick），用户游戏内核对。

## 怪猎世界角色 mod

- 用户说的 **怪猎世界 / MHW / 代理人 mod** = 用 MMD PMX 做怪猎世界角色外观。操作细则、路径、绑法和已踩过的坑见 **`MHW_MOD_GUIDE.md`**。动手前先读指南。制作脚本在 `ptools/mhw_mod/`（PMX 入口 `write_back.py`，FBX 源入口 `write_back_fbx.py`）。当前做少女前线代理人原皮。工作目录 `C:\modemake\mhw_agent\run_20261007`。不要解包整个 `chunk`。不要拉长腿骨，不要逆蒙皮手臂，不要把铠甲空壳只缩到原点。
- 现成可用换装包：`C:\baidunetdiskdownload\[MHWI] 洛茜（四合一）`。游戏读 `nativePC` 松散文件，不替换开局皮甲。

## Sifu / PSKX 工作流

- Sifu 流程操作细则见 `ptools/blender_skill/SIFU_WORKFLOW.md`。用户说「做这个 mod」并给 PMX 目录或 **PSKX**（游戏抽取网格，顶替 PMX 生态位，走 `pskx_migrate.py`）时，按手册跑完 Blender 迁移、看预览、再 `ue finish-sifu-mod` 导入 Cook 打包，不要停在 FBX。Blender 用节点指定的 HTTP 服务（blender_server，默认 127.0.0.1:3000 `/exec`）。
- 原 `code` 仓库命令桥的 `blender` / `ue` 命令组已随拆分移除：在 ZCode 会话里直接执行本仓库脚本（如 `ptools/ue_skill/sifu_start.py`），或按手册走 HTTP 服务。

## 改完验收

- mod 产物装进游戏目录（`nativePC` / Sifu pak）后让用户进游戏核对；脚本与指南改动自验后主动 git commit + push，不要 force-push。
