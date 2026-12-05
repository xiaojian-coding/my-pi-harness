"""session/compaction —— 压缩核心（切点对齐/前缀保护/摘要失败放弃/防低估）。"""
import pytest

from my_pi.session.compaction import (
    Compactor, find_cut_index, _make_summary_msg, CHARS_PER_TOKEN,
)


class FakeLLM:
    """可编程假 LLM：stream 返回固定摘要。"""
    def __init__(self, summary="摘要内容"):
        self.summary = summary
        self.calls = 0
        self.last_prompt = None

    def stream(self, messages, tools=None, cancellation=None):
        self.calls += 1
        self.last_prompt = messages[0]["content"]
        from my_pi.llm.events import done_event
        class R:
            content = self.summary
        class E:
            type = "done"
            response = R()
        yield E()


class TestFindCutIndex:
    def test_keep_recent_30pct(self):
        msgs = [{"role": "user", "content": str(i)} for i in range(20)]
        cut = find_cut_index(msgs, start=0)
        assert cut == 14          # 20 - max(2, 20*0.3=6)

    def test_too_few_not_cut(self):
        msgs = [{"role": "user", "content": "x"}]
        assert find_cut_index(msgs, start=0) == 0

    def test_cut_not_on_tool_head(self):
        # 构造：切点自然落在 tool 上（保留区全是 tool 结果）→ 对齐后不切在 tool
        msgs = [
            {"role": "user", "content": "q0"},
            {"role": "user", "content": "q1"},
            {"role": "user", "content": "q2"},
            {"role": "user", "content": "q3"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
            {"role": "tool", "tool_call_id": "t", "content": "r"},
        ]
        cut = find_cut_index(msgs, keep_recent_ratio=0.2, start=0)
        # 原始 cut = 6 - 1 = 5（tool）→ 对齐后 cut 不应指向 tool
        assert msgs[cut].get("role") != "tool", f"切点落在 tool 上: {cut}"

    def test_respects_start(self):
        msgs = [{"role": "user", "content": str(i)} for i in range(10)]
        cut = find_cut_index(msgs, start=5)   # 只在 [5..10) 找
        assert cut >= 5


class TestMakeSummaryMsg:
    def test_is_user_role(self):
        m = _make_summary_msg("摘要")
        assert m["role"] == "user"

    def test_marks_not_a_request(self):
        m = _make_summary_msg("摘要")
        assert "不是新的用户请求" in m["content"]
        assert "摘要" in m["content"]


class TestCompactorDoCompact:
    def _msgs(self, n=20):
        msgs = [{"role": "system", "content": "sys"}]
        for i in range(n):
            msgs.append({"role": "user", "content": f"q{i}"})
            msgs.append({"role": "assistant", "content": f"a{i}"})
        return msgs

    def test_compress_reduces(self):
        comp = Compactor(FakeLLM("旧对话摘要"), max_tokens=100000)
        msgs = self._msgs(20)
        out = comp.maybe_compact(msgs)
        # 41 条 → 不压缩（token 未超）直接测 force
        out = comp.force_compact(msgs)
        assert len(out) < len(msgs)
        assert comp.summary_pos is not None

    def test_prefix_protected(self):
        """前缀（system + 旧摘要）逐字节不变。"""
        import copy
        comp = Compactor(FakeLLM("摘要"), max_tokens=100000)
        v1 = self._msgs(10)
        out1 = comp.force_compact(v1)
        snapshot = copy.deepcopy(out1[:comp.summary_pos + 1])
        # 追加新消息再压一轮
        v1b = out1 + [{"role": "user", "content": "新问题"}]
        out2 = comp.force_compact(v1b)
        assert out2[:len(snapshot)] == snapshot          # 旧前缀不变（KV 缓存）
        assert "摘要" in out2[comp.summary_pos]["content"]  # 新摘要在旧前缀后

    def test_summary_failure_aborts(self):
        class FailLLM:
            def stream(self, messages, tools=None, cancellation=None):
                from my_pi.llm.events import error_event
                yield error_event("模型挂了")
        comp = Compactor(FailLLM(), max_tokens=100000)
        msgs = self._msgs(10)
        out = comp.force_compact(msgs)
        assert out is msgs                    # 失败 → 原样返回（不写坏）


class TestCurrentTokens:
    def test_real_tokens_priority(self):
        comp = Compactor(FakeLLM())
        comp.report_usage({"prompt_tokens": 500}, [{"role": "user", "content": "x" * 100}])
        assert comp.current_tokens([{"role": "user", "content": "x"}]) == 500

    def test_delta_counted(self):
        """上次调用后新增的消息要计入（防低估）。"""
        comp = Compactor(FakeLLM())
        old_msgs = [{"role": "user", "content": "x" * 400}]
        comp.report_usage({"prompt_tokens": 100}, old_msgs)   # 400字符=100token
        new_msgs = old_msgs + [{"role": "tool", "content": "y" * 4000}]  # +4000字符
        t = comp.current_tokens(new_msgs)
        assert t > 100          # 增量被计入
        assert t == pytest.approx(1100, rel=0.2)

    def test_fallback_chars_div(self):
        comp = Compactor(FakeLLM())
        t = comp.current_tokens([{"role": "user", "content": "x" * 400}])
        assert t == 100         # 400 // 4
