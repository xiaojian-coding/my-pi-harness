"""
my_pi.session.compaction —— 上下文压缩（前缀保护压缩）

问题：对话越来越长 → 超出模型窗口（如 128k/1M token）→ 调模型会报错。
办法：把旧对话压缩成摘要（保留最近的一部分，前面的总结成一段话）。

核心思想（KV 缓存经济学）：
  LLM API 会对"消息前缀"做 KV 缓存——前缀完全相同才命中（省钱+提速）。
  所以压缩的黄金法则：绝不改动"已压缩区"的任何字节！
    - 消息 0（system）永不触碰
    - 旧摘要消息永不改写，只在其后追加新摘要
    - 每次压缩只替换 [上次摘要之后 .. 新切点) 这一段
  这样前缀始终逐字节一致，缓存持续命中。

另外：
  - 切点做"工具组对齐"：尾部不能以 tool 结果开头（会孤儿化 → 400）
  - 压缩摘要由模型生成，失败时兜底不中断
"""

# 4 个字符 ≈ 1 个 token, 常用的粗略估计（英文字符）
# 中文实际更接近 1 字符 ≈ 1 token，所以这个估算对中文偏小（会低估）
CHARS_PER_TOKEN = 4          


def find_cut_index(messages, keep_recent_ratio=0.3, start=0):
    """
    在压缩时决定"从哪里切开"——切点之前压缩成摘要，切点之后保留原文。
    """
    if len(messages) - start <= 2:
        return start                 # 可压区只有 ≤2 条，没意义，区内太少不压

    span = len(messages) - start  # 可压缩区的总长度
    keep_count = max(2, int(span * keep_recent_ratio))  # 保留最近 30%（至少留 2 条）
    cut_index = len(messages) - keep_count  # 切点 = 总数 - 要保留的

    # 工具组对齐（两方向）：
    # 1) 尾部不能以 tool 结果开头（否则孤儿结果 → 400）→ 往后跳过 tool 结果
    # 2) 但也不能越过 assistant(tool_calls) 的结果（把整组留尾部）→ 往前回退
    while cut_index < len(messages) and messages[cut_index].get("role") == "tool":
        cut_index += 1               # 尾部不以 tool 开头
    while cut_index - 1 > start and messages[cut_index - 1].get("role") == "tool":
        cut_index -= 1               # 尾部不以 tool 开头（再保险）
    return max(cut_index, start)


def _make_summary_msg(summary_text):
    return {
        "role": "user",
        # 用 user 角色（而非 system）：很多 OpenAI 兼容 API 要求 system 只能出现在开头，
        # 压缩后的摘要若放 system 会出错，所以务实用 user；但明确标注"这是摘要/不是新请求"，
        # 避免模型把它误当成一个用户任务去执行。
        "content": (
            "【以下是之前对话的摘要，仅作为背景信息。它不是新的用户请求，"
            "请结合之后的用户消息继续对话：】\n\n" + summary_text
        ),
    }


SUMMARY_PROMPT = """请把下面的对话压缩成一段简洁的摘要，作为后续对话的背景。要求：
1. 用户的目标 / 任务是什么（当前在做什么）
2. 已完成的关键操作和结果（特别是：修改/创建了哪些文件、执行了什么命令、得到了什么关键数据或报错）
3. 关键决定、结论，以及用户明确表达的偏好或约束
4. 当前进展到哪一步、下一步待办是什么
5. 保留必要的具体信息（文件路径、变量名、报错信息、数字），不要泛泛而谈

用第三人称客观陈述（如"用户想…／已完成…／下一步…"）。控制在 300 字以内。
对话内容：
{conversation}

直接输出摘要，不要多余的话。"""


def serialize_messages(messages):
    """把消息列表拼成一段文字（给模型看）。"""
    lines = []
    for m in messages:
        role = m.get("role", "?")
        content = m.get("content", "") or ""
        if content:
            lines.append(f"[{role}]: {content}")
        # 工具调用也粗略带上
        if m.get("tool_calls"):
            names = [tc.get("function", {}).get("name", "?") for tc in m["tool_calls"]]
            lines.append(f"[{role} 调用工具]: {', '.join(names)}")
    return "\n".join(lines)


