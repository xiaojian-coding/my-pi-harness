"""core/tool_history —— 工具历史自愈（孤儿补占位/丢弃）。"""
from my_pi.core.tool_history import repair_tool_history, sanitize_in_place, CANCELLED_RESULT


def roles(msgs):
    return [m["role"] for m in msgs]


class TestOrphanToolCall:
    def test_missing_result_filled(self):
        msgs = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "function": {"name": "f", "arguments": "{}"}}]},
        ]
        out, changed = repair_tool_history(msgs)
        assert changed and roles(out) == ["assistant", "tool"]
        assert out[-1]["tool_call_id"] == "t1" and out[-1]["content"] == CANCELLED_RESULT

    def test_missing_result_before_user(self):
        msgs = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "function": {"name": "f", "arguments": "{}"}}]},
            {"role": "user", "content": "下一句"},
        ]
        out, _ = repair_tool_history(msgs)
        assert roles(out) == ["assistant", "tool", "user"]


class TestOrphanResult:
    def test_orphan_result_dropped(self):
        msgs = [
            {"role": "tool", "tool_call_id": "ghost", "content": "孤儿"},
        ]
        out, changed = repair_tool_history(msgs)
        assert changed and out == []

    def test_no_id_call_result_dropped(self):
        msgs = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "f", "arguments": "{}"}}]},   # 无 id
            {"role": "tool", "tool_call_id": "t1", "content": "x"},
        ]
        out, changed = repair_tool_history(msgs)
        assert changed and roles(out) == ["assistant"]


class TestMultipleCalls:
    def test_out_of_order_results(self):
        msgs = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "function": {"name": "f1", "arguments": "{}"}},
                {"id": "t2", "function": {"name": "f2", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "t2", "content": "r2"},   # 乱序
            {"role": "tool", "tool_call_id": "t1", "content": "r1"},
        ]
        out, changed = repair_tool_history(msgs)
        assert not changed and roles(out) == ["assistant", "tool", "tool"]

    def test_one_missing_one_real(self):
        msgs = [
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "function": {"name": "f1", "arguments": "{}"}},
                {"id": "t2", "function": {"name": "f2", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "t1", "content": "r1"},
        ]
        out, changed = repair_tool_history(msgs)
        assert changed
        tools = [m for m in out if m["role"] == "tool"]
        assert [m["tool_call_id"] for m in tools] == ["t1", "t2"]  # 真结果在前，t2 补占位


class TestCleanHistory:
    def test_clean_not_modified(self):
        msgs = [
            {"role": "user", "content": "q"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "function": {"name": "f", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "t1", "content": "r"},
            {"role": "assistant", "content": "答"},
        ]
        out, changed = repair_tool_history(msgs)
        assert not changed and out == msgs


class TestSanitizeInPlace:
    def test_in_place_mutation(self):
        msgs = [{"role": "assistant", "content": "", "tool_calls": [
            {"id": "t1", "function": {"name": "f", "arguments": "{}"}}]}]
        ref = msgs                       # 模拟共享列表
        changed = sanitize_in_place(msgs)
        assert changed and len(msgs) == 2 and len(ref) == 2   # 原地修复，共享引用可见
