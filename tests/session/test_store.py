"""session/store —— JSONL 存储（追加/读取/重写原子性/peek）。"""
import os

import pytest

from my_pi.session.store import JsonlStore


@pytest.fixture
def store(tmp_path):
    return JsonlStore(os.path.join(str(tmp_path), "s.jsonl"))


class TestAppendLoad:
    def test_append_and_load(self, store):
        store.append({"a": 1})
        store.append({"b": 2})
        assert store.load_all() == [{"a": 1}, {"b": 2}]

    def test_append_chinese_not_escaped(self, store):
        store.append({"msg": "你好"})
        raw = open(store.path, encoding="utf-8").read()
        assert "你好" in raw  # ensure_ascii=False

    def test_load_bad_lines_skipped(self, store):
        with open(store.path, "w", encoding="utf-8") as f:
            f.write('{"ok": 1}\n坏行\n{"ok": 2}\n')
        assert store.load_all() == [{"ok": 1}, {"ok": 2}]

    def test_load_nonexistent(self):
        assert JsonlStore(os.path.join(str(pytest.importorskip.__module__ and "."), "x")).load_all() == []


class TestRewriteAtomic:
    def test_rewrite_replaces(self, store):
        store.append({"old": 1})
        store.rewrite([{"new": 1}, {"new": 2}])
        assert store.load_all() == [{"new": 1}, {"new": 2}]

    def test_rewrite_no_tmp_residue(self, store):
        store.rewrite([{"x": 1}])
        tmp_files = [f for f in os.listdir(os.path.dirname(store.path)) if f.endswith(".tmp")]
        assert not tmp_files  # 原子写不残留 .tmp


class TestPeek:
    def test_peek_limit(self, store):
        for i in range(100):
            store.append({"i": i})
        peeked = store.peek(5)
        assert len(peeked) == 5           # 只读前 5 条
        assert peeked[0]["i"] == 0        # 顺序正确

    def test_peek_more_than_exists(self, store):
        store.append({"only": 1})
        assert len(store.peek(50)) == 1
