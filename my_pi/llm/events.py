"""
my_pi.llm.events —— 流式事件类型

事件 = 流式过程中"发生了一件事"的通知。
我们定义几种事件 type，上层根据 type 决定怎么处理。
这是整个项目的"神经信号"定义——所有层（provider → loop → agent → TUI）之间都靠这些 Event 传递信息。
模型不是"憋完整段话再说"，而是一个字一个字吐。
所以没法"返回一个结果"了事，得用事件流——"来了一小段文字"、"开始调工具了"、"出错了"、"结束了"……
"""

from dataclasses import dataclass, field


# 事件类型常量（用字符串区分）
TEXT_DELTA = "text_delta"     # 文字增量
REASONING_DELTA = "reasoning_delta"   # 思维链增量（思考模式）
RETRY = "retry"               # 重试通知（模型调用失败，稍后自动重试）
TOOL_START = "tool_start"     # 工具开始执行（前端可显示"运行中"）
TOOL_RESULT = "tool_result"   # 工具执行结果
USAGE = "usage"               # 用量（每次模型调用完成都发一次）
DONE = "done"                 # 结束
ERROR = "error"               # 出错
TURN_END = "turn_end"         # 一轮结束（agent 层用，带完整回复）
STEERING = "steering"         # 运行中用户即时插话
FOLLOWUP = "followup"         # 本轮结束后用户追加任务
TURN_END_REASON = "turn_end_reason"   # 本轮被 before_turn 钩子跳过的原因


@dataclass
class Event:
    """一个事件。type 决定是什么事件，其它字段按类型不同而不同。"""
    type: str                                     # 事件类型
    text: str = ""                                # 文字增量（type=text_delta 时有）
    response: object = None                       # 完整回复（type=done 时有，是个 Response）
    error: str = ""                               # 错误信息（type=error 时有）
    duration_ms: int = 0                          # 耗时（type=tool_result 时有）
    usage: dict = field(default_factory=dict)     # 用量（type=usage 时有）


def text_delta_event(text: str) -> Event:
    """构造一个"文字增量"事件。"""
    return Event(type=TEXT_DELTA, text=text)


def reasoning_delta_event(text: str) -> Event:
    """构造一个"思维链增量"事件（思考模式）。"""
    return Event(type=REASONING_DELTA, text=text)


def retry_event(attempt, max_retries, delay, error):
    """构造一个"重试通知"事件（让前端知道在重试，不是卡死）。"""
    return Event(type=RETRY,
                 text=f"第 {attempt}/{max_retries} 次 · {delay:.1f}s 后继续",
                 error=error)


def usage_event(usage: dict) -> Event:
    """构造一个"用量"事件（每次模型调用完成都发一次，供累计计量）。
    修复：之前只在 TURN_END 统计最后一次调用的 usage，ReAct 多轮工具调用时严重少算。"""
    return Event(type=USAGE, usage=usage or {})


def tool_result_event(text: str, duration_ms: int = 0) -> Event:
    """构造一个"工具结果"事件。"""
    return Event(type=TOOL_RESULT, text=text, duration_ms=duration_ms)


def done_event(response) -> Event:
    """构造一个"结束"事件。"""
    return Event(type=DONE, response=response)


def error_event(msg: str) -> Event:
    """构造一个"出错"事件。"""
    return Event(type=ERROR, error=msg)


def turn_end_event(response) -> Event:
    """构造一个"一轮结束"事件（response 是完整 Response 对象）。"""
    return Event(type=TURN_END, response=response)
