#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
命令注册器（无第三方依赖）：用于自动发现和注册命令
支持两种注册方式：
1. @register_command - 注册到命令组（如 'pdf', 'ue'）
2. @register_main_command - 直接注册为主应用命令（无中间层级）

注册表只存「组名 / 命令名 / 帮助文本 / 函数对象」，CLI 解析由
ptools.main 用标准库 argparse 按函数签名自动生成。
"""
from typing import Any, Dict, List

# 全局命令注册表：group_name -> {"help": str, "commands": [{"name","help","function"}]}
COMMAND_REGISTRY: Dict[str, Dict[str, Any]] = {}
# 主应用命令注册表：[{"name","help","function"}]
MAIN_COMMAND_REGISTRY: List[Dict[str, Any]] = []


def command_group(name: str, help: str = "") -> Dict[str, Any]:
    """
    命令组装饰器/工厂：创建（或获取）一个命令分组

    :param name: 命令组名称（如 'pdf', 'cad', 'memory'）
    :param help: 命令组帮助信息
    """
    if name not in COMMAND_REGISTRY:
        COMMAND_REGISTRY[name] = {"help": help, "commands": []}
    else:
        COMMAND_REGISTRY[name].setdefault("help", help)
    return COMMAND_REGISTRY[name]


def _command_entry_name(func, name: str = None) -> str:
    return name or func.__name__.replace('_cmd', '').replace('_', '-')


def register_command(group_name: str, name: str = None, **kwargs):
    """
    命令注册装饰器：将函数注册为命令
    如果命令组不存在，会自动创建

    :param group_name: 所属的命令组名称
    :param name: 命令名称（默认使用函数名，去掉 _cmd 后缀、下划线转连字符）
    :param kwargs: 兼容保留（旧 typer 参数，忽略）

    使用示例:
        @register_command('pdf', 'merge')
        def merge_pdf_cmd(...):
            pass
    """
    def decorator(func):
        command_name = _command_entry_name(func, name)
        group = command_group(group_name, f"{group_name} 命令组")
        commands = group["commands"]
        # 幂等：同名命令覆盖旧条目（注册表刷新重载时避免重复）
        commands[:] = [c for c in commands if c.get("name") != command_name]
        commands.append({
            "name": command_name,
            "help": (func.__doc__ or "").strip(),
            "function": func,
        })
        return func
    return decorator


def register_main_command(name: str = None, **kwargs):
    """
    直接注册为主应用命令的装饰器（无命令组层级）

    :param name: 命令名称（默认使用函数名，去掉 _cmd 后缀、下划线转连字符）
    :param kwargs: 兼容保留（旧 typer 参数，忽略）
    """
    def decorator(func):
        command_name = _command_entry_name(func, name)
        MAIN_COMMAND_REGISTRY[:] = [c for c in MAIN_COMMAND_REGISTRY if c.get("name") != command_name]
        MAIN_COMMAND_REGISTRY.append({
            "name": command_name,
            "help": (func.__doc__ or "").strip(),
            "function": func,
        })
        return func
    return decorator


def get_all_commands() -> Dict[str, Dict[str, Any]]:
    """获取所有已注册的命令（包括命令组和主应用命令）"""
    result = {k: dict(v) for k, v in COMMAND_REGISTRY.items()}

    # 添加主应用命令到结果中（用于 help 显示）
    if MAIN_COMMAND_REGISTRY:
        result["[主应用]"] = {
            "help": "主应用直接命令",
            "commands": [
                {"name": c["name"], "help": c["help"], "function": c["function"]}
                for c in MAIN_COMMAND_REGISTRY
            ],
        }

    return result


def get_command_group(name: str) -> Dict[str, Any]:
    """获取指定命令组的信息"""
    return COMMAND_REGISTRY.get(name)


def get_main_command_registry() -> List[Dict[str, Any]]:
    """获取主应用命令注册表"""
    return list(MAIN_COMMAND_REGISTRY)


def set_main_app_instance(app) -> None:
    """兼容保留：旧 typer 主应用引用，现已无实际作用"""


def register_all_main_commands() -> None:
    """兼容保留：主应用命令在装饰时已注册，无需再处理"""
