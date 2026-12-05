"""tools/truncate —— 输出预算（硬截断/落盘/spill 清理）。"""
import os

from my_pi.tools.truncate import truncate_output, MAX_CHARS, PREVIEW_CHARS, MAX_SPILL_FILES


class TestShortOutput:
    def test_within_limit_unchanged(self):
        assert truncate_output("hello") == "hello"

    def test_exactly_limit(self):
        t = "x" * MAX_CHARS
        assert truncate_output(t) == t

    def test_non_string_coerced(self):
        assert truncate_output(12345) == "12345"


class TestHardTruncate:
    def test_truncated_without_spill(self):
        out = truncate_output("x" * 30000)
        assert len(out) <= MAX_CHARS + 50      # 截断 + 提示
        assert "已截断" in out

    def test_truncate_fallback_on_spill_fail(self, tmp_path):
        # spill_dir 指向一个文件（makedirs 会失败）→ 落盘失败退回硬截断
        bad = tmp_path / "not_a_dir"
        bad.write_text("x")
        out = truncate_output("y" * 30000, spill_dir=str(bad))
        assert "已截断" in out


class TestSpill:
    def test_spill_writes_file_with_path(self, tmp_path):
        spill = os.path.join(str(tmp_path), "spill")
        out = truncate_output("z" * 30000, spill_dir=spill)
        assert "已存至文件" in out
        assert os.path.isdir(spill)

    def test_spill_preview_length(self, tmp_path):
        spill = os.path.join(str(tmp_path), "spill")
        out = truncate_output("z" * 30000, spill_dir=spill)
        assert out.startswith("z" * PREVIEW_CHARS)   # 预览 = 前 PREVIEW_CHARS

    def test_spill_prune_keeps_recent(self, tmp_path):
        spill = os.path.join(str(tmp_path), "spill")
        os.makedirs(spill, exist_ok=True)     # 先建目录（手动造文件需要）
        # 造 MAX_SPILL_FILES + 5 个旧文件
        for i in range(MAX_SPILL_FILES + 5):
            f = os.path.join(spill, f"tool_output_{1000000 + i}.txt")
            open(f, "w").write(f"old{i}")
        truncate_output("z" * 30000, spill_dir=spill)     # 触发清理 + 落盘
        files = os.listdir(spill)
        assert len(files) <= MAX_SPILL_FILES + 1          # 清理到上限 + 1 个新的
