# gatamodmake

- GTA5 Legacy 人物转换入口：setup.py → build.py → verify.py → install.py。
- 先读 README.md。保留原 PMX；资源、游戏模板、工具、构建产物和日志仅放 ignored vendor/work/dist。
- game-dev/gta5-story 负责人物生成；默认不要替换街头 NPC 或主角。
- 修改转换必须重新 build 并检查预览、打包二进制；离线检查不等于游戏内验收。
- 用户要求保留 PMX 原比例：只允许全身统一单位换算/平移，禁止把网格按 GTA 骨架分段拉伸。调整 GTA rest 关节贴合源模型，保留标签/层级/动画轴；必须同步导出外部 YFT 骨架，打包不得用模板 YFT 覆盖。
- 只能在 GTA5 退出后安装；保留安装备份与哈希，禁止改基础游戏 RPF。
