"""
my_pi.core.tool_history —— 工具历史修复（自愈）

API 的硬性规则：对话历史里的工具调用必须严格配对：
    assistant: 我要调工具（tool_calls: [{id:"t1", name:"read_file", ...}]）
    必须紧跟tool: 工具结果（tool_call_id:"t1", content:"..."）    ← id 必须对得上
如果不成对（用户中断、消息截断、压缩切坏了组），DeepSeek/OpenAI 会返回 400。

本模块做两件事：
  1. 孤儿 tool_call（assistant 声明了调用但没有结果）→ 合成"已取消/无结果"的 tool 消息补上
  2. 孤儿 tool 结果（tool 消息找不到对应的调用）→ 丢弃
修完后历史重新配对，API 不再报 400。
"""

# 合成的占位结果（模型看到它就知道这个调用没跑成）
CANCELLED_RESULT = "[已中断] 该工具调用未执行完成，无结果。"


def repair_tool_history(messages):
    """
    修复工具历史，返回 (新列表, 是否有改动)。
    messages 是 dict 列表（agent.messages）。
    """
    changed = False
    out = []
    # 当前组里"还没等到结果"的 tool_call id 集合
    pending_ids = []

    for msg in messages:
        role = msg.get("role")

        if role == "assistant":
            # 新 assistant：先把上一组没闭合的 tool_call 补上合成结果
            if pending_ids:
                for tid in pending_ids:
                    out.append({"role": "tool", "tool_call_id": tid, "content": CANCELLED_RESULT})
                pending_ids = []
                changed = True
            out.append(msg)
            for tc in msg.get("tool_calls") or []:   # 记下这次 assistant 声明的调用
                tid = tc.get("id")
                if tid:
                    pending_ids.append(tid)
            continue

        if role == "tool":
            tid = msg.get("tool_call_id")  
            if tid in pending_ids:  # 有对应调用 → 保留
                out.append(msg)
                pending_ids.remove(tid)  # 闭合
            else:
                # 孤儿结果（找不到对应的调用）→ 丢弃
                changed = True
            continue

        # 其他角色（user/system）：先闭合上一组，再原样保留
        if pending_ids:
            for tid in pending_ids:
                out.append({"role": "tool", "tool_call_id": tid, "content": CANCELLED_RESULT})
            pending_ids = []
            changed = True
        out.append(msg)

    # 结尾还有没闭合的 → 补合成结果
    if pending_ids:
        for tid in pending_ids:
            out.append({"role": "tool", "tool_call_id": tid, "content": CANCELLED_RESULT})
        changed = True

    return out, changed


def sanitize_in_place(messages):
    """原地修复（只有真有改动才改写列表）。返回是否改了。"""
    repaired, changed = repair_tool_history(messages)
    if changed:
        messages[:] = repaired
    return changed
