"""
my_pi.tools.coding.find_tool —— 按文件名/glob 搜索文件

按文件名/glob 模式搜索文件（递归，跳过依赖目录）——和 grep（按内容搜）互补

例如：find(pattern="*.py")  找所有 py 文件
      find(pattern="test_*") 找所有 test_ 开头的文件
"""

import fnmatch
import os

from my_pi.tools.base import Tool
from my_pi.tools.truncate import truncate_output

# 忽略目录：依赖、构建产物、git、缓存——搜索时跳过（否则搜 node_modules 会遍历几万个文件）
IGNORE_DIRS = {"node_modules", "dist", ".git", "__pycache__", "sessions", "venv", ".venv", ".my_pi_spill"}
DEFAULT_LIMIT = 1000


class FindTool(Tool):
    name = "find"
    safe = True          # 只读，可并发
    description = (
        "按文件名/glob 模式递归搜索文件（自动跳过 node_modules/.git 等依赖和缓存目录）。"
        "例如 pattern='*.py' 找所有 Python 文件，pattern='test_*' 找 test_ 开头的文件。"
        "和 grep 互补：find 按文件名搜，grep 按文件内容搜。"
        "只要知道文件名、不知道在哪时用它；要看文件内容用 grep，要读单个文件用 read_file。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "glob 模式，如 *.py / test_* / *.json（默认 * 全部）",
            },
            "path": {
                "type": "string",
                "description": "搜索目录（默认工作区根目录）",
            },
            "limit": {
                "type": "integer",
                "description": "最多返回结果数（默认 1000）",
            },
        },
        "required": [],
    }

    def __init__(self, workspace_root):
        self.workspace_root = os.path.abspath(workspace_root)  # 默认工作区

    def _resolve(self, path):
        if not path or path == ".":
            return self.workspace_root
        if os.path.isabs(path):
            return os.path.abspath(path)
        return os.path.abspath(os.path.join(self.workspace_root, path))

    def execute(self, pattern="*", path=".", limit=DEFAULT_LIMIT):
        target = self._resolve(path)
        if not os.path.isdir(target):
            raise NotADirectoryError(f"目录不存在：{target}")

        limit = int(limit) if (limit and int(limit) > 0) else DEFAULT_LIMIT
        norm_pattern = pattern.replace("\\", "/")
        matched = []
        truncated = False

        for dirpath, dirnames, filenames in os.walk(target):
            # 剪枝跳过依赖目录
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS and not d.startswith("."))
            for fname in sorted(filenames):
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, self.workspace_root).replace("\\", "/")
                # 三重匹配：相对路径 / 原 pattern / 文件名本身
                if (fnmatch.fnmatch(rel, norm_pattern)
                        or fnmatch.fnmatch(rel, pattern)
                        or fnmatch.fnmatch(fname, pattern)):
                    matched.append(rel)
                    if len(matched) >= limit:
                        truncated = True      # 用独立标记，不把提示混进结果列表
                        break
            if truncated:
                break

        if not matched:
            return f"没有匹配 '{pattern}' 的文件"
        head = f"找到 {len(matched)} 个文件" + ("（已达上限，结果可能不全）" if truncated else "") + "：\n"
        return truncate_output(head + "\n".join(matched))
