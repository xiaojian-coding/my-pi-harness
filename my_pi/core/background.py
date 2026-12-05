"""
my_pi.core.background —— 后台任务

后台任务系统——让"长命令"在后台跑，不阻塞主对话，之后可以查状态/输出/杀掉。
先在后台起进程拿 job_id，主循环继续干别的；需要时 poll 查状态/输出。

设计：
  - BackgroundRunner 管理多个后台作业（job_id → 进程 + 输出缓冲）
  - 后台进程的输出重定向到临时文件，poll 时读文件
  - kill 时清理进程树（Windows/Linux 都处理）
"""

import os
import subprocess
import tempfile
import time
import uuid
import threading


class BackgroundJob:
    """一个后台作业。"""
    def __init__(self, job_id, proc, output_path, command):
        self.job_id = job_id
        self.proc = proc
        self.output_path = output_path  # 输出重定向到的临时文件
        self.command = command
        self.started_at = time.time()

    @property
    def running(self):
        return self.proc.poll() is None  # 还在跑吗（poll 返回 None = 在跑）

    def read_output(self, tail_kb=8):
        """
        读输出。只读文件末尾 tail_kb KB（避免大日志每次全读拖慢内存/速度；
        后台任务的日志"最新部分"通常最重要）。
        """
        try:
            size = os.path.getsize(self.output_path)
            with open(self.output_path, "r", encoding="utf-8", errors="replace") as f:
                if size > tail_kb * 1024:
                    f.seek(size - tail_kb * 1024)    # 跳到末尾前 tail_kb KB
                return f.read()
        except OSError:
            return ""

    def status(self):
        if self.running:
            return "running"
        return f"exited({self.proc.returncode})"


class BackgroundRunner:
    """后台任务管理器。"""

    MAX_RUNNING = 8       # 同时运行的后台任务上限（防模型一次起太多进程/临时文件）

    def __init__(self, workdir):
        self.workdir = os.path.abspath(workdir)
        self.jobs = {}                # job_id → BackgroundJob
        self._lock = threading.Lock()

    def _running_count(self):
        with self._lock:
            return sum(1 for j in self.jobs.values() if j.running)

    def list_job_ids(self):
        """列出所有 job_id（工具层用，不直接访问内部 jobs/_lock）。"""
        with self._lock:
            return list(self.jobs.keys())

    def run(self, command, timeout=None):
        """
        在后台起一个命令，立即返回 job_id。
        输出重定向到临时文件，poll 时读取。
        timeout：最长运行秒数，超时自动终止（None = 不限时）。
        """
        # ⭐ 顺手清理已结束作业的输出文件，防止临时文件长期堆积
        self._prune_finished()
        # ⭐ 并发上限：同时运行的后台任务过多时拒绝（防一次起太多进程/文件）
        if self._running_count() >= self.MAX_RUNNING:
            raise RuntimeError(
                f"同时运行的后台任务已达上限 {self.MAX_RUNNING}，请先等待/结束一些任务再派。")

        job_id = uuid.uuid4().hex[:8]
        fd, out_path = tempfile.mkstemp(prefix=f"bg_{job_id}_", suffix=".log")
        os.close(fd)
        out_f = open(out_path, "w", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                command,
                shell=True,
                cwd=self.workdir,
                stdout=out_f,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except Exception as e:
            out_f.close()
            raise RuntimeError(f"后台启动失败：{e}")

        job = BackgroundJob(job_id, proc, out_path, command)
        with self._lock:
            self.jobs[job_id] = job

        # 超时自动终止（后台线程定时杀树，不阻塞主循环）
        if timeout:
            def _timeout_killer():
                deadline = time.time() + timeout
                while time.time() < deadline:
                    if proc.poll() is not None:
                        break
                    time.sleep(1)
                if proc.poll() is None:
                    self._kill_tree(proc)
            threading.Thread(target=_timeout_killer, daemon=True).start()

        return job_id

    def poll(self, job_id):
        """查状态 + 输出。返回 (status, output) 或 (None, None) 若不存在。"""
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            return None, None
        return job.status(), job.read_output()

    def kill(self, job_id):
        """杀进程（含子进程树）。"""
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            return False
        self._kill_tree(job.proc)
        return True

    def cleanup(self):
        """清理所有已结束作业的临时输出文件。"""
        with self._lock:
            jobs = list(self.jobs.values())
        for job in jobs:
            if not job.running:
                try:
                    os.remove(job.output_path)
                except OSError:
                    pass

    def _prune_finished(self):
        """
        清理已结束作业的临时文件（run 时顺手调用，防临时文件堆积）。
        只删输出文件、保留 job 记录（之后仍能 poll 到状态，只是输出为空）。
        """
        with self._lock:
            finished = [j for j in self.jobs.values() if not j.running]
        for job in finished:
            try:
                if os.path.exists(job.output_path):
                    os.remove(job.output_path)
            except OSError:
                pass

    @staticmethod
    def _kill_tree(proc):
        """杀掉进程及其子进程。"""
        try:
            if os.name == "nt":
                # Windows：taskkill /F /T 杀整个进程树
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                               capture_output=True)
            else:
                proc.terminate()
        except Exception:
            pass
