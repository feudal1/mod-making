# 老滚5 AI 随从指南（Mantella + 自家 LLM 网关 + GPT-SoVITS 津风语音）

目标：在上古卷轴5里养一个 AI 随从——跟着跑、麦克风/打字对话、LLM 走自家 OpenAI 兼容网关、
说话是 GPT-SoVITS 合成的天津风音色，游戏内自动字幕+口型。

```
麦克风(Moonshine本地STT) ─┐
打字(UIExtensions)       ├→ Mantella.exe(Python后端) ─→ LLM(自家网关, OpenAI兼容)
                          │        │
                          │        └→ 台词文本 ─→ 语音桥 127.0.0.1:8792 /v1/audio/speech
                          │                        (python-tools mantella_tts_bridge)
                          │                            └→ GPT-SoVITS 津风(amatsukaze) → WAV
                          └→ 游戏内: 播放+字幕+FonixData生成口型(.lip)
```

## 1. 采购与安装

- Steam 买 **The Elder Scrolls V: Skyrim Special Edition**（App 489830）即可，周年版(AE)升级包非必需。
- **安装库选 G:\SteamLibrary**（和 L4D2 同库）——绝对不要 Program Files，Mantella 要在游戏目录读写文件。
- **Mod Organizer 2**：便携版已解压在 **G:\ModOrganizer2\ModOrganizer.exe**（v2.5.2），后续 mod 全部走 MO2，不要手扔 Data。

Nexus 清单（按装顺序；SE/AE 通用于当前 Steam 版）：

| mod | Nexus ID | 说明 |
|---|---|---|
| SKSE | 30379 | **Nexus 下载**（silverlock 直链已停更）；1.7.104 对应 SKSE 2.3.1，解压到游戏根目录（MO2 外） |
| Address Library for SKSE Plugins | 32444 | 必装 |
| SkyUI | 12604 | Mantella MCM 菜单 |
| UIExtensions | 17561 | 打字输入对话用（不装就只能麦克风） |
| FonixData (Mod Manager Install) | 40971 | 口型(.lip)生成，必装 |
| Mantella | 98631 | 主角登场 |
| Nether's Follower Framework | 55853 | 把 AI NPC 收成随从（跟跑/战斗/骑马） |
| No NPC Greetings（可选） | 746 | 防原版语音插嘴打断 Mantella |

前置：VC++ 2015-2022 运行库（vc_redist.x64.exe）。之后**必须用 MO2 的 SKSE 启动**，别点 Steam 原版 exe。

## 2. Mantella 配置

配置入口：MO2 里右键 Mantella mod → Open in Explorer，改设置文件（新版本也有设置 GUI）；
API key 放同目录 **GPT_SECRET_KEY.txt**（一行纯 key，别带引号）。

### LLM（自家网关）

- `llm_api`：服务选择框支持自由填写——填自家 OpenAI 兼容网关地址（ts-assistant chat-proxy 8787 或直连网关）。
- `model`：填网关背后的模型名（不在下拉里就手填，勾 Custom Model / 自由编辑）。
- key 写入 GPT_SECRET_KEY.txt。本地 URL 走假 key 即可。
- 语言设置改成 **Chinese/Simplified Chinese**，NPC 会说中文（我们的 TTS 本来就是中文音色）。
- `max_response_sentences_single` 默认 4 句，配合 TTS 速度可调小到 2~3，降低等待。

### TTS（两步走）

1. **先用 Piper 跑通**（默认离线免费，零配置）：`tts_service = Piper`，进游戏确认对话/口型全链路 OK。
2. **切津风语音**：`tts_service = OpenAI-Compatible`，
   `openai_tts_url = http://127.0.0.1:8792`，`openai_tts_model = default`。
   本地 URL Mantella 发假 Bearer key，桥不校验。
   - 请求契约（已按 Mantella `src/tts/openai_compatible.py` 核对）：POST `{url}/v1/audio/speech`，
     body `{model, input, voice, response_format:"wav", speed}`，返回 WAV 字节。
   - `voice` 是 NPC 的游戏内语音类型名（如 `femaleyoungeager`），桥做映射。

## 3. 语音桥（python-tools 侧，已就绪）

```bash
cd E:\code\python-tools
C:\...\Python312\python.exe -m game_buddy.mantella_tts_bridge   # 监听 127.0.0.1:8792
```

- 端口约定：8790 ptools 命令桥 / 8791 gsv-lite / **8792 本桥**，别挪。
- 引擎环境：`gsv_tts` 装在 **Python312 全局**（`.venv` 里没有），换环境要先 `pip install gsv-tts-lite==0.4.3`。
- 音色映射：默认任何 NPC 都出 **amatsukaze（津风）**；想按语音类型区分，在 `game_buddy/config.yaml` 加：

```yaml
mantella_default_preset: amatsukaze
mantella_voice_map:
  femaleyoungeager: amatsukaze
  femalecommander: laffey_anan
```

- 实现落点：`game_buddy/mantella_tts_bridge.py`（HTTP 层）+ `ptools/tts/gsv.py` 的 `synth_wav()`（只合成不外放）。
- 2026-10-29 实测：CPU 两句 3.4s 音频合成 9.65s、模型加载 10s、返回 32kHz/16bit/单声道 WAV。

## 4. 随从玩法

1. MO2-SKSE 进游戏 → Mantella 窗口自动弹出「Waiting for player to select an NPC...」。
2. 包里多一个 Mantella 法术，对任意 NPC 施放即开对话（打字走 UIExtensions，或按麦克风键说话）。
3. 看中谁（推荐找个女声 NPC，如旅店老板娘/女猎人），用 **NFF** 的「招募」功能收为随从——之后 AI 陪跑全程。
4. 对话历史在 `Documents\My Games\Mantella\Data\Skyrim\conversations\`。

## 5. 验收清单

- [ ] 打字提问 → NPC 以中文回复 + 游戏内字幕
- [ ] 津风音色（不是 Piper 机械音）
- [ ] 说话时嘴动（.lip 生成正常）
- [ ] NFF 收随从后过图/战斗不丢人
- [ ] Mantella 黑窗全程开着不关

## 6. 已知坑

- **Steam 自动更新会打崩 SKSE**：更新后 MO2-SKSE 启动报错，等 SKSE 出新版或临时回退（Steam 里关自动更新最省心）。
- **CPU 合成延迟**：一句 3~5s 等待。缓解：`max_response_sentences_single` 调小；Mantella 开 `fast_response_mode`；
  根治：给 Python312 装 CUDA 版 torch/gsv-tts-lite 走 GPU。
- 桥没启动时 Mantella 会静默没有语音（日志里 warn），先进游戏前确认 `curl 127.0.0.1:8792/health` ready。
- mod 全装在 MO2 虚拟目录，卸载=取消勾选；游戏目录本体保持干净。
- 别对着 Program Files 里的老安装位置硬装，权限+路径双坑。
