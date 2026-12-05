"""
my_pi.tools.coding.bash_tool —— Shell 执行工具

让 agent 能跑命令（python/git/装依赖…），带超时、杀进程树、编码自适应、输出截断（防撑爆上下文）。
危险命令由 PermissionGate 在钩子层拦截（工具本身不做判断）。
"""

import os
import subprocess

from my_pi.tools.base import Tool
from my_pi.tools.truncate import truncate_output


class BashTool(Tool):
    name = "bash"
    description = (
        "在项目工作目录下执行 shell 命令，返回 stdout/stderr 和退出码。"
        "适合：运行程序/脚本、装依赖、git 操作、构建、查看环境信息。"
        "注意：读文件、搜内容、列目录请优先用专用工具（read_file / grep / find / ls），"
        "不要用 cat / ls / grep 命令代替；危险命令会被安全门禁拦截；"
        "超长输出会被截断（完整内容已落盘，可用读文件工具查看）。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的命令，例如 python app.py 或 git status",
            },
            "timeout": {
                "type": "integer",
                "description": "超时秒数，默认 60，范围 1-300",
            },
        },
        "required": ["command"],
    }

    def __init__(self, workspace_root):
        self.workspace_root = workspace_root

    def execute(self, command, timeout=60):
        timeout = min(max(1, int(timeout)), 300)
        proc = subprocess.Popen(
            command,
            shell=True,                    # 让命令走 shell（支持管道等）
            cwd=self.workspace_root,       # 工作区内执行（不是进程当前目录）
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            out_bytes, err_bytes = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # 超时要杀整个进程树（否则孙进程（bash → python）会变孤儿继续跑）
            self._kill_tree(proc)
            try:
                out_bytes, err_bytes = proc.communicate(timeout=5)
            except Exception:
                out_bytes, err_bytes = b"", b""
            raise TimeoutError(f"命令超时（>{timeout} 秒）：{command[:60]}")

        # 编码自适应：Windows 下 cmd 输出是 GBK，Python 脚本输出是 UTF-8。
        # 先按 UTF-8 解；解出来替换符太多就退回 GBK（locale 编码）。
        stdout = self._smart_decode(out_bytes)
        stderr = self._smart_decode(err_bytes)

        # 组装输出：stdout + stderr + 退出码
        parts = []
        if stdout:
            parts.append(stdout.rstrip())
        if stderr:
            parts.append("[stderr]\n" + stderr.rstrip())
        out = "\n".join(parts) if parts else "（无输出）"
        # 超大输出落盘（不丢信息；模型可回读）
        spill_dir = os.path.join(self.workspace_root, ".my_pi_spill")
        out = truncate_output(out, spill_dir=spill_dir)

        return f"[exit code: {proc.returncode}]\n{out}"

    @staticmethod
    def _kill_tree(proc):
        """杀整个进程树（Windows taskkill /T；其他 terminate）。"""
        if os.name == "nt":
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],   # /T=树 /F=强制
                               capture_output=True)
            except Exception:
                proc.kill()
        else:
            try:
                proc.kill()
            except Exception:
                pass

    @staticmethod
    def _smart_decode(data: bytes) -> str:
        """UTF-8 优先，乱码多则退回 GBK（Windows 中文终端的本地编码）。"""
        if not data:
            return ""
        text = data.decode("utf-8", errors="replace")
        # 替换符占比高 → 大概率不是 UTF-8，改用 GBK
        if text.count("\ufffd") > max(1, len(text) // 20):
            try:
                return data.decode("gbk", errors="replace")
            except Exception:
                return text
        return text
