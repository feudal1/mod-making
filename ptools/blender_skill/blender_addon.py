"""构建 Blender addon 分发 ZIP。"""
from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import Optional


ADDON_NAME = "blender_server"
SOURCE_DIR = Path(__file__).resolve().parents[1] / ADDON_NAME
DEFAULT_OUTPUT = SOURCE_DIR.with_suffix(".zip")


def build_blender_server_addon(output_path: Optional[Path | str] = None) -> dict:
    """将当前 blender_server 源码打包为可由 Blender 安装的 ZIP。

    归档内保留 ``blender_server/`` 顶层目录，且只收集 Python 源码，
    不将缓存、测试文件或项目虚拟环境带入插件包。
    """
    source_dir = SOURCE_DIR
    output = Path(output_path).expanduser() if output_path else DEFAULT_OUTPUT
    if not source_dir.is_dir():
        return {"status": "error", "message": f"找不到插件源目录: {source_dir}"}

    files = sorted(
        path for path in source_dir.rglob("*.py")
        if not any(part in {"__pycache__", ".pytest_cache", ".mypy_cache"} for part in path.parts)
        and path.name not in {".env"}
    )
    if not files:
        return {"status": "error", "message": f"插件源目录中没有 Python 文件: {source_dir}"}

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_name: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f"{output.stem}.", suffix=".tmp", dir=output.parent, delete=False
        ) as temp:
            temp_name = temp.name
        with zipfile.ZipFile(temp_name, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                relative = Path(ADDON_NAME) / path.relative_to(source_dir)
                archive.write(path, relative.as_posix())
        os.replace(temp_name, output)
        temp_name = None
    except (OSError, zipfile.BadZipFile) as exc:
        return {"status": "error", "message": f"生成插件 ZIP 失败: {exc}", "output": str(output)}
    finally:
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:
                pass

    return {
        "status": "success",
        "output": str(output),
        "files": [str(Path(ADDON_NAME) / path.relative_to(source_dir)) for path in files],
        "message": "Blender 插件 ZIP 已生成",
    }


if __name__ == "__main__":
    print(build_blender_server_addon())
