"""
my_pi.core.subagent_tasks —— 子任务生命周期管理（任务级编排）

补齐"异步派发 → 查状态"能力：
  dispatch_subagent  ：派一个，阻塞等结果
  dispatch_parallel  ：派 N 个，阻塞等全部
  dispatch_async     ：派一个，立即返回 task_id（后台线程跑），不阻塞  
  check_tasks        ：查某个/all 任务的状态与结果

三态：running / completed / error
"""

import threading
import uuid

from my_pi.core.subagents import run_subagent


class SubagentTaskStatus:
    RUNNING = "running"      # 运行中
    COMPLETED = "completed"  # 完成
    ERROR = "error"          # 出错


class SubagentTask:
    """一个子任务句柄。线程安全（worker 写、主线程读）。"""
    def __init__(self, task_id, description):
        self.id = task_id
        self.description = description
        self.status = SubagentTaskStatus.RUNNING
        self.result = None
        self.error = None
        self._lock = threading.Lock()   # 线程安全（worker写/主线程读）

    def set_result(self, result):
        with self._lock:
            self.result = result
            self.error = None
            self.status = SubagentTaskStatus.COMPLETED

    def set_error(self, error):
        with self._lock:
            self.error = error
            self.result = None
            self.status = SubagentTaskStatus.ERROR

    def snapshot(self):
        with self._lock:
            return {
                "id": self.id,
                "description": self.description,
                "status": self.status,
                "result": self.result,
                "error": self.error,
            }


class SubagentTaskManager:
    """管理所有子任务（异步创建 / 查询）。"""

    MAX_CONCURRENT = 4        # 同时运行的子任务上限（防模型一次派 100 个烧钱）
    KEEP_FINISHED = 20        # 已结束任务最多保留多少个（防 tasks 字典无限增长/结果占内存）

    def __init__(self, llm, subagent, tools=None):
        self.llm = llm
        self.subagent = subagent
        self.tools = tools
        self.tasks = {}                 # task_id → SubagentTask（按创建顺序）
        self._lock = threading.Lock()

    def _running_count(self):
        return sum(1 for t in self.tasks.values() if t.status == "running")

    def _prune_finished(self):
        """
        清理已结束任务堆积：只保留最近 KEEP_FINISHED 个已完成任务，更早的删掉
        （防 tasks 字典无限增长、结果占内存）。必须在持锁时调用。
        """
        finished = [tid for tid, t in self.tasks.items()
                    if t.status != SubagentTaskStatus.RUNNING]
        if len(finished) <= self.KEEP_FINISHED:
            return
        for tid in finished[:len(finished) - self.KEEP_FINISHED]:
            self.tasks.pop(tid, None)

    def create_task(self, description):
        """
        异步创建一个子任务，立即返回 task_id。
        同时运行的任务超过上限时拒绝（防烧钱）。
        """
        with self._lock:
            if self._running_count() >= self.MAX_CONCURRENT:
                raise RuntimeError(
                    f"同时运行的子任务已达上限 {self.MAX_CONCURRENT}，"
                    f"请先用 check_tasks 等待/收集已有任务的结果。")
            self._prune_finished()      # 顺手清理旧的已完成任务（防内存堆积）
            task_id = uuid.uuid4().hex[:8]
            task = SubagentTask(task_id, description)
            self.tasks[task_id] = task

        def _worker():  # 后台线程跑
            try:
                result = run_subagent(self.llm, self.subagent, description, tools=self.tools)  # 跑子代理（阻塞）
                task.set_result(result)
            except Exception as e:
                task.set_error(str(e))

        threading.Thread(target=_worker, daemon=True).start()  # 起线程，立即返回
        return task_id    # 不阻塞，马上给 id

    def get(self, task_id):
        with self._lock:
            return self.tasks.get(task_id)

    def list_all(self):
        with self._lock:
            return list(self.tasks.values())

    def format_status(self, task_id="all"):
        """格式化任务状态（供 check_tasks 工具返回）。"""
        if task_id == "all":
            tasks = self.list_all()
            if not tasks:
                return "（当前没有子任务）"
            lines = [f"共 {len(tasks)} 个任务："]
            for t in tasks:
                s = t.snapshot()
                lines.append(self._fmt_one(s))
            return "\n".join(lines)
        t = self.get(task_id)
        if t is None:
            return f"没有 id 为 {task_id} 的任务"
        return self._fmt_one(t.snapshot())

    @staticmethod
    def _fmt_one(s):
        head = f"[{s['id']}] {s['status']} — {s['description'][:40]}"
        if s["status"] == SubagentTaskStatus.COMPLETED:
            return head + f"\n  结果：{s['result']}"
        if s["status"] == SubagentTaskStatus.ERROR:
            return head + f"\n  错误：{s['error']}"
        return head + "\n  （运行中…）"
