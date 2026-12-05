"""
my_pi.tools.task_tool —— 任务管理工具

模型用这些工具管理 TODO：创建、更新状态、查看、删除。
"""

from my_pi.tools.base import Tool


class CreateTaskTool(Tool):
    name = "create_task"
    description = (
        "创建一个新任务（待办）。当需要把复杂任务拆成多步骤时，用它建立待办清单。"
        "创建后返回 task_id，后续用 update_task 改状态、delete_task 删除时要用它。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "subject": {"type": "string", "description": "任务标题（一句话）"},
            "description": {"type": "string", "description": "任务详细描述：这一步具体要做什么（可选）"},
        },
        "required": ["subject"],
    }

    def __init__(self, task_store):
        self.task_store = task_store

    def execute(self, subject, description=""):
        return self.task_store.create(subject, description)


class UpdateTaskTool(Tool):
    name = "update_task"
    description = (
        "更新任务的状态。开始做某任务时设为 in_progress，做完设为 completed。"
        "task_id 来自 create_task 或 list_tasks。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "task_id": {"type": "string", "description": "任务 ID"},
            "status": {
                "type": "string",
                "enum": ["pending", "in_progress", "completed"],   # 强制合法值
                "description": "新状态：pending（待办）/ in_progress（进行中）/ completed（已完成）",
            },
        },
        "required": ["task_id", "status"],
    }

    def __init__(self, task_store):
        self.task_store = task_store

    def execute(self, task_id, status):
        return self.task_store.update(task_id, status)


class ListTasksTool(Tool):
    safe = True
    name = "list_tasks"
    description = "查看当前所有任务和状态（[ ] 待办 / [>] 进行中 / [x] 已完成）。"
    parameters = {"type": "object", "properties": {}, "required": []}

    def __init__(self, task_store):
        self.task_store = task_store

    def execute(self):
        return self.task_store.render_board()


class DeleteTaskTool(Tool):
    name = "delete_task"
    description = "删除一个任务（建错了或不再需要时用）。task_id 来自 create_task 或 list_tasks。"
    parameters = {
        "type": "object",
        "properties": {
            "task_id": {"type": "string", "description": "要删除的任务 ID"},
        },
        "required": ["task_id"],
    }

    def __init__(self, task_store):
        self.task_store = task_store

    def execute(self, task_id):
        return self.task_store.delete(task_id)
