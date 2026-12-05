"""
my_pi.cli —— 命令行交互入口

它是整个项目的"总装配车间"——把散装的零件（LLM、工具、门禁、记忆、会话……）组装成一台能跑的 agent，并启动两种运行模式。

让 agent 能在终端里像 pi 一样对话：
  python -m my_pi
支持：连续对话、流式显示、工具调用展示、/exit /reset 命令。
"""

import os
import sys

# 修 Windows 终端中文乱码，Windows 中文系统的终端默认编码是 GBK（不是 UTF-8）
# 当 Python 往终端 print 中文时：程序内部是 UTF-8 字符串，终端按 GBK 解码 → 乱码
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from my_pi.llm import LLM, Config
from my_pi.llm.events import TEXT_DELTA, ERROR, TURN_END, TOOL_RESULT
from my_pi.core.agent import Agent
from my_pi.tools.registry import ToolRegistry
from my_pi.tools import register_builtin_tools
from my_pi.session.session import Session
from my_pi.paths import project_root

def load_api_key(provider="deepseek"):
    """从项目根目录的 .env 读对应 provider 的 key（委托给 config 层实现）。"""
    from my_pi.llm.config import load_api_key_for
    try:
        return load_api_key_for(provider)
    except ValueError as e:
        raise SystemExit(f"❌ {e}")


def resolve_provider(explicit=None):
    """决定用哪家：显式参数 > 环境变量 MY_PI_PROVIDER > 默认 deepseek。"""
    if explicit:
        return explicit
    env = os.environ.get("MY_PI_PROVIDER", "").strip().lower()
    if env:
        return env
    return "deepseek"


def load_mcp_tools():
    """
    如果项目根目录有 mcp.json，加载 MCP 外部工具。
    返回 (MCPTool 列表, manager)。失败不抛异常（MCP 挂了不影响 agent 启动）。
    """
    root = project_root()
    mcp_path = os.path.join(root, "mcp.json")
    if not os.path.exists(mcp_path):
        return [], None
    try:
        from my_pi.mcp.manager import MCPManager
        manager = MCPManager(mcp_path)
        mcp_tools, errors = manager.start_all()
        for e in errors:
            print(f"⚠ [MCP] {e}", file=sys.stderr)
        if mcp_tools:
            print(f"[MCP] 已加载 {len(mcp_tools)} 个外部工具", file=sys.stderr)
        return mcp_tools, manager
    except Exception as e:
        print(f"⚠ [MCP] 加载失败: {e}", file=sys.stderr)
        return [], None


def build_tools_and_hooks(provider="deepseek"):
    """
    组装工具集 + 安全钩子（CLI 和 RPC 共用）。
    返回 (registry, gate)。编码工具的门禁作为 hooks 注入 agent。
    """
    from my_pi.tools.coding import register_coding_tools
    from my_pi.codemode import register_codemode
    root = project_root()
    registry = register_builtin_tools(ToolRegistry())
    count, gate = register_coding_tools(registry, workspace_root=root)   # write/edit/ls/bash/grep/find + PermissionGate
    register_codemode(registry, workspace_root=root)     # codemode: run_python

    # ⭐ Skills：加载技能目录 + 注册 use_skill 工具（渐进式披露）
    from my_pi.core.skills import SkillManager
    from my_pi.tools.skills_tool import UseSkillTool
    skills_dir = os.path.join(root, "skills")
    skill_manager = SkillManager(skills_dir if os.path.isdir(skills_dir) else None)  # 扫描 skills/ 目录
    if skill_manager.names():
        registry.register(UseSkillTool(skill_manager))  # 有技能才注册 use_skill 工具

    # 子代理工具：dispatch_subagent（单个）+ dispatch_parallel（并行多个）
    # 子 agent 的工具集 = 除 dispatch 系列之外的全部工具（防递归套娃）
    from my_pi.tools.subagent_tool import DispatchSubagentTool, DispatchParallelTool
    from my_pi.core.subagents import Subagent
    from my_pi.llm import LLM, Config

    sub_tools = ToolRegistry()
    for name in registry.names():
        if name.startswith("dispatch") or name.startswith("mcp__"):
            continue
        sub_tools.register(registry.get(name))

    subagent_cfg = Subagent(
        name="general",
        description="通用子代理，能读文件/搜索/执行命令完成独立子任务",
        system_prompt="你是一个专注完成指定子任务的助手。用工具把任务做完，最后给简洁总结。",
    )
    llm = LLM(Config(api_key=load_api_key(provider)))
    registry.register(DispatchSubagentTool(llm, subagent_cfg, sub_tools, hooks=gate))
    registry.register(DispatchParallelTool(llm, subagent_cfg, sub_tools, hooks=gate))

    # 异步子任务（任务级编排）：dispatch_async + check_tasks
    from my_pi.core.subagent_tasks import SubagentTaskManager
    from my_pi.tools.async_task_tool import DispatchAsyncTool, CheckTasksTool
    task_manager = SubagentTaskManager(llm, subagent_cfg, sub_tools)
    registry.register(DispatchAsyncTool(task_manager))
    registry.register(CheckTasksTool(task_manager))

    # 任务看板（task_store/task_tool）+ 后台任务（background）
    # 作用：给 agent 一个 TODO 清单管理能力。
    from my_pi.core.task_store import TaskStore
    from my_pi.tools.task_tool import CreateTaskTool, UpdateTaskTool, ListTasksTool, DeleteTaskTool
    from my_pi.core.background import BackgroundRunner
    from my_pi.tools.background_tool import BackgroundRunTool, BackgroundPollTool
    task_store = TaskStore(os.path.join(root, "sessions", "tasks.json"))
    background = BackgroundRunner(workdir=root)
    registry.register(CreateTaskTool(task_store)) # 建任务
    registry.register(UpdateTaskTool(task_store)) # 改状态
    registry.register(ListTasksTool(task_store))
    registry.register(DeleteTaskTool(task_store)) # 看看板
    registry.register(BackgroundRunTool(background))
    registry.register(BackgroundPollTool(background))

    # 长期记忆（MemoryStore + add/remove 工具）
    from my_pi.core.memory import MemoryStore
    from my_pi.tools.memory_tool import AddMemoryTool, RemoveMemoryTool, ListMemoryTool, ClearMemoryTool
    memory_store = MemoryStore(os.path.join(root, "memory")) 
    registry.register(AddMemoryTool(memory_store))  # 创建记忆存储，数据存到 项目根/memory/MEMORY.md
    registry.register(RemoveMemoryTool(memory_store))
    registry.register(ListMemoryTool(memory_store))
    registry.register(ClearMemoryTool(memory_store))

    total = len(registry.names())
    print(f"[工具] {total} 个就绪：文件读写/编辑 · 命令执行 · 代码搜索 · Python 沙箱 · "
          f"子代理协作 · 任务清单 · 长期记忆 · 危险命令拦截", file=sys.stderr)
    return registry, gate, skill_manager, memory_store

