"""
my_pi.tools.coding.write_file —— 写文件工具（覆盖式）

把内容整个写进文件，目录不存在自动建，带写锁。
"""

import os

from my_pi.tools.base import Tool
from my_pi.tools.security import FILE_MUTATION_QUEUE


class WriteFileTool(Tool):
    name = "write_file"
    description = (
        "把内容整体写入文件（覆盖式；文件不存在则创建，父目录不存在会自动创建）。"
        "适合：创建新文件、或对文件做整体重写。"
        "只改文件的一小部分请用 edit_file（更安全，不会动其他内容）。"
        "覆盖会丢弃文件原有内容，重写已有文件前建议先 read_file 确认。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "目标文件路径（相对工作区或绝对路径）",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整内容（UTF-8 文本，会覆盖文件全部原有内容）",
            },
        },
        "required": ["path", "content"],
    }

    def __init__(self, workspace_root):
        self.workspace_root = os.path.abspath(workspace_root)

    def _resolve(self, path):
        """相对路径 → 基于工作区解析；绝对路径原样。"""
        if os.path.isabs(path):
            return os.path.abspath(path)
        return os.path.abspath(os.path.join(self.workspace_root, path))

    def execute(self, path, content):
        abs_path = self._resolve(path)
        os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)

        with FILE_MUTATION_QUEUE.locked(abs_path):
            # 记录旧行数（用于给模型反馈变化量）
            old_lines = 0
            if os.path.exists(abs_path):
                with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                    old_lines = sum(1 for _ in f)
            # 原子写：先写临时文件再 os.replace，防写一半崩了损坏原文件
            tmp = abs_path + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            os.replace(tmp, abs_path)
        new_lines = content.count("\n") + (0 if content.endswith("\n") or not content else 1)

        return f"已写入 {abs_path}（{old_lines} 行 → {new_lines} 行，{len(content)} 字符）"
