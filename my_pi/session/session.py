"""
my_pi.session.session —— 树状会话的管理器

维护"会话树"（entries）、当前分支位置（leaf_id）、以及当前分支消息缓存（messages）
"""

from my_pi.session.store import JsonlStore
from my_pi.session.entries import make_message_entry, entry_from_dict
from my_pi.session.tree import path_to_leaf


class Session:
    """一个会话（树状）：条目构成一棵树，leaf_id 指向当前分支末端。"""

    def __init__(self, store, entries=None, leaf_id=None):
        self.store = store
        self.entries = entries or []          # 所有条目（树的节点）
        self.leaf_id = leaf_id                # 当前叶子
        # 当前分支的消息缓存（兼容 agent.py，它直接用 self.messages）
        self.messages = self._current_path_messages()

    def _current_path_messages(self):
        """从 leaf 回溯到根，取当前分支的消息列表。"""
        if self.leaf_id is None:
            return []
        path = path_to_leaf(self.entries, self.leaf_id)
        return [e["message"] for e in path if e.get("type") == "message"]

    @classmethod
    def load(cls, path):
        """从文件加载（兼容旧的线性数据）。"""
        store = JsonlStore(path)
        raw_entries = store.load_all()
        entries = []
        prev_id = None
        for raw in raw_entries:
            e = entry_from_dict(raw)
            # 旧数据没有 parent_id：按顺序串成链（旧格式可能连 id 都没有）
            if e.get("parent_id") is None and prev_id is not None and "parent_id" not in raw:
                e["parent_id"] = prev_id
            entries.append(e)
            prev_id = e["id"]
        leaf = entries[-1]["id"] if entries else None
        return cls(store, entries, leaf)

    def history(self):
        """返回"当前分支"的消息列表。"""
        return self.messages

    def append_raw(self, message):
        """完整追加：挂树 + 写文件 + 同步缓存列表（用于"消息还不在列表里"的直接调用场景）。"""
        entry = make_message_entry(message, parent_id=self.leaf_id)
        self.entries.append(entry)
        self.leaf_id = entry["id"]           # 新 leaf = 这条
        self.messages.append(message)        # 同步缓存
        self.store.append(entry)

    def append_entry(self, message):
        """
        只挂树 + 写文件，【不动缓存列表】。
        用于 agent 流程：消息已经被 append 进共享列表（agent.messages 就是 session.messages），
        这里只负责"落树 + 落盘"。如果再 append 缓存就会重复（潜伏 bug：消息出现两次）。
        """
        entry = make_message_entry(message, parent_id=self.leaf_id)
        self.entries.append(entry)
        self.leaf_id = entry["id"]
        self.store.append(entry)

    def branch(self, to_entry_id):
        """回退：把 leaf_id 指向某个历史条目，并重建 messages 缓存（不删数据）。"""
        self.leaf_id = to_entry_id
        self.messages = self._current_path_messages()   # 重建当前分支消息

    def rebuild_after_compaction(self, new_messages):
        """
        压缩后重建会话树：用压缩后的新消息列表整树重建。
        必须同步 entries + leaf_id + messages + store 四者——
        之前只 rewrite store 不同步 entries/leaf_id，重启后 path_to_leaf 断链丢历史。
        """
        self.messages = list(new_messages)
        self.entries = []
        prev_id = None
        for m in self.messages:
            entry = make_message_entry(m, parent_id=prev_id)
            self.entries.append(entry)
            prev_id = entry["id"]
        self.leaf_id = prev_id
        # 整树重写落盘（条目本身就是 dict，直接写）
        self.store.rewrite(self.entries)
