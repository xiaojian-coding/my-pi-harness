"""
my_pi.llm.stream —— 流式累积器

流式过程中，数据是一小片一小片来的：
  文字：这里一片"你"，那里一片"好"
  工具调用：名字一片、参数一片
这个累积器负责把它们"攒"起来，最后拼成一个完整的 Message。
"""

from my_pi.llm.models import ToolCall, Response


class StreamAccumulator:
    """流式累积器：喂进去一个个碎片，最后吐出一个完整 Response。"""

    def __init__(self):
        self.content_parts = []      # 收集文字片段
        self.reasoning_parts = []    # 收集思维链片段（思考模式）
        self.tool_calls = {}         # 收集工具调用（按 index 累积）
        self.usage = {}              # 用量（prompt_tokens/completion_tokens/total_tokens）
        self.finish_reason = None    # API 返回的 finish_reason（stop/length/tool_calls）

    def feed_usage(self, usage):
        """喂入用量统计（流式最后一包）。"""
        self.usage = usage or {}

    def set_finish_reason(self, reason):
        """记录 API 返回的 finish_reason（length 表示被长度截断）。"""
        if reason:
            self.finish_reason = reason

    def feed_text(self, text: str):
        """喂入一片文字。"""
        self.content_parts.append(text)

    def feed_reasoning(self, text: str):
        """喂入一片思维链（思考模式）。"""
        self.reasoning_parts.append(text)

    def feed_tool_call(self, index: int, tool_id: str, name: str, arguments: str):
        """
        喂入一片工具调用。工具调用是分片来的，所以要按 index 累积拼接。
        """
        # 第一次见到这个 index，先建个空壳
        if index not in self.tool_calls:
            self.tool_calls[index] = ToolCall(id="", name="", arguments="")
        tc = self.tool_calls[index]
        if tool_id:
            tc.id = tool_id
        if name:
            tc.name += name            # 名字可能是分片的，拼起来
        if arguments:
            tc.arguments += arguments  # 参数可能是分片的，拼起来

    def finish(self, stop_reason: str = "stop") -> Response:
        """结束：把所有碎片拼成完整 Response。"""
        # 按 index 排序，保证工具调用顺序正确
        tool_calls_list = [self.tool_calls[i] for i in sorted(self.tool_calls.keys())]
        # finish_reason 优先（真实 API 值）；没有则用传入的推断值
        final_reason = stop_reason
        if self.finish_reason:
            # 归一化：tool_calls → toolUse（保持一致）
            final_reason = "toolUse" if self.finish_reason == "tool_calls" else self.finish_reason
        return Response(
            content="".join(self.content_parts),   # 所有文字片段拼成一个字符串
            tool_calls=tool_calls_list,
            stop_reason=final_reason,
            reasoning_content="".join(self.reasoning_parts),
            usage=self.usage,
        )
