import time, os
from engine.lib.config import load_config
from engine import health

FIX = "tests/fixtures/instance"

def test_event_freshness(tmp_path):
    f = tmp_path / "ws_events.jsonl"; f.write_text("{}\n")
    assert health.fresh(str(f), max_age_h=24) is True

def test_event_stale(tmp_path):
    f = tmp_path / "ws_events.jsonl"; f.write_text("{}\n")
    old = time.time() - 99*3600; os.utime(f, (old, old))
    assert health.fresh(str(f), max_age_h=24) is False

def test_event_missing(tmp_path):
    assert health.fresh(str(tmp_path / "nope.jsonl"), max_age_h=24) is False
