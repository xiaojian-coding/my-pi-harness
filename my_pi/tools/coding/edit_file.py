"""
my_pi.tools.coding.edit_file —— 精确编辑工具
把文件里的 old_string 替换成 new_string
"""

import os

from my_pi.tools.base import Tool
from my_pi.tools.security import FILE_MUTATION_QUEUE


class EditFileTool(Tool):
    name = "edit_file"
    description = (
        "对已有文件做精确替换编辑：把 old_string 替换为 new_string。"
        "编辑前建议先用 read_file 读取文件确认原文（old_string 必须与文件内容完全一致，"
        "包括空白和缩进）。old_string 必须唯一，多出处时加 replace_all=true。"
        "适合局部修改；整体重写请用 write_file。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "要编辑的文件路径",
            },
            "old_string": {
                "type": "string",
                "description": "要被替换的原文（必须与文件内容完全一致，含空白/缩进；建议带上下文以保证唯一）",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的新内容；若要删除这段内容，传空字符串",
            },
            "replace_all": {
                "type": "boolean",
                "description": "是否替换全部匹配（默认 false，只替换唯一一处）",
            },
        },
        "required": ["path", "old_string", "new_string"],
    }

    def __init__(self, workspace_root):
        self.workspace_root = os.path.abspath(workspace_root)

    def _resolve(self, path):
        if os.path.isabs(path):
            return os.path.abspath(path)
        return os.path.abspath(os.path.join(self.workspace_root, path))

    def execute(self, path, old_string, new_string, replace_all=False):
        abs_path = self._resolve(path)
        if not os.path.isfile(abs_path):
            raise FileNotFoundError(f"文件不存在：{abs_path}")

        with FILE_MUTATION_QUEUE.locked(abs_path):   # 单文件写锁
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()  

            count = content.count(old_string)  # 数 old_string 出现几次
            if count == 0:
                # 给模型有用的报错：提示重读文件
                raise ValueError(
                    f"old_string 在文件中不存在（0 处）。请先用 read_file 确认最新内容再编辑。"
                )
            if count > 1 and not replace_all:
                raise ValueError(
                    f"old_string 出现了 {count} 处（不唯一）。请带上更多上下文让它唯一，"
                    f"或使用 replace_all=true 全部替换。"
                )

            if replace_all:
                new_content = content.replace(old_string, new_string)  # 全部替换
                replaced = count
            else: 
                new_content = content.replace(old_string, new_string, 1)   # 只替换第一处
                replaced = 1

            with open(abs_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(new_content)

        return f"已编辑 {abs_path}（替换 {replaced} 处，{len(old_string)} → {len(new_string)} 字符）"
