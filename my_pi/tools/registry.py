"""
my_pi.tools.registry —— 工具注册表

管理所有工具（name → Tool），并提供"执行工具"的能力。
执行时遵循 Never-Throw：任何错误都转成 ToolResult(is_error=True)，不抛异常。
"""

import json
from my_pi.tools.base import ToolResult
from my_pi.tools.truncate import truncate_output


class ToolRegistry:
    """工具注册表。"""

    def __init__(self):
        self._tools = {}       # name → Tool 实例

    def register(self, tool):
        """注册一个工具。重名则报错（防静默覆盖导致难查的 bug）。"""
        if tool.name in self._tools:
            raise ValueError(
                f"工具名重复：'{tool.name}' 已注册。请检查是否重复注册或工具名冲突。")
        self._tools[tool.name] = tool

    def get(self, name):
        """按名字取工具。"""
        return self._tools.get(name)

    def all_specs(self):
        """所有工具的说明书（发给模型）。"""
        return [t.spec() for t in self._tools.values()]

    def names(self):
        """所有工具名。"""
        return list(self._tools.keys())

    def execute(self, tool_call):
        """
        执行一个工具调用。tool_call 是模型返回的 {"id", "function": {"name", "arguments"}}。
        Never-Throw：任何错误都转成 ToolResult(is_error=True)，绝不抛出去。
        """
        func_name = tool_call["function"]["name"]
        raw_args = tool_call["function"]["arguments"]
        call_id = tool_call.get("id", "")

        # 1) 找工具
        tool = self.get(func_name)
        if tool is None:
            return ToolResult(f"错误：没有名为 '{func_name}' 的工具。可用：{self.names()}", is_error=True)

        # 2) 解析参数（⚠️ arguments 是 JSON 字符串，要 loads 成 dict）
        try:
            args = json.loads(raw_args) if raw_args else {}
        except json.JSONDecodeError as e:
            return ToolResult(f"错误：工具参数不是合法 JSON：{e}", is_error=True)

        # 3) 执行（出错捕获，转成错误结果）
        try:
            result = tool.execute(**args)          # **args 把字典拆成参数
            if isinstance(result, ToolResult):
                return result
            return ToolResult(truncate_output(result))   # 字符串结果，截断后返回
        except Exception as e:
            # Never-Throw：工具崩了，把错误当结果返回给模型
            return ToolResult(f"工具执行失败：{type(e).__name__}: {e}", is_error=True)
