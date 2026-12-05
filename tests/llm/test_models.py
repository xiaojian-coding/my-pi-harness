"""llm/models —— 数据结构（Message/ToolCall/Response 的 to_dict / to_message）。"""
from my_pi.llm.models import Message, ToolCall, Response


class TestMessage:
    def test_user_message_to_dict(self):
        m = Message(role="user", content="你好")
        d = m.to_dict()
        assert d == {"role": "user", "content": "你好"}

    def test_tool_calls_serialized(self):
        m = Message(role="assistant", content="",
                    tool_calls=[ToolCall(id="t1", name="read_file", arguments='{"path":"a"}')])
        d = m.to_dict()
        assert d["tool_calls"] == [
            {"id": "t1", "type": "function",
             "function": {"name": "read_file", "arguments": '{"path":"a"}'}}
        ]

    def test_tool_call_id_kept(self):
        m = Message(role="tool", content="结果", tool_call_id="t1")
        assert m.to_dict()["tool_call_id"] == "t1"

    def test_reasoning_content_kept(self):
        m = Message(role="assistant", content="", reasoning_content="思考")
        assert m.to_dict()["reasoning_content"] == "思考"

    def test_no_tool_calls_omitted(self):
        m = Message(role="user", content="hi")
        d = m.to_dict()
        assert "tool_calls" not in d and "tool_call_id" not in d


class TestResponse:
    def test_to_message(self):
        r = Response(content="回答", reasoning_content="想",
                     tool_calls=[ToolCall(id="t", name="f", arguments="{}")])
        m = r.to_message()
        assert m.role == "assistant"
        assert m.content == "回答"
        assert m.tool_calls[0].name == "f"
        assert m.reasoning_content == "想"

    def test_defaults(self):
        r = Response()
        assert r.content == "" and r.stop_reason == "stop" and r.tool_calls == []
