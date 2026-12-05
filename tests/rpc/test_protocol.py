"""rpc/protocol —— 方法常量 + 事件转 JSON + 响应构造。"""
import json

import pytest

from my_pi.rpc.protocol import (
    event_to_dict, response_line,
    METHOD_PROMPT, METHOD_STEER, METHOD_TREE, METHOD_SHUTDOWN,
)
from my_pi.llm.events import (
    Event, TEXT_DELTA, REASONING_DELTA, RETRY, TOOL_START, TOOL_RESULT,
    USAGE, STEERING, FOLLOWUP, ERROR, TURN_END,
)


class TestMethods:
    def test_20_methods_defined(self):
        import my_pi.rpc.protocol as p
        methods = [v for k, v in vars(p).items() if k.startswith("METHOD_")]
        assert len(methods) >= 20
        assert len(methods) == len(set(methods))   # 方法名不重复


class TestEventToDict:
    def _base(self, ev):
        d = event_to_dict(ev)
        assert d["type"] == "event" and d["event"] == ev.type
        return d

    def test_text_delta(self):
        d = self._base(Event(type=TEXT_DELTA, text="hi"))
        assert d["text"] == "hi"

    def test_reasoning_delta(self):
        d = self._base(Event(type=REASONING_DELTA, text="思考"))
        assert d["text"] == "思考"

    def test_retry_with_error(self):
        d = self._base(Event(type=RETRY, text="第1次", error="503"))
        assert d["text"] == "第1次" and d["error"] == "503"

    def test_usage(self):
        d = self._base(Event(type=USAGE, usage={"total_tokens": 9}))
        assert d["usage"]["total_tokens"] == 9

    def test_tool_result_duration(self):
        d = self._base(Event(type=TOOL_RESULT, text="工具: 结果", duration_ms=55))
        assert d["text"] == "工具: 结果" and d["duration_ms"] == 55

    def test_steering_followup(self):
        assert self._base(Event(type=STEERING, text="s"))["text"] == "s"
        assert self._base(Event(type=FOLLOWUP, text="f"))["text"] == "f"

    def test_error(self):
        d = self._base(Event(type=ERROR, error="boom"))
        assert d["error"] == "boom"

    def test_turn_end_content(self):
        class R: content = "最终"
        assert self._base(Event(type=TURN_END, response=R()))["content"] == "最终"

    def test_turn_end_none_response(self):
        assert self._base(Event(type=TURN_END, response=None))["content"] == ""

    def test_all_serializable(self):
        """每种事件的 dict 都能 json.dumps（协议要求）。"""
        events = [
            Event(type=TEXT_DELTA, text="t"), Event(type=REASONING_DELTA, text="r"),
            Event(type=RETRY, text="t", error="e"), Event(type=TOOL_START, text="s"),
            Event(type=TOOL_RESULT, text="r", duration_ms=1), Event(type=USAGE, usage={"a": 1}),
            Event(type=STEERING, text="s"), Event(type=FOLLOWUP, text="f"),
            Event(type=ERROR, error="e"), Event(type=TURN_END, response=None),
        ]
        for ev in events:
            json.dumps(event_to_dict(ev))   # 不抛即通过


class TestResponseLine:
    def test_ok_with_result(self):
        d = response_line(7, ok=True, result={"x": 1})
        assert d == {"type": "response", "id": 7, "ok": True, "result": {"x": 1}}

    def test_error(self):
        d = response_line(2, ok=False, error="坏了")
        assert d["ok"] is False and d["error"] == "坏了"

    def test_id_pairing(self):
        """响应 id 必须等于请求 id（JSON-RPC 配对）。"""
        assert response_line(99).get("id") == 99
