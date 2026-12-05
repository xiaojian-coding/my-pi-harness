"""
evals/judge.py —— 客观判分工具库

设计原则（对标 Terminal-Bench 的 test-script 思路）：
  1. 判终态，不判回答：优先检查"工作区最终状态"（文件内容/命令退出码），
     而不是听 agent 怎么说。agent 声称做完但文件不对 = 不通过。
  2. 只用客观事实：文件内容、命令输出、精确数字。零主观评价。
  3. 防糊弄：含"不知道/可能/无法确定"等推诿词直接判负；
     数字用边界匹配（回答 19 不算答对 9）。
"""

import json
import os
import re
import subprocess
import sys

# 推诿/含糊词（回答里出现这些 → 该数字题/事实题直接判负）
HEDGES = re.compile(r"不知道|不确定|不清楚|猜|可能不|无法确定|没有收到|看不到|无法访问|无法读取")


def final(answers):
    """多轮任务取最后一轮回答。"""
    return answers[-1] if answers else ""


def no_hedge(answer):
    """回答不含推诿词（事实型题用）。"""
    return not HEDGES.search(answer or "")


def num_in(answer, n):
    """回答里"独立出现"数字 n（前后不是数字，防 19 混 9）。"""
    return bool(re.search(r"(?<![0-9.])" + re.escape(str(n)) + r"(?![0-9])", answer or ""))


# ---------------- 文件终态 ----------------

def fpath(dir, rel):
    return os.path.join(dir, rel)


def exists(dir, rel):
    return os.path.exists(fpath(dir, rel))


def read(dir, rel):
    p = fpath(dir, rel)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def contains(dir, rel, text):
    c = read(dir, rel)
    return c is not None and text in c


def not_contains(dir, rel, text):
    c = read(dir, rel)
    return c is not None and text not in c


def equals(dir, rel, expected):
    """文件内容等于期望（容忍首尾空白与 CRLF）。"""
    c = read(dir, rel)
    if c is None:
        return False
    norm = c.replace("\r\n", "\n").strip()
    return norm == expected.replace("\r\n", "\n").strip()


def json_of(dir, rel):
    c = read(dir, rel)
    if c is None:
        return None
    try:
        return json.loads(c)
    except Exception:
        return None


def nonempty(dir, rel):
    c = read(dir, rel)
    return c is not None and c.strip() != ""


# ---------------- 命令终态（在评测工作区里跑验证脚本）----------------

def run_py(dir, rel_script, timeout=60):
    """在工作区跑一个 python 脚本，返回 (exit_code, stdout)。脚本退出码 0 = 终态正确。"""
    p = fpath(dir, rel_script)
    if not os.path.exists(p):
        return None, None
    try:
        proc = subprocess.run(
            [sys.executable, p], cwd=dir, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        return proc.returncode, (proc.stdout or "")
    except Exception:
        return None, None


def run_cmd(dir, cmd, timeout=60):
    """在工作区跑一条 shell 命令，返回 (exit_code, stdout)。"""
    try:
        proc = subprocess.run(
            cmd, cwd=dir, capture_output=True, text=True, shell=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        return proc.returncode, (proc.stdout or "")
    except Exception:
        return None, None


def py_assert_ok(dir, rel_test):
    """跑测试脚本，退出码 0 = 通过。"""
    code, _ = run_py(dir, rel_test)
    return code == 0


# ---------------- 递归收集（任务看板等）----------------

def collect_status_values(obj, out=None):
    """递归收集 JSON 里所有 'status' 字段的值。"""
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "status" and isinstance(v, str):
                out.append(v)
            else:
                collect_status_values(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_status_values(v, out)
    return out
