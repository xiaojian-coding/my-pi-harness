"""tools/security —— 权限门禁（危险命令黑名单、路径边界）。"""
import pytest

from my_pi.tools.security import PermissionGate, FileMutationQueue, FILE_MUTATION_QUEUE


@pytest.fixture
def gate(tmp_path):
    return PermissionGate(str(tmp_path))


class TestDangerousBash:
    @pytest.mark.parametrize("cmd", [
        "rm -rf /",
        "rm -fr /data",
        "rm -r -f .",
        "format C:",
        "del /f /s x.txt",
        "rmdir /s /q dir",
        "mkfs.ext4 /dev/sda",
        "shutdown -h now",
        "reboot",
    ])
    def test_blocked(self, gate, cmd):
        reason = gate.run_before_tool_call("bash", {"command": cmd})
        assert reason is not None  # 拦截
        assert "危险命令" in reason

    @pytest.mark.parametrize("cmd", [
        "python app.py",
        "git status",
        "pip install requests",
        "echo hello",
        "npm run build",
    ])
    def test_allowed(self, gate, cmd):
        assert gate.run_before_tool_call("bash", {"command": cmd}) is None


class TestPathBoundary:
    def test_write_inside_ok(self, gate, tmp_path):
        assert gate.run_before_tool_call("write_file", {"path": "a.py", "content": "x"}) is None

    def test_write_outside_blocked(self, gate, tmp_path):
        reason = gate.run_before_tool_call("write_file", {"path": "../evil.txt", "content": "x"})
        assert reason and "越出" in reason

    def test_write_sibling_blocked(self, gate, tmp_path):
        # 相似前缀（ws-evil）不能被 ws 放行
        sibling = str(tmp_path) + "-evil.txt"
        reason = gate.run_before_tool_call("write_file", {"path": sibling, "content": "x"})
        assert reason and "越出" in reason

    def test_edit_outside_blocked(self, gate, tmp_path):
        reason = gate.run_before_tool_call("edit_file", {"path": "../x", "old_string": "a", "new_string": "b"})
        assert reason

    def test_read_tools_not_checked(self, gate, tmp_path):
        # 只读工具不做路径边界检查
        assert gate.run_before_tool_call("grep", {"pattern": "x", "path": "/"}) is None

    def test_allow_outside_config(self, tmp_path):
        g = PermissionGate(str(tmp_path), allow_outside_workspace=True)
        assert g.run_before_tool_call("write_file", {"path": "../x", "content": ""}) is None

    def test_blocked_log_records(self, gate):
        gate.run_before_tool_call("write_file", {"path": "../x", "content": ""})
        assert gate.blocked_log  # 有审计记录


class TestFileMutationQueue:
    def test_same_path_shares_lock(self):
        q = FileMutationQueue()
        with q.locked("a.txt"):
            pass
        with q.locked("a.txt"):
            pass
        assert len(q.locked_paths()) == 1  # 同路径共用一把锁

    def test_different_paths_different_locks(self):
        q = FileMutationQueue()
        with q.locked("a.txt"):
            pass
        with q.locked("b.txt"):
            pass
        assert len(q.locked_paths()) == 2

    def test_global_singleton_shared(self):
        assert FILE_MUTATION_QUEUE is not None
