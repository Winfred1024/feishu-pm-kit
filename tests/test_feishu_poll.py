import pytest
from engine.lib.config import load_config
from engine import feishu

FIX = "tests/fixtures/instance"

@pytest.fixture
def clean_state():
    cfg = load_config(FIX)
    # Clean breakpoint files before test
    bp = cfg.state_dir / ".last_msg_id"
    if bp.exists():
        bp.unlink()
    for name in cfg.feishu.get("dm_chat_ids", {}):
        dbp = cfg.state_dir / f".last_dm_{name}_id"
        if dbp.exists():
            dbp.unlink()
    yield
    # Cleanup after test
    if bp.exists():
        bp.unlink()
    for name in cfg.feishu.get("dm_chat_ids", {}):
        dbp = cfg.state_dir / f".last_dm_{name}_id"
        if dbp.exists():
            dbp.unlink()

def test_get_new_after_breakpoint():
    msgs = [{"message_id": "m3"}, {"message_id": "m2"}, {"message_id": "m1"}]
    assert [m["message_id"] for m in feishu.get_new(msgs, "m1")] == ["m2", "m3"]
    assert [m["message_id"] for m in feishu.get_new(msgs, None)] == ["m1", "m2", "m3"]

def test_poll_uses_config(monkeypatch, clean_state):
    cfg = load_config(FIX)
    calls = {}
    def fake_fetch(c, chat_id, **kw):
        calls.setdefault("ids", []).append(chat_id)
        return [{"message_id": "m1", "sender": {"id": "ou_b", "sender_type": "user"},
                 "create_time": "1", "msg_type": "text",
                 "content": '{"text":"hi"}'}]
    monkeypatch.setattr(feishu, "fetch_messages", fake_fetch)
    out = feishu.poll(cfg)
    assert "oc_demo" in calls["ids"]
    assert out["group"][0]["sender"] == "乙"
