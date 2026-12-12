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

### 硬性条件：导入模型和原生模型重叠，三视图都要看（2026-12-10）

宣告对齐、绑定或这版能进游戏之前，必须把**导入的模型**和**原生主角身体**叠在同一位置，用正交相机看完三张：

- 主视（从正面看）
- 侧视（从侧面看）
- 俯视（从正上方看）

少一张就不能验收。只看主视、只看一张透视图、或只报顶点距离，都不算过。三张都要能指出胸、肩臂、头、腿、脚和原生身体差在前后、高低还是宽窄。差还在就继续改，不能写成已通过。

对齐只用骨骼的平移和旋转。整根骨头带着自己的蒙皮一起动，父骨动了子骨跟着动。禁止按顶点组把胸、锁骨、大臂、小臂、腿拆开挪网格，禁止逐块改顶点坐标。那样接缝会撕开，看起来是碎的。网格顶点坐标保持不动，也不缩放骨头去贴皮肤外轮廓。三视图看的是骨骼摆完之后的蒙皮。

原生身体用游戏原版网格（`ref_source_mesh` / 原版 `SK_W_MainChar_01`），导入模型用正在做的这套蒙皮。两边顶点坐标都不为了重叠去改。

### 硬性条件：骨骼左右对称，脊椎在中轴线上（2026-12-10）

三视图一起查。骨骼不满足下面两条，对齐不算过。

- 中轴线是原版骨盆和脊柱共用的那条 X，不是世界坐标 0。原版在 `x=-5.47` 附近。`pelvis`、`spine_01`、`spine_02`、`spine_03`、`neck_01`、`neck_02`、`head` 的头部都要在这条线上，左右偏差超过 0.5 厘米不算过。不许把脊柱挪到胸口外轮廓上。两个模型的中线重合度见下一节。
- 左右成对的骨头互为镜像：锁骨、手臂、手、大腿、小腿、脚到中轴线的距离相同，高度和前后相同，旋转相反。只拉一边、或左右用不同的角度，都不算过。

### 硬性条件：T 字手臂一条线、中线重合度、肩膀高度（2026-12-10）

双臂摆成 T 字（向两侧平伸）后，下面三项和重合比例一起打印。有一项超差，对齐不算过。

- **左右手臂一条线。** 比的是整条手臂，不是只看肩膀。大臂、小臂、手三处，各取该段权重顶点的中位高度。左侧和右侧的高度差都要在 0.5 厘米以内，前后差也在 0.5 厘米以内。同一侧从大臂到手的高度差超过 1 厘米，这只手臂是斜的，也不算过。只抬一边，把另一条手臂留在下面，不算过。
- **骨骼中线重合度。** 脊柱链取 `pelvis`、`spine_01`、`spine_02`、`spine_03`、`neck_01`、`neck_02`、`head` 的头部到骨盆中线的距离，最大的那一个记作骨骼偏差。骨骼中线重合度 = 1 − 骨骼偏差 / 5 厘米。偏差超过 0.5 厘米（重合度低于 0.9）不算过。两个模型再比一条中线：躯干中段（大约腰到胸，去掉离中线 14 厘米以外的手臂和飘出的衣摆）取左右中点，再和左右锁骨、左右大腿、左右脚的中点一起平均。模型中线差超过 1 厘米不算过。
- **肩膀高度。** 每一侧肩膀上沿（锁骨和大臂权重里，离中线大约 8 到 24 厘米这一段的 90% 高度）和另一具模型的同一侧比。左右两边的高低差都要在 1 厘米以内。肩膀低于袖子或顶出袖子上沿，都不算过。左右用同一个高度来抬，好让两条手臂还在一条线上。
- **两模型的手臂中线、脚中线。** 各取左右中点，再比两个模型。手臂中线用大臂、小臂、手三段权重顶点的中位 X，左右相加除以 2。脚中线用脚和脚掌权重顶点的中位 X，左右相加除以 2。相差 = 原生身体的中点 X − 导入模型的中点 X。重合率 = 1 − |相差| / 5 厘米。相差和重合率都要打印。相差超过 0.5 厘米（重合率低于 0.9）不算过。只对齐一边、把中点留在中轴线外面，也不算过。

### 硬性条件：重合率和距离差值表（2026-12-10）

正视图、侧视图、俯视图改完都要出这张表。四肢分开各一行：左臂、右臂、左腿、右腿。单位厘米。

每一行取该肢体权重顶点的中位位置，不是骨头头部。臂含 `upperarm`、`lowerarm`、`hand` 和五指。腿含 `thigh`、`calf`、`foot`、`ball`。左右按骨头名后缀 `_l`、`_r` 分开。中位是把该轴坐标排序后取中间那个，X、Y、Z 各自取。

相差 = 原生身体（黑）的中位 − 导入模型（红）的中位。三列是左右（X）、前后（Y）、高低（Z）。前后以角色面朝的方向为前，Y 减小是更靠前。三维距离是这三列的平方和再开方。重合率 = 1 − 三维距离 / 5 厘米，算出来小于 0 就记 0。

