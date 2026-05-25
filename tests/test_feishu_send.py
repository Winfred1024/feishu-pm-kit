from engine.lib.config import load_config
from engine import feishu

FIX = "tests/fixtures/instance"

def test_mention():
    assert feishu.mention("ou_a", "甲") == '<at user_id="ou_a">甲</at>'

def test_send_builds_cmd(monkeypatch):
    cfg = load_config(FIX)
    captured = {}
    monkeypatch.setattr(feishu, "lark", lambda c, *a, **k: captured.setdefault("args", a) or {"ok": True})
    feishu.send(cfg, to="group", markdown="hi")
    assert "+messages-send" in captured["args"]
    assert cfg.feishu["group_chat_id"] in captured["args"]
    assert "--markdown" in captured["args"]
