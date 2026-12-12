# 从「正在用的 Blender」读选区（不是磁盘 .blend）

## 为什么 AI 经常「看不见」你框了什么

| 方式 | 读到的是什么 |
|------|----------------|
| `--background xxx.blend --python …` | 只有**保存到磁盘**时的状态；没有当前编辑模式选区、没保存的改动 |
| 直接打开 `.blend` 文件解析 | 同上，且不含视口里实时选中 |
| **`127.0.0.1:3000` `/exec`** | **当前 GUI 进程**的 `bpy.context`（你在活动 Blender 里选中的面/物体/骨骼） |

本仓库 Blender 2.93 自带 **Blender HTTP Server** 插件（`ptools/blender_server`），启动图形界面后控制台应出现：

`Blender 标准库 HTTP Server listening on http://127.0.0.1:3000`

侧栏 **FastAPI Server** 面板可确认状态。

## 一键导出选区 Markdown（给 AI / 自己留档）

Blender **保持打开**，在任意终端：

```powershell
cd E:\code\mod-making
python -m ptools.blender_skill.live_context -o E:\mod_make\heise3_sifu\live_selection.md
```

然后在对话里让 AI **读这个 md**，或粘贴终端输出的 Markdown。  
在 Blender 里改选区后**再跑一遍**即可更新（不必为了「让 AI 看见选区」先 Ctrl+S）。

不带 `-o` 时只打印到终端：

```powershell
python -m ptools.blender_skill.live_context
```

## 手动 POST `/exec`（最小示例）

```powershell
$body = @{
  code = @'
import bpy, json
result = {
  "mode": bpy.context.mode,
  "active": bpy.context.active_object.name if bpy.context.active_object else None,
  "selected": [o.name for o in bpy.context.selected_objects],
}
'@
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri http://127.0.0.1:3000/exec -Method POST -Body $body -ContentType "application/json; charset=utf-8"
```

Python：

```python
from ptools.blender_skill.blender_api import _send_code_to_exec
resp = _send_code_to_exec('result = {"objects": [o.name for o in bpy.context.selected_objects]}')
```

注意：在 Blender 里执行的代码末尾应赋值 **`result = {...}`**（字典），HTTP 响应里会带回；不要用 `return`。

## 编辑模式要带上「选了哪些材质的面」

`live_context` 在 **编辑模式**下会统计：

- 选中点/边/面数量  
- **按材质槽**的选中面计数（例如裙子 `Costume`、脸 `Face`）  
- 各材质贴图路径、是否 **packed**、磁盘路径是否 **缺失**

纯色脸、紫顶点多半是 **Face 贴图路径断掉**或材质未切到 **材质预览/渲染**；导出报告里看 `missing_file: true` 的项。

## 和 Sifu 管线配合

- 迁移脚本（`sifu_migrate` / `fbx_migrate`）走同一套 `_send_code_to_exec`，改的是 Blender 里的场景。  
- **验收变形**（裙子炸开、手飞出去）：在 Blender 里框问题区域 → `live_context -o …md` → 把 md 或截图一起发给 AI，比「只保存 blend」准得多。

## 探活

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```

连不上：确认开的是**图形界面** Blender（不是刚跑完就退出的 background 进程），且插件已启用。