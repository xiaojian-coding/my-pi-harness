"""
my_pi.core.loop —— 整个项目的心脏
loop.py是 ReAct 循环的完整实现。其他文件都是零件，这个是"让 agent 真正运转"的引擎。

让"模型 → 工具 → 结果 → 再模型"循环转起来，直到模型不再要工具。
中间处理取消、插话、自动续写、工具历史自愈、并发执行、用量上报。
"""

import threading

from my_pi.llm.events import (TEXT_DELTA, REASONING_DELTA, DONE, ERROR, TURN_END,
                              TOOL_RESULT, TOOL_START, USAGE, STEERING, FOLLOWUP,
                              TURN_END_REASON, Event, turn_end_event, error_event)
from my_pi.core.tool_history import sanitize_in_place


class CancellationToken:
    """
    取消令牌（线程安全）。agent.cancel() 触发，循环在安全点检查并退出。
    协作式取消：不硬杀线程，在"调模型前/每片流式/每个工具前"检查。
    """

    def __init__(self):
        self._event = threading.Event()

    def cancel(self):
        self._event.set()  # 触发

    def wait(self, timeout=None):
        """等待 timeout 秒；若期间被取消则提前返回。
        供 provider 重试等待使用（Event.wait 可被打断）。返回 True 表示"已取消"。"""
        return self._event.wait(timeout)

    @property
    def cancelled(self):
        return self._event.is_set()


def _cancelled(token):
    return token is not None and token.cancelled


# 自动续写：最多续几次（防 length 死循环烧钱）
MAX_CONTINUE = 3


def _auto_continue(llm, messages, tool_specs, first_msg, cancellation):
    """
    自动续写（生成器）：模型回答太长因 length 截断时，反复追加"继续"拼接完整回答。
    - 把已生成内容作为 assistant 历史，发"继续"提示，模型接着写
    - 拼接 content（不重复）
    - 最多 MAX_CONTINUE 次
    yield 事件（text_delta 增量给前端），最终 return 合并后的 Response。
    """
    full_content = first_msg.content
    final_msg = first_msg
    count = 0

    while count < MAX_CONTINUE and not _cancelled(cancellation):
        count += 1
        # 把已生成内容放进历史，并提示接着写（⭐ try/finally 保证临时消息一定清理）
        messages.append({"role": "assistant", "content": full_content})
        messages.append({"role": "user",
                         "content": "（你的上一条回答因长度限制被截断了，请从中断处直接继续，"
                                    "不要重复已经写过的内容，也不要重新开头。）"})
        try:
            cont_msg = None
            for event in llm.stream(messages, tools=tool_specs, cancellation=cancellation):
                if _cancelled(cancellation):
                    return final_msg
                if event.type == TEXT_DELTA:
                    yield event
                elif event.type == REASONING_DELTA:
                    yield event
                elif event.type == ERROR:
                    return final_msg            # 续写出错 → 保留已生成的，不再续
                elif event.type == DONE:
                    cont_msg = event.response
                    # ⭐ 续写调用的 usage 也上报
                    u = getattr(cont_msg, "usage", None) or {}
                    if u.get("total_tokens") or u.get("prompt_tokens"):
                        yield Event(type=USAGE, usage=u)

            if cont_msg is None:
                break
            # 拼接（简单拼接；模型被要求不重复）
            full_content += cont_msg.content
            # 合并成一个 Response（保留最后的 stop_reason 判断是否还要续）
            from my_pi.llm.models import Response
            final_msg = Response(
                content=full_content,
                tool_calls=cont_msg.tool_calls or final_msg.tool_calls,
                stop_reason=cont_msg.stop_reason,
                reasoning_content=final_msg.reasoning_content + cont_msg.reasoning_content,
                usage=cont_msg.usage or final_msg.usage,
            )
        finally:
            # ⭐ 无论成功/错误/取消，都清理临时 append 的两条消息（防污染历史）
            messages.pop()      # 去掉"继续"提示
            messages.pop()      # 去掉临时 assistant

        if cont_msg is None:
            break
        if cont_msg.stop_reason != "length" or cont_msg.tool_calls:
            break                       # 写完了 / 要调工具了 → 停止续写

    return final_msg


