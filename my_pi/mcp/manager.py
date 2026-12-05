"""
my_pi.mcp.manager —— MCP 服务器管理器

读 mcp.json 配置，启动全部服务器、发现工具、包装成 harness 工具列表。
单个服务器失败不拖垮整体（继续启动其它，失败信息打 stderr）。
"""

import json
import os
import sys

from my_pi.mcp.client import McpClient, McpError
from my_pi.mcp.tools import MCPTool


class MCPManager:
    """管理多个 MCP 服务器连接。"""

    def __init__(self, config_path):
        self.config_path = config_path
        self.clients = []                 # list[McpClient]
        self.tools = []                   # list[MCPTool]（全部服务器发现的工具）

    def start_all(self):
        """
        读配置 → 逐个启动服务器 → 发现工具 → 包装成 Tool。
        返回 (tools, errors)：tools 是 MCPTool 列表，errors 是失败摘要。
        """
        if not os.path.exists(self.config_path):
            return [], []

        with open(self.config_path, "r", encoding="utf-8") as f:
            try:
                config = json.load(f)
            except json.JSONDecodeError as e:
                _warn(f"mcp.json 解析失败: {e}")
                return [], []

        servers = config.get("mcpServers", {})
        errors = []

        for name, cfg in servers.items():
            command = cfg.get("command")
            if not command:
                errors.append(f"{name}: 缺少 command")
                continue
            client = None                       # 提前初始化（防构造失败时 except 里 NameError）
            try:
                client = McpClient(
                    name=name,
                    command=command,
                    args=cfg.get("args", []),
                    env=cfg.get("env"),
                    cwd=cfg.get("cwd"),
                )
                client.start()                       # initialize 握手
                client.list_tools()                  # 发现工具
                self.clients.append(client)

                for tool_def in client.tools:        # 包装成 harness 工具
                    self.tools.append(MCPTool(client, name, tool_def))

            except Exception as e:                   # 任何异常都不拖垮整体（不只 McpError）
                errors.append(f"{name}: {e}")
                _warn(f"MCP 服务器 {name} 启动失败: {e}")
                if client is not None:               # 只在成功构造时才 shutdown
                    try:
                        client.shutdown()
                    except Exception:
                        pass

        return self.tools, errors

    def shutdown_all(self):
        """关停全部服务器。"""
        for client in self.clients:
            client.shutdown()
        self.clients = []


def _warn(msg):
    """警告走 stderr（不污染 stdout 协议通道）。"""
    print(f"[MCP] {msg}", file=sys.stderr, flush=True)
