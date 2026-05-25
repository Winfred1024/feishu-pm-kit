from engine import bootstrap
from engine.lib.config import load_config

FIX = "tests/fixtures/instance"

def test_render():
    out = bootstrap.render("你好 {{display}} 群 {{group_chat_id}}",
                           {"display": "演示", "group_chat_id": "oc_x"})
    assert out == "你好 演示 群 oc_x"

def test_scaffold_creates_domains(tmp_path):
    inst = tmp_path / "inst"
    bootstrap.scaffold(str(inst), domains=["项目档案", "客户档案"])
    assert (inst / "项目档案").is_dir()
    assert (inst / "客户档案").is_dir()
    assert (inst / ".state").is_dir()
    assert (inst / "模板" / "项目档案模板.md").exists()

def test_build_context():
    cfg = load_config(FIX)
    ctx = bootstrap.build_context(cfg)
    assert ctx["display"] == "演示团队"
    assert ctx["group_chat_id"] == "oc_demo"
    assert ctx["daily_report_time"] == "18:30"
    assert "甲" in ctx["team_block"] and "ou_a" in ctx["team_block"]
    assert "乙" in ctx["team_block"]
    assert "ou_a" in ctx["manager_block"]
    assert "张三" in ctx["dm_block"]

def test_render_instance_docs(tmp_path):
    # copy fixture config into a temp instance dir, render docs, assert no leftover placeholders
    import shutil, os
    inst = tmp_path / "inst"; inst.mkdir()
    shutil.copy(f"{FIX}/config.yaml", inst / "config.yaml")
    cfg = load_config(str(inst))
    bootstrap.render_instance_docs(cfg)
    claude = (inst / "CLAUDE.md").read_text(encoding="utf-8")
    assert "演示团队" in claude
    assert "{{" not in claude            # all placeholders filled
    assert (inst / "说明.md").exists()
