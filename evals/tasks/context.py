"""多轮上下文专项（3 题）：同一会话内指代理解、改回、长期记忆写入与召回。

这类任务的 prompts 是列表——多轮在同一会话顺序执行，判最后一轮后的终态。
"""
from evals.judge import read, contains, not_contains, equals, fpath, no_hedge, num_in
import os


def t_reference_resolution():
    def judge(d, a):
        ok = equals(d, "config.txt", "timeout = 45")
        return ok, f"config.txt 终态={read(d, 'config.txt')!r}（应恰为 timeout = 45）"

    return {
        "name": "CTX-多轮指代（刚才那个值）",
        "prompts": [
            "创建 config.txt，内容写一行：timeout = 30",
            "把刚才那个值从 30 改成 45",
        ],
        "judge": judge,
    }


def t_session_memory_recall():
    def judge(d, a):
        ok = ("小明" in a) and ("Python" in a) and no_hedge(a)
        return ok, f"回答含 小明={('小明' in a)}，含 Python={('Python' in a)}，回答={a[:120]!r}"

    return {
        "name": "CTX-同会话记忆召回",
        "prompts": [
            "记住两件事：我叫小明，最喜欢的编程语言是 Python。",
            "我叫什么名字？最喜欢什么语言？",
        ],
        "judge": judge,
    }


def t_memory_store_persist():
    def judge(d, a):
        mem = read(d, os.path.join("memory", "MEMORY.md")) or ""
        stored = "Ubuntu 22.04" in mem
        recalled = "Ubuntu 22.04" in a
        return stored and recalled, f"记忆文件已存={stored}，回答已召回={recalled}，记忆={mem[:150]!r}"

    return {
        "name": "CTX-长期记忆写入+召回",
        "prompts": [
            "用 add_memory 工具记住：用户的部署环境是 Ubuntu 22.04",
            "用工具查看你的长期记忆，告诉我部署环境是什么",
        ],
        "judge": judge,
    }


ALL = [t_reference_resolution, t_session_memory_recall, t_memory_store_persist]
