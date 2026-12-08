# Sifu MOD 制作流程

用户说「**做这个 mod**」并给出 PMX 目录时，按本文件从头跑到游戏包。不要只做到 FBX。
给 **PSKX**（游戏抽取网格，如别人 mod 里拆出的 SK_XXX_00.pskx）时走文末「PSKX 源流程」一节——pskx 顶替 PMX 的生态位，目标仍是主角 SK_W_MainChar_01。

**总览：** 找 PMX → Blender 迁到 Sifu PSK → 去掉 MMD 叠加层 → 看预览 → UE 导入绑定 → Cook → PAK 到 `~mods`。

默认输出根目录 `E:\mod_make\typhoea_sifu\run_<时间戳>\`。游戏包固定覆盖 `G:\Sifu\Sifu\Content\Paks\~mods\pakchunk99-XXX-P.pak`（同一槽，后做的角色换掉前一个）。

## 用户说「做这个 mod」时的步骤

1. **探活**  
   Blender `http://localhost:3000/exec`（CATS、`io_scene_psk_psa`）。UE 4.26 编辑器 Python 口 `localhost:8070`。PSK 默认 `sifu_config.py` 的 `PSK_PATH`。  
   在活动 Blender 里框了问题部位要给 AI 看时，用 **`BLENDER_LIVE_CONTEXT.md`**：`python -m ptools.blender_skill.live_context -o …\live_selection.md`（不要只靠未保存的 .blend 或 background 读盘）。
2. **找 PMX**  
   在用户给的文件夹里取 `.pmx`（子目录也搜）。有多份时用主模型，不要用配件/物理单独文件。
3. **Blender 四阶段**（`my_python` 目录）：

   ```powershell
   python -m ptools.blender_skill.sifu_migrate --pmx "完整\路径\模型.pmx" --psk "G:\相关工程文件\相关工程文件\SK_W_MainChar_01.psk"
   ```

   可选 `--workflow-num N` 写入 `E:\my_data\ai_workflow_runs\calls.jsonl`。新目录里已有 `before_rerun.blend` 会停，换新输出目录。
4. **看图**  
   `preview_front.png`、`proof_raise.png`、`run_report.json`、`material_name_map.json`。头发不能跟手臂走；槽名应是衣服/皮肤/头发/虹膜底色。`stage3` 的 `material_overlay.dropped` 是已删的 spa/toon/emo 层。
5. **UE 收尾**（编辑器要开着，8070 通）：

   ```powershell
   python -m ptools.main ue finish-sifu-mod --fbx-path "E:\mod_make\typhoea_sifu\run_...\SK_W_MainChar_01.fbx"
   ```

   等价拆开：`ue import-pipeline --fbx-path ...` → `ue cook` → `ue build-sifu-mod`。
6. **进游戏**  
   复制 PAK 时若 Permission denied，先关 Sifu 再拷。只换 `pakchunk99-XXX-P.pak`，不要另留一份同资源高号包叠加载。

## 执行前检查

- Blender 2.93 + 命令服务；外部 Python 能 `import requests`。
- 模型要有 MMD「頭」「首」、左右肩臂；PSK 要有 `head`、`neck_01`、`neck_02`。映射不对就改规则，不能用包围盒最高点当头骨。
- UE 工程、游戏路径在 `ue_skill/file_ops_paths.json`。
- 导入 FBX 时 **不要** 让 UE 自带材质/贴图（中文槽名会并成 1 槽）。用 `tex_ascii/T_slot_XX.png` 手绑 `M_CharaMaster_Cloth` 的 BaseColor。

## 文件分工

| 文件 | 职责 |
| --- | --- |
| `sifu_migrate.py` | 备份、四阶段调度、报告落盘 |
| `sifu_config.py` | 默认 PMX / PSK / 输出目录 / 对象名 |
| `model_units.py` | MMD 顶层 ×100 一次，厘米 |
| `sifu_pipeline.py` | 导入、权重、`rebuild_materials`、去叠加层、ASCII 导出 |
| `sifu_pose.py` / `sifu_tail.py` | 姿态、头颈腿脸、尾巴 |
| `ue_skill/fbx_total.py` | FBX 骨骼网格导入 + 绑槽 |
| `ue_skill/file_ops.py` | Cook、`finish_sifu_mod`、打 PAK |

## Blender 顺序与单位

