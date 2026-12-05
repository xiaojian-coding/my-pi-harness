"""core/loop —— 纯逻辑部分（自动续写、取消令牌、并发选择）。"""
import pytest

from my_pi.core.loop import (
    run_loop, CancellationToken, _auto_continue, MAX_CONTINUE,
)
from my_pi.llm.events import done_event
from my_pi.llm.models import Message, ToolCall
from my_pi.tools.registry import ToolRegistry


def _resp(content="", tool_calls=None, stop="stop"):
    class R:
        pass
    r = R()
    r.content = content
    r.tool_calls = tool_calls or []
    r.stop_reason = stop
    r.reasoning_content = ""
    r.usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    def to_message():
        return Message(role="assistant", content=content, tool_calls=r.tool_calls)
    r.to_message = to_message
    return r


def _drive(gen):
    """驱动生成器，返回 StopIteration.value（最终返回值）。"""
    try:
        while True:
            next(gen)
    except StopIteration as e:
        return e.value


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def stream(self, messages, tools=None, cancellation=None):
        self.calls += 1
        yield done_event(self.responses.pop(0))


class TestCancellationToken:
    def test_cancel_flag(self):
        t = CancellationToken()
        assert not t.cancelled
        t.cancel()
        assert t.cancelled

    def test_wait_interrupted(self):
        t = CancellationToken()
        t.cancel()
        assert t.wait(timeout=5) is True

    def test_wait_timeout(self):
        t = CancellationToken()
        assert t.wait(timeout=0.05) is False


class TestAutoContinue:
    def test_continues_on_length(self):
        """length 截断 → 续写拼接（first_msg="第一部分" + 续写"第二部分"）。"""
        llm = FakeLLM([_resp("第二部分", stop="stop")])
        msgs = [{"role": "user", "content": "写长文"}]
        final = _drive(_auto_continue(llm, msgs, None,
                                      _resp("第一部分", stop="length"), None))
        assert final.content == "第一部分第二部分"

    def test_max_continue_limit(self):
        """连续 length → 最多续 MAX_CONTINUE 次（防死循环烧钱）。"""
        llm = FakeLLM([_resp(f"续{i}", stop="length") for i in range(20)])
        final = _drive(_auto_continue(FakeLLM([]) and llm, [{"role": "user", "content": "写"}],
                                      None, _resp("段0", stop="length"), None))
        # 段0 + MAX_CONTINUE 次续写
        expected = "段0" + "".join(f"续{i}" for i in range(MAX_CONTINUE))
        assert final.content == expected

    def test_tool_calls_stop_continue(self):
        """续写结果要调工具 → 停止续写（控制权交主循环）。"""
        tc = ToolCall(id="t1", name="f", arguments="{}")
        llm = FakeLLM([_resp("", tool_calls=[tc], stop="tool_calls")])
        final = _drive(_auto_continue(llm, [{"role": "user", "content": "x"}], None,
                                      _resp("部分", stop="length"), None))
        assert final.tool_calls

    def test_cancel_keeps_partial(self):
        """续写中取消 → 保留已生成部分。"""
        token = CancellationToken()
        token.cancel()      # 预先取消 → 续写立即返回
        llm = FakeLLM([_resp("续写", stop="length")])
        final = _drive(_auto_continue(llm, [{"role": "user", "content": "x"}], None,
                                      _resp("已有", stop="length"), token))
        assert final.content == "已有"    # 保留已生成的


class TestRunLoop:
    def test_simple_answer(self):
        llm = FakeLLM([_resp("你好呀")])
        msgs = [{"role": "user", "content": "hi"}]
        events = list(run_loop(llm, msgs, None))
        types = [e.type for e in events]
        assert "turn_end" in types
        assert msgs[-1]["content"] == "你好呀"        # assistant 回复入历史

    def test_tool_call_loop(self):
        from my_pi.tools.base import Tool
        class Echo(Tool):
            name = "echo"
            description = ""
            safe = True
            parameters = {"type": "object", "properties": {}}
            def execute(self): return "回声"
        reg = ToolRegistry()
        reg.register(Echo())

        tc = ToolCall(id="t1", name="echo", arguments="{}")
        llm = FakeLLM([
            _resp("", tool_calls=[tc], stop="tool_calls"),
            _resp("工具说: 回声"),
        ])
        msgs = [{"role": "user", "content": "hi"}]
        events = list(run_loop(llm, msgs, reg))
        types = [e.type for e in events]
        assert "tool_start" in types and "tool_result" in types
        assert msgs[-2]["role"] == "tool"        # 工具结果入历史
        assert msgs[-1]["content"] == "工具说: 回声"

    def test_max_turns_stop(self):
        tc = ToolCall(id="t", name="f", arguments="{}")
        llm = FakeLLM([_resp("", tool_calls=[tc], stop="tool_calls")] * 50)
        events = list(run_loop(llm, [{"role": "user", "content": "hi"}],
                               FakeTools(), max_turns=3))
        assert any(e.type == "turn_end" for e in events)

    def test_cancel_stops(self):
        token = CancellationToken()
        token.cancel()
        llm = FakeLLM([_resp("hi")])
        events = list(run_loop(llm, [{"role": "user", "content": "x"}], None,
                               cancellation=token))
        assert any(e.type == "turn_end" for e in events)   # 安全收尾不崩

    def test_usage_events_emitted(self):
        llm = FakeLLM([_resp("hi")])
        events = list(run_loop(llm, [{"role": "user", "content": "x"}], None))
        assert any(e.type == "usage" for e in events)      # P1-2：usage 上报


class FakeTools:
    def all_specs(self): return []
    def get(self, name): return None
    def execute(self, call):
        from my_pi.tools.base import ToolResult
        return ToolResult("[工具]", is_error=False)
