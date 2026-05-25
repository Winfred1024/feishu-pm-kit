from engine.lib.config import load_config
from engine import gen_index

FIX = "tests/fixtures/instance"

def test_scan_and_validate():
    cfg = load_config(FIX)
    projects = gen_index.scan_projects(cfg)
    assert len(projects) == 1
    warns = gen_index.validate(cfg, projects)
    errs = [w for w in warns if w[0] == "ERROR"]
    assert errs == []

def test_id_regex_uses_prefix():
    cfg = load_config(FIX)
    assert gen_index.id_pattern(cfg).match("QXCDC2600001")
    assert not gen_index.id_pattern(cfg).match("WRONG26X00001")