1. 备份当前场景到本次目录，再清场。
2. 导入 PSK（厘米），烘 T-pose 参考网格。
3. 导入 PMX，`convert_mmd_to_centimeters()`：只放大新导入顶层 ×100。场景 `scale_length=0.01`。
4. MMD T-pose，记下肩肘腕、頭/首、腿、脸、尾巴 landmark，再删 MMD 骨架。无尾骨则跳过尾巴。
5. `align_psk_height_to_mmd()`：比例 = MMD高度 / PSK高度，**只缩 PSK**。再手臂、頭/首头颈、腿子树平移（不缩放骨长）、脸（头骨锚点缩放+平移，**不旋转、不 warp 参考网格**）。
6. 表面权重 + 语义修复；头发归头；有尾巴则建 `tail_01..` 并按弧长重绑。存 `aligned_T_pose.blend`，逆蒙皮回游戏静止姿。`rebuild_materials()` 后立刻 `strip_mmd_overlay_slots()`（眼白/遮罩/spa/sp/toon/emo/_hi/sinnk 等不透明后会盖住底色）。
7. 头发/尾巴/骨盆手臂审计，渲染预览，`sanitize_export_names` 写成 `T_slot_XX`，导出 FBX（`path_mode=COPY`，贴图在 `tex_ascii`）。

**×100 和身高匹配是两件事。** PSK 不参与 ×100；身高匹配不反向缩 MMD。

## UE 要点

- 导入：`import_materials/textures = False`，槽名才能保住。
- 贴图参数必须直接写 `TextureParameterValue` 列表；UE 4.26 的 `set_material_instance_texture_parameter_value` 会返回 False。
- 骨骼网格槽用 `SkeletalMaterial()` 新建，不要 `slot.copy()`（会截断槽数）。
- `materials.clear()` 会把所有面 index 打成 0，改槽前先记下再回写。
- `build_sifu_mod` **只打包已经 Cook 过的** `Saved/Cooked/WindowsNoEditor/.../Content/Characters`。没 Cook 就是旧资源。

## 运行（仅 Blender）

```powershell
Set-Location E:/code/code/my_python
python -m ptools.blender_skill.sifu_migrate --pmx "D:/models/model.pmx"
```

阶段报告：`stage1_import_psk.json` … `stage4_verify_export.json`、`run_report.json`。第 3 步失败不要在已改场景上重跑权重，换新目录完整重来。

## 验收

| 阶段 | 必须看到 |
| --- | --- |
| 单位 | 只放大一次 MMD 顶层 |
| 身高 | 缩的是 PSK |
| 头颈 | 對齊「頭／首」，不是角尖 |
| 头发 | `hair_audit` 手臂位移 0，转头有位移 |
| 预览 | 脸、衣服、头发颜色对；双臂水平 |
| 材质 | `tex_ascii` 与槽数一致；无 spa/toon/emo 当 BaseColor |
| UE | 每槽 MI `BaseColor=T_slot_XX` |
| 游戏 | 新 PAK 时间戳已更新；关游戏才能覆盖 |

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 模型差 100 倍 | 查 `model_units` 报告，后面不要再 ×100 |
| 白眼 / 没虹膜 | 1) 叠加层眼白/遮罩没删；2) 脸皮在虹膜前面且不透明（给眼眶打洞或恢复脸贴图 alpha）；3) 虹膜 PNG 大面积透明，布料材质把透明当成白（把空像素填成虹膜色、alpha=1） |
| 头发黑或错贴图 | `sp.png` / `*_hi` / spa 被当成 BaseColor，应删层，留下髪图集 |
| UE 只有 1 个材质槽 | 中文名被 FBX 合并，必须 `T_slot_XX`；或 `materials.clear()` 没回写 index |
| UE 白模 | BaseColor 没写上 |
| Cook 成功但游戏还是旧模 | 没覆盖 `pakchunk99-XXX-P.pak`，或游戏占用文件 |
| 尾巴乱 / 没有尾巴 | 无尾骨会 skip；有尾看 `tail.restored` |
| 静止姿裙子/袖子扇开，抬手又正常 | 见 `SIFU_CLOTH_WEIGHTS.md`。逆蒙皮前宽松布料必须单骨，弯曲权重放在逆蒙皮之后 |
| 衣服没包住身体、走路穿模 | **不能改网格**。禁止挪顶点、缩放、补面、删面。只改骨骼绑定。见 `SIFU_CLOTH_WEIGHTS.md` 开头的硬规则 |
| 肩膀皮肤伸出大臂袖口，原版却是包住的 | 肩布在逆蒙皮前被改成 100% `lowerarm`，绕肘掉下去了。用源模型的 `upperarm` 权重重算这一次逆蒙皮，再绑回 `upperarm`。不要整圈拉回对齐姿态，会和袖管拉裂。见 `SIFU_CLOTH_WEIGHTS.md` 肩膀一节 |
| 脸颊拉出原版脸 | 逆蒙皮把脸皮顶点带离原位，事后改权重送不回去。按顶点序号把 `aligned_T_pose` 的 `Face` / `Face_transparent` 坐标抄回来。不要按最近点去吸，透明脸会吸到脸皮上把边拉长。见 `SIFU_CLOTH_WEIGHTS.md` 脸颊一节 |
| 全身发光 | 不要另做自发光材质。给当前材质实例的 `ComboMap` 挂一张纯红透明图（RGBA 255,0,0,0），`BaseColor` 不动。见 `SIFU_CLOTH_WEIGHTS.md` 全身发光一节 |
| 第 3 步中途失败 | 完整重跑，不要接着坏场景迁 |

