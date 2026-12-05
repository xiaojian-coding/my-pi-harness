"""
my_pi.session.entries —— 会话条目（带 id / parent_id，构成树状会话的节点）
"""

import uuid


def _new_id():
    """
    生成新条目 id（uuid 前 8 位）。
    ⚠️ 不能用进程内计数器（e1/e2...）：id 会随会话文件跨重启持久化，
    计数器每次重启归零必然撞 id（真实踩过的坑：树显示错乱、路径回溯失效）。
    """
    return uuid.uuid4().hex[:8]


def make_message_entry(message, parent_id=None, entry_id=None):
    """构造一条"消息条目"（树节点：id + parent_id + message）。"""
    return {
        "type": "message",
        "id": entry_id or _new_id(),
        "parent_id": parent_id,
        "message": message,
    }


def entry_from_dict(d):
    """
    从 dict 还原条目；兼容旧/残缺数据：
      - 没有 id → 自动补（否则树回溯会断）
      - 没有 parent_id → 补 None（当作根节点）
      - 没有 type → 补 "message"（历史版本可能没写 type）
    """
    if not isinstance(d, dict):
        raise TypeError(f"条目必须是 dict，收到 {type(d).__name__}")
    d = dict(d)                          # 复制，不改调用方对象
    d.setdefault("id", _new_id())
    d.setdefault("parent_id", None)
    d.setdefault("type", "message")
    return d
