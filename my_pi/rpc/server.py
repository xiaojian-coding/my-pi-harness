"""
my_pi.rpc.server —— RPC 服务端（双进程架构的 Python 侧）

整个双进程架构的核心服务端——把 Agent 包装成"stdio 上的 JSON 服务"。TUI 就是连它。

为什么双线程：
   prompt 会跑很久（模型+工具），不能占住读线程（否则 steer/cancel 请求收不到）。
   所以主线程只管"收+分发"，耗时任务交给工作线程。
"""

import json
import sys
import time
import threading
import queue as queue_mod

from my_pi.rpc.protocol import (
    event_to_dict, response_line,
    METHOD_PROMPT, METHOD_STEER, METHOD_FOLLOW_UP,
    METHOD_RESET, METHOD_GET_MESSAGES, METHOD_GET_STATE,
    METHOD_LIST_MODELS, METHOD_SET_MODEL,
    METHOD_LIST_SESSIONS, METHOD_LOAD_SESSION,
    METHOD_GET_SETTINGS,
    METHOD_GET_THINKING, METHOD_SET_THINKING,
    METHOD_COMPACT, METHOD_SET_NAME, METHOD_GET_STATUS,
    METHOD_CANCEL,
    METHOD_GET_TRACE,
    METHOD_TREE, METHOD_FORK, METHOD_SHUTDOWN,
)


