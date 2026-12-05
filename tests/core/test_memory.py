"""core/memory —— 长期记忆（add/remove/list/clear/检索）。"""
import pytest

from my_pi.core.memory import MemoryStore, MAX_CHARS, MAX_ENTRIES


@pytest.fixture
def ms(tmp_path):
    return MemoryStore(str(tmp_path / "memory"))


class TestAdd:
    def test_add_and_list(self, ms):
        ms.add("用户是 Java 程序员")
        out = ms.list_all()
        assert "Java" in out

    def test_dedup(self, ms):
        ms.add("喜欢咖啡")
        r = ms.add("喜欢咖啡")
        assert "跳过" in r

    def test_empty_content(self, ms):
        assert "未记录" in ms.add("")

    def test_max_entries(self, ms):
        for i in range(MAX_ENTRIES):
            ms.add(f"条目{i}")
        assert "上限" in ms.add("超出的")


class TestRemove:
    def test_remove_by_keyword(self, ms):
        ms.add("用户喜欢 Python")
        ms.add("用户喜欢 Go")
        ms.remove("Go")
        out = ms.list_all()
        assert "Go" not in out and "Python" in out

    def test_remove_warns_broad_keyword(self, ms):
        # remove 的行为：包含关键词的都删（描述里已警告模型关键词要具体）
        ms.add("用户A")
        ms.add("用户B")
        ms.remove("用户")     # 太宽 → 全删
        assert len(ms.entries) == 0


class TestClear:
    def test_clear(self, ms):
        ms.add("a"); ms.add("b")
        assert "2" in ms.clear()
        assert len(ms.entries) == 0


class TestPersistence:
    def test_persist_across_instances(self, tmp_path):
        ms1 = MemoryStore(str(tmp_path / "m"))
        ms1.add("跨实例记忆")
        ms2 = MemoryStore(str(tmp_path / "m"))   # 新实例从文件加载
        assert any("跨实例" in e for e in ms2.entries)


class TestSearch:
    def _fill(self, ms):
        ms.add("用户偏好使用 TypeScript 严格模式写代码")
        ms.add("用户喜欢用 Python 做数据分析")
        ms.add("用户在做 Java 后端实习")
        ms.add("用户住在杭州")

    def test_relevant_hit(self, ms):
        self._fill(ms)
        hits = ms.search("TS 代码 严格 模式")
        assert hits and "TypeScript" in hits[0][1]

    def test_no_false_positive(self, ms):
        self._fill(ms)
        hits = ms.search("模式")
        bad = [e for s, e in hits if "Python" in e or "杭州" in e or "Java" in e]
        assert not bad  # 无关条目不被误匹配

    def test_unrelated_query_no_hits(self, ms):
        self._fill(ms)
        # 与所有记忆毫无交集
        hits = ms.search("今天天气如何 quantitative")
        assert not any("杭州" in e for s, e in hits)


class TestFormatForPrompt:
    def test_few_entries_full(self, ms):
        ms.add("偏好A")
        out = ms.format_for_prompt()
        assert "偏好A" in out

    def test_empty_no_output(self, ms):
        assert ms.format_for_prompt() == ""
