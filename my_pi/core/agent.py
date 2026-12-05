"""
my_pi.core.agent —— Agent 外壳（支持消息队列）
把 LLM、工具、会话、记忆、压缩、追踪器组装成一个"完整的 AI 助手"，并提供对话入口。
loop.py 是心脏（循环逻辑），agent.py 是躯干（把零件组装起来 + 管理状态）。
"""

import os

from my_pi.core.loop import run_loop, CancellationToken
from my_pi.llm.events import TURN_END, USAGE, TOOL_RESULT, TOOL_START, ERROR, RETRY
from my_pi.session.compaction import Compactor
from my_pi.core.message_queue import MessageQueue


class Agent:
    def __init__(self, llm, tools=None, session=None, hooks=None,
                 skill_manager=None, memory_store=None,
                 system_prompt=(
                     "你是一个能在本地环境实际干活的 AI 助手，擅长读代码、改文件、执行命令。\n"
                     "工作方式：\n"
                     "- 关于代码、文件、环境的事实，一律用工具查证（读文件/搜索/跑命令），不要凭记忆编造；"
                     "不确定时明确说“我不确定”，而不是瞎猜。\n"
                     "- 复杂任务先简短说明思路，再分步用工具完成，最后汇报结果。\n"
                     "- 需要多处只读信息时，可以一次发起多个独立的只读工具调用（系统会并行执行）。\n"
                     "- 工具报错时，先看错误信息判断原因，必要时换个方式重试，别轻易放弃。\n"
                     "输出：简洁专业，用中文；提到文件给出相对路径；代码用代码块。\n"
                     "安全：对可能造成破坏的操作（删除、覆盖、改配置、跑会改动系统的命令），先说明要做什么再做。"
                 ),
                 max_context_tokens=None):
        """
        接收一堆零件（模型、工具、会话、门禁、技能、记忆……），全部存成属性。
        """
        self.llm = llm
        self.tools = tools
        self.session = session
        self.hooks = hooks
        self.skill_manager = skill_manager
        self.memory_store = memory_store
        self.system_prompt = system_prompt
        # 压缩器的窗口按模型真实值（不再写死 1M——否则压缩永不触发）
        if max_context_tokens is None:
            from my_pi.llm.config import context_window_for
            model = getattr(llm.config, "model", "") if hasattr(llm, "config") else ""
            max_context_tokens = context_window_for(model)
        self.compactor = Compactor(llm, max_tokens=max_context_tokens)
        self.message_queue = MessageQueue()      # ← 新增消息队列
        # 累计 token 用量（跨整次运行）
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0,
                            "total_tokens": 0, "requests": 0,
                            "cache_hit_tokens": 0, "cache_miss_tokens": 0}
        # 当前运行的取消令牌（cancel() 触发，循环在安全点退出）
        self._cancel_token = None
        # 每轮 token 消耗样本（供"还能撑几轮"预估）
        self._turn_usage_samples = []
        # 可观测性追踪器（记录工具调用/错误，导出脱敏）
        from my_pi.core.tracer import EventTracer
        self.tracer = EventTracer(max_events=500)

        full_prompt = self._build_system_prompt()
        if session is not None:
            self.messages = session.messages  # ← 关键：直接引用 session 的 messages
            if not self.messages:
                m = {"role": "system", "content": full_prompt}
                self.messages.append(m)
                session.append_entry(m)     # 只落树+落盘（m 已在共享列表里，别重复）
        else:
            self.messages = [{"role": "system", "content": full_prompt}]

    def _build_system_prompt(self, query=None):
        """拼系统提示 = 人设 + 技能清单 + 相关记忆（memory 按 query 检索相关条目）。"""
        parts = [self.system_prompt]
        if self.skill_manager is not None and self.skill_manager.names():
            catalog = self.skill_manager.format_catalog()
            if catalog:
                parts.append(catalog)
        if self.memory_store is not None:
            mem = self.memory_store.format_for_prompt(query=query)   # 按 query 检索相关记忆
            if mem:
                parts.append(mem)
        return "\n\n".join(parts)


    def steer(self, content):
        """即时转向：agent 运行时调用，下一轮插入。"""
        self.message_queue.add_steering(content)

    def follow_up(self, content):
        """排队追问：agent 本轮结束后调用，续命继续。"""
        self.message_queue.add_followup(content)

    def _persist_from(self, start_index):
        """
        把 messages[start_index:] 落树 + 落盘。
        用 append_entry（只写树+文件，不动缓存列表）——
        这些消息已经在共享列表里了，append_raw 会再 append 一次导致重复。
        """
        if self.session is None:
            return
        for msg in self.messages[start_index:]:
            self.session.append_entry(msg)

    def reset(self):
        """
        这是/reset 命令背后的实现
        清空当前对话，回到"只有系统提示"的初始状态，并且把这个"清空"持久化到磁盘（重开程序也不会看到旧历史）。
        reset 必须持久化——否则重开后旧历史复活。
        """
        self.messages.clear()  # 清空内存里的消息列表
        self.compactor.reset()               # 重置压缩器

        # 重新加一条系统提示（人设 + 技能 + 记忆），清空后不能啥都没有——得留个系统提示，否则对话无法开始。
        m = {"role": "system", "content": self._build_system_prompt()}  
        self.messages.append(m)
        if self.session is not None:
            # 整树重建为只含新 system（旧对话不会在重开后复活）
            self.session.rebuild_after_compaction(self.messages)
        else:
            self._persist_from(len(self.messages) - 1)

    # 取消：外部线程调用，当前运行的循环在安全点退出
    def cancel(self):
        if self._cancel_token is not None:
            self._cancel_token.cancel()
            return True
        return False

    def prompt_stream(self, user_input, workspace_root=None):
        """把用户输入变成"跑一轮完整对话，边跑边把事件流式返回"，跑完还要处理压缩和落盘"""
        # 每轮新建一个"停止按钮"，挂到 self 上。这样 cancel() 能按到它。
        token = CancellationToken()
        self._cancel_token = token
        try:
            start = len(self.messages)
            # 把当前问题当 query，重新构建系统提示——这样记忆能"按当前问题检索相关条目"（不是全塞）
            if self.memory_store is not None and self.messages and self.messages[0].get("role") == "system":
                self.messages[0]["content"] = self._build_system_prompt(query=user_input)
            # 多模态：输入含 @图片路径 → 构造图片内容块
            from my_pi.llm.multimodal import build_multimodal_content
            content_blocks, _ = build_multimodal_content(
                user_input, workspace_root or os.getcwd())
            user_content = content_blocks if content_blocks is not None else user_input
            self.messages.append({"role": "user", "content": user_content})

            # ⭐ 核心:跑 ReAct 循环 + 消费事件
            for event in run_loop(self.llm, self.messages, self.tools,
                                  hooks=self.hooks, message_queue=self.message_queue,
                                  cancellation=token):
                if event.type == USAGE:
                    # 累计 token 用量, 每次模型调用都算，不只最后一轮
                    u = event.usage or {}
                    if u.get("prompt_tokens") or u.get("completion_tokens"):
                        self.total_usage["prompt_tokens"] += u.get("prompt_tokens", 0)
                        self.total_usage["completion_tokens"] += u.get("completion_tokens", 0)
                        self.total_usage["total_tokens"] += u.get("total_tokens", 0)
                        self.total_usage["requests"] += 1
                        # 缓存计量（缓存命中 = 省钱）
                        self.total_usage["cache_hit_tokens"] = self.total_usage.get("cache_hit_tokens", 0) + (u.get("prompt_cache_hit_tokens") or 0)
                        self.total_usage["cache_miss_tokens"] = self.total_usage.get("cache_miss_tokens", 0) + (u.get("prompt_cache_miss_tokens") or 0)
                        # 真实 token 报告给压缩器（精确决策 + 锚定比例校准）
                        self.compactor.report_usage(u, self.messages)
                        # 记录每轮平均消耗（供"还能撑几轮"预估）
                        self._turn_usage_samples.append(u.get("prompt_tokens", 0) + u.get("completion_tokens", 0))
                        # tracer 记录用量
                        if self.tracer is not None:
                            self.tracer.record("usage", {"prompt_tokens": u.get("prompt_tokens"),
                                                          "completion_tokens": u.get("completion_tokens")})
                # ⭐ 可观测性：记录工具调用 / 错误事件（记录里可能混进敏感数据：已脱敏）
                if self.tracer is not None:
                    if event.type == TOOL_START:
                        self.tracer.record("tool_start", {"tool": event.text})  # 记工具名
                    elif event.type == TOOL_RESULT:
                        self.tracer.record("tool_result", {"detail": (event.text or "")[:200]})  # 记结果前200字
                    elif event.type == ERROR:
                        self.tracer.record("error", {"error": event.error})   # 记错误
                    elif event.type == RETRY:
                        self.tracer.record("retry", {"detail": event.text})  # 记重试
                yield event

        finally:
            # 无论正常结束还是异常/取消，都清掉令牌——防止残留（下次 cancel 误按旧按钮）
            if self._cancel_token is token:
                self._cancel_token = None
        compacted = self.compactor.maybe_compact(self.messages, cancellation=token)
        if compacted is not self.messages:
            self.messages = compacted
            if self.session is not None:
                # 压缩后整树重建（同步 entries/leaf_id/store，防重启断链丢历史）
                self.session.rebuild_after_compaction(self.messages)
            # 压缩后锚定状态作废（旧 last_prompt_tokens 是压缩前的，会低估）
            self.compactor.last_prompt_tokens = None
        else:
            self._persist_from(start)

    def prompt(self, user_input):
        """
        同步跑完整一轮，只返回最终的文字结果（不关心中间过程）。子 agent 用它。

        与 prompt_stream 的区别：
          - prompt_stream：逐事件流式返回（text_delta / tool_start / usage …），给 CLI/TUI 显示用
          - prompt：内部转调 prompt_stream，但只挑 TURN_END 里的最终回复文字返回，
                    适合"程序化调用、只要结论"的场景（如子代理完成任务后回一句总结）

        返回：最终回复文本（字符串）；若这一轮为空/被取消（response 为 None），返回空串。
        """
        final = ""
        for event in self.prompt_stream(user_input):
            if event.type == TURN_END and event.response is not None:
                final = event.response.content
        return final
