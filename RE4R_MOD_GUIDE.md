# 生化危机 4 重制版：PMX 换里昂

身体网格、外部骨架和装进游戏，都在一个脚本里：`ptools/re4r_mod/build_retarget.py`。用 Blender 跑它，不要再套一层 `run_guide.py`，也不要改运行目录里的旧副本。

贴图转换用的是另一套 Blender（4.2 才有 Modding Toolkit），所以仍是旁边的 `convert_tex.py` 和 `make_neutral_tex.py`。网格构建不要调用它们。

## 跑法

网格用 Blender 4.5：`D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe`。

不传参数就是当前菲谢尔路径（脚本顶部 `DEFAULTS`）。捐赠网格必须是黄昏江湖那份 T 字骨架，10568 字节，不要用原版解包（手臂下垂，骨架 5512 字节）。

```text
blender --background --python ptools/re4r_mod/build_retarget.py -- donor.mesh pmx out.mesh manifest.json rest.png [prop.pmx]
```

第 6 个 `prop.pmx` 可选，用来并入手持小道具（例如阿哈的 `假面.pmx`）：道具原点视为握把，贴到左手腕并刚性绑 `手首.L`，材质仍按 manifest 的 PMX 材质名分槽。

脚本结束时如果 `re4` 没在运行，会把身体网格复制到 `cha000`–`cha003` 的 `*_00`，并写上 `cha000.skeleton.5`。不覆盖 mdf。游戏开着就只打印 `INSTALL_SKIP`。

成功日志里要有：`ARM_EXPORT (1.0, 1.0, 1.0)`、`ELBOW`、`FINGER`、`SHRINK`、`GUN_REACH`、`EXPORT {'FINISHED'}`、`SKEL`、`INSTALL`。

## 不要做

- 不要重写 mdf。可用的是黄昏江湖那份 14192 字节。少一个材质名，整个人发灰。
- 不要打未加密 pak。游戏不读。
- 不要只换一套服装。四个 `*_00` 一起换。
- 不要把夕的头发装进 `cha000_20`、`cha003_20`。那是头发物理资产槽（黄昏江湖原版=头+物理发），要放只能放当前角色自己的头发，见下面「头发物理」。
- 不要在 `re4` 还开着时盖 loose 文件。
- 导出前 `arm.scale` 必须是 1。网格骨架和 `cha000.skeleton.5` 不一致时，游戏会把人再拉长。
- 不要只缩网格、不缩外部骨架。`fit_to_skeleton` 先贴到里昂身高，`shrink_applied` 再用同一个倍数把顶点和骨架一起缩回去。
- 不要从手腕按中指一个比例缩短全部手指。大拇指和小指会漂出模型。
- 不要把指骨的 Blender Y 轴扭到沿手指。手指长度在骨骼局部 X 上，这样改会把弯曲轴转开大约 80 度，握枪时拇指和食指拧掉。指骨只平移，不改朝向。
- 不要改 `L_Wep` / `R_Wep` 的平移。握枪动作每帧把武器骨写回原位，改了游戏里看不出来。枪偏前时用 `reach_for_gun` 把手和手指送向枪，掌骨留在原地。
- 不要调用已经删掉的压胸、拉平、脖子重绑、按半径抢大腿。靴子规则还在：主导骨是 Thigh 或 Shin 且 `z < 0.16` 的顶点给同侧 Foot。

## 路径

游戏目录名在 `EVIL 4` 和 `BIOHAZARD` 之间是两个空格：

`G:\SteamLibrary\steamapps\common\RESIDENT EVIL 4  BIOHAZARD RE4`

玩家是 `natives\STM\_Chainsaw\Character\ch\cha0\cha000`，不是 `chc0`。REFramework 的 `LooseFileLoader_Enabled=true`。

REFramework 在 RE4R 里的配置正本是**游戏根目录 `re2_fw_config.txt`**（沿用 re2_ 前缀，日志也是 `re2_framework_log.txt`）；根目录那个 `re4_fw_config.txt` 是早先自造的，游戏根本不读，改它等于没改。想确认松散文件真的被加载，把 `re2_fw_config.txt` 里 `LooseFileLoader_LogLooseFiles` / `LooseFileLoader_LogAccessedFiles` 改 true，进游戏看 `reframework_loose_files.txt`。

