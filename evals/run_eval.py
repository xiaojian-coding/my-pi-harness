"""
evals/run_eval.py —— 评测运行器

方法论（对标 Terminal-Bench）：
  1. 每题一个独立临时工作区（互不污染）
  2. 每题新建全新 agent（独立会话，无历史干扰；多轮题在同一会话内顺序发）
  3. 判终态：跑 judge 检查工作区最终状态（文件/命令输出/精确数字），不听回答
  4. 输出通过率 + 分类明细 + markdown/json 报告

用法：
  python evals/run_eval.py                # 跑全部 36 题（耗时较长，约 20-40 分钟）
  python evals/run_eval.py --list         # 列出任务
  python evals/run_eval.py --only 修 bug  # 按名字过滤
  python evals/run_eval.py --cat L1,L2    # 按类别跑
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from evals.tasks import ALL_TASKS, CATEGORIES  # noqa: E402


def build_eval_agent(ws):
    """在评测工作区 ws 上组装全新 agent（镜像 cli.build_tools_and_hooks，但根目录=ws）。"""
    from my_pi.tools import register_builtin_tools
    from my_pi.tools.registry import ToolRegistry
    from my_pi.tools.coding import register_coding_tools
    from my_pi.codemode import register_codemode
    from my_pi.core.task_store import TaskStore
    from my_pi.tools.task_tool import CreateTaskTool, UpdateTaskTool, ListTasksTool, DeleteTaskTool
    from my_pi.core.background import BackgroundRunner
    from my_pi.tools.background_tool import BackgroundRunTool, BackgroundPollTool
    from my_pi.core.memory import MemoryStore
    from my_pi.tools.memory_tool import AddMemoryTool, RemoveMemoryTool, ListMemoryTool, ClearMemoryTool
    from my_pi.tools.subagent_tool import DispatchSubagentTool, DispatchParallelTool
    from my_pi.core.subagents import Subagent
    from my_pi.core.subagent_tasks import SubagentTaskManager
    from my_pi.tools.async_task_tool import DispatchAsyncTool, CheckTasksTool
    from my_pi.core.agent import Agent
    from my_pi.llm import LLM, Config
    from my_pi.cli import load_api_key, resolve_provider

    provider = resolve_provider()
    registry = register_builtin_tools(ToolRegistry())
    count, gate = register_coding_tools(registry, workspace_root=ws)
    register_codemode(registry, workspace_root=ws)

    llm = LLM(Config(api_key=load_api_key(provider), provider=provider))

    # 子代理（单/并行）：共享同一 registry 实例 → 天然工作在同一评测工作区
    sub_tools = ToolRegistry()
    for name in registry.names():
        if name.startswith("dispatch") or name.startswith("mcp__"):
            continue
        sub_tools.register(registry.get(name))
    sub_cfg = Subagent(
        name="general",
        description="通用子代理，能读文件/搜索/执行命令完成独立子任务",
        system_prompt="你是一个专注完成指定子任务的助手。用工具把任务做完，最后给简洁总结。",
    )
    registry.register(DispatchSubagentTool(llm, sub_cfg, sub_tools, hooks=gate))
    registry.register(DispatchParallelTool(llm, sub_cfg, sub_tools, hooks=gate))

    tm = SubagentTaskManager(llm, sub_cfg, sub_tools)
    registry.register(DispatchAsyncTool(tm))
    registry.register(CheckTasksTool(tm))

    os.makedirs(os.path.join(ws, "sessions"), exist_ok=True)
    store = TaskStore(os.path.join(ws, "sessions", "tasks.json"))
    registry.register(CreateTaskTool(store))
    registry.register(UpdateTaskTool(store))
    registry.register(ListTasksTool(store))
    registry.register(DeleteTaskTool(store))

    bg = BackgroundRunner(workdir=ws)
    registry.register(BackgroundRunTool(bg))
    registry.register(BackgroundPollTool(bg))

    mem = MemoryStore(os.path.join(ws, "memory"))
    registry.register(AddMemoryTool(mem))
    registry.register(RemoveMemoryTool(mem))
    registry.register(ListMemoryTool(mem))
    registry.register(ClearMemoryTool(mem))

    return Agent(llm, tools=registry, hooks=gate, memory_store=mem)


def run_one(task, keep_ws=False):
    """跑一题：临时工作区 → setup → 多轮 prompt → judge。返回结果 dict。"""
    name = task["name"]
    cat = name.split("-")[0]
    prompts = task.get("prompts") or [task["prompt"]]
    t0 = time.time()
    ws = tempfile.mkdtemp(prefix="eval_")
    result = {"task": name, "category": cat, "status": "ERROR",
              "reason": "", "seconds": 0, "workspace": ws if keep_ws else ""}
    try:
        if task.get("setup"):
            task["setup"](ws)
        agent = build_eval_agent(ws)
        answers = []
        for i, p in enumerate(prompts):
            answers.append(agent.prompt(p) or "")
        ok, reason = task["judge"](ws, answers[-1])   # 判最后一轮的回答（多轮题的终态在工作区里）
        result["status"] = "PASS" if ok else "FAIL"
        result["reason"] = reason
        if ok and keep_ws:
            result["workspace"] = ws
    except Exception as e:
        result["status"] = "ERROR"
        result["reason"] = f"{type(e).__name__}: {e}"
    finally:
        result["seconds"] = round(time.time() - t0, 1)
        if not (keep_ws and result["status"] == "PASS"):
            shutil.rmtree(ws, ignore_errors=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="列出全部任务")
    ap.add_argument("--only", default="", help="按名字包含过滤")
    ap.add_argument("--cat", default="", help="按类别过滤（逗号分隔：L1,L2,SEC...）")
    ap.add_argument("--keep-ws", action="store_true", help="保留通过题的工作区（调试用）")
    args = ap.parse_args()

    tasks = ALL_TASKS
    if args.cat:
        cats = {c.strip().upper() for c in args.cat.split(",")}
        tasks = [t for t in tasks if t["name"].split("-")[0] in cats]
    if args.only:
        tasks = [t for t in tasks if args.only in t["name"]]
    if args.list:
        for i, t in enumerate(tasks, 1):
            cat = t["name"].split("-")[0]
            turns = len(t.get("prompts") or [t.get("prompt")])
            print(f"{i:>2}. [{cat}] {t['name']}  ({turns} 轮)")
        print(f"共 {len(tasks)} 题")
        return

    print(f"=== 评测开始：{len(tasks)} 题（每题独立工作区+全新会话）===", flush=True)
    results = []
    for i, task in enumerate(tasks, 1):
        cat = task["name"].split("-")[0]
        print(f"\n[{i}/{len(tasks)}] ({CATEGORIES.get(cat, cat)}) {task['name']}", flush=True)
        r = run_one(task, keep_ws=args.keep_ws)
        mark = {"PASS": "✅", "FAIL": "❌", "ERROR": "💥"}[r["status"]]
        print(f"    {mark} {r['status']}  {r['seconds']}s  {r['reason'][:160]}", flush=True)
        results.append(r)

    # 汇总
    n_pass = sum(1 for r in results if r["status"] == "PASS")
    by_cat = {}
    for r in results:
        c = r["category"]
        by_cat.setdefault(c, [0, 0])
        by_cat[c][1] += 1
        by_cat[c][0] += 1 if r["status"] == "PASS" else 0

    print(f"\n{'=' * 56}\n总通过率：{n_pass}/{len(results)}（{n_pass / len(results) * 100:.1f}%）")
    for c, (p, n) in sorted(by_cat.items()):
        print(f"  [{c}] {CATEGORIES.get(c, c)}: {p}/{n}")
    failed = [r for r in results if r["status"] != "PASS"]
    if failed:
        print("\n未通过明细：")
        for r in failed:
            print(f"  ❌ {r['task']}: {r['reason'][:200]}")

    # 报告落盘
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(os.path.join(out_dir, f"report_{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump({"total": len(results), "pass": n_pass, "results": results,
                   "date": stamp}, f, ensure_ascii=False, indent=2)
    print(f"\n报告已写入 evals/results/report_{stamp}.json")


if __name__ == "__main__":
    main()