def _run_single_tool(tools, hooks, tc, cancellation):
    """
    执行单个工具调用，返回 dict：
      {message: 要 append 的 tool 消息, events: [tool_start?, tool_result]}
    """
    import json
    import time as _time
    from my_pi.tools.base import ToolResult

    tool_call = {"id": tc.id, "function": {"name": tc.name, "arguments": tc.arguments}}

    # 取消检查点：工具执行前
    if _cancelled(cancellation):
        msg = {"role": "tool", "tool_call_id": tc.id,
               "content": "[已取消] 用户中断了本次执行。"}
        return {"message": msg,
                "events": [Event(type=TOOL_RESULT, text=f"{tc.name}: [已取消]", duration_ms=0)]}

    # 钩子（权限门禁）
    blocked_reason = None
    if hooks is not None:
        try:
            args = json.loads(tc.arguments) if tc.arguments else {}
        except json.JSONDecodeError:
            args = {}
        blocked_reason = hooks.run_before_tool_call(tc.name, args)

    if blocked_reason:
        result = ToolResult(f"操作被拦截：{blocked_reason}", is_error=True)
        _ms = 0
    else:
        _t0 = _time.time()
        result = tools.execute(tool_call)  # 真正执行
        _ms = int((_time.time() - _t0) * 1000)

    return {"message": result.to_message(tc.id),
            "events": [Event(type=TOOL_RESULT,
                             text=f"{tc.name}: {str(result.content)[:100]}",
                             duration_ms=_ms if not blocked_reason else 0)]}


def _execute_tool_batch(tools, hooks, tool_calls, cancellation):
    """
    分级执行一批工具调用，按【原顺序】返回结果列表。
    - 全部工具都 safe（只读）且 >1 个 → 并行（ThreadPoolExecutor）
    - 否则（含非安全工具）→ 整批串行

    只读工具（读文件/搜索）可以并行 → 快
    写工具（写文件/执行命令）必须串行 → 防冲突（两个写同时改文件会乱）

    每个元素：{message, events}，events 里先用 tool_start（前端显示"运行中"）再 tool_result。
    调用方负责 yield 事件。
    """
    from concurrent.futures import ThreadPoolExecutor

    # 判断是否可并行：所有工具都存在且 safe
    all_safe = True
    for tc in tool_calls:
        tool = tools.get(tc.name) if tools else None
        if tool is None or not getattr(tool, "safe", False):
            all_safe = False
            break

    can_parallel = all_safe and len(tool_calls) > 1

    # 预先发 tool_start 事件（并行时一次性全发；串行时也在各自执行前发）
    # 这里先计算每个调用的结果，再统一组装 start+result 事件
    if can_parallel:
        results = [None] * len(tool_calls)
        with ThreadPoolExecutor(max_workers=min(4, len(tool_calls))) as pool:
            futs = {pool.submit(_run_single_tool, tools, hooks, tc, cancellation): i
                    for i, tc in enumerate(tool_calls)}
            for fut, i in futs.items():
                results[i] = fut.result()
    else:
        results = [_run_single_tool(tools, hooks, tc, cancellation) for tc in tool_calls]

    # 给每个结果前面补一个 tool_start 事件（前端据此建"运行中"卡片）
    out = []
    for tc, r in zip(tool_calls, results):
        start_ev = Event(type=TOOL_START, text=tc.name)
        out.append({"message": r["message"], "events": [start_ev, r["events"][0]],
                    "tool_name": tc.name})
    return out


