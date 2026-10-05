# RE4 mod 制作环境（Blender 插件安装经验）

2026-10-05 由 ZCode 会话安装并验证。本机结论：**生化危机4 重制版（RE Engine）mod 制作不用 UE**，Blender 插件是唯一版本限定点。

## 当前环境

| 项 | 值 |
| --- | --- |
| Blender | 4.2.23 LTS，`C:\Program Files\Blender Foundation\Blender 4.2\blender.exe` |
| RE Mesh Editor | `main` 分支 zip，装为模块 `RE_Mesh_Editor`，已启用 |
| Modding-Toolkit | v2.8.2 release zip，装为模块 `Modding_Toolkit`，已启用 |
| 插件目录 | `%APPDATA%\Blender Foundation\Blender\4.2\scripts\addons\` |
| 安装包留档 | `C:\my_data\blender_addons\zips\`（zip）+ 同级 `install_addons.py` / `enable_addons.py` / `verify_addons.py` |
| Sifu 用 Blender | 仍是 2.93（localhost:3000 那套），两套共存互不影响 |

## 版本限定结论

- **UE 不参与**。RE4 重制版是 RE Engine，mod 流程 = RE Tool 提取资源 → Blender 改 `.mesh`/`.mdf2` → 打包 → Fluffy Mod Manager 挂载，没有 UE cook/PAK 环节。
- **RE Mesh Editor**（alphaZomega/NSACloud，Blender 内原生导入导出 RE Engine mesh/mdf2）：最新版标称要求 Blender ≥ 4.3.2；旧版能跑 3.3–4.2 但不修 bug；**Blender 5.1 有 bug（导入导出极慢），留在 5.0 及以下**。回退 tag：V0.51–V0.65 都有 git tag。
- **Modding-Toolkit**（Dimcirui）：支持 Blender 4.x，推荐 4.3+；RE4R 完整支持，且 **MMD 可作为转换源**（PMX 模型可直接进它的转换流程）。

## 安装经验（headless 可复现）

1. **包从哪来**：RE Mesh Editor 没有 GitHub Releases，直接取 `https://codeload.github.com/NSACloud/RE-Mesh-Editor/zip/refs/heads/main`；Modding-Toolkit 取 release 资产（如 `Modding-Toolkit-v2.8.2.zip`）。
2. **两个 zip 顶层文件夹都带连字符**（`RE-Mesh-Editor-main`、`Modding-Toolkit`），不是合法 Python 模块名，**解压后必须改名**为 `RE_Mesh_Editor` / `Modding_Toolkit` 再放进 addons 目录。
3. **headless 启用**（不用手点 GUI）：

   ```bash
   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" --background --python "C:\my_data\blender_addons\enable_addons.py"
   ```

   脚本内容 = `addon_utils.enable(mod, default_set=True, persistent=True)` + `bpy.ops.wm.save_userpref()`。
4. **验证**（真实启动加载，不算子作弊）：

   ```bash
   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" --background --python "C:\my_data\blender_addons\verify_addons.py"
   ```

   检查 `addon_utils.check()` 两项 loaded/enabled，以及关键类注册：`MESH_FH_drag_import`、`MDF_FH_drag_import`、`IMPORT_MT_re_mesh_editor`、`EXPORT_MT_re_mesh_editor`、`NODE_PT_mtk_packed_shader`。2026-10-05 全部通过。
5. 本 shell 没有系统 Python，文件操作用 **Blender 自带 Python**：`C:\Program Files\Blender Foundation\Blender 4.2\4.2\python\bin\python.exe`。

## 已知风险

- main 分支的 RE Mesh Editor 在 4.2 上只验证了「启用 + 面板/文件处理器注册」；真导入 RE4 mesh 若报 4.3 API 错误，换 tag V0.61 重装（同目录重跑 `install_addons.py` 改下载 URL 即可）。
- Blender 换大版本（如升 4.5）时配置目录按版本分，`4.2\scripts\addons` 不会自动跟过去，要把 addons 目录整个复制到新版本目录下再启用。
- RE Mesh Editor 的拖拽导入（FH 文件处理器）需要 Blender 4.1+，4.2 满足。

## RE4 mod 工作流形状（后续补全成完整手册时用）

RE Tool/REExtractor 提取游戏资源 → Blender（装好上述两插件）改模型/材质 → 打包 → Fluffy Mod Manager 安装到游戏。材质槽和贴图绑定用 Modding-Toolkit 的 `re4.mdf_gen_process` / `re4.mdf_tex_process` 算子。