## 输出

- `before_rerun.blend`、`aligned_T_pose.blend`、`final_rest.blend`
- `preview_front.png`、`proof_raise.png`
- `SK_W_MainChar_01.fbx`、`tex_ascii\`、`material_name_map.json`

## 在 AI 会话中

触发：「做这个 mod」+ 模型目录。先读本文件。页面种子流程 7（冲突则换空闲号）节点：`st-sifu-run` → `st-sifu-judge` → `st-sifu-ue`。同步到 ZCode 后按页面编号执行。`--workflow-num N` 记调用日志；AI 结论用 `st-sifu-judge`。

## 单位与骨骼细则（实现约束）

- 头颈：`fit_psk_head_to_mmd()` 用「頭」「首」世界坐标，脸部子骨随头，颈部衔接。缺骨报错。
- 腿：`fit_psk_legs_to_mmd()` 纯子树平移對齊 足/ひざ/足首/つま先，**不缩放骨长**。
- 脸：`fit_psk_face_to_mmd()` 头骨锚点统一缩放、双眼中心平移、目/顎吸附；禁止旋转；禁止 warp 参考网格（warp 会让下巴采到 spine 权重）。
- 面部权重：`repair_face_weights()` 把头周围混入的 spine/teeth/tongue 并回 head。
- 尾巴：`sifu_tail` 宿主骨 spine_01 → spine_02 → pelvis；根段向宿主过渡约 8 厘米。
- `capture_tail_landmarks` 比较骨名，不要用 `is` 比 Blender 骨对象身份。
- 艾莲校服 PMX 的尾链命名为 `尾_0_1` … `尾_20_1`；尾骨识别需包含 `^尾(?:_|\d|$)`。迁移报告若显示无尾骨，不能直接打包：本模型应识别 21 根尾骨，尾巴顶点的腿骨动作位移应为 0。

## PSKX 源流程（pskx 顶替 PMX 生态位）

源是游戏抽取网格（如别人 mod 里拆出的 SK_XXX_00）时，不用 CATS/单位换算/日文骨名那套，改走：

```powershell
Set-Location E:/code/code/my_python
python -m ptools.blender_skill.pskx_migrate --pskx "源.gltf或.pskx" --psk "G:\相关工程文件\相关工程文件\SK_W_MainChar_01.psk" [--tex-root "FModel导出的角色目录"] --output "E:\mod_make\10.4\run_xxx"
```

- **优先用 FModel 的 glTF 导出当源**：UModel/旧 io_scene_psk_psa 的 PSKX 链路会丢面（同一 mesh 的 touming 段 PSK 版 76,965 面 vs glTF 版 84,537 面，少了 8,572 面，游戏里表现为破面）。glTF 由 Blender 自带 io_scene_gltf2 导入，**Blender 2.93 的导入器已按场景单位换算成厘米，不要再 ×100**，只需 `transform_apply(rotation+scale)` 烘干净对象变换。
- glTF 不带贴图：`--tex-root` 指 FModel 导出角色目录（含 Materials/*.json + Maps/*.png），JSON 的 `Textures.BaseColor` 末段即贴图名；UModel 布局的 `Materials/<名>.mat`（`Diffuse=`）也兼容。
- stage2 = `sifu_pipeline.prepare_pskx`：T-pose 烘焙、UE 骨名 landmark（head/neck_01/大腿/眼睛）、删源骨架留权重。
- stage3 = `transfer_weights_pskx`：同 PMX 流程的对齐/拟合，但权重用「同名骨恒等映射」——同名骨直接保留源的游戏级蒙皮，目标没有的骨（jiggle、modder 垃圾骨如 you/zuo）落回表面搬运。
- **TwoSided 补面**：FModel 材质 JSON 标 `TwoSided` 的槽（透明纱 touming）在游戏单面布料材质下会透视破面，管线自动复制面并翻法线。
- 头发识别：拼音材质按「含 发/髪/hair 或以 fa 结尾」（baihoufa/baiqianfa）。
- 无贴图/占位贴图槽：`touming`（无贴图）和 `jiadao→jindutiao`（100% 纯品红占位遮罩）不能删，用 `my_python/ptools/ue_skill/make_flat_tex.py <run目录>` 补平色 PNG（纱=米白、甲刀=浅粉；按 material_name_map.json 数据驱动找槽），FBX 不用重导。
- 目标 PSK **必须用 G 盘原件** `G:\相关工程文件\相关工程文件\SK_W_MainChar_01.psk`（268 骨原版）。`E:\edge下载\SK_W_MainChar_01\SK_W_MainChar_01.pskx` 是从装过尾巴 mod 的游戏里抽的（278 骨、多 10 根 `C_Tail*_Sec`），当目标会把污染骨架打进 pak 替换 Base_skeleton，游戏动画索引错位 → 进关卡即崩（2026-10-04 踩坑）。
- mod pak 的 `.sig` **必须拷当前游戏底包** `pakchunk0-WindowsNoEditor.sig`（file_ops.py 的既定机制）。拿旧 mod 留下的 sig（游戏更新过就过期）也会崩——同日踩坑，崩溃点表现为 `FPrecomputedVolumetricLightmap::AddToScene` 空指针，与角色无关的假象。
- G 盘不在时：Blender 侧等盘回来再跑；UE 侧 `ue build-sifu-mod --sifu-dir` 指本地暂存 `~mods` 目录绕开弹窗，盘回来后再拷 pak + 当前底包 sig 进游戏。

### 透明材质（2026-10-04，两版结论）

**游戏侧唯一可行做法：材质实例必须挂游戏自带主材质**（shipping 版着色器库里没有新材质的 shader，自建 Material 图在 UE 预览正常、游戏读不到）。**隐藏面片物理代理（touming 等「透明」槽）的验证配方**——从原版 mod 的 `touming.uasset` 二进制里扫出的引用（用 python 正则扫 uasset 里的 `/Game/...` 字符串即可还原任何 MI 的挂载）：

- 挂 **`/Game/Characters/_Shared/Materials/Master/Specifics/M_Chara_Childs_Hair`**（Masked+TwoSided+clip0.333），`Albedo=Solid_Black`，`AlphaMap` 用**纯黑灰度图**（仓库 `my_python/ptools/ue_skill/ue_assets/hide_mask/Alpha.png`，或 `make_flat_tex.py --hide <输出.png>` 现生成）→ 完全不可见。
- **关键：Childs_Hair 的遮罩读贴图灰度/亮度**（白=不透明、黑=透明），**不是 alpha 通道**——挂 `HairCard_Straight` 只有一半透（亮度不均），挂 alpha=0 但 RGB 非黑的图也不透。做隐藏贴图就做全黑 RGB 的平色图。
- 素材已入库（`sync_sample_content` 会自动镜像进 UE 工程）：`my_python/ptools/ue_skill/ue_assets/Content/Characters/_Shared/` 下 `Materials/Master/Specifics/M_Chara_Childs_Hair.uasset`、`Textures/Generic/Solid_Black.uasset`、`Textures/Hair/HairCard_Straight.uasset`。
- 这三个资产的 uasset 已入仓库 `ue_assets/Content/Characters/_Shared/` 同路径（sync_sample_content 自动拷进工程；pak 仍不带 `_Shared`，游戏用自己的真身）。
- **`M_CharaMaster_Cloth` 方案不可用**：其 Mask 输入不吃 BaseColor alpha，全黑 alpha=0 贴图挂上去在 UE 和游戏里都渲染成黑色（2026-10-04 实测）。工程 sample 拷贝显示 OPAQUE 也是 UModel 丢 blend 的假象。

UE 4.26 Python 建材质图的坑（仅编辑器内预览用途）：
- 连线 API 是 `MaterialEditingLibrary.connect_material_expressions(表达式, 输出名str, 表达式, 输名str)` 和 `connect_material_property(表达式, 输名str, MaterialProperty)`——**按名字连**；`expr.outputs`/`multiply.a` 等引脚属性是 protected 读不了。
- 枚举名：`unreal.MaterialProperty.MP_BASE_COLOR`（不是 MP_BASECOLOR）、`unreal.BlendMode.BLEND_MASKED`（不是 BLEND_Masked）。
- mod 自建材质必须放 `/Game/Characters/MainChar/W/Materials`——打包脚本会删 cooked `_Shared`，放那儿进不了 pak。
- TwoSided 材质配「手工补背面的几何」会共面 z-fighting：几何已翻面补背的用 TwoSided=False 版，原生单面几何（如头发卡）用双面版。
