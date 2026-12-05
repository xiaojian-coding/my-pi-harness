"""tools/registry —— 注册表 + Never-Throw。"""
import pytest

from my_pi.tools.registry import ToolRegistry
from my_pi.tools.base import Tool, ToolResult


class OkTool(Tool):
    name = "ok"
    description = "返回 ok"
    parameters = {"type": "object", "properties": {}}
    def execute(self): return "ok!"


class FailTool(Tool):
    name = "fail"
    description = "抛异常"
    parameters = {"type": "object", "properties": {}}
    def execute(self): raise RuntimeError("炸了")


class ResultTool(Tool):
    name = "result"
    description = "返回 ToolResult"
    parameters = {"type": "object", "properties": {}}
    def execute(self): return ToolResult("自定义结果", is_error=False)


def make_registry():
    reg = ToolRegistry()
    reg.register(OkTool())
    reg.register(FailTool())
    reg.register(ResultTool())
    return reg


class TestRegister:
    def test_register_and_get(self):
        reg = make_registry()
        assert reg.get("ok") is not None
        assert reg.get("nope") is None
        assert set(reg.names()) == {"ok", "fail", "result"}

    def test_duplicate_raises(self):
        reg = ToolRegistry()
        reg.register(OkTool())
        with pytest.raises(ValueError, match="重复"):
            reg.register(OkTool())   # 重名 → 报错（防静默覆盖）

    def test_all_specs(self):
        reg = make_registry()
        specs = reg.all_specs()
        assert all(s["type"] == "function" for s in specs)
        assert {s["function"]["name"] for s in specs} == {"ok", "fail", "result"}


class TestExecuteNeverThrow:
    def test_success_string(self):
        out = make_registry().execute(
            {"id": "1", "function": {"name": "ok", "arguments": "{}"}})
        assert out.content == "ok!" and not out.is_error

    def test_success_toolresult_passthrough(self):
        out = make_registry().execute(
            {"id": "1", "function": {"name": "result", "arguments": "{}"}})
        assert out.content == "自定义结果" and not out.is_error

    def test_exception_to_error_result(self):
        out = make_registry().execute(
            {"id": "1", "function": {"name": "fail", "arguments": "{}"}})
        assert out.is_error and "RuntimeError" in out.content and "炸了" in out.content

    def test_unknown_tool(self):
        out = make_registry().execute(
            {"id": "1", "function": {"name": "nope", "arguments": "{}"}})
        assert out.is_error and "nope" in out.content

    def test_bad_json_args(self):
        out = make_registry().execute(
            {"id": "1", "function": {"name": "ok", "arguments": "不是json"}})
        assert out.is_error and "JSON" in out.content

    def test_kwargs_passed(self):
        reg = ToolRegistry()
        class Echo(Tool):
            name = "echo"
            description = ""
            parameters = {"type": "object", "properties": {"msg": {"type": "string"}}}
            def execute(self, msg): return f"echo:{msg}"
        reg.register(Echo())
        out = reg.execute({"id": "1", "function": {
            "name": "echo", "arguments": '{"msg": "hi"}'}})
        assert out.content == "echo:hi"


class TestToolResultToMessage:
    def test_openai_format(self):
        m = ToolResult("内容").to_message("call_1")
        assert m == {"role": "tool", "tool_call_id": "call_1", "content": "内容"}
