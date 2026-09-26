#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Blender 启动与 Blender 内置 Python 依赖管理。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Optional

import psutil


_DEFAULT_BLENDER_EXES = (
    Path(r"D:\blender\2.93\blender.exe"),
    Path(r"D:\blender\2.93\2.93\blender.exe"),
    Path(r"D:\blender2.9\blender.exe"),
    Path(r"C:\Program Files\Blender Foundation\Blender 2.93\blender.exe"),
)


def is_blender_running() -> bool:
    """检查 Windows 系统中是否存在 blender.exe 进程。"""
    for proc in psutil.process_iter(["name"]):
        try:
            name = proc.info.get("name")
            if name and name.lower() == "blender.exe":
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return False


def blender_executable_candidates() -> Iterable[Path]:
    """返回按优先级排列的 Blender 可执行文件候选路径。"""
    configured = os.environ.get("BLENDER_EXE")
    if configured:
        yield Path(configured).expanduser()
    yield from _DEFAULT_BLENDER_EXES


def find_blender_executable() -> Optional[Path]:
    """寻找本机 Blender 可执行文件。"""
    for candidate in blender_executable_candidates():
        if candidate.is_file():
            return candidate
    return None


def blender_python_candidates(blender_exe: Optional[Path] = None) -> Iterable[Path]:
    """返回 Blender 2.93 内置 Python 的候选路径，不使用项目虚拟环境。"""
    configured = os.environ.get("BLENDER_PYTHON")
    if configured:
        yield Path(configured).expanduser()

    if blender_exe:
        exe = Path(blender_exe)
        # Blender 安装目录通常包含 python/bin/python.exe。
        yield exe.parent / "python" / "bin" / "python.exe"
        yield exe.parent / "2.93" / "python" / "bin" / "python.exe"
        # 兼容 D:\blender\2.93\2.93\blender.exe 这种目录布局。
        for parent in exe.parents:
            yield parent / "python" / "bin" / "python.exe"

    yield Path(r"D:\blender\2.93\2.93\python\bin\python.exe")
    yield Path(r"D:\blender\2.93\python\bin\python.exe")
    yield Path(r"C:\Program Files\Blender Foundation\Blender 2.93\2.93\python\bin\python.exe")


def _is_blender_293_python(python_exe: Path) -> bool:
    """确认候选解释器可执行且是 Python 3.9（Blender 2.93 的内置版本）。"""
    if not python_exe.is_file():
        return False
    try:
        result = subprocess.run(
            [str(python_exe), "-c", "import sys; print(sys.version_info[:2])"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "(3, 9)" in result.stdout.strip()


def find_blender_python(blender_exe: Optional[Path] = None) -> Optional[Path]:
    """寻找并验证 Blender 2.93 自带 Python 解释器。"""
    seen: set[Path] = set()
    for candidate in blender_python_candidates(blender_exe or find_blender_executable()):
        candidate = candidate.resolve()
        if candidate in seen:
            continue
        seen.add(candidate)
        if _is_blender_293_python(candidate):
            return candidate
    return None


def install_blender_dependencies(
    packages: tuple[str, ...] = ("fastapi>=0.110,<0.116", "uvicorn>=0.27,<0.35"),
    *,
    blender_python: Optional[Path] = None,
    timeout: int = 300,
) -> dict:
    """将可选 HTTP 依赖安装到 Blender 2.93 内置 Python。"""
    python_exe = Path(blender_python) if blender_python else find_blender_python()
    if not python_exe:
        return {"status": "error", "message": "找不到 Blender 2.93 内置 Python（可设置 BLENDER_PYTHON）"}
    command = [str(python_exe), "-m", "pip", "install", *packages]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "error", "python": str(python_exe), "message": f"安装依赖超时（>{timeout}秒）"}
    except OSError as exc:
        return {"status": "error", "python": str(python_exe), "message": f"无法运行 Blender Python: {exc}"}
    if result.returncode:
        return {
            "status": "error",
            "python": str(python_exe),
            "message": "安装依赖失败",
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-4000:],
        }
    return {"status": "success", "python": str(python_exe), "message": "Blender HTTP 服务依赖安装完成", "stdout": result.stdout[-4000:]}


def start_blender():
    """启动 Blender，并返回真实启动结果。"""
    if is_blender_running():
        print("已经有 Blender 程序在运行，无需打开。")
        return "打开成功"

    blender_path = find_blender_executable()
    if not blender_path:
        message = "找不到 Blender 可执行文件，请设置 BLENDER_EXE"
        print(f"错误: {message}")
        return {"status": "error", "message": message}

    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "start_new_session": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    try:
        subprocess.Popen([str(blender_path)], **kwargs)
    except OSError as exc:
        print(f"启动 Blender 失败: {exc}")
        return {"status": "error", "message": str(exc), "executable": str(blender_path)}
    print(f"Blender 启动指令已发送: {blender_path}")
    return {"status": "success", "message": "打开成功", "executable": str(blender_path)}


if __name__ == "__main__":
    print(start_blender())
