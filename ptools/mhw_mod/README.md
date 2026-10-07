# 怪猎世界角色 mod

用 MMD PMX 做怪猎世界角色外观。工作目录在 `C:\modemake\mhw_agent\run_20261007`。风堇先停。

当前源模型是少女前线代理人原皮：

- `C:\modemake\_Agent_代理人原皮_by_少女前线2：追放_51a75a405578a9940aed776272383a84\_Agent_代理人原皮\GirlsFrontline AgentSSR01.pmx`

游戏在 `C:\Program Files (x86)\Steam\steamapps\common\Monster Hunter World`。不要解包整个 `chunk`，那是 55 GB。

当前存档角色是女猎人 `feudal`。公会卡防具系列是 520，对应女猎人 `pl038_0020`（索拉 γ），不是开局皮甲 `pl001_0000`。身体装在这套上：

`nativePC/pl/f_equip/pl038_0020/{body,helm,arm,wst,leg}/mod/f_{部位}038_0020.mod3`

身体放整个人，头、臂、腰、腿收成一个点，避免铠甲零件还露在外面。皮甲那套也做过一份，但这个角色没穿着，所以游戏里看不到。

已有的可用换装包：`C:\baidunetdiskdownload\[MHWI] 洛茜（四合一）`（作者谛听Dimcirui）。怪猎读游戏目录下的 `nativePC` 松散文件，不打 pak。五个子目录各自带一份 `modinfo.ini`，装进 Fluffy 或直接拷进游戏根目录即可。

| 子目录 | 游戏里穿上才看到 | 编号 |
|---|---|---|
| Ciri | 希里 | `pl119_0000`，脸 `face003`，头发 `hair404` |
| Claire | 克莱尔部 | `pl131_0000`，脸 `face004`，头发 `hair407` |
| Sakura | 樱 | `pl070_0000`，脸 `face002`，头发 `hair402` |
| Stygian Zin b+ | 精英·狱狼龙贝塔 | `pl107_0110`，不换脸和头发 |
| Texture | 必装材质 | `nativePC/pl/Dimcirui/Wulfa/*.tex` |

身体材质写在 `mrl3` 里，指向 `pl\Dimcirui\Wulfa\cloth1_ALBA` 这类路径，所以不装 Texture 会花。四套的身体 `mod3` 都是 682540 字节，但内容并不相同。这包没有替换开局皮甲 `pl001_0000`。

给 AI 的操作细则、禁止项和坏相对照表在仓库根 `MHW_MOD_GUIDE.md`。本文只留路径。脚本以仓库这份为准。
