"""
my_pi.mcp.tools —— MCP 工具适配器

把 MCP 服务器声明的工具，包装成 harness 的 Tool（能进 ToolRegistry、能被模型调用）。
"""

from my_pi.tools.base import Tool


class MCPTool(Tool):
    """一个 MCP 工具的 harness 适配器。"""

    def __init__(self, client, server_name, tool_def):
        self.client = client                          # McpClient（调它执行）
        self.server_name = server_name
        # 保存原始工具名（P1-9：不要用 split 还原——名字本身含 __ 会解析错）
        self.raw_name = tool_def.name
        # 名字加前缀：mcp__<server>__<tool>（pi 的规范，防重名冲突）
        self.name = f"mcp__{server_name}__{tool_def.name}"
        self.description = (
            f"[MCP/{server_name}] {tool_def.description}"
        )
        self.parameters = tool_def.input_schema       # MCP 的 inputSchema 直接就是 JSON Schema
        self.safe = False                             # 外部工具默认视为不安全（串行）

    def execute(self, **kwargs):
        text, is_error = self.client.call_tool(self.raw_name, kwargs)
        if is_error:
            # 工具级错误：抛出去，registry 会兜底转成错误结果给模型（Never-Throw 链路）
            raise ValueError(text)
        return text
