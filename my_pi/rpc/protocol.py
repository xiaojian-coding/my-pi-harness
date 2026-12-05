"""
my_pi.rpc.protocol —— RPC 协议定义

定义：有哪些方法（别人能调什么）、有哪些事件（我们会吐什么）、
以及"内部 Event 对象 → 协议 JSON"的转换。
"""

from my_pi.llm.events import (TEXT_DELTA, ERROR, TURN_END, TOOL_RESULT, USAGE,
                              REASONING_DELTA, RETRY, TOOL_START, STEERING, FOLLOWUP)

# ============================================================
# 方法名：别人能调用我们哪些"函数"
# ============================================================
METHOD_PROMPT = "prompt"                # 发一条用户消息，触发 agent 跑
METHOD_STEER = "steer"                  # 即时转向（agent 运行时插话）
METHOD_FOLLOW_UP = "follow_up"          # 排队追问（本轮结束后追加任务）
METHOD_RESET = "reset"                  # 清空对话
METHOD_GET_MESSAGES = "get_messages"    # 拿当前对话历史
METHOD_GET_STATE = "get_state"          # 拿当前状态（模型/工具/消息数）
METHOD_LIST_MODELS = "list_models"      # 列出可用模型
METHOD_SET_MODEL = "set_model"          # 切换模型
METHOD_LIST_SESSIONS = "list_sessions"  # 列出历史会话
METHOD_LOAD_SESSION = "load_session"    # 加载/切换会话
METHOD_GET_SETTINGS = "get_settings"    # 读取完整设置/状态（供 /settings 面板）
METHOD_GET_THINKING = "get_thinking"    # 读取思考模式状态
METHOD_SET_THINKING = "set_thinking"    # 设置思考模式（开关+档位）
METHOD_COMPACT = "compact"              # 手动触发上下文压缩
METHOD_SET_NAME = "set_name"            # 给当前会话命名
METHOD_GET_STATUS = "get_status"        # 详细状态（供 /status）
METHOD_CANCEL = "cancel"                # 取消当前正在运行的对话
METHOD_GET_TRACE = "get_trace"          # 取事件追踪（调试用，已脱敏）
METHOD_TREE = "tree"                    # 查看会话树（条目列表 + 当前分支）
METHOD_FORK = "fork"                    # 回退/分叉到某个历史条目
METHOD_SHUTDOWN = "shutdown"            # 关闭服务


# ============================================================
# 事件名：我们会往外吐哪些"通知"
# ============================================================
EVENT_RUN_END = "run_end"               # 一轮 prompt 彻底结束（RPC 层自有信号）


def event_to_dict(event):
    """
    把内部 Event 对象转成"协议 dict"（能 json.dumps 的朴素类型）。
    输出格式：{"type": "event", "event": 事件名, ...附加字段}
    """
    d = {"type": "event", "event": event.type}

    if event.type == TEXT_DELTA:
        d["text"] = event.text                       # 文字增量
    elif event.type == REASONING_DELTA:
        d["text"] = event.text                       # 思维链增量（思考模式）
    elif event.type == RETRY:
        d["text"] = event.text                       # 重试通知
        d["error"] = event.error                     # 触发重试的原始错误
    elif event.type == TOOL_START:
        d["text"] = event.text                       # 工具名（开始执行）
    elif event.type == USAGE:
        d["usage"] = event.usage                     # 用量事件（P1-2：每次模型调用完成）
    elif event.type == TOOL_RESULT:
        d["text"] = event.text                       # 工具调用摘要（loop 造的）
        d["duration_ms"] = getattr(event, "duration_ms", 0)   # 工具耗时
    elif event.type == STEERING:
        d["text"] = event.text                       # 插话被插入的通知
    elif event.type == FOLLOWUP:
        d["text"] = event.text                       # 追加任务被插入的通知
    elif event.type == ERROR:
        d["error"] = event.error                     # 出错信息
    elif event.type == TURN_END:
        # 一轮结束：把 AI 的最终回答带给前端（response 可能是 None：超轮数时）
        d["content"] = event.response.content if event.response is not None else ""
    return d


def response_line(rid, ok=True, result=None, error=None):
    """
    构造一条"响应"（回复某次请求）。
    rid 是请求里的 id——响应必须带同一个 id，对方才知道"这是回复我哪次调用"。
    """
    d = {"type": "response", "id": rid, "ok": ok}
    if result is not None:
        d["result"] = result
    if error is not None:
        d["error"] = error
    return d
