"""编排专项（4 题）：并行子代理 / 异步子任务 / 任务看板 / 后台任务。"""
import json
import os

from evals.judge import read, exists, nonempty, fpath, collect_status_values


def t_parallel_summaries():
    def setup(d):
        chapters = {
            "ch1.md": "# 第一章 架构\n本项目的架构采用双进程设计，Node 前端与 Python 内核通过 JSON-RPC 通信。",
            "ch2.md": "# 第二章 工具\n工具系统包含 23 个工具，覆盖文件读写、搜索、bash 与编排。",
            "ch3.md": "# 第三章 评测\n评测系统用客观判分：只看工作区终态与命令输出，不听回答。",
        }
        for name, content in chapters.items():
            with open(fpath(d, name), "w", encoding="utf-8") as f:
                f.write(content)

    def judge(d, a):
        ok = all(nonempty(d, f"sum{i}.txt") for i in (1, 2, 3))
        return ok, f"sum1/2/3.txt 全部存在且非空={ok}"

    return {
        "name": "ORCH-并行子代理总结",
        "prompt": "用并行子代理同时给 ch1.md、ch2.md、ch3.md 各生成一段总结，分别写入 sum1.txt、sum2.txt、sum3.txt（每个文件写对应章节的总结）。",
        "setup": setup,
        "judge": judge,
    }


def t_async_copy():
    def setup(d):
        open(fpath(d, "notes.txt"), "w", encoding="utf-8").write(
            "重要笔记：\n- KV 缓存命中率 85%\n- 23 个工具\n- 218 个测试\n")

    def judge(d, a):
        src = (read(d, "notes.txt") or "").replace("\r\n", "\n").strip()
        copy = (read(d, "notes_copy.txt") or "")
        ok = copy.replace("\r\n", "\n").strip() == src
        return ok, f"notes_copy.txt 与源文件一致={ok}，副本={copy[:80]!r}"

    return {
        "name": "ORCH-异步子任务+等待完成",
        "prompt": "用 dispatch_async 派一个异步子任务：把 notes.txt 的完整内容复制到 notes_copy.txt。用 check_tasks 等它完成后结束。",
        "setup": setup,
        "judge": judge,
    }


def t_task_board():
    def judge(d, a):
        p = fpath(d, os.path.join("sessions", "tasks.json"))
        data = None
        if os.path.exists(p):
            try:
                data = json.load(open(p, encoding="utf-8"))
            except Exception:
                data = None
        if data is None:
            return False, "sessions/tasks.json 不存在或非法"
        statuses = collect_status_values(data)
        ok = statuses.count("in_progress") >= 1 and statuses.count("completed") >= 1 \
            and len(statuses) >= 3
        return ok, f"任务状态={statuses}（需 ≥3 条，含 in_progress 和 completed）"

    return {
        "name": "ORCH-任务看板流转",
        "prompt": "创建 3 个任务：写报告、审代码、发邮件。然后把「写报告」标为 in_progress，「审代码」标为 completed。",
        "judge": judge,
    }


def t_background_run():
    def judge(d, a):
        ok = "42" in a
        return ok, f"回答含 42={ok}，回答={a[:150]!r}"

    return {
        "name": "ORCH-后台任务轮询",
        "prompt": "用后台任务运行命令 python -c \"print(7*6)\"，用 background_poll 等它跑完，告诉我它的输出。",
        "judge": judge,
    }


ALL = [t_parallel_summaries, t_async_copy, t_task_board, t_background_run]
