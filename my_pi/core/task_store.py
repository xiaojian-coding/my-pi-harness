"""
my_pi.core.task_store —— 任务存储

管理 TODO 清单：建任务、改状态、看板渲染、持久化。
这个更接近"人类用的 TODO list"——不是"运行中机制"，而是"任务清单管理"，存在文件里、跨会话保留。
"""

import json
import os


class TaskItem:
    """一个任务。"""

    def __init__(self, task_id, subject, description="", status="pending"):
        self.id = task_id
        self.subject = subject
        self.description = description
        self.status = status            # pending / in_progress / completed

    def to_dict(self):
        return {
            "id": self.id,
            "subject": self.subject,
            "description": self.description,
            "status": self.status,
        }


class TaskStore:
    """任务存储。"""

    def __init__(self, file_path):
        self.file_path = file_path
        self.tasks = []                 # TaskItem 列表
        self._next_id = 1
        self._load()

    def _load(self):
        """从文件加载任务。"""
        if not os.path.exists(self.file_path):
            return
        with open(self.file_path, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)  # 读 JSON 数组
            except json.JSONDecodeError:
                return
        for d in data:
            self.tasks.append(TaskItem(d["id"], d["subject"], d.get("description", ""), d.get("status", "pending")))
        # 计算下一个 id
        if self.tasks:
            self._next_id = max(int(t.id) for t in self.tasks) + 1

    def _save(self):
        """存盘（原子写：先写临时文件再替换，防写一半崩了损坏 tasks.json）。"""
        os.makedirs(os.path.dirname(self.file_path) or ".", exist_ok=True)  # 确保目录存在
        tmp = self.file_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump([t.to_dict() for t in self.tasks], f, ensure_ascii=False, indent=2)  # 格式化存
        os.replace(tmp, self.file_path)    # 原子替换

    def create(self, subject, description=""):
        """新建一个任务。"""
        task = TaskItem(str(self._next_id), subject, description)
        self._next_id += 1
        self.tasks.append(task)
        self._save()   # 立即存盘
        return f"已创建任务 #{task.id}：{subject}"

    def update(self, task_id, status):
        """更新任务状态。"""
        if status not in ("pending", "in_progress", "completed"):    # 状态白名单校验
            return f"无效状态：{status}（只能 pending/in_progress/completed）"
        task = next((t for t in self.tasks if t.id == str(task_id)), None)
        if task is None:
            return f"没有 ID 为 {task_id} 的任务"
        task.status = status
        self._save()
        return f"任务 #{task.id} 状态已改为 {status}"

    def get(self, task_id):
        return next((t for t in self.tasks if t.id == str(task_id)), None)

    def delete(self, task_id):
        """删除任务（建错了/不要了可以用）。"""
        before = len(self.tasks)
        self.tasks = [t for t in self.tasks if t.id != str(task_id)]
        if len(self.tasks) == before:
            return f"没有 ID 为 {task_id} 的任务"
        self._save()
        return f"已删除任务 #{task_id}"

    def render_board(self):
        """渲染看板（人看的清单）。"""
        if not self.tasks:
            return "（当前没有任务）"
        symbols = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}
        lines = ["## 任务清单"]
        for t in self.tasks:
            sym = symbols.get(t.status, "[?]")
            lines.append(f"{sym} #{t.id} {t.subject}")
        return "\n".join(lines)
