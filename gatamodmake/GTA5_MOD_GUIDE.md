# GTA5 人物替换 Mod 制作经验

MMD PMX / Unity FBX → GTA5 Legacy (1.0.3889) 剧情模式 ped 替换/同伴。全程 overlay DLC，不动基础 RPF。

## 管线

`build.py --source <模型> --model <名>` → extract(stock模板) → blender_build(网格/骨架/材质) → build_ytd(贴图字典) → package(rpf) → verify(校验) → dist/stream/{model}.{ydd,yft,ymt,ytd}

测试安装：`py work/build_overlay.py ydd yft ytd --model <名> --prefix <前缀> --install` 产出独立 overlay 包（如 `dz*`、`bis*`），写进 dlclist 后启动。装包前必须杀掉 GTA5.exe。

## 关键机制（踩过的坑）

### .ymt 贴图覆盖
- `.ymt` 的 texId 按 `{部位}_diff_{NNN}_{字母}_{后缀}` 拼贴图名覆盖组件贴图 —— drawable 里 shader 的 sampler 名**会被这个约定名替换**，不是用 drawable 自己声明的名字。
- 所以 `.ytd` 必须把约定名（`head_diff_*`/`hair_diff_*`/`uppr_diff_*`/`lowr_diff_*`）的内容**直接换成目标贴图**（名字保留内容替换）。
- 约定名只留 `_a_` 变体足够（8.6MB vs 25MB）。25MB+ 会 ERR_GEN_ZLIB_2 闪退；pymateria 的 EmbeddedTexture 存的是解码后像素，DDS 格式/压缩改不了大小，只能砍张数或分辨率。

### 多图集合并（FBX 关键解法）
- Unity FBX 多材质多图集 + .ymt 每组件只有一张贴图 → 唯一稳定解：**把源图集预先合并成一张大 atlas**（2048²，每图集占 1024² 象限），把材质 UV 缩放映进象限，之后每个部件只有一个 stem，什么 strip/细节重映射都不用。
- V 轴方向：PIL paste 左上原点、Blender UV 左下原点、DDS 翻折 → 象限 `oy=(1-qy)*0.5`。翻错一次就是"脸吃 Map1、衣服变黑"。
- 网格面上挂的材质槽 ≠ 其 UV 对应的图集（前发挂 Body_2 但 UV 是按 Map1 发区画的）→ 按**顶点权重骨名**（hair 骨）判定改映到对图集象限，不要按空间盒判（比例尺坑：FBX 单位下头部 z>1.2 不是 0.15）。
- `HairShadow` 之类的 Unity 阴影贴花层直接删面，不然会把图集内容当阴影花纹盖在脸上。

### 骨架
- **骨名对照错 = 关节不挪**：GTA 骨名是 `SKEL_L_UpperArm` 不是 `SKEL_L_UpArm`。bone_map 里错一个名 → `edit_bones.get` 返回 None 静默跳过。
- 重定向做法：把 GTA 关节 rest 位移到源模型关节位（保层级/tag/动画轴），网格只整体平移不形变 —— 保持源比例+零售动画兼容。**不要**做"姿态对齐"（把源四肢摆成 GTA T-pose）：绕骨旋转烘姿态会让四肢变妖怪，关节位置适配已自洽。
- 无权重顶点（飘的刘海尖）兜底绑最近的 GTA 关节。

### 部件分类
- 按面分到 head/hair/uppr/lowr 槽，每槽独立 drawable。头发面要按**主导骨名含 hair** 判（不然材质名不含 hair 的发束面落到 uppr）。
- 部件 dominant 贴图按语义选（head→face 关键词），不是按面数 —— 颈部皮肤面数多过脸会把脸贴图挤成条带。

### 贴地问题（浮空）
- 悬空根因：GTA 走路动画把**骨盆钉在绝对高度**（~0.95m），脚到地只取决于腿链长度够不够 stock 腿。**改 rest 骨位/骨架下沉都救不了** —— rest 姿态下顶点位置不变，渲染时腿还是原来那么长。
- 能踩地的办法只有：①整个模型等比放大到腿够 stock 长（比例不变只是变大只，推荐）；②定制骨盆更低的 .ycd 动画（vanilla 没有现成矮骨盆动画，得改动画文件，大工程）；③接受悬浮。
- 只拉关节不拉顶点 = 步态变形且脚照样悬（顶点跟着原位置走，关节只是换了个枢轴）。
- 腿链只拉 z 不拉 x/y = 骨骼方向被掰弯，跑步时腿像妖怪一样扭。

### 部件级"隐藏衣服"（透明效果）
- Unity 模型的皮肤/衣服/配件常共用材质和图集 —— **不能按材质删**（会把皮肤一起带走）。
- 正确拆法：同一材质的面做**连通岛分析**（edge adjacency 洪泛）—— 衣服是一整块大岛，鞋/腕带/花等配件是小岛，删大留小就"衣服透明但配件在"。反向也成立（Body_1 = 皮肤大岛 + 内衣小岛，删小留大=脱内衣）。
- `HairShadow` 之类 Unity 阴影贴花层直接删面。
- 半透效果试过：Map2 alpha=128 + `ped_default_cutout.sps` —— cutout 是逐像素二值判定不是真混合，alpha=128 呈筛网状半透，能用但丑；DXT1 只有 1-bit alpha 会把半 alpha 压成 0（全消失），要保 alpha 必须 DXT5。

### 布料尾巴
- `CHARACTER_CLOTH_MESH`（≤254 顶点），根顶点钉骨 + 大腿碰撞胶囊 + ped_cloth shader；weight~0.02、wind_scale~3.0 摆动明显。

### FBX 导入
- `bpy.ops.object.join()` 后原对象引用全部失效，要重新取 `meshes[0]`。
- Unity FBX 不内嵌贴图：按 `Materials/MAT_*.json` 的贴图名手动绑 `_D.png`。
- `work/textures` 跨模型残留会串贴图，convert_materials 开头要清空。

### 打包
- assets.py package 校验 = 打包产物逐字节回读对比源文件，不一致即挂（RPF 内层条目有大小上限会截断）。
- 单文件 bisect 包（`build_overlay.py ydd|yft|ymt|ytd`）用来隔离哪个文件崩。
- 进游戏闪退先查 `Documents\Rockstar Games\GTA V\launcher.log` 崩溃地址。

### 调试技巧
- **贴图归属 bisect**：拿不准某面归哪个组件/贴哪个贴图 → 把该部件约定名换成纯色测试贴图（如纯粉），进游戏看它变不变色。一下就能分清是"贴图内容错"还是"组件归属错"。
- 预览只渲部分部件（leg 多）不代表产物坏，看 build.log 的 PARTS 计数。

## 待办
- 眨眼：GTA 是 morph 驱动，Sollumz 不导 morph target，需手写 MorphController 块（未做）。
- 尾物理已接但未在 FBX 模型上验。
- InfinityFree 上传需要 IFREE_FTP_USER/PASS。