# CLI 启动时打印的欢迎页
def print_welcome(llm, tools, session):
    """打印欢迎信息。"""
    print("=" * 56)
    print(" my-pi-harness".center(56))
    print("=" * 56)
    print(f"  模型：{llm.config.provider}/{llm.config.model}")
    if session is not None:
        print(f"  会话：已加载 {len(session.history())} 条历史")
    print("  命令：/exit 退出   /reset 清空对话")
    print("=" * 56)

# CLI 模式下"跑一轮对话 + 把过程实时显示出来"的函数——CLI 的流式渲染器。
def display_events(agent, user_input):
    print("▍ ", end="", flush=True)
    _root = project_root()
    for event in agent.prompt_stream(user_input, workspace_root=_root):
        # 文字增量：模型生成一个字就打印一个字（end="" 不换行，连起来）→ 这就是"打字机效果"。
        if event.type == TEXT_DELTA:
            print(event.text, end="", flush=True)          # 逐字显示
        elif event.type == TOOL_RESULT:
            print(f"\n   🔧 {event.text}", end="", flush=True)   # 工具调用
        elif event.type == ERROR:
            print(f"\n   ❌ 出错：{event.error}", end="", flush=True)
        elif event.type == TURN_END:
            pass
    print()      # 最后换行


def _setup_agent(provider=None):
    """
    装配一个可用的 Agent（CLI 和 RPC 两个入口共用）。
    provider 不传时：环境变量 MY_PI_PROVIDER > 默认 deepseek。
    返回 (agent, mcp_manager, session)。
    CLI / RPC 共用此函数，保证两种模式的能力完全一致（工具/MCP/记忆/会话都不分裂）。
    """
    api_key = load_api_key(provider)
    llm = LLM(Config(api_key=api_key, provider=provider))
    print(f"[模型] {llm.config.provider}/{llm.config.model}（{llm.config.base_url}）", file=sys.stderr)
    tools, gate, skill_manager, memory_store = build_tools_and_hooks(provider)

    # MCP 外部工具（mcp.json 存在时加载；警告走 stderr）
    mcp_tools, mcp_manager = load_mcp_tools()
    for t in mcp_tools:
        tools.register(t)

    # 注册退出钩子：程序退出时关掉 MCP 子进程（防僵尸残留；atexit 兜住异常退出）
    if mcp_manager is not None:
        import atexit
        atexit.register(mcp_manager.shutdown_all)

    # CLI 和 RPC 共用同一个会话文件 sessions/cli.jsonl——所以你在 CLI 聊的内容，TUI 里也能看到（共享历史）。
    root = project_root()
    session = Session.load(os.path.join(root, "sessions", "cli.jsonl"))

    agent = Agent(llm, tools=tools, session=session, hooks=gate,
                  skill_manager=skill_manager, memory_store=memory_store)
    return agent, mcp_manager, session


def main_rpc(provider=None):
    """
    无头模式入口：python -m my_pi --rpc
    stdout 从此只输出协议 JSON（任何多余打印都会破坏协议）。
    就绪信息打到 stderr（stderr 不属于协议通道）。
    """
    agent, mcp_manager, _session = _setup_agent(resolve_provider(provider))

    # 就绪信号走 stderr（前端可以靠它判断内核已加载）
    print("RPC server ready", file=sys.stderr, flush=True)

    from my_pi.rpc.server import RpcServer
    server = RpcServer(agent)
    try:
        server.run_stdio()   # ⭐ 阻塞在这里，进入服务循环
    finally:
        # ⭐ 正常退出路径也显式清理（atexit 兜底异常退出；这里保证顺序）
        if mcp_manager is not None:
            mcp_manager.shutdown_all()


def main(provider=None):
    agent, mcp_manager, session = _setup_agent(resolve_provider(provider))

    print_welcome(agent.llm, agent.tools, session)

    # 主循环
    try:
        while True:
            try:
                user_input = input("\n❯ ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见Bye。")
                break

            if not user_input:
                continue

            # 命令处理
            if user_input in ("/exit", "/quit", "exit", "quit"):
                print("再见Bye。")
                break
            if user_input == "/reset":
                agent.reset()
                print("（对话已清空）")
                continue

            # 正常对话
            display_events(agent, user_input)
    finally:
        # ⭐ 正常退出路径也显式清理（atexit 兜底异常退出；这里保证顺序）
        if mcp_manager is not None:
            mcp_manager.shutdown_all()


if __name__ == "__main__":
    main()
