"""session/entries —— 会话条目（uuid 防撞、旧数据兼容）。"""
from my_pi.session.entries import _new_id, make_message_entry, entry_from_dict


class TestNewId:
    def test_unique(self):
        ids = {_new_id() for _ in range(1000)}
        assert len(ids) == 1000  # 1000 次无碰撞

    def test_is_8_hex(self):
        import re
        assert re.fullmatch(r"[0-9a-f]{8}", _new_id())


class TestMakeMessageEntry:
    def test_structure(self):
        e = make_message_entry({"role": "user", "content": "hi"}, parent_id="p1")
        assert e["type"] == "message"
        assert e["parent_id"] == "p1"
        assert e["message"] == {"role": "user", "content": "hi"}
        assert len(e["id"]) == 8


class TestEntryFromDict:
    def test_full_data_untouched(self):
        d = {"type": "message", "id": "abc", "parent_id": "p", "message": {}}
        assert entry_from_dict(d)["id"] == "abc"     # 已有 id 不覆盖

    def test_missing_id_added(self):
        e = entry_from_dict({"message": {}})
        assert len(e["id"]) == 8

    def test_missing_parent_added(self):
        e = entry_from_dict({"id": "x", "message": {}})
        assert e["parent_id"] is None

    def test_missing_type_added(self):
        e = entry_from_dict({"id": "x", "message": {}})
        assert e["type"] == "message"

    def test_not_dict_raises(self):
        import pytest
        with pytest.raises(TypeError):
            entry_from_dict("not-a-dict")
