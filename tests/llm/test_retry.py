"""llm/retry —— 重试策略（可重试判断、退避延迟）。"""
import pytest

from my_pi.llm.retry import is_retryable, compute_delay_seconds, RetryPolicy


class TestIsRetryable:
    @pytest.mark.parametrize("msg", [
        "HTTP 429: rate limited",
        "HTTP 503: server error",
        "网络错误：Connection refused",
        "连接被拒绝",
        "流未正常结束（未收到 [DONE]，可能被截断）",
        "timeout",
    ])
    def test_retryable(self, msg):
        assert is_retryable(msg) is True

    @pytest.mark.parametrize("msg", [
        "HTTP 401: invalid api key",
        "HTTP 400: bad request",
        "密钥无效",
        "余额不足",
        "某个未知错误",
    ])
    def test_not_retryable(self, msg):
        assert is_retryable(msg) is False

    def test_non_retryable_takes_priority(self):
        # 同时含可重试和不可重试关键词 → 不可重试优先（保守）
        assert is_retryable("429 但 invalid api key") is False


class TestComputeDelay:
    def test_exponential_backoff(self):
        p = RetryPolicy(base_delay_ms=2000, jitter=0.0, max_delay_ms=30000)
        assert compute_delay_seconds(1, p) == pytest.approx(2.0)
        assert compute_delay_seconds(2, p) == pytest.approx(4.0)
        assert compute_delay_seconds(3, p) == pytest.approx(8.0)

    def test_max_delay_cap(self):
        p = RetryPolicy(base_delay_ms=2000, jitter=0.0, max_delay_ms=5000)
        # 第5次应是 32s，但被 max 5s 截断
        assert compute_delay_seconds(5, p) == pytest.approx(5.0)

    def test_retry_after_used(self):
        p = RetryPolicy()
        assert compute_delay_seconds(1, p, retry_after=7) == pytest.approx(7.0)

    def test_jitter_range(self):
        p = RetryPolicy(base_delay_ms=2000, jitter=0.2, max_delay_ms=30000)
        # 4.0 ± 20% → [3.2, 4.8]
        for _ in range(50):
            d = compute_delay_seconds(2, p)
            assert 3.2 <= d <= 4.8
