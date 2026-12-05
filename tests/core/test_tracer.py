"""core/tracer —— 事件追踪 + 脱敏。"""
from my_pi.core.tracer import EventTracer, redact_sensitive_data as R


class TestRedact:
    def test_key_name_sensitive(self):
        assert R({"api_key": "sk-real", "name": "bash"}) == \
            {"api_key": "***REDACTED***", "name": "bash"}

    def test_key_in_middle_of_command(self):
        # ⭐ 关键：key 藏在长命令中间也脱敏（全文查找）
        cmd = "curl -H 'Authorization: Bearer sk-abcdef1234567890abcdef' https://api.x.com"
        out = R({"command": cmd})
        assert "sk-abcdef1234567890abcdef" not in out["command"]
        assert "REDACTED" in out["command"]

    def test_nested(self):
        out = R({"args": {"header": "Bearer abcdefghij1234567890xyz"},
                 "list": ["sk-aaaaaaaaaaaaaaaaaaaa"]})
        assert "abcdefghij1234567890xyz" not in str(out)
        assert "sk-aaaaaaaaaaaaaaaaaaaa" not in str(out)

    def test_no_false_positive_short(self):
        assert R({"word": "sk-short"})["word"] == "sk-short"   # 短词不误伤
        assert R({"msg": "normal text"})["msg"] == "normal text"


class TestEventTracer:
    def test_ring_buffer_maxlen(self):
        t = EventTracer(max_events=3)
        for i in range(10):
            t.record("e", {"i": i})
        snap = t.snapshot()
        assert len(snap) == 3                  # 环形：只留最近 3
        assert [e["data"]["i"] for e in snap] == [7, 8, 9]

    def test_record_redacts_on_store(self):
        t = EventTracer()
        t.record("tool_call", {"api_key": "sk-secret123"})
        snap = t.snapshot()
        assert snap[0]["data"]["api_key"] == "***REDACTED***"   # 存时就脱敏

    def test_export(self, tmp_path):
        t = EventTracer()
        t.record("e1", {"x": 1})
        path = str(tmp_path / "trace.json")
        out = t.export(path)
        assert out == path
        import json
        d = json.load(open(path, encoding="utf-8"))
        assert d["event_count"] == 1
