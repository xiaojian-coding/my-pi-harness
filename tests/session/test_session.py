"""session/session —— 树状会话（append/branch/压缩重建/持久化）。"""
import pytest

from my_pi.session.session import Session


@pytest.fixture
def sess(tmp_path):
    return Session.load(str(tmp_path / "s.jsonl"))


class TestAppend:
    def test_append_raw_updates_all(self, sess):
        sess.append_raw({"role": "user", "content": "hi"})
        assert len(sess.messages) == 1
        assert len(sess.entries) == 1
        assert sess.leaf_id == sess.entries[0]["id"]

    def test_append_entry_no_double(self, sess):
        """agent 流程：消息已在共享列表 → append_entry 不能重复 append。"""
        sess.messages.append({"role": "user", "content": "hi"})   # 手动 append（模拟 agent）
        sess.append_entry({"role": "user", "content": "hi"})      # 只挂树
        assert len(sess.messages) == 1                            # ✅ 不重复
        assert len(sess.entries) == 1


class TestPersist:
    def test_reload(self, sess, tmp_path):
        sess.append_raw({"role": "user", "content": "hello"})
        sess.append_raw({"role": "assistant", "content": "world"})
        s2 = Session.load(sess.store.path)
        assert [m["content"] for m in s2.messages] == ["hello", "world"]


class TestBranch:
    def test_branch_rollback(self, sess):
        sess.append_raw({"role": "user", "content": "问题A"})
        sess.append_raw({"role": "assistant", "content": "答A"})
        branch_point = sess.entries[0]["id"]     # 回退到"问题A"（第一条）
        sess.append_raw({"role": "user", "content": "问题B"})
        sess.append_raw({"role": "assistant", "content": "答B"})
        sess.branch(branch_point)
        assert [m["content"] for m in sess.messages] == ["问题A"]
        assert len(sess.entries) == 4            # 旧数据不删（树里还在）


class TestRebuildAfterCompaction:
    def test_rebuild_syncs_all(self, sess, tmp_path):
        for c in ["a", "b", "c", "d"]:
            sess.append_raw({"role": "user" if c in "ac" else "assistant", "content": c})
        before_entries = len(sess.entries)
        sess.rebuild_after_compaction(sess.messages[:2])    # 压缩成 2 条
        assert len(sess.messages) == 2
        assert len(sess.entries) == 2
        # 落盘同步
        s2 = Session.load(sess.store.path)
        assert len(s2.messages) == 2


class TestLoadOldLinearData:
    def test_old_data_chained(self, tmp_path):
        """旧格式（无 id/parent_id）→ 按顺序串成链。"""
        from my_pi.session.store import JsonlStore
        p = str(tmp_path / "old.jsonl")
        store = JsonlStore(p)
        store.append({"message": {"role": "user", "content": "旧1"}})
        store.append({"message": {"role": "assistant", "content": "旧2"}})
        s = Session.load(p)
        assert len(s.messages) == 2
        assert s.entries[1]["parent_id"] == s.entries[0]["id"]   # 串成链
