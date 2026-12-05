"""tools/coding 各工具（write/edit/ls/find/grep/bash 集成）。"""
import os

import pytest

from my_pi.tools.coding import register_coding_tools
from my_pi.tools.registry import ToolRegistry


@pytest.fixture
def reg(tmp_path):
    reg = ToolRegistry()
    register_coding_tools(reg, str(tmp_path))
    return reg


def call(reg, name, **kwargs):
    import json
    return reg.execute({"id": "t", "function": {
        "name": name, "arguments": json.dumps(kwargs)}})


class TestWriteFile:
    def test_write_new_with_dirs(self, reg, tmp_path):
        out = call(reg, "write_file", path="src/deep/a.py", content="x = 1\n")
        assert not out.is_error
        assert os.path.exists(os.path.join(str(tmp_path), "src", "deep", "a.py"))

    def test_overwrite_feedback(self, reg, tmp_path):
        call(reg, "write_file", path="f.txt", content="l1\nl2\nl3")
        out = call(reg, "write_file", path="f.txt", content="l1\n")
        assert "3 行 → 1 行" in out.content

    def test_no_tmp_residue(self, reg, tmp_path):
        call(reg, "write_file", path="f.txt", content="x")
        assert not [f for f in os.listdir(str(tmp_path)) if f.endswith(".tmp")]


class TestEditFile:
    def _setup(self, reg):
        call(reg, "write_file", path="code.py", content="def foo():\n    return 1\n\ndef bar():\n    return 2\n")

    def test_edit_success(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "edit_file", path="code.py",
                   old_string="return 1", new_string="return 100")
        assert "替换 1 处" in out.content

    def test_edit_not_found(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "edit_file", path="code.py", old_string="不存在", new_string="x")
        assert out.is_error and "不存在" in out.content

    def test_edit_ambiguous(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "edit_file", path="code.py", old_string="def ", new_string="x")
        assert out.is_error and "不唯一" in out.content

    def test_edit_replace_all(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "edit_file", path="code.py", old_string="def ",
                   new_string="def ", replace_all=True)
        assert not out.is_error

    def test_edit_delete_via_empty(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "edit_file", path="code.py",
                   old_string="def bar():\n    return 2\n", new_string="")
        content = open(os.path.join(str(tmp_path), "code.py"), encoding="utf-8").read()
        assert "bar" not in content and "foo" in content


class TestLsFindGrep:
    def _setup(self, reg):
        call(reg, "write_file", path="src/a.py", content="def hello(): pass\n")
        call(reg, "write_file", path="b.md", content="# 标题\n")

    def test_ls(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "ls", path="src")          # ls 不递归——直接列 src
        assert "a.py" in out.content               # b.md 在根目录，不在 src
        out_root = call(reg, "ls", path=".")
        assert "b.md" in out_root.content

    def test_find_glob(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "find", pattern="*.py")
        assert "a.py" in out.content and "b.md" not in out.content

    def test_grep_content(self, reg, tmp_path):
        self._setup(reg)
        out = call(reg, "grep", pattern="hello", glob="*.py")
        assert "a.py" in out.content

    def test_grep_binary_skipped(self, reg, tmp_path):
        self._setup(reg)
        open(os.path.join(str(tmp_path), "bin.dat"), "wb").write(b"hello\x00\x01")
        out = call(reg, "grep", pattern="hello")
        assert "bin.dat" not in out.content


class TestBash:
    def test_bash_echo(self, reg):
        out = call(reg, "bash", command="echo bash_ok")
        assert "bash_ok" in out.content

    def test_bash_cwd_is_workspace(self, reg, tmp_path):
        call(reg, "write_file", path="marker.txt", content="x")
        out = call(reg, "bash", command="dir /b marker.txt" if os.name == "nt" else "ls marker.txt")
        assert "marker" in out.content

    def test_bash_timeout(self, reg):
        out = call(reg, "bash",
                   command="ping -n 6 127.0.0.1" if os.name == "nt" else "sleep 5",
                   timeout=1)
        # Never-Throw：TimeoutError 被转成 is_error=True 的结果
        assert out.is_error and "超时" in out.content