表下再附六行分段：左右大腿、左右小腿、左右脚。算法相同。分段两边的顶点数差了三倍以上时，这一行的中位不能拿来当移动量：红侧小腿权重点常常只剩膝盖附近几百个，黑侧小腿落在脚踝，高低差会被算成十几厘米。这时改用侧视里同一高度段的前沿（该高度段里靠前的 20% 位置）来比前后。

任一肢体或任一分段的三维距离超过 0.5 厘米（重合率低于 0.9）不算过。左右差、前后差、高低差都要能在表上读出来，不能只报一个合数。

### 硬性条件：重合比例（2026-12-10）

对齐每次改完都要报两个模型的重合比例。下降就不留这次改动。

身体范围去掉头发和猫耳（材质槽 `T_slot_02`、`T_slot_17`、`T_slot_18`），脸、衣服、四肢留着。正交投影到主视（XZ）、侧视（YZ）、俯视（XY），格子 1 厘米。每一视图的重合比例是红色剪影被黑色剪影盖住的格子数，除以红色格子数。三项平均就是这版的重合比例。交并比（交集除以并集）和「红色顶点离黑色表面 3 厘米以内的比例」一起打印，用来看是套住了还是只擦到边。

| 阶段 | 必须看到 |
| --- | --- |
| 重叠三视图 | 导入模型与原生身体同位置的主视、侧视、俯视都看过，三处轮廓对齐 |
| 骨骼对称 | 脊柱各节在同一条中轴线上；左右成对骨头互为镜像 |
| T字臂线 | 双臂平伸时，左右大臂、小臂、手在同一条水平线上；左右高度差超过 0.5 厘米，或同一条手臂从肩到手斜了超过 1 厘米，不算过 |
| 中线重合度 | 脊柱贴骨盆中线，重合度低于 0.9 不算过；两个模型的躯干中线差超过 1 厘米不算过 |
| 肩膀高度 | 左右肩膀上沿分别和另一具模型的同一侧比，高低差超过 1 厘米不算过 |
| 手臂中线 | 两个模型的左右手臂中点之差，超过 0.5 厘米（重合率低于 0.9）不算过 |
| 脚中线 | 两个模型的左右脚中点之差，超过 0.5 厘米（重合率低于 0.9）不算过 |
| 距离差值表 | 四肢分开列出左右、前后、高低相差和三维距离、重合率；任一段超过 0.5 厘米（重合率低于 0.9）不算过 |
| 重合比例 | 主视、侧视、俯视的红色被黑色盖住的比例，三项平均；改完不得下降 |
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
| 正视一只脚朝外撇，脚骨欧拉角却是 0 | 看本地位移是不是镜像，再看大腿、小腿、脚到骨盆中线的左右差。差了几厘米，整条腿就被撑到中线外面。两只脚的平移收成镜像，两条大腿用同一个世界坐标 X 收到中线上。脚掌骨轴一上一下是绑定静止姿，不要转 180 度去补镜像，脚趾蒙皮会翻面 |
| 距离差值表里脚的前后差有 7～8 厘米，或小腿高低差有十几厘米 | 脚比鞋长时对齐的是鞋头（该高度段最前的点），中位留在脚跟，这列不能当成脚还在后面，也不要再按中位把脚往前推。小腿两边顶点数差三倍以上时，中位不作移动量，改比同一高度段的前沿 |

### 脚扭和距离差值（2026-12-10）

预览文件是 `H:\mod_backup\hair_preview\overlay_legs.blend`。红身体是原版网格，黑的是正在做的蒙皮。顶点坐标不动。这次脚朝外撇，姿势角是 0，问题在平移：

- 左脚本地位移 `[-1.17, -1.05, -2.38]`，右脚 `[1.63, 0.34, -2.32]`，不是镜像。清成镜像后再用同一个世界 Y 把两只鞋头一起对齐。单独平移一只脚会把脚踝剪开。
- 大腿、小腿、脚到骨盆中线的左右差都是约 **-4.2 厘米**，右边整条腿在中线外面。来源是更早一步把骨盆、锁骨、大腿、脚的网格中点各自收到世界 0，左右不再关于脊柱对称。两条大腿用同一个世界 X（这次是 +2.08 厘米）一起收，左右差回到 0。
- 距离表里小腿高低差约 -13 厘米是假的：红侧小腿只有三百多个点在膝盖附近，黑侧两千多个点在脚踝。顶点数差超过三倍，这一行不能当移动量。
- 鞋头对齐之后，脚的中位仍在鞋后面约 7～8 厘米，因为红脚比黑鞋长，中位落在脚跟。按这个中位再往前推，鞋头会伸出鞋子。之前按中位推过一次，侧视能看见。

这套预览姿势不写回 `final_rest.blend`，也不替换游戏骨架。打包进游戏的是静止姿网格，绑原版 `Base_skeleton`，导入时 `update_skeleton_reference_pose` 保持关闭。游戏里看不到红身体这次的摆位。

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
