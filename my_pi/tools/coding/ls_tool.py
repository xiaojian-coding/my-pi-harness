"""
my_pi.tools.coding.ls_tool —— 目录列表工具
"""

import os

from my_pi.tools.base import Tool
from my_pi.tools.truncate import truncate_output


class LsTool(Tool):
    safe = True
    name = "ls"
    description = (
        "列出某个目录下的直接内容（文件/子目录，文件带大小），不递归。"
        "用于了解项目结构、确认某个文件或目录是否存在。"
        "看深层子目录用 find（递归按名搜），看文件内容用 read_file / grep。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "目录路径（默认工作区根目录）；想看的更深就传子目录路径，如 'my_pi/core'",
            }
        },
        "required": [],
    }

    def __init__(self, workspace_root):
        self.workspace_root = os.path.abspath(workspace_root)

    def _resolve(self, path):
        if not path or path == ".":
            return self.workspace_root
        if os.path.isabs(path):
            return os.path.abspath(path)
        return os.path.abspath(os.path.join(self.workspace_root, path))

    def execute(self, path="."):
        abs_path = self._resolve(path)
        if not os.path.isdir(abs_path):
            raise NotADirectoryError(f"目录不存在：{abs_path}")

        # os.scandir：一次系统调用拿 is_dir/is_file/size（比 listdir+stat 快，且不用额外 stat）
        entries = sorted(os.scandir(abs_path), key=lambda e: e.name)
        if not entries:
            return "（空目录）"

        lines = []
        for entry in entries:
            try:
                if entry.is_dir():
                    lines.append(f"  📁 {entry.name}/")
                else:
                    size = entry.stat().st_size            # 用缓存的 DirEntry.stat（不额外系统调用）
                    size_str = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
                    lines.append(f"  📄 {entry.name}  ({size_str})")
            except OSError:
                lines.append(f"  ❓ {entry.name}  (无法读取)")   # 坏链接/权限 → 不崩，标出来
        out = f"{abs_path}（{len(entries)} 项）：\n" + "\n".join(lines)
        return truncate_output(out)                            # 大目录截断（与 find/grep 一致）
