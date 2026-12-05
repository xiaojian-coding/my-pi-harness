"""
my_pi.tools.subagent_tool —— 派发子 agent 的工具

主 agent 用这个工具，把一个子任务交给子 agent 独立完成。
"""

from my_pi.tools.base import Tool
from my_pi.core.subagents import run_subagent


class DispatchSubagentTool(Tool):
    name = "dispatch_subagent"
    description = (
        "把一个子任务交给一个独立的子 agent 去完成。子 agent 会独立工作并返回总结。"
        "适合处理复杂的、可以独立完成的子任务（比如分析大量文件）。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "交给子 agent 的完整子任务描述：说清要做什么、目标、期望输出什么。子 agent 看不到当前对话，只靠这段描述独立工作。",
            }
        },
        "required": ["task"],
    }

    def __init__(self, llm, subagent, sub_tools, hooks=None):
        self.llm = llm
        self.subagent = subagent
        self.sub_tools = sub_tools      # 子 agent 能用的工具（不含 dispatch，防递归）
        self.hooks = hooks              # 与主 agent 共享门禁（防绕过）

    def execute(self, task):
        # 跑子 agent，返回结果
        result = run_subagent(self.llm, self.subagent, task, tools=self.sub_tools, hooks=self.hooks)
        return f"[子 agent 完成] {result}"


class DispatchParallelTool(Tool):
    name = "dispatch_parallel"
    description = (
        "并行派发多个子任务给多个独立子 agent，同时执行并汇总结果。"
        "适合相互独立、可并行完成的任务（比如同时分析多个文件）。"
        "有写操作冲突的场景请改用串行。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "子任务描述列表（每个子任务独立完成）。每项都要写清楚做什么、期望输出什么——子 agent 看不到对话，只靠描述工作。最多 8 个。",
            }
        },
        "required": ["tasks"],
    }

    def __init__(self, llm, subagent, sub_tools, hooks=None):
        self.llm = llm
        self.subagent = subagent
        self.sub_tools = sub_tools      # 不含 dispatch 系列，防递归
        self.hooks = hooks              # 与主 agent 共享门禁

    def execute(self, tasks):
        from my_pi.core.subagents import run_subagents_parallel
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("tasks 必须是非空列表")
        # 并发上限（防模型一次派 100 个烧钱）
        if len(tasks) > 8:
            raise ValueError(f"一次最多并行 8 个子任务（收到 {len(tasks)} 个）。请分批派发。")
        results = run_subagents_parallel(self.llm, self.subagent, tasks,
                                         tools=self.sub_tools, hooks=self.hooks,
                                         max_workers=min(len(tasks), 8))
        blocks = []
        for i, (task, result) in enumerate(results, 1):
            blocks.append(f"### 子任务{i}：{task}\n{result}")
        return f"[并行完成 {len(results)} 个子任务]\n\n" + "\n\n".join(blocks)
