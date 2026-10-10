# mod 制作仓库

游戏角色 mod 制作脚本与操作手册，从原 `code` 单体仓库拆分而来（保留 git 历史）。

## 目录结构

- `ptools/re4r_mod/` — 生化危机 4 重制版（RE4R）角色 mod：用 MMD PMX 替换里昂，入口 `build_retarget.py`
- `ptools/mhw_mod/` — 怪猎世界（MHW）角色 mod：MMD PMX / FBX 源写回，入口 `write_back.py` / `write_back_fbx.py`
- `ptools/endfield_mod/` — 明日方舟：终末地动画（VMD 跑步等）
- `ptools/blender_skill/` — Blender 迁移管线（PMX / PSKX 导入、SIFU 工作流，见 `SIFU_WORKFLOW.md`）
- `ptools/blender_server/` — Blender 内置 HTTP 服务端（blender_addon 挂接）
- `ptools/ue_skill/` — Unreal Engine 远程操作（FBX 导入、Cook 打包；含 UnrealPak.exe 与 ue_assets 模板资产）
- `ptools/ue_server/` — UE 内 Python HTTP 服务端
- `RE4R_MOD_GUIDE.md` — RE4R mod 操作细则、路径、材质合同与踩坑结论（动手前先读）
- `MHW_MOD_GUIDE.md` — MHW mod 操作细则、路径、绑法与踩坑结论（动手前先读）

## 使用约定

- 脚本保留 `ptools.` 包前缀 import：把本仓库根目录加进 `PYTHONPATH`（或在其根目录下运行），
  `from ptools.ue_skill import ...` 等引用保持可用。
- mod 运行产物、Blender/UE 工程与打包输出仍在各机器的 `C:\modemake\...` 等运行目录，不进本仓库。
- 原 `code` 仓库命令桥的 `blender` / `ue` 命令组（cmd_wrappers/blender_commands.py、ue_commands.py）
  已随拆分移除；需要时在 ZCode 会话里直接执行本仓库脚本，或按各 GUIDE / SIFU 手册走 HTTP 服务。
