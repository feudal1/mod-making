# RE4 里昂 ← 奥黛塔 PMX 换模运行报告（2026-10-05）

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

## 产物位置

- mod 包：`C:\modemake\odette_re4\run_20261005_2030\zzz_odette_leon.pak`
- 脚本：同目录 `build_swap.py`（换模）、`build_blanks.py`（隐形件）、`make_textures.py`（tex 转换）、`inspect_*.py`/`render_*.py`（侦查）
- 命名提取的游戏资源：`game_named\`（84GB，后续做 RE4 mod 直接用，勿删）；`game_extract\`（哈希名堆，84GB，可删）
- 工具：`C:\my_data\re4_modding\tools\`（REE.Unpacker/Packer + Projects 清单）、Blender 扩展 MMD Tools + RE Mesh Editor(0.61 打补丁) + Modding-Toolkit
