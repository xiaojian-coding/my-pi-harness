"""session/manager —— 会话文件列表（预览/排序/命名）。"""
import os

import pytest

from my_pi.session.manager import list_sessions, get_session_name, set_session_name
from my_pi.session.store import JsonlStore


@pytest.fixture
def sessions_dir(tmp_path):
    d = str(tmp_path / "sessions")
    os.makedirs(d, exist_ok=True)
    return d


def _make_session(d, name, contents):
    store = JsonlStore(os.path.join(d, f"{name}.jsonl"))
    for role, content in contents:
        store.append({"type": "message", "message": {"role": role, "content": content}})


class TestListSessions:
    def test_lists_sorted_by_mtime(self, sessions_dir):
        _make_session(sessions_dir, "a", [("user", "会话A的问题")])
        import time; time.sleep(0.05)
        _make_session(sessions_dir, "b", [("user", "会话B的问题")])
        result = list_sessions(sessions_dir)
        assert [s["name"] for s in result] == ["b", "a"]   # 最新的在前

    def test_skips_empty_sessions(self, sessions_dir):
        _make_session(sessions_dir, "empty", [])
        _make_session(sessions_dir, "real", [("user", "hi")])
        result = list_sessions(sessions_dir)
        assert [s["name"] for s in result] == ["real"]

    def test_nonexistent_dir(self, tmp_path):
        assert list_sessions(str(tmp_path / "不存在")) == []


class TestSessionName:
    def test_set_and_get(self, sessions_dir):
        _make_session(sessions_dir, "s", [("user", "x")])
        path = os.path.join(sessions_dir, "s.jsonl")
        assert get_session_name(path) is None       # 没命名
        set_session_name(path, "调试登录")
        assert get_session_name(path) == "调试登录"

    def test_display_name_in_list(self, sessions_dir):
        _make_session(sessions_dir, "s", [("user", "预览内容")])
        set_session_name(os.path.join(sessions_dir, "s.jsonl"), "我的会话")
        result = list_sessions(sessions_dir)
        assert result[0]["display_name"] == "我的会话"
