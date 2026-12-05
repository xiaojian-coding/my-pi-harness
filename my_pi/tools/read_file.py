"""
my_pi.tools.read_file —— read_file 工具

读取指定文件内容，带 workspace 解析 + 5MB 大小上限（防 OOM）
"""

import os
from my_pi.tools.base import Tool

MAX_READ_BYTES = 5 * 1024 * 1024     # 单文件最多读 5MB（防大文件 OOM）


class ReadFileTool(Tool):
    safe = True
    name = "read_file"
    description = (
        "读取指定文本文件的内容（代码/文本/配置等）。只读，不修改。"
        "适合查看源码、配置、文档；若只想知道哪里出现某个词，用 grep 更省；"
        "只想看目录里有什么文件，用 ls / find。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "要读取的文件路径（相对 workspace 或绝对路径）",
            }
        },
        "required": ["path"],
    }

    def __init__(self, workspace_root=None):
        # workspace_root 让相对路径按工作区解析，和 write_file/edit_file/ls/grep/find 一致
        self.workspace_root = os.path.abspath(workspace_root) if workspace_root else None

    def _resolve(self, path):
        if os.path.isabs(path) or not self.workspace_root:
            return path  # 绝对路径 或 没 workspace → 原样
        return os.path.join(self.workspace_root, path)   # 相对路径 → 拼 workspace

    def execute(self, path):
        resolved = self._resolve(path)
        # 出错直接 raise，registry 会兜底转成错误结果（Never-Throw）
        if not os.path.exists(resolved):
            raise FileNotFoundError(f"文件不存在：{path}（解析为 {resolved}）")
        # 大小上限：先看文件大小，过大直接拒绝（防 OOM）
        size = os.path.getsize(resolved)
        if size > MAX_READ_BYTES:
            raise ValueError(
                f"文件过大（{size / 1024 / 1024:.1f}MB > {MAX_READ_BYTES / 1024 / 1024:.0f}MB 上限）。"
                f"请用 read_file 配合其他方式分段读取，或用 grep 定位。")
        # ⭐ 二进制检测：读前 1KB，含 \x00 视为二进制，拒绝（否则读出来全是乱码、浪费上下文）
        try:
            with open(resolved, "rb") as fb:
                if b"\x00" in fb.read(1024):
                    raise ValueError(
                        f"这是二进制文件（{path}），read_file 只读文本。如需查看请用其他工具。")
        except OSError:
            pass
        with open(resolved, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