class Compactor:
    """
    压缩器（前缀保护压缩）。

    状态：self.summary_pos —— 当前视图里"最后一条摘要消息"的下标。
      None = 从没压缩过；≥0 = messages[summary_pos] 是摘要（不可再改写）。
    每次压缩替换 [summary_pos+1 .. cut) 为新摘要（追加在下一条），
    之前的所有字节保持不变 → KV 缓存前缀持续命中。
    """

    def __init__(self, llm, max_tokens=None, threshold=0.8):
        self.llm = llm                    # 用来生成摘要的模型
        # max_tokens 不传时，按 llm 的模型真实窗口自动查（防写死 1M 对 128k 模型永不压缩）
        if max_tokens is None:
            from my_pi.llm.config import context_window_for
            model = getattr(getattr(llm, "config", None), "model", "")
            max_tokens = context_window_for(model)
        self.max_tokens = max_tokens      # 模型窗口大小（token）
        self.threshold = threshold        # 触发阈值（0.8 = 80%）
        self.summary_pos = None           # 最后摘要的下标（None=未压缩过）
        # 真实 token 计量：API 返回的 prompt_tokens（比字符估算精确）
        self.last_prompt_tokens = None    # 上一次调用真实的上下文 token 数
        self.last_prompt_chars = None     # 上次调用时的字符数（用于算之后新增消息的量）
        self.last_usage = {}              # 完整 usage（含缓存/成本字段）
        # usage 锚定比例：真实 token / 消息字符数（自适应估算）
        self.token_ratio = None           # 锚定比例（真实 token/字符）

    def reset(self):
        """会话被清空/切换/分叉时调用：摘要边界作废，回到未压缩状态。"""
        self.summary_pos = None           # 摘要边界作废
        self.last_prompt_tokens = None
        self.last_prompt_chars = None     # 一并作废
        self.last_usage = {}
        self.token_ratio = None           # 锚定比例作废（内容变了要重算）

    def report_usage(self, usage, messages=None):
        """
        模型每返回一次 usage 就报告一次：
          1) 记真实上下文 token 数（prompt_tokens）
          2) 用 prompt_tokens / 消息字符数 校准锚定比例（自适应估算）
        """
        if not usage:
            return
        pt = usage.get("prompt_tokens")   # API 返回的真实 token 数
        if isinstance(pt, int) and pt > 0:
            self.last_prompt_tokens = pt
            # 锚定：算出当前内容的真实 token/字符比例
            if messages is not None:
                chars = sum(len(str(m.get("content", ""))) for m in messages)
                if chars > 0:
                    self.token_ratio = pt / chars
                self.last_prompt_chars = chars   # 记下当时字符数（供 current_tokens 算增量）
        self.last_usage = usage

    def _chars(self, messages):
        return sum(len(str(m.get("content", ""))) for m in messages)

    def current_tokens(self, messages):
        """
        取当前上下文 token 数：
          1) 有真实值 → 真实值 + 之后新增消息的估算增量（防新增内容被低估）
          2) 有锚定比例 → 字符 × 真实比例
          3) 都没有 → chars // CHARS_PER_TOKEN 兜底
        """
        if self.last_prompt_tokens is not None:
            # 上次调用的真实 token 对应"当时"的消息；之后可能新增（如工具大结果），
            #    用字符增量估算补上，避免低估导致"该压没压"、下轮超窗 400。
            if self.last_prompt_chars is not None:
                delta = self._chars(messages) - self.last_prompt_chars
                if delta > 0:
                    ratio = self.token_ratio or (1 / CHARS_PER_TOKEN)
                    return self.last_prompt_tokens + int(delta * ratio)
            return self.last_prompt_tokens     # 无增量信息 → 用真实值
        chars = self._chars(messages)
        if self.token_ratio:
            return max(1, int(chars * self.token_ratio))    # ② 锚定比例算
        return chars // CHARS_PER_TOKEN   # ③ 兜底估算

    def estimate_remaining_turns(self, avg_tokens_per_turn):
        """预估上下文还能撑几轮（供状态展示）。"""
        used = self.last_prompt_tokens or 0
        remaining = self.max_tokens * self.threshold - used    # 还能用多少
        if avg_tokens_per_turn and avg_tokens_per_turn > 0:
            return max(0, int(remaining // avg_tokens_per_turn))   # 除以每轮平均 → 还能几轮
        return None

    def maybe_compact(self, messages, cancellation=None):
        """
        如果需要压缩就压缩；不需要就原样返回。
        用真实 prompt_tokens 判断（有则精确，无则估算）。
        """
        tokens = self.current_tokens(messages)
        if tokens <= self.max_tokens * self.threshold:   # 没到 80%
            return messages           # 原样返回（不压）
        return self._do_compact(messages, cancellation=cancellation)

    def force_compact(self, messages, cancellation=None):
        """强制压缩（不管阈值）——供 /compaction 手动触发。"""
        return self._do_compact(messages, cancellation=cancellation)

    def _do_compact(self, messages, cancellation=None):
        """
        前缀保护式压缩：
          可压缩区 = [summary_pos+1 .. cut)（首次是 [1 .. cut)，system 永不动）
          替换该区为新摘要消息；summary_pos 之前的字节原封不动。
          摘要失败返回 None → 调用方放弃压缩（不写坏历史）。
        """
        # 可压缩区起点：首次 = 1（跳过 system）；之后 = 最后摘要的下一条
        region_start = 1 if self.summary_pos is None else self.summary_pos + 1

        cut = find_cut_index(messages, start=region_start)
        if cut <= region_start:
            return messages           # 区内没有可压的

        # 对要压缩的部分生成摘要（失败 → 放弃压缩，绝不写坏历史）
        old_part = messages[region_start:cut]
        conversation_text = serialize_messages(old_part)
        summary_text = self._summarize(conversation_text, cancellation=cancellation)
        if summary_text is None:
            return messages           # 摘要失败/被取消 → 放弃压缩
        summary_msg = _make_summary_msg(summary_text)

        # 前缀保护式组装：region_start 之前一字节不改
        new_messages = messages[:region_start] + [summary_msg] + messages[cut:]
        self.summary_pos = region_start
        return new_messages

    def _summarize(self, conversation_text, cancellation=None):
        """
        调模型生成摘要。失败/被取消返回 None（调用方放弃压缩，不写坏历史）。
        摘要请求本身可能超窗 → 对 conversation_text 做长度保护（首尾各 4 万字符）。
        """
        # 保护：摘要请求自己的输入也要有上限（否则接近窗口时摘要请求自己 400）
        if len(conversation_text) > 80000:
            conversation_text = (
                conversation_text[:40000]
                + "\n\n……（中间内容过长已省略）……\n\n"
                + conversation_text[-40000:]
            )
        prompt = SUMMARY_PROMPT.format(conversation=conversation_text)
        result = ""
        for event in self.llm.stream([{"role": "user", "content": prompt}],
                                     cancellation=cancellation):
            if event.type == "done":
                result = event.response.content
            elif event.type == "error":
                return None                    # 失败 → None，放弃压缩
        if not result or not result.strip():
            return None
        return result
