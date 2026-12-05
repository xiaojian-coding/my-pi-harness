"""
my_pi.tools.coding —— 编码工具层

让 agent 真正能干活：写文件、精确编辑、列目录、执行命令、搜索内容。
安全：PermissionGate（hooks 层拦截危险命令/越界路径）+ 单文件写锁。

用法：
    from my_pi.tools.coding import register_coding_tools
    register_coding_tools(registry, workspace_root=root)
"""

from my_pi.tools.coding.write_file import WriteFileTool
from my_pi.tools.coding.edit_file import EditFileTool
from my_pi.tools.coding.ls_tool import LsTool
from my_pi.tools.coding.bash_tool import BashTool
from my_pi.tools.coding.grep_tool import GrepTool
from my_pi.tools.coding.find_tool import FindTool
from my_pi.tools.security import PermissionGate

__all__ = [
    "register_coding_tools",
    "WriteFileTool", "EditFileTool", "LsTool",
    "BashTool", "GrepTool", "FindTool",
]


def register_coding_tools(registry, workspace_root):
    """注册全部编码工具。返回 (工具数, gate)——gate 要作为 agent 的 hooks 传入。"""
    gate = PermissionGate(workspace_root)  # ① 建门禁（共享 workspace）
    tools = [
        WriteFileTool(workspace_root),    # ② 建 6 个工具实例（都传 workspace_root）
        EditFileTool(workspace_root),
        LsTool(workspace_root),
        BashTool(workspace_root),
        GrepTool(workspace_root),
        FindTool(workspace_root),
    ]
    for tool in tools:
        registry.register(tool)   # ③ 注册进工具表
    return len(tools), gate      # 自动算数量（加/删工具不会忘记改数字）
