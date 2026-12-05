"""
my_pi.tools.background_tool —— 后台任务工具

让 agent 能把长命令放到后台跑（不阻塞对话），之后用 poll 查状态/输出。
"""

from my_pi.tools.base import Tool


class BackgroundRunTool(Tool):
    name = "background_run"
    description = (
        "把长命令放到后台执行（不阻塞对话），立即返回 job_id。"
        "适合：长时间运行的构建/训练/服务/批量处理。之后用 background_poll 查状态和输出。"
        "同时最多运行 8 个后台任务，超出会失败。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要后台执行的命令",
            },
            "timeout": {
                "type": "integer",
                "description": "最长运行秒数（超时自动终止），默认 600，范围 30-3600",
            },
        },
        "required": ["command"],
    }

    def __init__(self, runner):
        self.runner = runner            # BackgroundRunner

    def execute(self, command, timeout=600):
        timeout = min(max(30, int(timeout)), 3600)
        try:
            job_id = self.runner.run(command, timeout=timeout)
        except RuntimeError as e:
            raise ValueError(str(e))    # 并发超限 → ValueError（registry 转成错误结果给模型）
        return f"后台任务已启动，job_id={job_id}。用 background_poll 查询状态和输出。"


class BackgroundPollTool(Tool):
    name = "background_poll"
    safe = True                        # 只读查询
    description = (
        "查询后台任务的状态和输出。参数 job_id 来自 background_run 的返回，或 'all' 查询全部。"
        "running 表示还在跑；exited(N) 表示已结束（N 是退出码），会附带输出尾部。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "job_id": {
                "type": "string",
                "description": "job_id（background_run 返回的）或 'all' 查询全部（默认 all）",
            }
        },
        "required": [],
    }

    def __init__(self, runner):
        self.runner = runner

    def execute(self, job_id="all"):
        if job_id == "all":
            ids = self.runner.list_job_ids()      # 用后端公开方法，不直接碰 _lock/jobs
            if not ids:
                return "（没有后台任务）"
            lines = []
            for jid in ids:
                status, output = self.runner.poll(jid)
                tail = output[-200:] if output else "（无输出）"
                lines.append(f"[{jid}] {status}\n  输出尾部: {tail}")
            return "\n".join(lines)
        status, output = self.runner.poll(job_id)
        if status is None:
            return f"没有 job_id={job_id} 的任务"
        tail = output[-1000:] if output else "（无输出）"
        return f"[{job_id}] {status}\n输出尾部:\n{tail}"
