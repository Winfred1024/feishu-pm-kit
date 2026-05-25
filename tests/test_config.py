import pytest
from engine.lib.config import load_config, ConfigError

FIX = "tests/fixtures/instance"

def test_load_ok():
    c = load_config(FIX)
    assert c.name == "demo"
    assert c.project_id_prefix == "QXCDC26"
    assert c.feishu["group_chat_id"] == "oc_demo"
    assert c.pm["active_stages"] == ["勘验", "报价", "合同", "施工中"]
    assert str(c.state_dir).endswith("/.state")

def test_missing_required(tmp_path):
    (tmp_path / "config.yaml").write_text("instance: {name: x}\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(str(tmp_path))
