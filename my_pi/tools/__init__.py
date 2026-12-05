"""
my_pi.tools —— 工具包

汇总各工具，提供注册入口。read_file 支持 workspace_root（相对路径按工作区解析）。
"""

import os

from my_pi.tools.get_time import GetTimeTool
from my_pi.tools.read_file import ReadFileTool


def register_builtin_tools(registry, workspace_root=None):
    """把所有内置工具注册进注册表。"""
    if workspace_root is None:
        # 默认：项目根（my_pi 的上一级）
        from my_pi.paths import project_root
        workspace_root = project_root()
    registry.register(GetTimeTool())
    registry.register(ReadFileTool(workspace_root=workspace_root))
    return registry
