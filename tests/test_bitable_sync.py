from engine.lib.config import load_config
from engine import bitable_sync, gen_index

FIX = "tests/fixtures/instance"

def test_build_records():
    cfg = load_config(FIX)
    projects = gen_index.scan_projects(cfg)
    recs = bitable_sync.build_records(cfg, projects, warns=[])
    r = recs[0]["fields"]
    assert r["编号"] == "QXCDC2600001"
    assert r["名称"] == "演示项目"
    assert r["毛利"] == -2295
    assert r["校验状态"] == "✅"

def test_sync_skips_when_disabled(monkeypatch):
    cfg = load_config(FIX)
    cfg.bitable["enabled"] = False
    assert bitable_sync.sync(cfg)["skipped"] is True
