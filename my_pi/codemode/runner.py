"""
my_pi.codemode.runner —— codemode 子进程执行器

设计：父进程 spawn 一个 Python 子进程，把 {code, tool_names, workspace} 传进去；
子进程里构建同一套工具、包装成 Python 函数注入 globals，exec 用户代码，
捕获 stdout 回传。子进程跑 = 沙箱隔离（死循环/删除/退出都伤不到主进程）。

用法：
    result = run_code_in_subprocess(code, tool_names, workspace, timeout=60)
    → (stdout_text, exit_code, timed_out)
"""

import json
import os
import re
import subprocess
import sys
import tempfile


# 子进程脚本（写到临时文件后执行；内容完全自主可控）
_CHILD_SCRIPT = r'''
import sys, json, os, traceback

ROOT = os.environ.get("MY_PI_ROOT", "")
if ROOT and ROOT not in sys.path:
    sys.path.insert(0, ROOT)  # 加项目根到 sys.path（能 import my_pi）

task = json.loads(sys.stdin.read())
code = task["code"]   # 用户代码
workdir = task["workspace"]
tool_names = task["tool_names"]

# 构建同一套工具（同一个 workspace，保证路径解析一致）
from my_pi.tools.registry import ToolRegistry
from my_pi.tools import register_builtin_tools
from my_pi.tools.coding import register_coding_tools
from my_pi.tools.security import PermissionGate

reg = ToolRegistry()
register_builtin_tools(reg, workspace_root=workdir)   # read_file 也要用同一 workspace
register_coding_tools(reg, workspace_root=workdir)

# codemode 子进程也要门禁（防绕过：原来 tools 直接 execute 不经任何检查）
GATE = PermissionGate(workdir)

def _make(tool_name):
    tool_obj = reg.get(tool_name)
    # 按工具 parameters 的参数名生成"显式签名"的包装函数，支持位置/关键字两种调用
    props = []
    required = []
    if tool_obj is not None:
        schema = getattr(tool_obj, "parameters", {}) or {}
        props = list((schema.get("properties") or {}).keys())
        required = list(schema.get("required") or [])

    def fn(*args, **kwargs):
        # 位置参数按 parameters 属性顺序映射成名字
        bound = {}
        for i, val in enumerate(args):
            if i < len(props):
                bound[props[i]] = val
        bound.update(kwargs)
        if tool_obj is None:
            raise RuntimeError("未知工具: " + tool_name)
        # 检查必填参数是否都提供了（给出比 TypeError 更友好的错误）
        missing = [r for r in required if r not in bound]
        if missing:
            raise TypeError(f"{tool_name} 缺少必填参数: {', '.join(missing)}")
        # codemode 里的工具调用也要过门禁（原实现直接 execute 绕过了 hooks）
        if GATE is not None:
            reason = GATE.run_before_tool_call(tool_name, bound)
            if reason:
                raise PermissionError("安全门禁拦截：" + reason)
        return tool_obj.execute(**bound)

    fn.__name__ = tool_name
    return fn

G = {"__name__": "__main__", "__builtins__": __builtins__}
for name in tool_names:
    G[name] = _make(name)

try:
    exec(compile(code, "<codemode>", "exec"), G)
except SystemExit:
    # 用户代码 sys.exit() —— 不让它真的退，当正常结束
    pass
except Exception:
    traceback.print_exc()
    sys.exit(1)
'''


def run_code_in_subprocess(code, tool_names, workspace, timeout=60, root=None):
    """
    在子进程里跑用户代码，返回 (stdout, exit_code, timed_out)。
    """
    # 把子进程脚本写到临时文件
    fd, script_path = tempfile.mkstemp(suffix=".py", prefix="codemode_child_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(_CHILD_SCRIPT)

        env = dict(os.environ)
        if root:
            env["MY_PI_ROOT"] = root
        env["PYTHONIOENCODING"] = "utf-8"
        # 清掉敏感环境变量（API Key 等不传给用户代码执行的子进程）
        for k in list(env.keys()):
            if re.search(r"(?i)api_?key|token|secret|password|credential", k):
                env.pop(k, None)

        payload = json.dumps({
            "code": code,
            "workspace": workspace,
            "tool_names": list(tool_names),
        })

        try:
            proc = subprocess.run(
                [sys.executable, script_path],
                input=payload,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
                cwd=workspace,
            )
        except subprocess.TimeoutExpired as e:
            partial = (e.stdout or "")
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", errors="replace")
            return partial, -1, True

        # 用户代码正常但子进程自身报错（如导入失败）→ 把 stderr 也带上便于诊断
        stdout = proc.stdout or ""
        if proc.returncode != 0 and not stdout.strip() and proc.stderr:
            stdout = "[子进程错误]\n" + (proc.stderr or "")
        return stdout, proc.returncode, False
    finally:
        try:
            os.unlink(script_path)
        except OSError:
            pass
