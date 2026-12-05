"""
my_pi.tools.security —— 安全机制：权限门禁 + 文件写锁

PermissionGate（作为 hooks 使用）：
  - 危险 bash 命令黑名单（rm -rf /、格式化磁盘等）→ 拦截
  - 写操作越出工作区边界 → 拦截（可配置放行）
  作为 agent 的 hooks 注入：run_before_tool_call 返回拦截原因，
  循环会转成错误结果给模型（历史依然配对完整）。

FileMutationQueue（单文件写锁）：
  - 同一文件的写操作严格排队（防并发写冲突）
  - 不同文件互不阻塞
"""

import os
import re
import threading
from contextlib import contextmanager


class PermissionGate:
    """
    权限门禁（实现 hooks 协议：run_before_tool_call）。

    策略：
      1. bash 命令黑名单（破坏性命令一律拦截）
      2. 写类工具（write_file/edit_file）的路径必须在工作区内（可配置放行）
    """

    # 危险 bash 命令黑名单（正则，命中即拦截）
    DANGEROUS_PATTERNS = [
        # rm 带递归 + 强制（任意顺序/合并）：rm -rf / rm -fr / rm -r -f / rm --recursive --force
        r"\brm\b[^|;&]*\s(-[a-z]*r[a-z]*f|-{1,2}\w*r\w*\s+-{1,2}\w*f\w*|-[a-z]*f[a-z]*r)",
        r"\brm\b\s+--recursive\b[^|;&]*--force|\brm\b\s+--force\b[^|;&]*--recursive",
        r"rmdir\s+/s\s+/q",                          # Windows 递归删
        r"format\s+[a-zA-Z]:",                       # 格式化磁盘
        r"del\s+/[sf]\s",                            # Windows 强删
        r"mkfs",                                     # Linux 格式化
        r"shutdown|reboot",                          # 关机重启
        r">\s*/dev/sd[a-z]",                         # 写磁盘设备
    ]

    # 需要检查路径边界的写类工具
    WRITE_TOOLS = {"write_file", "edit_file"}

    def __init__(self, workspace_root, allow_outside_workspace=False):
        self.workspace_root = os.path.abspath(workspace_root)
        self.allow_outside_workspace = allow_outside_workspace
        self._patterns = [re.compile(p, re.IGNORECASE) for p in self.DANGEROUS_PATTERNS]
        # 审计日志（谁被拦了）
        self.blocked_log = []

    def run_before_tool_call(self, tool_name, args):
        """返回拦截原因（字符串）或 None（放行）。"""
        # ① bash 黑名单
        if tool_name == "bash":
            cmd = str(args.get("command", ""))
            for pat in self._patterns:
                if pat.search(cmd):
                    reason = f"危险命令被拦截：{cmd[:60]}（命中规则 {pat.pattern}）"
                    self.blocked_log.append(reason)
                    return reason

        # ② 写类工具的路径边界
        if tool_name in self.WRITE_TOOLS and not self.allow_outside_workspace:
            p = str(args.get("path", ""))
            if p and not self._inside_workspace(p):
                reason = f"路径越出工作区被拦截：{p}（工作区：{self.workspace_root}）"
                self.blocked_log.append(reason)
                return reason

        return None                   # 放行

    def _inside_workspace(self, path):
        """
        路径是否在工作区内。
        - 相对路径也要 resolve（../ 可越界，原来直接放行是漏洞）
        - 用 Path.resolve()（解析符号链接）+ is_relative_to（/work 不会误放行 /work-evil）
        """
        try:
            from pathlib import Path
            p = Path(path)
            if not p.is_absolute():
                p = Path(self.workspace_root) / p
            resolved = p.resolve()
            ws = Path(self.workspace_root).resolve()
            return resolved == ws or ws in resolved.parents
        except (OSError, ValueError):
            return False              # 解析失败（坏路径/权限）→ 保守拒绝


class FileMutationQueue:
    """
    单文件写锁：同一文件的写操作严格排队，不同文件互不阻塞。

    用法：
        with queue.locked(abs_path):
            ... 读写文件 ...
    """

    def __init__(self):
        self._locks = {}
        self._guard = threading.Lock()

    @contextmanager
    def locked(self, path):
        abs_path = os.path.abspath(path)
        with self._guard:                    # 保护锁表本身的并发
            lock = self._locks.setdefault(abs_path, threading.Lock())
        with lock:
            yield

    def locked_paths(self):
        return list(self._locks.keys())


# 全局单例（所有写类工具共享同一把锁表）
FILE_MUTATION_QUEUE = FileMutationQueue()
