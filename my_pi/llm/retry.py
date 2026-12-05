"""
my_pi.llm.retry —— 智能退避重试

调模型失败时，判断"该不该重试、等多久再试"。
- 可重试：429/5xx/网络错误（临时故障）→ 等一会儿再试
- 不可重试：401/403/400（永久错误）→ 立刻放弃
"""

import random
import time
from dataclasses import dataclass


# 判断异常信息里是否包含"可重试"的关键词（临时故障）
RETRYABLE_KEYWORDS = [
    "429", "500", "502", "503", "504", "520", "524",      # HTTP 状态码
    "rate limit", "too many requests", "overloaded",       # 限流
    "timeout", "timed out", "connection", "network",       # 网络
    "service unavailable", "server error",                 # 服务器
    # 代码里错误信息可能带中文提示（"网络错误"/"流中断"/"截断"等），补上才能不漏判
    "网络", "连接", "超时", "截断", "中断", "流未正常", "重连",
]

# 不可重试的关键词（永久错误）
NON_RETRYABLE_KEYWORDS = [
    "401", "403", "400",                    # 认证/参数错误
    "invalid api key", "unauthorized",      # 密钥无效
    "permission denied", "insufficient_quota", "out of budget",  # 权限/欠费
    "bad request", "invalid request",
    # ⭐ 中文永久错误
    "密钥无效", "未授权", "余额不足", "欠费", "参数错误",
]


@dataclass
class RetryPolicy:
    """重试策略配置。"""
    max_retries: int = 3              # 最多重试几次
    base_delay_ms: float = 2000.0     # 基础延迟（毫秒）
    max_delay_ms: float = 30000.0     # 最大延迟
    jitter: float = 0.2               # 抖动比例（±20%）


def is_retryable(error_message):
    """判断这个错误信息是否"可重试"。"""
    msg = str(error_message).lower()
    # 先看是不是不可重试的（优先判断）
    for kw in NON_RETRYABLE_KEYWORDS:
        if kw in msg:
            return False
    # 再看是不是可重试的
    for kw in RETRYABLE_KEYWORDS:
        if kw in msg:
            return True
    return False     # 默认不重试（保守）


def compute_delay_seconds(attempt, policy, retry_after=None):
    """
    计算第 attempt 次重试前该等多少秒。
    - 优先用服务端给的 retry_after
    - 否则用指数退避 + 抖动
    """
    # 如果服务端说了"等 N 秒"，就听它的
    if retry_after is not None and retry_after > 0:
        return float(retry_after)

    # 指数退避：base * 2^(attempt-1)
    factor = 2 ** max(0, attempt - 1)
    delay_ms = policy.base_delay_ms * factor
    # 不超过最大延迟
    delay_ms = min(delay_ms, policy.max_delay_ms)

    # 加抖动：在 ±jitter 范围内随机
    if policy.jitter > 0:
        jitter_range = policy.jitter
        delay_ms = delay_ms * (1 + random.uniform(-jitter_range, jitter_range))

    return delay_ms / 1000.0     # 毫秒转秒