| 用途 | 路径 |
|---|---|
| 捐赠网格 | `E:\mod_make\RE4_Fischl\guide_run\DuskJianghu\...\cha0\cha000\00\cha000_00.mesh.221108797` |
| 捐赠骨架 | 同目录上一级 `cha000.skeleton.5`，10568 字节 |
| 脚本写出 | `E:\mod_make\RE4_Fischl\guide_run\out\` |
| 游戏身体 | `...\ch\cha0\cha00N\00\cha00N_00.mesh.221108797`，N 为 0–3 |
| 游戏骨架 | `...\ch\cha0\cha000.skeleton.5` |
| 材质 | `cha000_00.mdf2.32`，14192 字节，不要换 |
| 贴图 | `...\ch\Dimcirui\` |

手枪挂在 `Forearm → Hand → Hand_end → Wep`。转肘时掌骨落到掌心，枪跟着掌骨走。

## 打包发布 zip（Fluffy 报 `CopyFile failed`）

2026-12-14 用户装莉莉包报 `Installed mod with errors: lili (9 files failed to copy)`，9 行 `Error: CopyFile failed with`，但 `Backed up 74 / Copied 74`——74 个真文件其实全复制成功。原因在包本身：`PowerShell Compress-Archive`（Windows PowerShell 5.1）写出的 zip，条目名用 `\` 分隔（84 条里 83 条），并且额外写了 9 条以 `\` 结尾的目录条目；Fluffy 把目录条目当普通文件去 CopyFile，于是正好 9 行失败。`Modified 49 paths in game archives` 只是 Fluffy 刷自己的 ArchiveList，正常。

修复：用 `python -m ptools.re4r_mod.pack_mod_zip <源目录> <输出.zip> [--prefix natives]` 重打包——只写文件条目、`/` 分隔、无目录条目，写完回读自验（条目数、无反斜杠、无目录条目、逐文件 SHA-256 与源一致）。别再拿 `Compress-Archive` 出包；解压验包用 `Expand-Archive` 或 7-Zip 都行。

**出包要按「全量引用」取**：直接从游戏目录 `natives` 全量拷（排除 `*.bak*`），不要只从 `pkg` 复制——`pkg` 漏过 `_20` 头纱的 `ch/Nakomi/Alpha_ALBD.tex`，而 `cha000_20.mdf2.32` / `cha003_20.mdf2.32` 都引用它，别人装上就**卡在加载界面无限读条**（不是崩）。同理 `pkg` 还漏了 `drs2_ALBD/EMI`、43KB 版 `chain.53`、替换小刀 `wp50/wp5000`。出包后用 `python -m ptools.re4r_mod.check_tex_refs <zip|natives目录>` 自检 mdf→贴图引用，缺一张就会卡加载。

**2026-12-14 验收**：`re4r_lili_v72_full.zip`（88 natives + README，45,383,900 字节，SHA256 `74ab2366…ec0664`）对方机器实测通过——Leon 默认服装读档进村正常；`LooseFileLoader_LogLooseFiles=true` 日志读到 `ch/Nakomi/Alpha_ALBD.tex.143221013`、`cha000_20.mesh/.mdf2.32/.chain.53`、小刀 mesh/贴图，无 file not found、无 cha0/Chainsaw 报错。与旧包逐字节比：74 文件完全相同，仅新增 14 个引用件。装法要**先删 `natives\cha0` 再解压覆盖**，别在上个角色残留上盖。

## 材质

mdf 顺序：`body, metal2, hei, dress2, jin, yifu`。着色器 `_Chainsaw/MasterMaterial/Master/Env_Default_Emissive.mmtr`。物体名 `Group_0_Sub_0__body` 到 `Sub_5__yifu`。

槽位映射两种走法：manifest 只给 `{name, png}` 时按贴图文件名启发式（菲谢尔那套）；给 `{mat, slot, tile}` 时按 PMX 材质名映射，`tile` 是图集的归一化 `[u0,v0,w,h]`（**UV 空间，v0 从下往上**，图集若按像素行从上往下排要换算），UV 会重映射进 tile；`slot: "DROP"` 整块丢弃该部件。莉莉用后者：`E:\mod_make\RE4_Lili\run\pack_atlas.py`（PIL shelf 打包）从 17 张贴图打出 6 张图集 + `layout.json`（当 build 的 manifest）+ `manifest_tex.json`（喂 convert_tex.py）。17 张贴图多于 6 槽时必须合并图集，材质名以 PMX 日文本名为准（英文名常为空白）。MMD 的 `*+` 叠加高光层、`eye hi*`、`emo*`、`Cheek` 这类表情/高光覆盖网格必须 DROP——它们是黑底加色图，游戏里不透明会罩住本体（头发全黑、眼睛黑块）。

ALBD、EMI 格式字节 `0x63`（BC7_UNORM_SRGB）。NRRC 是 `0x62`（BC7_UNORM）。2048 带 mip 的 ALBD 是 5595624 字节。平坦法线或黑自发光是 8600 字节。身体发绿时换平坦 NRRC，不要重写 mdf。

有独立眼睛图（`瞳.png`、`目光.png` 等）才做 metal2 图集。没有这些图的模型不要把脸或头发塞进眼睛槽。`白目`、`星目` 留在脸贴图上。`spa`、`sph`、`bmp` 丢掉。

贴图用 Blender 4.2：`D:\blender\blender-4.2.23-windows-x64\blender.exe`，跑 `convert_tex.py`（ALBD）和 `make_neutral_tex.py`（平坦 NRRC、黑 EMI）。

## 症状

| 看到的 | 处理 |
|---|---|
| 走路脖子拉成长颈鹿 | 首/頭/髪 必须都绑 Neck_1，不要绑 Head/Neck_0——黄昏江湖捐赠网格整个头颈组件就是全 Neck_1 刚性跟随；拆到两根骨动画里会拉开 |
| 中段胸被腰部牵着走 | 有「上半身1」的模型要显式映射 Spine_1，否则默认落进 Spine_0 |
| 人被拉成里昂那么高 | 网格和 `cha000.skeleton.5` 要用同一个 `SHRINK` 倍数 |
| 手臂下垂、腿是对的 | 捐赠网格用了原版解包。换成黄昏江湖的 T 字网格 |
| 拇指、小指漂在模型外 | 不要整手从手腕一起缩。每节指骨平移到模型上 |
| 拇指、食指握枪时拧开 | 指骨朝向被改过。只平移，保持原来的局部轴 |
| 枪在手前面 | 先转肘让掌骨贴掌心。还偏前就跑 `reach_for_gun`，不要改 Wep |
| 整个人发灰 | 六个材质名没齐 |
| 身体发绿 | 换平坦 NRRC |
| 改了文件游戏没变 | `re4` 没完全退出，或 loose 加载没开 |

## 头发物理（chaXXX_20 + .chain.53）

黄昏江湖把「头+物理发」放在 `cha000_20`/`cha003_20` 网格里：网格自带 180 骨架
（身体骨 + ~110 根 `Hair_*/Ahoge/Earring_*` 发链骨，全部挂在 Head 下），
`*_20.chain.53` 按骨名驱动发链骨摆动；`AppSystem\Character\ch0a0z0\Costume\cha003_20.pfb.17`
是把网格+mdf+chain 组装起来的 prefab。`_00` 网格本身是无头身体（zmax≈1.5）。
只做 `_00` 换皮时 `_20` 保持原样也行（小一号的黄昏江湖头藏在动漫大头里看不见），
要给新角色做物理发才动它，参考 `E:\mod_make\RE4_Lili\run\build_hair20.py`：

- 从已导出的 `_00` 抽 hei(发)子网格（只含 MI_Hair1/MI_Bangs1），按 UV u<0.5 拆刘海/长发，
  tile 是 `[u0,v0,w,h]` 半幅可逆解回原始 UV。
- `_20` 骨架先按 SHRINK_K 同比例缩（Head 与游戏 Head 同位），发顶点按最近链段投影绑权，
  链根前 ~22% 混 Head 保持头皮刚性，刘海全绑 Head，end 骨只是折线末端不绑。
- 长发超过黄昏江湖链长的先把链整体拉长再绑（顶点分布 90 分位定倍率，cap 0.85~2.2）。
- `_00` 的发材质（MI_Hair1/MI_Bangs1）同步打进 DROP 再重建 `_00`——`_00` 必须无发，
  否则和 `_20` 叠出第二层且背面/遮挡渲成黑色（用户实测"两层头发多一层黑的"）。
  但六槽材质一个都不能缺：网格材质数少于 mdf 会让**整个 mdf 不绑定、全模型黑**，
  缺槽必须用退化三角 stub 占位（build_retarget 里 make_slot_stub 自动补）。
  `_20` 同理：mdf 有 hair/hair2/face/eye/body/metal2/yifu 七项，只交两个发子网格
  会整网无贴图（黑），缺的五个也要 stub——build_hair20.py 已自动补。
- 头部蒙皮分两骨：游戏转头/视线动画驱动 **Head**，Neck_1 只管颈部姿态。
  脸/眼必须绑 Head，头巾头饰按高度切（z>1.44→Head、1.40~1.44 半混），颈皮留
  Neck_1——全绑 Neck_1 会"头发动了脸不动"（v6 修复，build_retarget 已固化）。
  阿哈 2026-12-04 又踩到反向版本：PMX「頭」重定向落 Neck_1，`hei` 发帽/发根大量
  Neck_1，脸(`jin`)已经纯 Head，低头时变成“脸下去了头发还在原位”。因此 `hei` mesh
  不应残留 Neck_1：高位发根/发帽转 Head，低位长发上误混的 Neck_1 转主导 Pc 链；
  `body` 只按头高区(z>1.44 全转、1.40~1.44 半混)转 Head，颈皮仍留 Neck_1。
- 头巾/面纱类布料别留在 `_00`：物理发会穿透它。把 dress2 Alpha tile 里
  连通且 z>1.4 的布片抽进 `_20`：z>1.40 头骨覆盖区绑 Head（跟头转），
  其余绑最近发链（离链 >10cm 的下摆绑 Spine），`_00` 同布片删除；
  放 `_20` 的 face 槽（`_00` 无 face 材质，face_ALBD 写头巾图不冲突）。
  防头发摆出头巾（无碰撞体系，几何+权重压）：BVH 找头巾罩内发顶点，
  沿内法线推到罩面下 14mm；z>1.38 罩内段整段绑 Head（罩内看不见）；
  其余罩内顶点 Head 占比 ≥55% 减摆幅。build_hair20.py + drop_veil.py 已实现。
- **下垂布料（袖/裙摆/披风/大飘带）都要上物理**，别只给头发上：
  - `.chain.53` 按 **terminate 骨名（UTF-16 字符串+murmur 哈希）** 识别链，
    从末骨沿父链数 nodeCount 节。捐赠 `cha000_00.chain.53` 驱动
    `Tail`(16节,hip锚) + `Breast_L/R`(2节) 三组；骨不在骨架=死链。
  - **`_00` 链文件其实会加载**（si leon mod 的 29 组自定义 `cha000_00.chain.53`
    袖/裙/胸链全工作为证，它还同文件撒 `cha002_00`/`cha003_00` 覆盖三槽）。
    早先"无 pfb 引用=死资产"结论是错的。后续排坑又洗掉两个嫌疑：骨名带
    `.001` 后缀不是死因（v19 全改干净名照样不动）；链组 `windID=1`（克隆
    `_00` 原版组带过来的越界引用，工作组全是 0）也要顺手置 0。
    **真因是 `_20` 的链组件挂在 `Head` 骨下**（cha003_20.pfb 里明文），
    只驱动 Head 子树内关节——发链能动因为发骨全在 Head 下，挂 L_Hand/
    Hip/Spine_2 的袖/裙/胸链天然出界，数据写再对也不动。**布料/乳摇物理
    必须放 `_00`（全身资产，链组件覆盖整个骨架）**。v20 反转 v17 的搬运：
    cloth_data.pkl/breast_data.pkl 存的 _00 原始顶点+权重+源材质完整搬回
    `_00` 对应子网格（port00.py），`_20` 按位置删除搬出顶点还原纯头发
    （strip20.py）；`_00` 内按 si 的 terminate 名建骨链——
    `L/R_sleeveD_01_jnt_1→29`（8 节挂 L/R_Hand）、`chest_L/R→chest_L/R_tail`
    （2 节挂 Spine_2）、`Tail_00~14→tail_jnt17_tail`（复用 16 节链，只有
    末 6 节在 si 组 nodeCount=6 内被驱动）；**链文件直接用 si 的
    `cha000_00.chain.53`（16464B，29 组，游戏内验证过）撒三槽**——
    链解析只认 terminate 名+哈希，中间节名随意，用不到的组
    （dress_11 裙环/ribbon*）不解析也无害。_20 链保持发链原样。
  - **writeMDF 写出的 .mdf2 是坏的**（读回/导入都死循环）——别用它给
    `_20` 加材质槽。要挂新贴图用**现有材质的独占贴图槽**：`_20` 的 `eye`
    材质是 stub（_00 没有 eye 材质，`Dimcirui/eye_*` 是 _20 独占路径），
    布料子网格并进 `Group_0_Sub_3__eye`（材质数不变不用动 mdf），把
    `dress2_ALBD/EMI.tex` 复制成 `eye_ALBD/EMI.tex` 即可。`face` 同理
    已被头巾占用。
  - 激活死链：在网格骨架里补骨链时**骨名不许带点号**（.001 后缀=死链，见上），
    别用链文件里的 .001 名——自建干净名（如 `Slv_L_00→Slv_L_end` 挂 `L_Hand`，
    R 镜像），再把链文件 terminate 名+pymmh3.hash_wide 哈希同步改掉。
    里昂网格本有 `Breast_L_end`（无 .001，原版乳摇骨）不能占用。
    摆幅不明显别加骨——改 chain.53 里该组的 `settingID` 换参数预设即可
    （id=13 乳摇 hardness 0.6 微幅；id=8 弹簧布料明显摆动；writeREChain
    前 Header 的 count 字段要手动同步 list 长度，padding2 转 int）。
  - 袖片**按连通块选**别按位置切：只收跨过 |x|>0.55 且 ≥100 顶点的大袖片，
    小块手/腕/指装饰会误绑变形（v10 踩过，还原时 t=1 顶点已无原权重，
    需兜底绑回手骨）；**物理边界要在指尖以外**：|x|≤0.54 的袖段包着手腕
    和手背，也进渐混会把手拉变形——|x|<0.54 全留原权重、0.54~0.64 渐混、
    >0.64 全链（v11 从 0.45 开始混还是拉手腕，v12 收到 0.54 才好）。
    裙摆背部 dress2 顶点投影绑最近 Tail 段，近身处保留 20% 原权重。
    sleeve_chain.py 已实现（2806 袖 + 336 摆）。
  - **权重清坏了别猜，按位置移植原权重**：误绑顶点清权后兜底绑手掌会丢
    指节绑定（v12 手指饰件不跟手指，靠 finger_fix.py 修好）——从重建前
    保存的 `_00` 副本（hair_src 那份）按 KD-tree 位置匹配把原顶点组
    权重整组抄回来，0 距离漏配，比最近骨猜测准确。**但移植选区会连带
    冲掉区域里的物理权重**（v13 手指移植把手区袖片的 Breast 权重一起
    还原没了，breastW=0 → 袖子物理消失）——移植完要重跑 sleeve_chain
    把物理权重绑回来，或移植时排除已绑定物理骨的顶点。
  - **乳摇（对照 Ada 提夫洛丝 mod 学到的正解）**：顶点绑 `breast_L/R`
    （链 node0，主蒙皮层），`breast_L/R_tail` 是链尾**不蒙皮**；骨架
    胸骨→breast→tail 二级。`cha200_00.chain` 每组 2 节点 terminate 于
    `breast_*_tail`，SET4：hardness 0.2/damping 0.12/gravity -9.8/
    spring 0.1/angleLimit 1.31rad/collR 0.01。breast 骨只存在于网格
    内嵌骨架（fbxskel 没有）→ **链解析走网格内嵌骨架**再证。艾达无
    pfb 物理也活=角色 prefab 原生有 _00 链组件；里昂没有→`_00` 链死。
    莉莉实现：胸区顶点（乳尖球域 r<8.5cm，仅 body/dress2/yifu 材质）
    搬进 `_20` 对应槽，breast_L/R 挂 Spine_2，顶点按乳尖距离径向衰减
    绑 breast（内 0.9 → 边界 0），链组+SET4 整组克隆进 cha000_20.chain。
    breast_stage_a/b.py + breast_chain.py 已实现。

  - **乳摇正解 v2（v68 管线实测）**：顶点原地绑 `_00` 网格自带的 `Breast_L/R_00`
    （里昂遗留骨，只在内嵌骨架，链解析命中网格关节——同 Slv 教训），
    `Breast_*_end` 是链尾不蒙皮；`_00` 链组 terminate `chest_*_tail`→`Breast_*_end`
    + `pymmh3.hash_wide` 改哈希即可（SET5 = 艾达乳摇参数 hardness 0.2/damping 0.12）。
    **裂缝=相邻顶点胸权重差>0.35**（_probe_chestseam）：双球域（两侧 apex 独立）
    径向衰减 + 4 轮沿边平滑 + 差>0.25 边均值钳制 → 跳变归零；中线顶点自然各半，
    别按 x 符号硬切（硬切=中缝必裂）。`_breast_bind.py` 实现（球域 r_in 2.8cm/
    r_out 6.5-7.5cm/WMAX 0.9，apex z≈1.17）。
  - **`hei` 合并材质不带图集打包**：layout 把 MI_Bangs1/MI_Hair1 并进 hei 槽后，
    子网格保留的是各材质原始满幅 UV（两边 u 都 0~1 混叠）——按平均 u<0.5 拆
    刘海/长发是错的（那是旧 hair_src 2×2 图集布局的假设），会把两材质面切碎。
    正解：导入 lili.pmx 按顶点位置回溯材质分面（build_hair20.py 的 pos2tag），
    UV 原样直通。同理 `_refit20b` 的 SRC 必须指向 build_hair20 刚写的
    `out\cha000_20`——指 `pipe\pkg` 会把旧几何盖回新构建（pkg 的 _20 是 v38
    代抬高几何，头发浮 6cm 的元凶）。
  - **乳摇 v2 游戏内验收通过**（无裂缝，幅度正常）。apex z 1.17、r_out 7.5cm
    时上缘覆盖满意；残边钳制 12 轮才全收敛（3 轮不够）。
  - **部位"不想变形"= 刚性单骨，不是删权重**：脚 3728v 100% 绑同侧 `_Foot`
    （整鞋成刚体随脚骨走不拉伸）；脸/领口 z>1.28 的 Neck_1 顶点 100% 改 Head
    （领口不再随脖子扭）。`_rigid_ff.py`。注意子网格可能没目标组名，
    vertex_groups.new 先建再加；v.groups[i].weight 只读，清权要用
    `vg.add([i],0.0,'REPLACE')` 逐组清。
  - **头巾物理试袖参数失败已回退**：`_20` 链那 7 条驱动头巾的链
    （Hair_La/Ra/Lc/Rc/Ld/Rd/B）试过克隆 `_00` 袖 SET3（hardness 0.4/
    damping 0.6/spring 0.05/grav −9.8）当 SET6——游戏里又肉又飘不像布，
    已改回原 SET0（马尾参数 hardness 0.3/damping 0.3/grav −15 重垂感）。
    教训：writeREChain 前要把 ChainSettingsList 各项 `padding2` 转 int
    （v52+ 是 uint 字段，read 回来是 float，不转写一半崩文件）。

  - `_20` 头巾/发带垂尾别绑 Spine_2 兜底（静态，发链摆时底端拖着不动），
    Spine 兜底的垂布顶点改绑**最近发链段**（投影取段两端骨按 t 分权），
    ribbon_bind.py 已实现。**远端（离链 >11cm）顶点 100% 绑链会甩得太狠**
    （走路周期性"头发跳"），掺 50% Spine_2 压幅（cloth_stage_b.py 里
    VEIL damped 段）。
  - Blender 脚本坑：同进程 `bpy.ops.wm.read_homefile` 后再 `importfile`
    第二次会死循环——多文件处理拆多个进程跑；stdout 加
    `sys.stdout.reconfigure(line_buffering=True)` 才能实时看日志。
    `bpy.ops.mesh.separate` 靠 edit 模式选区不稳，搬面用 from_pydata
    手动重建 + bmesh 删孤立点。
  - 新链可用已装的 RE-Chain-Editor 插件写 chain.53
    （`modules/file_re_chain.py` 有完整 read/write，骨名哈希= `pymmh3.hash_wide`）。
  头发只留 `_20` 物理层。抽发源是重建前保存的带发 `_00` 副本
  （如 `cha000_00_hair_src.mesh`），build_hair20.py 的 MESH00 指向它。
  注意 hair_src 是旧骨架存档——build_hair20 用它的 Head 定 `k` 缩放，
  骨架一旦换比例（如「骨骼适配网格」版 1.48m）重建出的 `_20` 头就悬回
  旧高度（双层发复发），必须再过 `_refit20.py`（共享骨取新 `_00` rest、
  自定义骨保局部、顶点按 `Σw·(new·old⁻¹)` 重绑，幂等）；
  pipeline_run.py 已加 `refit20` 阶段在 hair20 之后。
- `_00` 要 DROP 的不止发材质：和 `_20` 重复的件都要丢——莉莉例子里
  `MI_Alpha1`（头纱，`_20` face 槽已带物理版）和 `辫子花`（发辫，
  `_20` hair 槽的 Hair_Lb/Rb 链覆盖同区域）也进了 manifest DROP，
  否则刚性件叠在物理层上又是"两层头发"。判断法：PMX 逐材质 dump
  顶点 z 范围，和 `_20` 子网格覆盖区重叠的归 DROP。
- 重建的发子网格要 `mesh.normals_make_consistent(inside=False)` 统一法线朝外，
  from_pydata 重建的绕序不一致会导致游戏内大片发暗。
- **武器挂点 = `L_Palm`/`R_Palm` 骨**：原版里昂手指全绑 Palm（3251 顶点），
  枪按 Palm 局部偏移挂载；retarget 出的新角色 Palm 常是 0 顶点空骨且位置
  不在掌心（莉莉在指尖外 9cm → 枪悬手背）。修法：以原版里昂手部顶点云在
  R_Palm 局部空间的分布为参照，把新角色 Palm 的 rest 移到同款骨-手几何
  （PCA 帧对齐，~9cm 平移 + ~15° 旋转），网格嵌骨架和 cha000.skeleton.5
  都要同步改（readFBXSkel/writeFBXSkel 只动 Palm 两条 entry）。
  fix_palm.py 已实现。零顶点骨随便动不扯皮，比挪手皮安全。
- `_20` mdf 材质名：`hair`/`hair2`/`face`/`eye`/`body`/`metal2`/`yifu`，只交 hair+hair2
  子网格也行；hair_ALBD/hair2_ALBD 用角色发贴图转，EMI 用平黑（body_EMI 同款），
  别留黄昏江湖的 5.5MB 发光贴图会染色。
- 安装：`_20` 网格 → cha000/cha003 两个 20 槽；`.chain.53`（cha000_00/cha000_20/cha002_00
  在 cha0 根，cha003_* 在 cha003 子目录）+ `cha003_20.pfb.17` 一起装。
- Blender 探针摆姿势前必须 `pose_bone.rotation_mode = "XYZ"`，否则 QUATERNION 模式下
  写 rotation_euler 不生效，会误以为权重没绑上。

## Blender 后台渲染自检（别每次都问用户要截图）

改完网格/骨骼后先自己渲染核对再让用户进游戏：

```powershell
& 'D:\blender\blender-4.5.9-x64\blender-4.5.9-windows-x64\blender.exe' -b --python <script.py>
```

要点（现成脚本在 `E:\mod_make\RE4_Lili\run\`）：
- `render_now.py`：导 `_20`+`_00`，多角度背面渲染 → `now_game/ear/above/close.png`
- `render_cmp.py`：PMX 原版 vs 我们网格并排（导 PMX 用 `bpy.ops.mmd_tools.import_model(scale=0.08)`）
- `overlay.py`：PMX 半透明红叠加我们灰，看形状差
- `render_bones2.py`：骨骼不可渲染，用 `primitive_cylinder_add` 把每根骨画成红色小圆柱再渲
- `diff_veil.py` / `ear_probe.py`：x-z 覆盖光栅化、按区域统计顶点/UV/法线
- 材质看不到颜色：Workbench `color_type='MATERIAL'` 只给材质色，贴图差异要去查子网格 UV/法线/材质名
- PMX 导入后会带 ~780 个骨骼刚体小对象，取主网格 `len(verts)>50000`，ours = `o not in pmxset`
- 顶点数一致的同文件可直接按索引还原位置；bmesh 追加面：`bm.faces.new` + `l[uv_l].uv` + `v[dl][gi]=w`（`loop_total` 只读别碰）

对照基准：`ref_v38\` = v38 干净网格；PMX 源 `C:\Users\Administrator\Downloads\Compressed\鸣潮_莉莉（修模绑骨后）*\鸣潮_莉莉1.05.pmx`

**每步必截三视图（Mod 监控页）**：每次骨骼/网格变换、部署前必截——

- **Blender 变换脚本**（import bpy 的那批）：`bpy.ops.re_mesh.exportfile(...)` 一律改写成 `bsnap.export(filepath, targetCollection, label="步骤描述", bones=改没改骨, ...)`——**导出即快照，一个脚本几次导出列表就几条**；非导出型变换（只改骨架 .skeleton 等）在改动后加 `bsnap.snap("步骤描述")`。caller 自动记 `脚本::函数:行号`（= 哪个方法改的），detach 拉起 CPython 渲染不等 Blender。`run\` 下 61 个旧脚本尾部已注入单次 snap；**新写变换脚本必须用 bsnap.export/bsnap.snap**。
- **CPython 脚本**：`from snap_3view import snap; snap("步骤描述")`，caller 同样自动；一个函数里调几次就有几条。
- **命令行兜底**：`python run\snap_3view.py "v67 改了什么" [--note "细节"] [--bones]`。
- 并发安全：多次触发经 `mod_monitor\.snap.lock` 文件锁串行渲染（最多等 10 分钟），快照顺序 = 调用顺序。

产物 `E:\mod_make\mod_monitor\re4_lili\<seq>\` 四张 Workbench 渲染（front/back/side/top）+ `steps.json`（含 caller）；`--bones`/`bones=True` 把 Hair_/Ahoge 链骨画成红柱。工作助手「Mod 监控」页签（chat-proxy `/api/mod-monitor`）4 秒轮询实时显示。默认渲 `run\out\` 下正式槽位网格（`cha###_##.mesh.<ver>`），`--mesh`/`meshes=` 可指定，`--project` 换项目。监控根目录取 `MOD_MONITOR_DIR`（默认 `E:\mod_make\mod_monitor`），触发日志 `snap.log`。


