"""
my_pi.core.subagents —— 子 Agent

子 agent = 一个独立的 Agent 实例，有自己独立的上下文。
主 agent 派它去完成子任务，它跑完返回结果。
目的：主 agent 可以把"独立的脏活"（分析一堆文件、做某个调查）外包给子 agent，子 agent 用完即弃——主 agent 的上下文不被污染。
"""

from dataclasses import dataclass


@dataclass
class Subagent:
    """子 agent 的配置。"""
    name: str
    description: str        # 给主 agent 看（决定什么时候派它）
    system_prompt: str      # 子 agent 的人设


def run_subagent(llm, subagent, task, tools=None, hooks=None):
    """
    运行一个子 agent：创建独立 Agent，跑任务，返回结果。

    关键：子 agent 的消息从空开始（不含主 agent 历史）—— 上下文隔离。
    防递归：subagent 的工具集里不含"派发子 agent"工具（由调用方保证）。
    子 agent 也要传 hooks（否则门禁被绕过，评审指出的漏洞）。
    """
    # 延迟导入，避免循环依赖（agent 模块可能会 import 这里）
    from my_pi.core.agent import Agent

    sub_agent = Agent(
        llm=llm,
        tools=tools,                     # 子 agent 可用工具（由调用方过滤掉 dispatch）
        system_prompt=subagent.system_prompt,
        memory_store=None,               # 子 agent 不共享记忆（隔离）
        session=None,                    # 子 agent 独立，不落盘
        hooks=hooks,                     # 与主 agent 共享门禁（防绕过）
    )

    # 跑子任务，返回最终文字
    result = sub_agent.prompt(task)
    return result or "（子任务无输出）"


def run_subagents_parallel(llm, subagent, tasks, tools=None, hooks=None, max_workers=4):
    """
    并行跑多个子任务（每个任务一个独立子 agent）。
    返回 [(task, result), ...]，顺序与输入 tasks 一致。
    单个失败不影响其他（失败的标记 [子任务失败]）。
    必须传 hooks，否则并行子 agent 会绕过权限门禁（与 run_subagent 一致）。
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    if not tasks:
        return []

    results = {}

    def _run_one(idx, task):
        try:
            return idx, run_subagent(llm, subagent, task, tools=tools, hooks=hooks)
        except Exception as e:
            return idx, f"[子任务失败] {e}"  # 单个失败不影响其他

    with ThreadPoolExecutor(max_workers=min(max_workers, len(tasks))) as pool:
        futures = [pool.submit(_run_one, i, t) for i, t in enumerate(tasks)]
        for fut in as_completed(futures):
            idx, res = fut.result()
            results[idx] = res

    return [(t, results[i]) for i, t in enumerate(tasks)]   # 按原顺序返回
