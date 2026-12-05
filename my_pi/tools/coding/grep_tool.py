"""
my_pi.tools.coding.grep_tool —— 内容搜索工具

按正则在目录里搜文件内容（递归，跳过依赖/二进制），返回 file:line: content
是 find 的互补工具——grep 搜内容、find 搜文件名。
"""

import fnmatch
import os
import re

from my_pi.tools.base import Tool
from my_pi.tools.truncate import truncate_output

IGNORE_DIRS = {"node_modules", "dist", ".git", "__pycache__", "sessions", "venv", ".venv"}
MAX_MATCHES = 60              # 最多返回的匹配行数


class GrepTool(Tool):
    safe = True  # 只读，可并发
    name = "grep"
    description = (
        "按正则表达式搜索文件内容（递归工作区，自动跳过依赖目录和二进制文件）。"
        "返回 file:line:内容，便于定位。找代码/配置/关键逻辑用它；"
        "只按文件名找不搜内容用 find；读整个文件用 read_file。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "正则表达式，例如 'def run_loop' 或 'TODO'",
            },
            "path": {
                "type": "string",
                "description": "搜索的目录（默认工作区根目录）",
            },
            "glob": {
                "type": "string",
                "description": "文件名过滤（如 '*.py'，只搜这类文件；默认全部文本文件）",
            },
        },
        "required": ["pattern"],
    }

    def __init__(self, workspace_root):
        self.workspace_root = os.path.abspath(workspace_root)

    def _resolve(self, path):
        if not path or path == ".":
            return self.workspace_root
        if os.path.isabs(path):
            return os.path.abspath(path)
        return os.path.abspath(os.path.join(self.workspace_root, path))

    def execute(self, pattern, path=".", glob=None):
        try:
            rx = re.compile(pattern)  # 先编译正则
        except re.error as e:
            raise ValueError(f"正则不合法：{e}")

        abs_path = self._resolve(path)
        if not os.path.isdir(abs_path):
            raise NotADirectoryError(f"目录不存在：{abs_path}")

        matches = []
        for dirpath, dirnames, filenames in os.walk(abs_path):
            # 剪枝：跳过依赖目录
            dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")]
            for fname in filenames:
                if glob and not fnmatch.fnmatch(fname.lower(), glob.lower()):   # 与 find 一致，支持完整 glob
                    continue
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, self.workspace_root).replace("\\", "/")   # 路径统一正斜杠
                # 二进制检测：读前 1KB，含 \x00 视为二进制，跳过（否则会搜出乱码噪音）
                try:
                    with open(full, "rb") as fb:
                        if b"\x00" in fb.read(1024):
                            continue
                except OSError:
                    continue
                try:
                    with open(full, "r", encoding="utf-8", errors="replace") as f:
                        for lineno, line in enumerate(f, 1):
                            if rx.search(line):
                                matches.append(f"{rel}:{lineno}: {line.rstrip()[:200]}")
                                if len(matches) >= MAX_MATCHES:
                                    break
                except OSError:
                    continue                # 读不了的（权限/占用）跳过
                if len(matches) >= MAX_MATCHES:
                    break
            if len(matches) >= MAX_MATCHES:
                break

        if not matches:
            return f"没有匹配：{pattern}"
        out = f"找到 {len(matches)} 处匹配：\n" + "\n".join(matches)
        return truncate_output(out)