def run_loop(llm, messages, tools, hooks=None, message_queue=None, max_turns=10,
             cancellation=None):
    """
    整个项目的引擎——ReAct 循环的主函数。
    完整 ReAct 循环：让"模型 → 工具 → 结果 → 再模型"转起来，直到模型不再要工具。
    """
    tool_specs = tools.all_specs() if tools else None # 取工具规格
    turn = 0

    # 自愈：进循环前先修复破碎的工具历史（孤儿 tool_call / 孤儿结果）
    sanitize_in_place(messages)

    # 外层循环：followup 可以"续命"重新进入
    while True:
        # ===== 内层循环：ReAct 轮次 =====
        more_work = True
        assistant_msg = None      # 每进入内层先重置（防止 before_turn 跳过时内层结束引用未赋值）
        while more_work:   
            turn += 1
            if turn > max_turns:
                yield turn_end_event(None)
                return   # 超轮数 → 停

            # 取消检查点 1：每轮开始
            if _cancelled(cancellation):
                yield turn_end_event(None)
                return

            # 每轮开始：检查 steering 队列，有就插入历史
            if message_queue is not None and message_queue.has_steering():  # 运行中插话
                for content in message_queue.drain_steering():
                    messages.append({"role": "user", "content": f"[用户即时插话]{content}"})
                    yield Event(type=STEERING, text=content)   # 通知上层

            # 钩子：每轮调模型前；返回非 None 表示"跳过本轮"（如预算耗尽）
            if hooks is not None and hasattr(hooks, "run_before_turn"):
                skip = hooks.run_before_turn(turn, messages)
                if skip:
                    # 真正跳过本轮：不调模型，直接结束整个内层循环
                    yield Event(type=TURN_END_REASON, text=str(skip))
                    more_work = False
                    break

            # ① 调模型（流式；取消时中途停，已生成的正文保留在事件里）
            assistant_msg = None
            interrupted_stream = False
            for event in llm.stream(messages, tools=tool_specs, cancellation=cancellation):
                if _cancelled(cancellation):
                    interrupted_stream = True
                    break
                if event.type == TEXT_DELTA:
                    yield event
                elif event.type == REASONING_DELTA:
                    yield event                     # 思维链增量：透传给上层
                elif event.type == ERROR:
                    # 钩子：出错
                    if hooks is not None and hasattr(hooks, "run_on_error"):
                        hooks.run_on_error(event.error)
                    yield event
                    return
                elif event.type == DONE:
                    assistant_msg = event.response  # 拿到完整回复
                    # 修复：每次模型调用完成都上报 usage（ReAct 多轮时全统计，不再只算最后一轮）
                    u = getattr(assistant_msg, "usage", None) or {}
                    if u.get("total_tokens") or u.get("prompt_tokens"):
                        yield Event(type=USAGE, usage=u)

            if interrupted_stream and assistant_msg is None:
                # 流被取消且还没拿到完整回复 → 历史保持完整（不加半截消息），干净结束
                yield turn_end_event(None)
                return

            # assistant_msg 为 None（空流/异常/无 DONE）→ 不能 to_message 崩
            if assistant_msg is None:
                yield error_event("模型未返回有效响应（空流或无 DONE）")
                yield turn_end_event(None)
                return

            # 自动续写：输出因 length 被截断时，追加"继续"再让模型说下去
            if (assistant_msg.stop_reason == "length"
                    and not assistant_msg.tool_calls):
                assistant_msg = yield from _auto_continue(
                    llm, messages, tool_specs, assistant_msg, cancellation)

            # ② 记历史
            messages.append(assistant_msg.to_message().to_dict())

            # ③ 没有工具调用 → 内层循环结束
            if not assistant_msg.tool_calls:
                more_work = False
                break

            # ④ 有工具调用 → 分级并发执行
            #    安全(只读)工具并行；含任一非安全工具则整批降级串行（保守，防冲突）
            for r in _execute_tool_batch(tools, hooks, assistant_msg.tool_calls, cancellation):
                messages.append(r["message"])
                yield r["events"][0]
                if len(r["events"]) > 1:
                    yield r["events"][1]
                # 钩子：工具执行后（观测/改写结果）
                if hooks is not None and hasattr(hooks, "run_after_tool_call"):
                    hooks.run_after_tool_call(r.get("tool_name", ""), r["message"].get("content"))

            if _cancelled(cancellation):
                # 工具阶段被取消 → 不再要最终回答，直接收尾
                if hooks is not None and hasattr(hooks, "run_after_turn"):
                    hooks.run_after_turn(turn, assistant_msg)
                yield turn_end_event(assistant_msg)
                return

        # ===== 内层结束： yield 最终回答 =====
        # 钩子：每轮结束后
        if hooks is not None and hasattr(hooks, "run_after_turn"):
            hooks.run_after_turn(turn, assistant_msg)
        yield turn_end_event(assistant_msg)

        # 内层结束后：检查 followup 队列，有就"续命"继续跑
        if message_queue is not None and message_queue.has_followup():
            for content in message_queue.drain_followup():
                messages.append({"role": "user", "content": f"[用户追加任务]{content}"})
                yield Event(type=FOLLOWUP, text=content)
            continue      # 外层循环继续（重新进内层）
        break             # 没有 followup，真正结束
