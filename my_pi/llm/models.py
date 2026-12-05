"""
my_pi.llm.models —— 数据结构定义

定义模型层里用到的"数据长什么样"：
  - Message        一条消息（role + content）
  - ToolCall       一次工具调用（名字 + 参数）
  - Response       一次完整回复（内容 + 工具调用 + 结束原因）
  - StreamChunk    流式过程中的一个碎片
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ToolCall:
    """一次工具调用。模型想调工具时，会给出 tool id、工具名、参数。"""
    id: str                               # 本次调用唯一 id（用来把结果对应回调用）
    name: str                             # 工具名，如 "get_time"
    arguments: str = ""                   # 参数（JSON 字符串，如 '{"path":"a.txt"}'）


@dataclass
class Message:
    """一条消息。field(default_factory=list) 表示"默认是空列表"。"""
    role: str                                     # 角色："user" / "assistant" / "system" / "tool"
    content: object = ""                          # 文字内容（str）或多模态块数组（list[dict]）
    tool_calls: list = field(default_factory=list)  # 如果这是 assistant 且要调工具，放这里
    tool_call_id: str = ""                        # 如果这是 tool 结果，对应哪个调用
    reasoning_content: str = ""                   # 思考模式的思维链（带 tools 时必须回传，否则 400）

    def to_dict(self):
        """
        转成 dict，才能存进 messages 历史发给模型（json 只能序列化 dict，不能序列化 dataclass）。
        """
        d = {"role": self.role, "content": self.content}   # content 是 str 或 list，都可直接序列化
        if self.tool_calls:
            # 工具调用也要转成 dict（ToolCall 对象不能直接被 json 序列化）
            d["tool_calls"] = [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name, "arguments": tc.arguments}}
                for tc in self.tool_calls
            ]
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.reasoning_content:
            # 思考模式：带 tools 时思维链必须回传，否则 DeepSeek 返回 400
            d["reasoning_content"] = self.reasoning_content
        return d


@dataclass
class Response:
    """一次完整的模型回复。"""
    content: str = ""                             # 完整文字
    tool_calls: list = field(default_factory=list)  # 所有工具调用（ToolCall 列表）
    stop_reason: str = "stop"                     # 结束原因：stop（说完）/ toolUse（要调工具）/ length（被截断）/ 其它API原值
    reasoning_content: str = ""                   # 思考模式的思维链
    usage: dict = field(default_factory=dict)     # 用量 {prompt_tokens, completion_tokens, total_tokens}

    def to_message(self) -> Message:
        """把 Response 转成 Message（方便 append 进对话历史）。"""
        return Message(role="assistant", content=self.content,
                       tool_calls=self.tool_calls, reasoning_content=self.reasoning_content)


@dataclass
class StreamChunk:
    """流式过程中的一个碎片。"""
    text_delta: str = ""                          # 这一片新增的文字（没有就是空）
    is_done: bool = False                         # 是不是最后一片
