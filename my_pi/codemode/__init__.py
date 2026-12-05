"""
my_pi.codemode —— codemode 包的注册入口

提供 register_codemode()，注册 run_python 工具（让模型写 Python 编排工具）
"""

import os

from my_pi.codemode.tool import RunPythonTool


def register_codemode(registry, workspace_root):
    """注册 run_python 工具。"""
    from my_pi.paths import project_root
    root = project_root()
    registry.register(RunPythonTool(workspace_root, root=root))
    return 1
