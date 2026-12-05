"""
my_pi.session.tree —— 树状会话的"纯算法库"

处理会话树的三件事：建索引、回溯路径、找分叉点

三个核心：
  entries_by_id       建索引（id → 条目）
  path_to_leaf        从 leaf 回溯到根，得到路径
  lowest_common_ancestor  两个节点的最近公共祖先（找分叉点）
"""


def entries_by_id(entries):
    """建索引：id → 条目。"""
    by_id = {}
    for e in entries:
        by_id[e["id"]] = e
    return by_id


def path_to_leaf(entries, leaf_id):
    """
    从 leaf 往回走到根，返回路径（根在前、叶在后）。
    """
    by_id = entries_by_id(entries)
    path = []
    current = leaf_id
    seen = set()
    while current is not None:
        if current in seen:
            break            # 防环（保险）
        seen.add(current)
        entry = by_id.get(current)
        if entry is None:
            break            # 父节点找不到，停
        path.append(entry)
        current = entry.get("parent_id")
    path.reverse()
    return path


def lowest_common_ancestor(entries, id1, id2):
    """找两个节点的最近公共祖先（分叉点）。没有返回 None。"""
    path1 = [e["id"] for e in path_to_leaf(entries, id1)]
    path2 = [e["id"] for e in path_to_leaf(entries, id2)]
    lca = None
    for a, b in zip(path1, path2):
        if a == b:
            lca = a
        else:
            break
    return lca