- **分支模型（main 永远是活线，弃线整体移出）**：修复一律在 main 上打步。回退重做时，把弃掉的那段步骤整体改挂到一条分支（如 `v21bad`，分叉点步骤记 `base`），主线从回退点继续——新修复不开新分支。手动改挂 = steps.json 里把那段 seq 的 `branch` 改成分支名、首步加 `base`；新步落地时同分支上一条同名自动标 bad（迭代去重）。页面分支下拉切线路、「基点#N」徽标标分叉点、「显示坏步骤」勾选才翻迭代历史。
## 头巾/布料物理：用 PMX 模型原生物理重建 RE chain（2026-11-22 验收）

核心结论：**PMX 自带的刚体+关节就是原作者的物理设计图**，比抄别的 mod 参数靠谱得多。
`lili.pmx` = 782 刚体 + 1268 关节；头纱 4 条竖带链（左右 A/B）+ 尾部行链。
解析用 mmd_tools 自带解析器（`mmd_tools.core.pmx`：`Header().load(fs)` → `fs.setHeader` → `Model().load(fs)`，字段 `rigids/joints`）。

### PMX → RE chain 参数映射（实测有效）

| PMX 字段 | RE chain 字段 | 换算 |
|---|---|---|
| 布带结构（按网格连通块分带） | 每带一条 ChainGroup，terminate=末骨 | 头巾 4 连通块→`VlIL/IR/TL/TR` 各 9 节 |
| rigid `mass`（根→梢 1.0→0.36 递减） | `node.gravityCoef` 同梯度 | 直接抄 |
| joint `limRot`（局部关节角 ~0.03→0.14 rad） | `node.angleLimitRad` | **不能 1:1 抄**！PMX 是关节局部角、RE 是锥偏转角，0.03 在 RE≈焊死=没物理。乘 ~7 到原生发链量级：0.26→1.65 |
| joint `spring*=0` | `springForce=0` | |
| joint `limLin=0`（节距刚性） | `reduceSelfDistanceRate=0.15` | |
| rigid `collision_group` | `node.collisionFilterFlags` | **不是“组号”**，是 32 位掩码；链节点 mask 与碰撞体 bit 有交集才碰撞，`-1`=全撞、`0`=不撞 |
| rigid `vAtt` 移动衰减递增 | 组级 `damping`（RE 无逐节阻尼，取均值 0.30） | 近似 |

