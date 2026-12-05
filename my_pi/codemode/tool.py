"""
my_pi.codemode.tool —— run_python 工具（codemode）

把工具暴露成 Python 函数，让模型写一段 Python 代码来编排它们。
执行在子进程沙箱里（见 runner.py）。
"""

import os

from my_pi.tools.base import Tool
from my_pi.tools.truncate import truncate_output
from my_pi.codemode.runner import run_code_in_subprocess

# 暴露给模型代码的工具（只读 + 轻量写，不含危险操作；危险命令还有门禁兜底）
CODEMODE_TOOL_NAMES = ["get_time", "read_file", "ls", "grep", "write_file", "bash"]


class RunPythonTool(Tool):
    name = "run_python"
    description = (
        "用 Python 代码编排工具（codemode）：在 code 里直接调用下列函数，它们会真实执行并返回字符串结果：\n"
        "  get_time() -> str\n"
        "  read_file(path) -> str\n"
        "  ls(path='.') -> str\n"
        "  grep(pattern, path='.', glob=None) -> str   # glob 可选，如 '*.py' 限定文件类型\n"
        "  write_file(path, content) -> str\n"
        "  bash(command, timeout=60) -> str   # 危险命令会被安全门禁拦截\n"
        "用法：用 print() 输出结果（只有 print 的内容会返回给你）；某工具调用失败会抛异常，"
        "需要时可 try/except 处理。适合循环/条件/批量处理多文件的场景，比逐个调工具省往返。"
        "代码在独立子进程沙箱里运行；请只通过上面的工具函数操作，不要直接 import os/subprocess 等做系统操作。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "要执行的 Python 代码（用上面列出的工具函数 + print 输出结果）",
            },
            "timeout": {
                "type": "integer",
                "description": "超时秒数（默认 60，最长 180）",
            },
        },
        "required": ["code"],
    }

    def __init__(self, workspace_root, root=None):
        self.workspace_root = os.path.abspath(workspace_root)
        self.root = root

    def execute(self, code, timeout=60):
        timeout = min(max(1, int(timeout)), 180)
        stdout, exit_code, timed_out = run_code_in_subprocess(
            code, CODEMODE_TOOL_NAMES, self.workspace_root, timeout=timeout, root=self.root
        )

        if timed_out:
            raise TimeoutError(f"代码执行超时（>{timeout} 秒）。请检查是否有死循环。")

        if not stdout.strip():
            stdout = "（无输出——记得用 print() 输出结果）"

        out = truncate_output(stdout)
        status = "ok" if exit_code == 0 else f"exit {exit_code}"
        return f"[codemode {status}]\n{out}"
