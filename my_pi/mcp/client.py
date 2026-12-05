"""
my_pi.mcp.client —— MCP 客户端（stdio 传输）

通过stdio子进程连接一个 MCP 服务器：
拉起服务器进程 → initialize 握手 → tools/list 发现工具 → tools/call 调用
"""

import json
import subprocess
import threading

from dataclasses import dataclass

# 本客户端支持的 MCP 协议版本（MCP 官方用日期当版本号，不是"日期数据"，升级协议时改这里）
MCP_PROTOCOL_VERSION = "2024-11-05"


class McpError(Exception):
    """MCP 通信/协议错误。"""


@dataclass
class McpToolDef:
    """MCP 服务器声明的工具（还没包装成 harness 的 Tool）。"""
    name: str
    description: str
    input_schema: dict


class McpClient:
    """一个 MCP 服务器连接（stdio 子进程）。"""

    def __init__(self, name, command, args=None, env=None, cwd=None, timeout=60):
        self.name = name                      # 服务器名（配置里的键）
        self.timeout = timeout                # 单次请求超时（秒）
        self.server_info = None               # initialize 返回的服务器信息
        self.tools = []                       # list[McpToolDef]（tools/list 之后填充）

        # ① 拉起 MCP 服务器子进程（三根管道：stdin 发命令 / stdout 收响应 / stderr 调试）
        import os
        child_env = {**os.environ, **(env or {})}
        self.proc = subprocess.Popen(
            [command] + (args or []),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=child_env,
            cwd=cwd,
        )

        self._pending = {}                    # id → {"event": Event, "result": 消息}
        self._lock = threading.Lock()
        self._next_id = 1
        self.dead = False                     # 服务器进程是否已退出

        # ② 读线程：逐行收服务器的 JSON-RPC 消息
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

        # ③  stderr 排水线程——stderr=PIPE 不读会阻塞服务器写日志，
        #    缓冲区(64KB)满后整个 server 卡死、所有请求超时。这里读掉并丢弃（可留最近一行做诊断）。
        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr_thread.start()

    def _drain_stderr(self):
        """读掉 stderr 防止管道阻塞；保留最近一行供诊断。"""
        self.last_stderr_line = ""
        try:
            for raw in self.proc.stderr:
                line = raw.decode("utf-8", errors="replace").strip()
                if line:
                    self.last_stderr_line = line[-300:]
        except Exception:
            pass

    # ---------- 通信底层 ----------
    def _read_loop(self):
        """读线程：逐行解析服务器的消息，按 id 唤醒等待者。
        循环结束（服务器退出/EOF）时，快速失败所有 pending 请求——
        不让它们熬满 60 秒超时。"""
        try:
            for raw in self.proc.stdout:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue                      # 非协议行，忽略

                mid = msg.get("id")
                if mid is None:
                    continue                      # 通知（无 id）——v1 不处理

                with self._lock:
                    waiter = self._pending.pop(mid, None)
                if waiter is not None:
                    waiter["result"] = msg
                    waiter["event"].set()         # 唤醒等待的请求
        finally:
            # EOF/异常退出：快速失败所有等待中的请求
            self.dead = True
            with self._lock:
                pending = list(self._pending.items())
                self._pending.clear()
            for mid, waiter in pending:
                err = {"jsonrpc": "2.0", "id": mid, "error": {
                    "code": -1,
                    "message": (f"MCP 服务器进程已退出"
                                f"（{getattr(self, 'last_stderr_line', '')[:200]}）")}}
                waiter["result"] = err
                waiter["event"].set()

    def _send(self, obj):
        """写一行 JSON 给服务器（加锁保护 stdin）。"""
        with self._lock:
            self.proc.stdin.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            self.proc.stdin.flush()

    def _request(self, method, params=None):
        """
        发一个 JSON-RPC 请求并等响应（阻塞，带超时）。
        返回 result；服务器返回 error 时抛 McpError。
        进程已死时快速失败（不白等超时）。
        """
        if self.dead:
            raise McpError(
                f"MCP 服务器进程已退出，无法调用 {method}。"
                f"（最后输出：{getattr(self, 'last_stderr_line', '')[:200]}）")
        with self._lock:
            mid = self._next_id
            self._next_id += 1
            waiter = {"event": threading.Event(), "result": None}
            self._pending[mid] = waiter

        self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})

        if not waiter["event"].wait(self.timeout):
            with self._lock:
                self._pending.pop(mid, None)
            raise McpError(f"MCP 请求超时（{method}，等了 {self.timeout} 秒）")

        resp = waiter["result"]
        if "error" in resp:
            err = resp["error"]
            raise McpError(f"MCP 错误（{method}）: {err.get('message', err)}")
        return resp.get("result", {})

    def _notify(self, method, params=None):
        """发一个通知（无 id，不需要响应）。"""
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    # ---------- MCP 协议 ----------
    def start(self):
        """initialize 握手 + 发 initialized 通知。返回服务器信息。"""
        import my_pi
        result = self._request("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,   # 本客户端支持的 MCP 协议版本（固定，非项目版本）
            "capabilities": {},
            "clientInfo": {"name": "my-pi-harness", "version": getattr(my_pi, "__version__", "0")},
        })
        self.server_info = result.get("serverInfo", {})
        self._notify("notifications/initialized")
        return result

    def list_tools(self):
        """tools/list：发现服务器提供哪些工具。返回 list[McpToolDef]。"""
        result = self._request("tools/list")
        self.tools = [
            McpToolDef(
                name=t.get("name", ""),
                description=t.get("description", ""),
                input_schema=t.get("inputSchema", {}),
            )
            for t in result.get("tools", [])
        ]
        return self.tools

    def call_tool(self, name, arguments):
        """
        tools/call：调用服务器的工具。
        返回 (文本, is_error)。
        """
        result = self._request("tools/call", {"name": name, "arguments": arguments})
        texts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        return "\n".join(texts), bool(result.get("isError", False))

    def shutdown(self):
        """终止服务器子进程（terminate → 等一会儿 → 必要时 kill，防僵尸进程）。"""
        try:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)     # 等它退出（防僵尸）
            except Exception:
                self.proc.kill()              # 还不退 → 强杀
                try:
                    self.proc.wait(timeout=2)
                except Exception:
                    pass
        except Exception:
            pass