### angleLimitDirection 语义（关键，错了布会卷起来）

`fq @ +X == 该段在父骨局部系内的 rest 方向`（拿原生发链验证 dot=1.00 全中）。
生成：`q = Vector((1,0,0)).rotation_difference(dirp)`，`dirp = parentRestWorldRot⁻¹ @ restSegDir`；
file 字段 X,Y,Z,W = q.x,q.y,q.z,q.w。**不要存骨的世界旋转**（会把整条链拧到盘上头）。

### 部署路径坑

cha000 的链在 `cha0\cha000_20.chain.53`（cha0 根目录；cha003 在 `cha0\cha003\`）。
`cha0\cha000\cha000_20.chain.53` 是错路径、游戏不读——曾因写错位置"改了没效果"。

### 链文件写出坑

`writeREChain` 前必须清洗 deepcopy 对象里混进 int 字段的 float
（`padding/padding2/shockAbsorptionRate`、组的 tag/hash/clsp 系列），
否则 `struct.error` 把文件写成截断坏档、读回直接挂。备份先行。

### 权重/骨

- 骨进 mesh 内嵌骨表即可（发链 Hair_* 也不在 skeleton.5 里）；链骨逐级父子挂、根挂 Head
- 顶点：清掉旧权重→带顶 ~12% 渐混 Head（防撕）→其余按就近 2 节反距离绑
- 现成脚本（`E:\mod_make\RE4_Lili\run\`）：`_veil_pmx_chain.py`（建骨绑权建组全套）、`_fix_quats.py`（方向修正）、`_pmx_phys2.py`（PMX 物理 dump）、`_veil_chain_only.py`（只重建链）

### 补充（袖子+头发原生物理，同日验收）

- **真运行时根**：`RESIDENT EVIL 4  BIOHAZARD RE4\natives\...`（目录名**双空格**）；
  `re_chunk_000.pak\natives\` 下的松散文件游戏不读，部署别写那边。
- `_00` 身体链在 `cha0\cha000_00.chain.53`（cha001/cha002/cha003 各有一份要同步）；
  `run\out\` 里 3KB 那份是旧残件，**以部署版为准回拷当源**。
- 袖子 `SlvL/SlvR_c_r` 骨阵（列=沿臂16、环=7，父链沿臂）部署版已带 14 组链——
  但全节点 `angleLimitRad=3.14`（≈无约束）。按 PMX `袖子AA` 设计修：
  列0-1 近刚性（PMX type0 锚）、限位梯度 0.10→1.57 到袖口；
  `collisionFilterFlags=-1` + 补上/下臂胶囊 4 颗（`_00` 原本 0 碰撞体）。
  设置 S3 阻尼 0.6→0.3（PMX vAtt≈0.9 保速）、重力 -12。
- 头发已是原生物理：89 根 Hair 骨全部被 18 条 `Hair_*` 链覆盖（限位 0.26→0.79、
  set id=2），无需改造。


## PMX 物理自动移植(2026-12-02 阿哈验收)

build_retarget.py 现在自动把 PMX 刚体/关节物理转成 RE chain,不用再手工建链:

1. **STAGE 1.5** 解析 PMX rigids/joints,mode 1/2 的动态骨按名字模式分链:
   前缀<股号>-<节点号> 按股分组、x_r_c 网格按列分组。Blender 侧 .L/.R 后缀自动换算(右後髪1-1→後髪1-1.R)。
2. **预算裁剪(必须)**:RE mesh 上限 **256 加权骨**,核心骨占 ~60,物理预算 ~190。
   网格列按 GRID_STRIDE 隔列保留、长链抽稀到 MAXLEN=5 节点、len<=2 短链(胸除外)裁掉。
   被裁骨权重映射到最近幸存骨(级联解析,目标本身被裁则沿链追)。阿哈 468→181 骨、41 链。
3. **Pc##_## 命名**的物理骨进 mesh 内嵌骨(不进 skeleton.5,与 Slv 同理),
   **链内强制线性父级**——chain 沿父链解算,链顺序即物理顺序,PMX 原层级冲突时以链为准(否则会 chain too short)。
   链根挂核心骨:頭→Head(跟眼神转头),其余按 resolve。fit/snap 变换全部跳过 Pc 骨(位置就是网格原位);
   臂链(核心祖先在臂/手)随 _arm_side_fit 做 A→T 旋转。
4. **chain 生成**:terminate=末骨,nodeCount=链长(root..tip 顺序同 fix_quats)。
   mass→gravityCoef(clamp 0.25-1),PMX 关节限位×7→angleLimitRad(clamp 0.18-1.65),
   刚体 size[0]×0.08→collisionRadius。方向四元数=Vector((1,0,0)).rotation_difference(dirp),
   dirp=骨段方向在**父骨** rest 系的表达(不是世界旋转!)。全部进 _00 chain(裙/袖在 Head 子树外,_20 只驱动 Head)。
   发链不再沿用这套 PMX 近似值：key 含 `髪/髮/劉海` 的 chain 改用独立 hair setting，并移植官方 `Hair_B_end` 的组/节点参数；方向四元数仍按阿哈骨骼重算。
   裙摆链同理：key 含 `裙` 的 chain 改用独立 skirt setting，并移植官方 `chc001_30_00` / `Skirt02_chain00_end` 的组/节点参数；不要继续用 PMX mass 换算出的低 gravityCoef。
5. 坑:.groups 元素是 bpy 引用,.add() 会重分配数组使引用失效读出垃圾索引——必须先拷贝成纯 int 再操作。
6. tex_convert_tool 在 factory-startup 下可能不可用,已 guard,眼珠贴图可离线补转。

裁剪参数在 STAGE 1.6 顶部(MAXLEN/GRID_STRIDE),验证脚本样板 E:\mod_make\RE4_Aha\run\verify_phys.py
(terminate 存在性+父链覆盖 nodeCount+权重覆盖)。性能不够就把 MAXLEN 调 4 或 GRID_STRIDE 调 4。


## 武器网格替换（wp 系列，如小刀 wp5000）

- 武器 mesh 是静态小骨架（root/_00/_100），全部顶点刚绑 _00；原版小刀 LOD0~4 五个 Group 同几何低配版，替换时只留 Group_0 单 LOD 即可。
- 材质必须保持 mdf 引用的原名（小刀 CombatKnife_Mat），UV 用道具自身的；贴图直接**同名覆盖**松散文件（wp5000_CombatKnife_ALBD/NRMR.tex.143221013），mdf2 不用动。
- 流程范本：ptools/re4r_mod/build_cane_knife.py（假面杖→小刀）+ convert_cane_tex.py。要点：握点移到原点、刃长方向对齐原武器（小刀沿 -Y，尖在 -0.267）、多材质 PMX 道具用 UV 格子合图并单材质。
- **大坑：mmd_tools 导入的网格自带 Basis shape key**，mesh.data.transform() 只改顶点不改 shape key，而 RE-Mesh-Editor 导出走 evaluated 网格（shape key 生效）——几何变换会被静���抵消，导出的是原始朝向！必须 obj.shape_key_clear() 再导出。
- 附带坑：mmd_tools 会把 PMX 刚体可视化成小 mesh（材质名 mmd_tools_rigid_*），join 前必须剔除；残留 armature 修改器也要清掉只留一个指向目标骨架的。


## 无物理基线降级(strip_pc_bones.py)

- 物理 mesh 拆掉 chain 后,Pc 网格骨失去驱动、冻结在绑定姿,部分权重顶点被拉成横飞的长丝条——**Pc 骨必须连骨带权重一起剥离**,不能只撤 chain。
- ptools/re4r_mod/strip_pc_bones.py:沿骨父链爬每根 Pc 骨的链锚核心骨(发链→Head、裙列→Hip/Spine、袖列→臂骨),Pc 权重按比例并入锚骨,归一化后删 Pc 顶点组与骨骼重导出,得到纯刚性基线。
- ptools/re4r_mod/render_zones.py:按主导权重骨着顶点色,workbench 三视角渲染分区图,供监控页面对照。


## 无物理版头发必须做高度梯度(hair_gradient.py)

- 长及腰的 MMD 头发整把绑 Head 是无物理版大忌:转头时发梢杠杆臂半米长,大幅扫动看着就像「发片乱飞」;且同缕发头/颈混绑必拉丝。
- 正解:ptools/re4r_mod/hair_gradient.py,按绑定姿 z 把权重摊成连续梯度——z1.45+ 纯 Head、1.15~1.32 Neck_1、0.8~1.0 Spine_2、0.6 以下 Spine_0,段间线性混合。相邻顶点权重连续→永不撕裂;发梢跟脊柱不跟头,转头不再甩。


## 换 mod 不换槽:_20 头槽旧 mod 残留物理发片乱飞(2026-12 实录)

**现象**:角色头脸附近有紫粉色(旧 mod 发色)发片/布条飞来飞去,转头时尤其疯狂;修新 mod 自己 `_00` 身体的任何绑定都不见效。

**根因**:在上一个 mod(黄昏江湖)之上直接覆盖安装时,`_00` 身体换成了新角色,但 `_20` 头槽还是旧 mod 的内容——旧头/发被缩进头内"隐藏",可它的 **chain 物理链文件(`cha000_20.chain.53`)一直在驱动旧物理骨**(Hair_*/Vl*/Fl* 等)。缩小的几何只是绑定姿藏进头壳,物理链一甩,顶点就跟骨飞出头外。绑定姿隐藏 ≠ 运行时隐藏。

**排查手法**:症状物体颜色/形制不像当前 mod 时,先怀疑别的槽位/上个 mod 残留。Blender 逐个导入各槽 mesh,统计顶点组主导骨里有没有 Hair/Vl/Slv/Pc 开头的物理骨权重(`inspect_20.py` 范式);`_20`、`chain` 文件都要查,不能只盯 `_00`。

**处理**:`ptools/re4r_mod/fix_20.py`——该槽全部物理骨权重强制改绑 Head(18,850v),**骨骼保留不删**(chain 引用不悬空,物理链空转无顶点跟随,零风险)。两个 `_20` 槽(cha000/20 + cha003/20)都要同步。

**教训**:换 mod 时旧 mod 的每个槽位都要显式处理——要么完整替换、要么刚性化拆除;光缩进头内是藏不住的,只要有物理链驱动就会飞出来。

## MMD 透明壳层陷阱：眼睛被糊住/像没贴图 (2026-12-03 阿哈实战)

**现象**: 游戏里眼睛一片白/黑、像没贴图; 脸上还可能出现黑白格小片。

**根因**: MMD 模型习惯用多层共面壳叠出眼睛——睫(睫毛)/目影(眼影线)/目光(高光)盖在白目+虹膜上面, 靠贴图 alpha 透明叠加。但 MMD 圈贴图常是 RGB 无 alpha(如颜.png), 到 RE4R 不透明渲染, 壳层变成实心片整片糊住眼球。

**排查**: 看材质 tex 是否同一个 png + z 范围重叠共面(mat_stats 的 zmin/zmax 紧贴); 用 PIL 检查贴图 mode 是否 RGB(无A)。

**处理**: manifest 里把覆盖壳层(睫/目影/目光/目光2)映射 DROP, 只留白目+虹膜本体。星瞳/特殊瞳孔图案一般画在主脸贴图里, 直接可见。若舍不得睫毛: 需给 ALBD 贴图补 alpha 并指望 shader 支持透明——mdf 不动的前提下不可行, 直接 DROP 最稳。

## Blender 查看器/对照场景三坑 (2026-12-03 阿哈实战)

1. **中文版 Blender 节点名是翻译过的**: `nodes.get("Principled BSDF")` 永远 None——节点叫「原理化 BSDF」。必须按类型找: `next(nd for nd in nodes if nd.type=="BSDF_PRINCIPLED")`。症状: 贴图节点静默不建, 模型全白像没贴图。
2. **RE 导出器不翻 UV 的 V 方向**: 查看器里贴原图直接用, 别翻 V——翻了采到颠倒区域, 裙子发黑渍、发肤发白。实测翻转前后渲染对比判死。
3. **Blender 4.2+ 材质不透明**: `surface_render_method` 只有 'DITHERED'/'BLENDED', 没有 'OPAQUE'(设了静默失败)。MMD 材质透明裙摆的正确处理: 断开 Principled 的 Alpha 输入链接 + 值设 1.0 + surface_render_method='DITHERED'。alpha 不处理的话视口里裙子透明。

## 嘴唇皱缩/顶点塌陷根因：删 shape keys 烘 morph 进 basis（2026-12-03 阿哈实锤结案）

**症状**：转换后嘴唇皱成米字/星形，原版正常。绑定姿态就坏，与动画无关。

**排查走过的弯路**（别再走）：先怀疑唇骨权重→数值对比唇表面顶点与原版逐位相同→怀疑贴图/UV→纯色渲染实验米字仍在=几何实锤→逐顶点距离对比发现 327 个嘴部顶点塌陷成 2 个质心点（194+133）。

**根因**：MMD 模型的张嘴 morph（あ/ん系）在导出模型时不是零值状态存储。管线 `while char.data.shape_keys: shape_key_remove(...)` 删形状键时，Blender 把**非零 morph 状态烘进 basis**——嘴部密集顶点（口腔内部为 morph 准备的重叠顶点群）整片坍缩。**删除前最多 6 顶点/点，删除后 194+133，复现一致**。

**修复**（已固化在 build_retarget.py）：删形状键前快照全部顶点 basis 位置，删完原样写回。验证标准：导出前堆叠诊断 `PREEXPORT_STACK` 各槽 worst 应无 >10 的堆叠点（jin 从 194/133 → 空，uniq 1971→2282）。

**辅助防御**：PMX 导入后对全部顶点加 ±0.02mm 微抖，打破精确同位，防任何 merge-by-distance 类焊接（不可见，无副作用）。

**经验**：MMD 转 RE4R 排查形变问题的正确姿势——先做纯色渲染区分几何 vs 贴图，再做逐顶点位置对比定位腐蚀模式（堆叠=合并/烘焙、偏移=骨骼、错乱=UV）。顶点位置必须在导入后、各处理阶段、导出前全程可对比。

## chain 加载路径：游戏从根级加载，不是 00 子目录（2026-12-03 物理全灭破案）

**症状**：mesh/chain 文件都在位、结构合法、物理却完全不动（头发裙摆全死）。

**根因**：游戏加载 chain 的路径是 `ch\cha0\cha00N_00.chain.53` 和/或 `ch\cha0\cha00N\cha00N_00.chain.53`（根级），**不是** mesh 用的 `cha00N\00\` 子目录！`cha003_20.pfb` 里 chain 引用（UTF-16）即为根级路径佐证。清理"错位文件"时误删根级 chain = 物理全灭；此后往 `00\` 子目录装多少 chain 游戏都看不见。

**对策**：管线部署 chain 时三个候选位置（cha0 根级 / cha00N 根级 / cha00N\00\）全铺，多余路径游戏不引用无害。**调物理先验证加载路径再调参数**——之前所有"限位/胶囊/重力"调试全打在空气上。

## mdf/pfb 引用扫描必须 UTF-16（2026-12-03）

mdf2/pfb 里贴图和 chain 路径是 UTF-16LE 编码，按 ASCII 扫永远为空——曾因扫描结果为空误判贴图"无引用"删掉，游戏启动卡死。清理残留前先 `read_mdf.py` UTF-16 全量扫引用。`_20` 隐藏头槽的 mdf 引用黄昏江湖 face/eye/hair/hair2/drs2 全套贴图，一张都不能删。

## 物理参数：莉莉式胸链与重力（2026-12-03）

- 成品 chain 里胸链限位是 π（等于不限），形状靠弹簧回位+正常重力维持；限位越收链条方向越拧坏。全局重力 -10（莉莉 -9.8），pipeline 原 -15 重 50% 是胸塌元凶之一。
- 胶囊碰撞格式：4 个一组形状 2（骨段对+半径），莉莉 chain 是格式参考；但** capsule 不是物理不动的嫌疑——加载路径才是**。
- 莉莉主 chain 没有头发链（只有尾/袖/胸/毛领）——她头发物理在 `_20` 头槽 chain 里；阿哈是全部 41 条都在主 chain（17 头发链血缘=父链爬到 Head/Neck）。

## chain 碰撞体机制（2026-12-03 RE Chain 视频 + RE4R 官方链实拆）

- 碰撞不是网格级精确碰撞，而是 **chain node 与 chain 文件内的简单几何体** 交互：球 `shape=1`、胶囊 `2`、锥形胶囊 `5` 最常用；OBB/Plane/LineSphere/LerpSphere 少用到先别碰。碰撞体挂骨（胶囊挂 joint→pairJoint 骨段），位置/半径按模型包络调。
- **物理链本身不是整条都碰**：默认只在每个 chain node 处有一个球（node `collisionShape=1`），节点间有缝，碰撞体可从缝穿过。可以调大 `collisionRadius` 或把节点改胶囊 `2`/拉伸胶囊 `3` 补缝，但半径过大、碰撞过密会鼓包/抽搐；碰撞机制只能缓解穿模，不是万能修复。
- 多条平行链之间的缝比单链节点缝更大。节点数相同的两条链可建 `ChainLinkData`，`nodeColLinkList` 形成一节节的链间联动碰撞，适合裙摆/披风这种成片布料；但联动碰撞覆盖面积大，过滤没配好会误伤，先别当第一手段。
- `collisionFilterFlags` 是 **32 位掩码按位与**，不是组号：碰撞体、chain node、link collision 各有 mask，`bitwise AND != 0` 才碰撞；`-1`=全撞、`0`=不撞。RE4R 官方例：`chc002_50_05` 里 Head 球 flag `1`、手臂胶囊 flag `2`、发链节点 flag `3`（=同时吃 1+2）。
- `_00` 与 `_20` 的碰撞表随各自 chain 文件走。我们 PMX 管线把发/裙/袖链全部放进 `_00` 后，`_20` 里的 Head 碰撞球**保护不到 `_00` 发链**；`build_retarget.py` 现在会把莉莉 `_20` 的 Head 球 + Spine/Shoulder/Hip 躯干胶囊复制进 `_00`，大腿跳过改用自造锥形胶囊。
- **RE4R 官方不变量**：提取的 31 个官方 v53 chain（包括没有碰撞体的）`Header.modelCollisionSearch` 全是 `1`；我们模板链继承成 `0`，会出现“文件被游戏读取、碰撞表也在，但完全不生效”。移植/新建 chain 时必须置 `1`。
- 官方碰撞链通常是 `calculateMode=3(Quality)`、`calculateStepTime=1.0`；模板链是 `1(Performance)/2.0`。组属性按链类型区分，不能全局强压：RE4R 官方发链组是 `attrFlags=33971`、`endRotConstMax=12.5`，而不少布料/碰撞链是 `33803`；非发链 settings 可让 `groupDefaultAttr` 带 `32`，官方发链 setting 本身仍是 `0`。
- 碰撞体 `rotOffset` 是四元数，必须是合法旋转；莉莉模板里 12 个碰撞体全是 `(0,0,0,0)`，管线现在统一修成单位旋转 `(0,0,0,1)`。RE4R 官方碰撞体通常就是 identity。
- RE4R `Head` 骨局部轴：`+Y` 向上、`+Z` 向前（阿哈 Blender 实测矩阵）。动漫头不能只抄真人头碰撞球心；2026-12-04 按面网格/发根距离重算为 `localY+0.030, localZ+0.015`、半径 `0.082`（盖 95% 脸部顶点但不吞发根中心）。ChainViewer 的球显示偏小，不能按蓝球视觉直接放大；`r=0.15` 会吞下大量发根，把发根顶离头皮。
- 阿哈胸廓/颈部比莉莉瘦，`Spine_0→Spine_2` 胸前胶囊不要沿用莉莉 `radius=0.12`，当前缩到 `0.095`；`Spine_2→Neck_1` 颈胶囊从 `0.07` 缩到 `0.05`。
- `_20` 的 `Hair_*`/`Ahoge` chain node 官方本来就是 `collisionRadius=0.0`；阿哈 visible mesh 不吃这些骨，2026-12-04 曾补到 `0.02` 但方向错误，已改回 `0.0`，避免不可见原始发链参与/干扰碰撞。
- 阿哈 visible mesh 的毛发权重主要在 `Pc` 骨（Blender 2026-12-04 检查：body 81 个 Pc 组、无 Hair 组），所以实际发型物理是 `_00` 里的 `Pc` chain。2026-12-04 起不再只调 PMX 转换参数，而是把官方 `Hair_B_end` 结构移植到 15 条头发 `Pc` 链：独立 hair setting（重建后 id 8；id 会随模板 setting 数变化，`gravityY=-15`、`springForce=0.01`、`hardness≈0.302`、`groupDefaultAttr=0`）、组 `attrFlags=33971`、`endRotConstMax=12.5`、节点 `gravityCoef/windCoef=1`、`collisionRadius=0`、`collisionFilterFlags=4`、`angleMode=1`、角度限制按节点 `15°/30°/45°/60°+` 递增。非头发 `Pc` 链仍用原 setting id 7（`gravityY=-12`），避免裙摆/袖子被发链参数拖塌。
- 阿哈长发一体感：不要全量独立模拟挂在主长发链下段的末端二级发链。`Pc08~11` 挂在 `Pc07_07/_10` 下、`Pc35~36` 挂在 `Pc33_10` 下，网格权重又与主链大量重叠；这些末端链独立运动会和主链双重驱动，发梢碎散、不柔顺。2026-12-04 起阿哈构建跳过这些 parent 后缀大于 `_04` 的二级 hair chain（骨 hierarchy 保留），分支作为子骨继承主链摆动。但 `Pc12/Pc37` 这种挂在 `Pc07_04/Pc33_04` 的较大侧发链必须保留物理——关掉后用户选中实测上半面僵住，像和下半截断开。`Pc04/05/28/29/30` 等直接挂 Head 的前发/侧发链也仍保留独立物理。
- 阿哈外侧细发 `後髪7/8` 是原版一节式物理骨，左右各两根；物理预算裁剪把 `len<=2` 短链整条丢掉后，这些高权重顶点会沿父级回落到 `Neck_1/Head`，监控页表现为贴在 `Pc12/Pc37` 上方的灰白刚性细丝。不要把它们强行生成 1 节点 RE chain（chain 方向无法定义，且原骨也并非彼此父子）；2026-12-04 起管线按 rest pose 距离把 `右/左後髪7-1、右/左後髪8-1` 的权重重新映射到同侧幸存的 `後髪1` 主链或 `後髪6` 侧链节点。验证指标：`hei` 头部以下 `Head` 主导顶点从 167 降到 2，当前权重图外侧细丝变回彩色。原版 PMX 物理范围可用 `ptools/re4r_mod/render_original_hair_physics.py` 渲染到 ts-assistant `public/modref/` 对比。
- 阿哈裙摆也不要用 PMX mass 近似：visible 裙摆主体是 6 条裙片链 `Pc61/65/67/69/72/75`，另有挂在裙片上的星饰链 `Pc25/48`。2026-12-04 起这 8 条移植官方 `chc001_30_00.chain.53` 的 `Skirt02_chain00_end` 结构（选它是因为官方同样 6 条 Skirt、5 节点裙链）：独立 skirt setting（重建后 id 9，`gravityY=-30`、`springForce≈0.021952`、`damping≈0.117649`、`hardness=0`、`groupDefaultAttr=32`）、组 `attrFlags=33803`、`endRotConstMax=12.566`、节点 `gravityCoef=1`、`angleMode=1`、角度限制 `1.57rad`、`collisionRadius≈0.02/0.03`、`collisionFilterFlags=-1`。官方裙摆重力本来就是 -30/-40 量级，远比头发的 -15 强。
- 主长发链 `Pc07_14`/`Pc33_14` 不要再裁掉头顶第一节。2026-12-04 的 4 节点肩部起始版会让 chain 丢失 `Pc*_00`/Head 锚定，出现“脸往下、头发还在原位”；用户确认 5 节点整条链形态本身没问题。真正的分离根因是 `hei`/`body` 高位蒙皮残留 `Neck_1`，应修权重而不是裁 chain；当前管线 `enable_shoulder_phys_trim=False`，保留完整 5 节点链。
- 普通胶囊 `shape=2` 只看 `radius`，`endRadius` 无效；要首末不同半径必须写 `shape=5`（TaperedCapsule）。RE4R 官方 chain v53 有形状 5 实例，不是荒野独占。
- 调穿模顺序：先修角度限制/朝向 → 确认 `modelCollisionSearch=1`、Quality/stepTime、官方 group/settings attr、合法碰撞旋转 → 按实际头部包络调碰撞体中心/半径 → 再调节点半径/形状 → 最后才考虑 link collision。碰撞体不是越多越好。
- 碰撞体几何可用 Blender 叠加检查：`ptools/re4r_mod/draw_chain_collisions_blender.py` 读取 `chain_collision_shapes.json`，在 `viewer.blend` 里按骨骼静态位置生成彩色球/胶囊，输出 `run/viewer_chain_collision.blend` 与 `run/chain_collision_preview.png`；`_00` 默认显示，`_20` 放在隐藏集合 `ChainCollision_20`。

## 对比查看器补充经验（2026-12-03）

- MMD 材质的原理化节点藏在 mmd 节点组内层，外层按 type 也找不到——绕开：外层直接新建 Principled 并联到输出。
- 原版对照侧也要删/隐藏 睫/目影/目光 壳层（与转换版 DROP 一致），否则强制不透明后壳层变"黑纱蒙脸"，无法对比。
- 材质→贴图权威映射直接从 PMX 二进制解析（mmd_tools.core.pmx.load），别按材质名猜——56/57 一次接全。
- 阿哈构建完整调用（五参+道具）：`blender -b --python build_retarget.py -- donor.mesh pmx out.mesh manifest.json rest.png prop.pmx`，存档在 `run\rebuild_v8.py`。donor 用 RE4_Fischl 的 DuskJianghu 副本即可，prop=假面.pmx（手杖刀）。


## 胸链乳摇破解(2026-12-04,提弗洛斯逆向)

提弗洛斯mod(H:\BaiduNetdiskDownload\Tifuluosi Beautiful Dream,Ada cha200)乳摇实测有效,解剖其cha2\cha200_00.chain.53(仅912字节,**只含2条胸链**)得到working参数,与我们塌陷版的差异:

| 参数 | 提弗洛斯(能动) | 我们之前(塌陷) |
|------|------|------|
| angleMode | **1** | 0 |
| angleLimitRad | **1.309(75度锥)** | 3.14(=不限) |
| collisionRadius | 0.01 | 0.03 |
| collisionShape | 0 | 1 |
| settings springForce | **0.1(弹簧回位!)** | 0(无回位->重力必胜->塌) |
| settings damping/minDamping | 0.12/0.12 | 0.30/0.26 |
| secondDamping | 0.08 | 0.05 |
| hardness | 0.2 | 0.3 |
| gravityY | -9.8 | -10 |
| reduceSelfDistanceRate | 0.3 | 0.15 |
| group endRotConstMax | 12.5 | (默认) |

**核心机理**: 不是碰撞托举,是springForce=0.1弱弹簧把胸拉回绑定姿势+75度锥限位防过度下垂,重力全额=下垂势,弹簧反向=回位势,两力平衡形成乳摇。ngleMode=1是锥限位模式,π限位时代替不了。

**结构**: 胸链独立文件/独立settings id(勿与发裙共用settings,springForce会硬化头发)。 terminate=breast/chest_X_tail,nodeCount=2(短链!)。

**阿哈应用**: 
un\fix_breast_chain.py后处理补丁(改既有chain文件,不用重建网格),
un\deploy_breast.py部署13位置。管线RIGID_CHEST跳过逻辑已于2026-12-04移除并改用本参数生成(见文末收官节)。

**教训**: chain文件写出失败会留下半截损坏文件覆盖源文件——永远先写临时文件+回读验证再替换正本(本次out正本被 corrupt 后从gamebak恢复)。


## 乳摇终案(2026-12-04结案): 胸顶点根本不在胸骨上

提弗洛斯参数全对但无效折腾一天后,权重解剖发现真根因:**转换后胸部1568个顶点权重全在Spine_1/2和Pc21/Pc46物理链上,chest_R/L胸骨上一个顶点都没有**。所以:
- rigid胸链无用——胸不是胸骨驱动的,是Pc21/46链拽着,链塌胸塌
- 修chest_R/L链参数无用——那些骨上没皮肤
- Blender绑定姿势好看——错配权重在rest pose下完全隐形,物理一跑才露馅

**正解**: Pc21_02/Pc46_02(3节点链)才是胸部的真驱动。把提弗洛斯参数(angleMode=1,rad=1.309,springForce=0.1,damping=0.12,方向四元数R=(0,-0.8016,-0.0073,0.5979)/L=(0,-0.6162,-0.0056,0.7876),独立settings id)套到这两条链上即乳摇成功。

**通用教训**: 调物理前先解剖权重——物理骨上到底有没有目标部位的皮肤顶点。MMD转RE权重重映射时胸骨权重会被并到邻近物理链,rest pose无法察觉,必须数顶点权重分布。

## 胸/裙收官(2026-12-04 第二轮): 胸链进管线,裙解剖确认无病

- **胸链已进管线**:uild_retarget.py 移除 RIGID_CHEST 跳过,胸链(右胸/左胸→Pc21/Pc46,3节点)用独立 pc_chest_set(id 重建后 10)生成:springForce=0.1、damping/minDamping=0.12、secondDamping=0.08、hardness=0.2、gravityY=-9.8、reduceSelfDistanceRate=0.3、settingsAttrFlags=1、groupDefaultAttr=16。节点 angleMode=1、angleLimitRad=1.309、collisionRadius=0.01、collisionShape=0、collisionFilterFlags=-1、gravityCoef=1。组 attrFlags=33971、endRotConstMax=12.5——注意管线尾部有统一刷 attrFlags=33803 的逻辑,胸链必须和发链一样豁免(提弗洛斯实测组就是 33971)。
- **胸锥方向四元数必须按侧照抄提弗洛斯**(R=(-1.59e-08,-0.8016,-0.0073,0.5979)/L=(1.07e-08,-0.6162,-0.0056,0.7876)),不能走程序化骨段方向——程序化方向会把胸拧坏。所有节点同方向。
- **裙摆解剖结论(无需修)**:dress2 7487 顶点 100% 由 Pc61/65/67/69/72/75 裙链主导,低摆区(z<1.05)无刚性骨残留;star 饰链 Pc25/48 也有物理。裙不是每个部位都有病,但权重解剖之前不知道。
- **权重解剖通用脚本**:
un/analyze_mesh_weights.py(Blender 批量,按子网格统计主导骨分布+胸区/低摆区刚性计数),rest pose 下隐形的错配只有数顶点才能发现。
- 物理骨上有没有皮肤,一张分布表定生死:本次胸区(z1.15-1.45)实测 Pc21_02 159+Pc46_02 149 个主导顶点,chest_R/L 依旧为 0——和旧解剖一致,胸链参数必须用在这两条 Pc 链上。



## 经验总结(2026-12-04 发/胸/裙三轮联调收官)

### 一、PMX 原生胸部物理结构(解包实测)

原版阿哈 PMX 胸部左右各一条 3 节链,3 个串联关节:

- 胸根→体干:**限位全 0 完全锁死**,胸根不独立动
- 第二段:±0.349rad(20°)
- 末端段:±0.436/0.262/0.175rad(25°/15°/10°)
- 刚体质量沿链衰减 1.0→0.5→0.1,末端轻才能颤
- 关节 spring_constant **全 0**:原生设计是纯摆动无弹簧,阻尼出弹性

Pc21/Pc46 链就是这两条原生胸链的转换,骨链结构是原生的;但驱动参数必须用 RE 化近似(提弗洛斯 springForce=0.1+75°锥),因为 MMD 胸部物理很大程度靠刚体互相碰撞托举,RE chain 没有这套体系,直接换算必塌。想更贴近原版手感可以把 angleLimitRad 从 1.309 往 0.35~0.45 收(原生限位只有 20~25°)。

### 二、跨部位通用方法论(三轮验证)

1. **调物理前先解剖权重,别调空气**。胸(chest_R/L 上零皮肤)、发(後髪7/8 权重回落 Head)、裙(解剖确认 100% 健康不用修)三个部位用同一张分布表定生死,两个有病一个没病——不数顶点永远不知道。rest pose 下错配完全隐形,工具:ptools/re4r_mod/analyze_mesh_weights.py(Blender 批量统计子网格主导骨+区域刚性计数)。
2. **把权重渲染成色块图,原版/转换版并排**。
ender_hair_physics_assignments.py+
ender_original_hair_physics.py 输出到 ts-assistant public/modref/,监控页 ModHairPhysicsMonitor.tsx 直读。肉眼对色块比瞪 chain 参数表快一个数量级。
3. **RE chain 形状 = springForce 回位 × 重力下垂 × 锥限位三力平衡**,不是 PMX 刚体碰撞。三者缺一必塌/必硬:乳摇(0.1 弹簧+75°锥)、发(0.01 弹簧+15~60°递增锥)、裙(0.022 弹簧+90°锥+hardness=0)是三套不同平衡点,必须**独立 settings id**,共用会互相拖垮。
4. **官方 chain 结构 > PMX 参数换算**。 hair 学 Hair_B_end、裙学 chc001 Skirt02、胸学提弗洛斯逆向——官方/实测 working 值的 group attr、endRotConstMax、gravityCoef=1、angleMode=1 都是整套组合的,单抄一两个字段没意义。
5. **子骨继承父链再独立跑 chain = 双重驱动**(碎毛根因);但关多少以实测为准,大分支链(Pc12/Pc37)必须留物理,否则上半截僵住像断掉。
6. **物理骨预算裁短链时,被裁权重必须显式重映射到幸存链**,不能沿父级自由回落——回落到刚性骨就是死区(後髪7/8 的灰白细丝)。1 节点 chain 不要造,方向无法定义。
7. **蒙皮骨映射错误在 rest pose 完全隐形**:頭→Neck_1 而非 Head 导致脸发分离,裁 chain 只是放大器。分离类症状先查权重映射,别动 chain 结构。
8. **碰撞体按 Blender 实测几何包络定,不是越大越好**:r=0.15 吞发根→头皮被顶开;ChainViewer 蓝球显示偏小,不能照着视觉调。最终 Head 球 r=0.082、盖 95% 脸部顶点但不吞发根中心。
9. **chain 文件写出=高危操作**:永远先写临时文件+回读验证再替换正本;int 字段 roundtrip 后会变 float,写前必须强制转回(padding/windID/settingsAttrFlags/id 等),否则 struct.error 留半截坏文件。
10. **管线尾部统一刷新逻辑(如 attrFlags=33803)会吃掉部位特化值**,新部位加进来时记得豁免——胸链 33971 就差点被刷掉。

### 三、CSDN 自动发文管线备忘

- ptools/re4r_mod/csdn/publish_csdn_hair.py:Edge 登录态解密(app_bound key 要 lsass  impersonation+双层 DPAPI)→ bizapi HMAC 签名 → saveArticle。
- Edge 运行中 Cookies 文件独占锁,sqlite/robocopy /B 都读不了,**只能卷影复制(VSS)** 拿影子副本。
- 图片两步上传:/resource-api/v1/image/direct/upload/signature 拿凭据(appName=direct_blog_markdown)→ multipart 直传华为 OBS → 回包 data.imageUrl 即 csdnimg.cn 公网地址。OBS 直连偶发 SSL 断连,必须缓存 URL+重试,别让发文流程重传。
- 新文章发布后公开页 404 是审核中,不是失败;saveArticle 返回 data.url 即最终地址。
- 副产品:
un/bisect.py 这种文件名会 shadow 标准库,踩一次 import bisect 炸全家,已改名 isect_chains.py——run 目录脚本起名避开 stdlib 模块名。
