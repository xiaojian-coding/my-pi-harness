"""
my_pi.tools.base —— 工具基类与结果

定义"工具"长什么样：
  - Tool        所有工具继承它，实现 name/description/parameters/execute
  - ToolResult  统一封装工具执行结果（成功/失败统一封装）
"""


class ToolResult:
    """工具执行结果。统一封装，成功和失败都用它。"""

    def __init__(self, content, is_error=False):
        self.content = content          # 给模型看的文字
        self.is_error = is_error        # 是否失败

    def to_message(self, tool_call_id):
        """
        转成发给模型的 tool 消息（OpenAI 协议格式）。
        tool_call_id 必须对应模型那次调用的 id。
        """
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": str(self.content),
        }


class Tool:
    """
    工具基类。子类要实现 name / description / parameters / execute。
    """
    name = ""             # 工具名（子类覆盖）
    description = ""      # 工具描述（给模型看，越清楚越好）
    parameters = {}       # 参数的 JSON Schema（子类覆盖）
    safe = False          # 是否只读安全：True 表示无副作用（可并发执行）

    def execute(self, **kwargs):
        """干活。子类必须实现。出错可以 raise（registry 会兜底转成错误结果）。"""
        raise NotImplementedError

    def spec(self):
        """返回给模型的工具说明书（OpenAI function 格式）。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }
