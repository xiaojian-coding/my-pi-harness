"""
my_pi.core.tracer —— 可观测性（事件追踪 + 敏感信息脱敏）

出问题时能看到 agent 运行的完整事件链路；导出时自动脱敏 api_key 等敏感信息。

问题：agent 跑起来是个黑盒——"它到底调了哪些工具？什么时候出的错？重试了几次？"出了问题没法回溯。
解决：把运行中的关键事件记下来（工具调用、错误、重试、用量），需要时快照/导出看。

用法：
    tracer = EventTracer(max_events=500)
    tracer.record("tool_call", {"name": "bash", "args": {...}})
    tracer.snapshot()          # 取全部事件（已脱敏）
    tracer.export("dump.json") # 导出 JSON（脱敏）
"""

import json
import re
import time
from collections import deque

# 敏感字段名匹配（api_key / token / secret / password / auth）
_SENSITIVE = re.compile(r"(?:api_?key|token|secret|password|auth|credential)", re.IGNORECASE)

# 字符串内的敏感 token 模式（全文查找，不只开头——key 可能藏在长命令/长文本中间）
_SK_RE = re.compile(r"(?:sk-|key-)[A-Za-z0-9_\-]{16,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{16,}")


def redact_sensitive_data(data):
    """递归脱敏：字典里 key 命中敏感词的，值替换成 ***REDACTED***。"""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if _SENSITIVE.search(str(k)):  # 键名是 api_key/token/...
                out[k] = "***REDACTED***"
            else:
                out[k] = redact_sensitive_data(v)  # 值替换掉
        return out
    if isinstance(data, list):
        return [redact_sensitive_data(item) for item in data]
    # 字符串里的敏感片段：全文查找替换（不只是"开头"——key 可能藏在长文本/命令中间）
    if isinstance(data, str):
        data = _SK_RE.sub("***REDACTED***", data)              # sk-xxx / key-xxx（≥16位）
        data = _BEARER_RE.sub(r"\1***REDACTED***", data)       # Bearer xxx → 保留前缀，抹 token
        return data
    return data


class EventTracer:
    """事件追踪器：环形缓冲记录事件，导出时脱敏。"""

    def __init__(self, max_events=500):
        self.max_events = max_events
        self.events = deque(maxlen=max_events)    # 最多存 max_events 条，超了自动丢最旧的

    def record(self, event_type, data=None):
        """记录一个事件。data 在存的时候就脱敏（防止敏感信息进内存）。"""
        self.events.append({
            "ts": time.time(),
            "type": event_type,
            "data": redact_sensitive_data(data) if data is not None else None,
        })

    def snapshot(self):
        """返回全部事件（已脱敏）。"""
        return list(self.events)

    def clear(self):
        self.events.clear()

    def export(self, path):
        """导出到 JSON 文件（已脱敏）。"""
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "exported_at": time.time(),
                "event_count": len(self.events),
                "events": list(self.events),
            }, f, ensure_ascii=False, indent=2)
        return path
