"""llm/stream —— 流式累积器（文字/思维链/工具调用分片拼接）。"""
from my_pi.llm.stream import StreamAccumulator


class TestStreamAccumulator:
    def test_text_accumulate(self):
        acc = StreamAccumulator()
        acc.feed_text("你")
        acc.feed_text("好")
        acc.feed_text("呀")
        r = acc.finish()
        assert r.content == "你好呀"

    def test_reasoning_accumulate(self):
        acc = StreamAccumulator()
        acc.feed_reasoning("想")
        acc.feed_reasoning("一下")
        r = acc.finish()
        assert r.reasoning_content == "想一下"

    def test_tool_call_single(self):
        acc = StreamAccumulator()
        acc.feed_tool_call(0, "t1", "get_time", "")
        acc.feed_tool_call(0, "", "", '{"a":')
        acc.feed_tool_call(0, "", "", '1}')
        r = acc.finish()
        assert len(r.tool_calls) == 1
        tc = r.tool_calls[0]
        assert tc.id == "t1" and tc.name == "get_time" and tc.arguments == '{"a":1}'

    def test_tool_call_multiple_sorted_by_index(self):
        acc = StreamAccumulator()
        # 乱序喂入 index 1 和 0
        acc.feed_tool_call(1, "t2", "f2", "")
        acc.feed_tool_call(0, "t1", "f1", "")
        r = acc.finish()
        assert [tc.id for tc in r.tool_calls] == ["t1", "t2"]  # 按 index 排序

    def test_finish_reason_tool_calls_normalized(self):
        acc = StreamAccumulator()
        acc.set_finish_reason("tool_calls")
        r = acc.finish()
        assert r.stop_reason == "toolUse"  # 归一化

    def test_finish_reason_length(self):
        acc = StreamAccumulator()
        acc.set_finish_reason("length")
        assert acc.finish().stop_reason == "length"

    def test_finish_reason_default(self):
        acc = StreamAccumulator()
        assert acc.finish().stop_reason == "stop"

    def test_usage(self):
        acc = StreamAccumulator()
        acc.feed_usage({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
        assert acc.finish().usage["total_tokens"] == 15
