"""session/tree —— 树算法（回溯路径、LCA）。"""
from my_pi.session.tree import entries_by_id, path_to_leaf, lowest_common_ancestor


def make_tree():
    """线性树：e1→e2→e3，以及 e2 的分叉 e3b。"""
    return [
        {"id": "e1", "parent_id": None, "message": {"role": "system", "content": "s"}},
        {"id": "e2", "parent_id": "e1", "message": {"role": "user", "content": "u"}},
        {"id": "e3", "parent_id": "e2", "message": {"role": "assistant", "content": "a"}},
        {"id": "e3b", "parent_id": "e2", "message": {"role": "assistant", "content": "b"}},
    ]


class TestEntriesById:
    def test_index(self):
        by_id = entries_by_id(make_tree())
        assert by_id["e1"]["message"]["role"] == "system"
        assert "e3b" in by_id


class TestPathToLeaf:
    def test_path_root_to_leaf(self):
        path = path_to_leaf(make_tree(), "e3")
        assert [e["id"] for e in path] == ["e1", "e2", "e3"]

    def test_branch_path(self):
        path = path_to_leaf(make_tree(), "e3b")
        assert [e["id"] for e in path] == ["e1", "e2", "e3b"]

    def test_cycle_no_loop(self):
        # 数据有环 → 防环保护（不死循环）
        entries = [{"id": "a", "parent_id": "b"},
                   {"id": "b", "parent_id": "a"}]
        path = path_to_leaf(entries, "a")   # 会正常返回（环被 seen 打断）
        assert path

    def test_broken_parent_stops(self):
        entries = [{"id": "e1", "parent_id": None}]
        path = path_to_leaf(entries, "e1")
        assert [e["id"] for e in path] == ["e1"]


class TestLCA:
    def test_common_ancestor(self):
        assert lowest_common_ancestor(make_tree(), "e3", "e3b") == "e2"

    def test_same_node(self):
        assert lowest_common_ancestor(make_tree(), "e3", "e3") == "e3"

    def test_none_for_unrelated(self):
        entries = [
            {"id": "a", "parent_id": None},
            {"id": "b", "parent_id": None},
        ]
        assert lowest_common_ancestor(entries, "a", "b") is None
