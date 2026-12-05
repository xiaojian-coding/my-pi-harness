"""
my_pi.core.message_queue —— 动态干预消息队列

管理两种插话消息：
  steering（即时转向）：内层循环每轮检查
  followup（排队追问）：内层循环结束后检查
"""

from dataclasses import dataclass, field
from enum import Enum
import threading
import time


class MsgType(Enum):
    STEERING = "steering"
    FOLLOWUP = "followup"


@dataclass
class QueuedMessage:
    content: str
    type: MsgType
    created_at: float = field(default_factory=time.time)


class MessageQueue:
    """
    消息队列管理器（线程安全）。

    steering/followup 由 UI 线程写入、工作线程消费，"取出+清空"不是原子操作，
    必须加锁，否则并发时可能把刚插入的消息一起清掉（丢消息）。
    """

    def __init__(self):
        self.steering_queue = []      # 即时转向消息
        self.followup_queue = []      # 排队追问消息
        self._lock = threading.Lock()  # 保护两个队列的读写

    def add_steering(self, content):
        """加一条即时转向消息。"""
        with self._lock:
            self.steering_queue.append(QueuedMessage(content, MsgType.STEERING))

    def add_followup(self, content):
        """加一条排队追问消息。"""
        with self._lock:
            self.followup_queue.append(QueuedMessage(content, MsgType.FOLLOWUP))

    def drain_steering(self):
        """取出所有 steering 消息并清空队列。返回 content 列表。（加锁：取+清原子）"""
        with self._lock:
            contents = [m.content for m in self.steering_queue]
            self.steering_queue.clear()
        return contents

    def drain_followup(self):
        """取出所有 followup 消息并清空队列。（加锁：取+清原子）"""
        with self._lock:
            contents = [m.content for m in self.followup_queue]
            self.followup_queue.clear()
        return contents

    def has_steering(self):
        with self._lock:
            return len(self.steering_queue) > 0

    def has_followup(self):
        with self._lock:
            return len(self.followup_queue) > 0