class RpcServer:
    """RPC 服务端：把 Agent 包装成"stdio 上的 JSON 服务"。"""

    def __init__(self, agent, writer=None):
        self.agent = agent
        # 输出目标可注入（默认 stdout；测试时传假 writer 收集输出）
        self.writer = writer if writer is not None else sys.stdout
        self._write_lock = threading.Lock()       # 保护 stdout（两线程共用）
        self._prompt_queue = queue_mod.Queue()    # prompt 请求队列（主线程放，工作线程取）
        self._stop = threading.Event()            # 停止旗（set 之后所有线程退）
        self._busy = False                        # 工作线程是否正在跑任务

    # ============================================================
    # 输出（加锁 + flush）
    # ============================================================
    def _write_line(self, obj):
        """把一个 dict 写成一行 JSON（线程安全，立刻刷出）。"""
        line = json.dumps(obj, ensure_ascii=False)
        with self._write_lock:   #  加锁（主线程+工作线程都写 stdout，不加锁会交错）
            self.writer.write(line + "\n")
            self.writer.flush()  #  必须 flush（不刷前端收不到）

    # ============================================================
    # 请求分发（独立成方法：不用接真 stdin 就能测试）
    # ============================================================
    def handle_line(self, line):
        """处理一行请求文本。"""
        try:
            req = json.loads(line)
        except json.JSONDecodeError as e:
            self._write_line({"type": "error", "message": f"不是合法 JSON: {e}"})
            return

        rid = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        handlers = {
            METHOD_PROMPT: self._h_prompt,
            METHOD_STEER: self._h_steer,
            METHOD_FOLLOW_UP: self._h_followup,
            METHOD_RESET: self._h_reset,
            METHOD_GET_MESSAGES: self._h_get_messages,
            METHOD_GET_STATE: self._h_get_state,
            METHOD_LIST_MODELS: self._h_list_models,
            METHOD_SET_MODEL: self._h_set_model,
            METHOD_LIST_SESSIONS: self._h_list_sessions,
            METHOD_LOAD_SESSION: self._h_load_session,
            METHOD_GET_SETTINGS: self._h_get_settings,
            METHOD_GET_THINKING: self._h_get_thinking,
            METHOD_SET_THINKING: self._h_set_thinking,
            METHOD_COMPACT: self._h_compact,
            METHOD_SET_NAME: self._h_set_name,
            METHOD_GET_STATUS: self._h_get_status,
            METHOD_CANCEL: self._h_cancel,
            METHOD_GET_TRACE: self._h_get_trace,
            METHOD_TREE: self._h_tree,
            METHOD_FORK: self._h_fork,
            METHOD_SHUTDOWN: self._h_shutdown,
        }
        handler = handlers.get(method)
        if handler is None:
            self._write_line(response_line(rid, ok=False,
                error=f"未知方法: {method}，可用：{list(handlers)}"))
            return

        #  控制面/运行面互斥——worker 正在跑任务时，
        #   会改 agent 状态的方法（load_session/fork/compact/reset）必须拒绝，
        #   否则会和正在遍历 messages 的运行线程互相踩踏（状态串/丢历史）。
        if self._busy and method in getattr(self, "MUTEX_METHODS", ()):
            self._write_line(response_line(rid, ok=False,
                error=f"任务运行中，{method} 需等当前任务结束（run_end）后再试"))
            return

        handler(rid, params)

    # 会修改 agent 状态、与运行互斥的方法
    MUTEX_METHODS = (
        "load_session", "fork", "compact", "reset", "set_name",
    )

    # ============================================================
    # 各方法的处理器
    # ============================================================
    def _h_prompt(self, rid, params):
        """prompt：先立刻回 ack，再把任务交给工作线程（不能占住读线程）。"""
        text = params.get("text", "")
        if not text:
            self._write_line(response_line(rid, ok=False, error="text 不能为空"))
            return
        self._write_line(response_line(rid, ok=True, result={"started": True}))
        self._prompt_queue.put(text)

    def _h_steer(self, rid, params):
        """steer：直接调 agent 的队列方法（往队列 append，线程安全）。"""
        self.agent.steer(params.get("content", ""))
        self._write_line(response_line(rid, ok=True, result={"steered": True}))

    def _h_followup(self, rid, params):
        self.agent.follow_up(params.get("content", ""))
        self._write_line(response_line(rid, ok=True, result={"follow_up": True}))

    def _h_reset(self, rid, params):
        self.agent.reset()
        self._write_line(response_line(rid, ok=True, result={"reset": True}))

    def _h_get_messages(self, rid, params):
        # messages 里都是 dict（模块2修过 dataclass 序列化坑），可以直接 json
        self._write_line(response_line(rid, ok=True,
                                       result={"messages": self.agent.messages}))

    def _h_get_state(self, rid, params):
        model = ""
        if hasattr(self.agent.llm, "config"):
            model = self.agent.llm.config.model
        tools = self.agent.tools.names() if self.agent.tools else []
        self._write_line(response_line(rid, ok=True, result={
            "model": model,
            "tools": tools,
            "message_count": len(self.agent.messages),
        }))

    def _h_shutdown(self, rid, params):
        self._write_line(response_line(rid, ok=True, result={"bye": True}))
        self._stop.set()                      # 举停止旗：主循环和工作线程都会退

    def _h_list_models(self, rid, params):
        """list_models：列出所有 provider 的可用模型（/model 跨家选择器）。"""
        models = self.agent.llm.list_all_models()
        self._write_line(response_line(rid, ok=True, result={"models": models}))

    def _h_set_model(self, rid, params):
        """set_model：切换模型（支持 "provider:model" 跨家切换）。"""
        model_id = params.get("model_id")
        if not model_id:
            self._write_line(response_line(rid, ok=False, error="缺少 model_id"))
            return
        try:
            final = self.agent.llm.set_model(model_id)
        except Exception as e:
            self._write_line(response_line(rid, ok=False, error=str(e)))
            return
        # 返回切换后的最终 provider/model（跨家时和请求的 model_id 不同——key 缺失等会抛错走上面）
        self._write_line(response_line(rid, ok=True, result=final))

    def _h_list_sessions(self, rid, params):
        """list_sessions：列出 sessions/ 目录下的历史会话。"""
        import os
        from my_pi.session.manager import list_sessions
        from my_pi.paths import project_root
        root = project_root()
        sessions_dir = os.path.join(root, "sessions")
        self._write_line(response_line(rid, ok=True, result={
            "sessions": list_sessions(sessions_dir)
        }))

    def _h_load_session(self, rid, params):
        """
        load_session：切换到一个历史会话文件。
        关键：换 agent.session + agent.messages，历史必须重建（和 fork 同理）。
        """
        import os
        from my_pi.session.session import Session
        path = params.get("path")
        if not path or not os.path.isfile(path):
            self._write_line(response_line(rid, ok=False, error=f"会话文件不存在：{path}"))
            return
        try:
            new_session = Session.load(path)
        except Exception as e:
            self._write_line(response_line(rid, ok=False, error=f"加载失败：{e}"))
            return
        # 切换 agent 的会话（重新绑定，指向新列表）
        self.agent.session = new_session
        self.agent.messages = new_session.messages
        self.agent.compactor.reset()         # 会话切换 → 摘要边界作废
        self._write_line(response_line(rid, ok=True, result={
            "loaded": path,
            "messages": new_session.messages,
        }))

    def _h_get_settings(self, rid, params):
        """get_settings：返回完整设置/状态（供 /settings 面板）。"""
        llm = self.agent.llm
        cfg = llm.config
        session = self.agent.session
        self._write_line(response_line(rid, ok=True, result={
            "provider": cfg.provider,
            "model": cfg.model,
            "base_url": cfg.base_url,
            "tools": self.agent.tools.names() if self.agent.tools else [],
            "message_count": len(self.agent.messages),
            "session_entries": len(session.entries) if session is not None else 0,
            "has_memory": self.agent.memory_store is not None,
            "has_skills": bool(self.agent.skill_manager and self.agent.skill_manager.names()),
        }))

    def _h_get_thinking(self, rid, params):
        cfg = self.agent.llm.config
        self._write_line(response_line(rid, ok=True, result={
            "thinking": bool(getattr(cfg, "thinking", False)),
            "effort": getattr(cfg, "reasoning_effort", "high"),
        }))

    def _h_set_thinking(self, rid, params):
        """set_thinking：开关思考模式 / 设档位。"""
        cfg = self.agent.llm.config
        if "thinking" in params:
            cfg.thinking = bool(params["thinking"])
        if "effort" in params:
            effort = params["effort"]
            if effort not in ("low", "high", "max"):
                self._write_line(response_line(rid, ok=False,
                    error=f"无效档位：{effort}（只能 low/high/max）"))
                return
            cfg.reasoning_effort = effort
        self._write_line(response_line(rid, ok=True, result={
            "thinking": cfg.thinking, "effort": cfg.reasoning_effort
        }))

    def _h_cancel(self, rid, params):
        """cancel：取消当前正在运行的对话（安全点退出，历史保持完整）。"""
        had = self.agent.cancel()
        self._write_line(response_line(rid, ok=True, result={"cancelled": had}))

    def _h_get_trace(self, rid, params):
        """get_trace：取事件追踪（已脱敏）。支持 export 到文件。"""
        tracer = getattr(self.agent, "tracer", None)
        if tracer is None:
            self._write_line(response_line(rid, ok=True, result={"events": []}))
            return
        # 可选：导出到文件
        export_path = params.get("export")
        if export_path:
            try:
                tracer.export(export_path)
                self._write_line(response_line(rid, ok=True, result={
                    "exported": export_path, "count": len(tracer.snapshot())}))
                return
            except Exception as e:
                self._write_line(response_line(rid, ok=False, error=f"导出失败：{e}"))
                return
        events = tracer.snapshot()
        self._write_line(response_line(rid, ok=True, result={
            "count": len(events), "events": events[-50:]}))   # 只返回最近 50 条

    def _h_compact(self, rid, params):
        """
        compact：手动强制压缩当前对话。
        压缩会重建消息列表，agent.messages 必须重新绑定（和 fork/load_session 同理）。
        """
        before = len(self.agent.messages)
        compacted = self.agent.compactor.force_compact(self.agent.messages)
        if compacted is self.agent.messages:
            self._write_line(response_line(rid, ok=True, result={
                "compacted": False, "before": before, "after": before,
                "message": "消息太少或无法压缩，未执行"
            }))
            return
        # 替换消息 + 重绑（session 是共享列表，直接换内容）
        self.agent.messages = compacted
        if self.agent.session is not None:
            # 压缩后整树重建（同步 entries/leaf_id/store，防重启断链丢历史）
            self.agent.session.rebuild_after_compaction(self.agent.messages)
        self._write_line(response_line(rid, ok=True, result={
            "compacted": True, "before": before, "after": len(compacted),
        }))

    def _h_set_name(self, rid, params):
        """set_name：给当前会话命名。"""
        import os
        from my_pi.session.manager import set_session_name
        name = params.get("name", "").strip()
        if not name:
            self._write_line(response_line(rid, ok=False, error="名字不能为空"))
            return
        session = self.agent.session
        if session is None or not getattr(session.store, "path", None):
            self._write_line(response_line(rid, ok=False, error="当前没有绑定会话文件"))
            return
        set_session_name(session.store.path, name)
        self._write_line(response_line(rid, ok=True, result={"name": name}))

    def _h_get_status(self, rid, params):
        """get_status：详细状态（供 /status 面板，含真实 token/缓存）。"""
        llm = self.agent.llm
        cfg = llm.config
        session = self.agent.session
        tu = getattr(self.agent, "total_usage", {})
        comp = self.agent.compactor
        # 真实上下文 token（优先 API 值，否则估算）
        approx_chars = sum(len(str(m.get("content", ""))) for m in self.agent.messages)
        real_tokens = comp.last_prompt_tokens
        if real_tokens is None:
            real_tokens = approx_chars // 4
        # 缓存命中率
        hit = tu.get("cache_hit_tokens", 0)
        miss = tu.get("cache_miss_tokens", 0)
        hit_rate = (hit / (hit + miss) * 100) if (hit + miss) > 0 else 0.0
        # 每轮平均消耗（"还能撑几轮"预估）
        samples = getattr(self.agent, "_turn_usage_samples", [])
        avg_per_turn = (sum(samples) / len(samples)) if samples else 0
        remain_turns = comp.estimate_remaining_turns(avg_per_turn)
        self._write_line(response_line(rid, ok=True, result={
            "provider": cfg.provider,
            "model": cfg.model,
            "thinking": bool(getattr(cfg, "thinking", False)),
            "effort": getattr(cfg, "reasoning_effort", "high"),
            "tools": self.agent.tools.names() if self.agent.tools else [],
            "message_count": len(self.agent.messages),
            "approx_tokens": real_tokens,
            "approx_chars": approx_chars,          # 前端 /status 用（之前缺，会显示 undefined）
            "context_window": getattr(comp, "max_tokens", 1000000),
            "total_usage": tu,
            "cache_hit_rate": round(hit_rate, 1),
            "remaining_turns": remain_turns,
            "session_path": getattr(session.store, "path", None) if session else None,
            "session_entries": len(session.entries) if session else 0,
        }))

    def _h_tree(self, rid, params):
        """
        tree：返回会话树。
        result:
          entries  [{id, parent_id, role, preview}]  所有条目（摘要）
          leaf_id  当前分支末端
          path_ids 当前分支路径上的条目 id（根→叶）
        """
        session = self.agent.session
        if session is None:
            self._write_line(response_line(rid, ok=False, error="当前 agent 没有绑定会话"))
            return

        from my_pi.session.tree import path_to_leaf
        entries_info = []
        for e in session.entries:
            m = e.get("message") or {}
            preview = str(m.get("content", ""))[:40].replace("\n", " ")
            entries_info.append({
                "id": e.get("id"),
                "parent_id": e.get("parent_id"),
                "role": m.get("role", "?"),
                "preview": preview,
            })
        path_ids = []
        if session.leaf_id:
            path_ids = [e["id"] for e in path_to_leaf(session.entries, session.leaf_id)]

        self._write_line(response_line(rid, ok=True, result={
            "entries": entries_info,
            "leaf_id": session.leaf_id,
            "path_ids": path_ids,
        }))

    def _h_fork(self, rid, params):
        """
        fork：回退/分叉到某个历史条目。
        关键：branch 会重建 session.messages（新列表），
        agent.messages 必须重新绑定到新列表，后续对话才走新分支。
        """
        session = self.agent.session
        if session is None:
            self._write_line(response_line(rid, ok=False, error="当前 agent 没有绑定会话"))
            return
        entry_id = params.get("entry_id")
        if not entry_id:
            self._write_line(response_line(rid, ok=False,
                error="缺少 entry_id（先用 tree 查看可用条目）"))
            return
        # 校验条目存在（branch 本身只是移指针，不校验）
        if not any(e.get("id") == entry_id for e in session.entries):
            self._write_line(response_line(rid, ok=False,
                error=f"没有 id 为 {entry_id} 的条目，先用 tree 查看"))
            return

        session.branch(entry_id)
        # 重新绑定 agent 的消息列表（branch 重建了 session.messages）
        self.agent.messages = session.messages
        self.agent.compactor.reset()         # 会话切换 → 摘要边界作废
        self._write_line(response_line(rid, ok=True, result={
            "forked_to": entry_id,
            "messages": session.messages,       # 顺手把新分支的消息给前端渲染
        }))

    # ============================================================
    # 工作线程
    # ============================================================
    def start_worker(self):
        """启动工作线程（daemon：主程序退出时自动结束）。"""
        t = threading.Thread(target=self._worker, daemon=True)
        t.start()
        return t

    def _worker(self):
        """工作线程：等 prompt 任务 → 跑 agent → 把事件写成 JSON 行。"""
        while not self._stop.is_set():
            try:
                # 最多等 0.2 秒：等不到就回去查停止旗（不能死等，否则退不掉）
                text = self._prompt_queue.get(timeout=0.2)
            except queue_mod.Empty:
                continue

            self._busy = True                # 标记"正在跑"（EOF 时主线程等它）
            try:
                from my_pi.paths import project_root
                _root = project_root()
                # 跑 agent，把每个内部 Event 转成协议 dict 写出去
                for event in self.agent.prompt_stream(text, workspace_root=_root):
                    self._write_line(event_to_dict(event))
                # 整轮彻底结束：发 run_end（前端靠它知道"可以恢复输入框"）
                self._write_line({"type": "event", "event": "run_end"})
            except Exception as e:
                # 兜底：worker 内部任何异常都不能让线程死掉，发 error + run_end
                import traceback
                tb = traceback.format_exc()
                try:
                    self._write_line({"type": "event", "event": "error",
                                      "error": f"运行时错误：{e}"})
                    self._write_line({"type": "event", "event": "run_end"})
                except Exception:
                    pass
                print(f"[RPC] worker 异常（已兜底，线程继续）：\n{tb}", file=__import__("sys").stderr)
            finally:
                self._busy = False           # 无论成功/异常，都标记"跑完了"

    def wait_idle(self, timeout=30):
        """
        等 agent 空闲（正在跑的任务收尾）。
        用途：stdin EOF 时（比如管道测试里 prompt 后输入就结束了），
        主线程要等工作线程把任务跑完再退出，否则守护线程会被提前杀掉。
        """
        deadline = time.time() + timeout
        # 队列里还有没跑的任务、或正在跑 → 都算忙
        while (self._busy or not self._prompt_queue.empty()) and time.time() < deadline:
            time.sleep(0.1)

    # ============================================================
    # 主循环（接管 stdin）
    # ============================================================
    def run_stdio(self):
        """主线程：逐行读 stdin → 分发。stdin 关闭或收到 shutdown 时退出。"""
        self.start_worker()                   # 先把工作线程启动起来
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            self.handle_line(line)
            if self._stop.is_set():
                break
        # stdin 关闭（EOF）：等正在跑/排队中的任务收完尾再退出
        self.wait_idle()
