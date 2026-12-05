"""llm/events —— 事件类型与构造函数。"""
from my_pi.llm.events import (
    TEXT_DELTA, REASONING_DELTA, RETRY, TOOL_START, TOOL_RESULT,
    USAGE, DONE, ERROR, TURN_END,
    Event, text_delta_event, reasoning_delta_event, retry_event,
    usage_event, done_event, error_event, turn_end_event, tool_result_event,
)


class TestEventConstants:
    def test_constants_unique(self):
        # 所有事件类型常量必须唯一
        all_types = [TEXT_DELTA, REASONING_DELTA, RETRY, TOOL_START,
                     TOOL_RESULT, USAGE, DONE, ERROR, TURN_END]
        assert len(all_types) == len(set(all_types))

    def test_constants_are_strings(self):
        for t in [TEXT_DELTA, REASONING_DELTA, RETRY, TOOL_START,
                  TOOL_RESULT, USAGE, DONE, ERROR, TURN_END]:
            assert isinstance(t, str)


class TestEventConstructors:
    def test_text_delta(self):
        e = text_delta_event("hi")
        assert e.type == TEXT_DELTA and e.text == "hi"

    def test_reasoning_delta(self):
        e = reasoning_delta_event("thinking")
        assert e.type == REASONING_DELTA and e.text == "thinking"

    def test_retry(self):
        e = retry_event(1, 3, 2.0, "503")
        assert e.type == RETRY
        assert "1/3" in e.text
        assert e.error == "503"

    def test_usage(self):
        e = usage_event({"total_tokens": 100})
        assert e.type == USAGE and e.usage == {"total_tokens": 100}

    def test_usage_empty_dict(self):
        e = usage_event(None)  # None → 空 dict
        assert e.usage == {}

    def test_done(self):
        obj = object()
        e = done_event(obj)
        assert e.type == DONE and e.response is obj

    def test_error(self):
        e = error_event("boom")
        assert e.type == ERROR and e.error == "boom"

    def test_turn_end(self):
        obj = object()
        e = turn_end_event(obj)
        assert e.type == TURN_END and e.response is obj

    def test_tool_result(self):
        e = tool_result_event("结果", 123)
        assert e.type == TOOL_RESULT and e.text == "结果" and e.duration_ms == 123


class TestEventDefaults:
    def test_event_fields_default(self):
        e = Event(type=TEXT_DELTA)
        assert e.text == "" and e.error == "" and e.duration_ms == 0
        assert e.response is None and e.usage == {}
