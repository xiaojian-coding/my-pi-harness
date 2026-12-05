"""core/message_queue —— 插话队列（基础 + 线程安全）。"""
import threading
import time

from my_pi.core.message_queue import MessageQueue

N_WRITERS = 8
N_PER = 500


class TestBasic:
    def test_steering_drain(self):
        mq = MessageQueue()
        mq.add_steering("往东")
        mq.add_steering("慢点")
        assert mq.has_steering()
        assert mq.drain_steering() == ["往东", "慢点"]
        assert not mq.has_steering()

    def test_followup_drain(self):
        mq = MessageQueue()
        mq.add_followup("追加任务")
        assert mq.drain_followup() == ["追加任务"]

    def test_queues_independent(self):
        mq = MessageQueue()
        mq.add_steering("s")
        mq.add_followup("f")
        assert mq.drain_steering() == ["s"]
        assert mq.drain_followup() == ["f"]


class TestThreadSafety:
    def test_concurrent_add_drain_no_loss(self):
        """8 写线程 × 500 条 + 消费线程 → 不丢、不重。"""
        mq = MessageQueue()
        added, lock = [], threading.Lock()

        def writer(wid):
            for i in range(N_PER):
                c = f"w{wid}-{i}"
                mq.add_steering(c)
                with lock:
                    added.append(c)

        consumed, done = [], threading.Event()

        def consumer():
            while not done.is_set():
                consumed.extend(mq.drain_steering())
                time.sleep(0.001)   # 让出 CPU（busy-wait 会饿死写线程）
        t_consumer = threading.Thread(target=consumer)
        t_consumer.start()

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(N_WRITERS)]
        for t in threads: t.start()
        for t in threads: t.join()
        done.set()
        t_consumer.join()
        consumed.extend(mq.drain_steering())   # 收尾

        assert set(added) == set(consumed)     # 不丢、不重
        assert len(consumed) == len(set(consumed))
