"""core/background —— 后台任务（run/poll/并发上限/清理）。"""
import time

import pytest

from my_pi.core.background import BackgroundRunner


@pytest.fixture
def runner(tmp_path):
    return BackgroundRunner(str(tmp_path))


class TestRunPoll:
    def test_run_and_poll(self, runner):
        jid = runner.run('python -c "print(\'bg_ok\')"')
        time.sleep(1.5)
        status, output = runner.poll(jid)
        assert "exited" in status and "bg_ok" in output

    def test_poll_nonexistent(self, runner):
        assert runner.poll("不存在") == (None, None)

    def test_output_tailed(self, runner):
        jid = runner.run('python -c "print(\'A\' * 100)"')
        time.sleep(1.5)
        _, output = runner.poll(jid)
        assert len(output) <= 8500    # 只读末尾 ~8KB


class TestConcurrencyLimit:
    def test_max_running(self, runner):
        runner.MAX_RUNNING = 3        # 测试用小值
        ids = [runner.run('python -c "import time; time.sleep(3)"') for _ in range(3)]
        with pytest.raises(RuntimeError, match="上限"):
            runner.run('python -c "time.sleep(3)"')
        for jid in ids:
            runner.kill(jid)          # 清理


class TestKill:
    def test_kill_running(self, runner):
        jid = runner.run('python -c "import time; time.sleep(10)"')
        time.sleep(0.5)
        assert runner.kill(jid) is True
        time.sleep(0.5)
        status, _ = runner.poll(jid)
        assert "running" not in status     # 已被杀


class TestTimeoutKill:
    def test_timeout_kills(self, runner):
        jid = runner.run('python -c "import time; time.sleep(10)"', timeout=2)
        time.sleep(3.5)                     # 等超时杀树
        status, _ = runner.poll(jid)
        assert "running" not in status      # 被超时终止
