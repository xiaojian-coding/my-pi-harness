"""
my_pi.tools.async_task_tool —— 异步子任务工具

dispatch_async: 派任务,立即返回
check_tasks: 查进度
"""

from my_pi.tools.base import Tool


class DispatchAsyncTool(Tool):
    name = "dispatch_async"
    description = (
        "异步派发一个子任务给子代理：立即返回 task_id，不阻塞。"
        "适合耗时较长的独立任务——派出去后你可以继续做别的事，之后用 check_tasks 查进度和结果。"
        "同时最多运行 4 个子任务，超出会失败。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "交给子代理的完整任务描述：清楚说明要做什么、目标是什么、期望输出什么，子代理看不到当前对话，只靠这段描述。",
            }
        },
        "required": ["task"],
    }

    def __init__(self, task_manager):
        self.task_manager = task_manager

    def execute(self, task):
        try:
            task_id = self.task_manager.create_task(task)
        except RuntimeError as e:
            raise ValueError(str(e))       # registry 兜底转错误结果给模型
        return (f"已异步派发子任务，task_id={task_id}。"
                f"你可以继续做别的事，之后用 check_tasks（task_id='all' 或 '{task_id}'）查进度。")


class CheckTasksTool(Tool):
    name = "check_tasks"
    safe = True        # 只读查询
    description = (
        "查询子任务的状态和结果。参数 task_id：具体任务 id，或 'all' 查全部（默认）。"
        "返回每个任务的 running/completed/error 状态；completed 附带结果，error 附带错误信息。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task_id": {
                "type": "string",
                "description": "任务 id（dispatch_async 返回的），或 'all' 查询全部（默认 all）",
            }
        },
        "required": [],
    }

    def __init__(self, task_manager):
        self.task_manager = task_manager

    def execute(self, task_id="all"):
        return self.task_manager.format_status(task_id)
