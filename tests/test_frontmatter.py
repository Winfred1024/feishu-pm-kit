from engine.lib import frontmatter as fm

SAMPLE = """---
project_id: QXCDC2600001
my_revenue: 2399
last_updated: 2026-05-03
client_company: （待补充）
---
# 示例食品项目
## 七、风险异常事件
| 时间 | 事件类型 | 描述 | 处置 | 成本影响 |
|---|---|---|---|---|
| 2026-04-23 | 设备故障 | x | y | 100 |
"""

def test_parse_md(tmp_path):
    p = tmp_path / "a.md"; p.write_text(SAMPLE, encoding="utf-8")
    meta, body = fm.parse_md(str(p))
    assert meta["project_id"] == "QXCDC2600001"
    assert meta["my_revenue"] == 2399
    assert "示例" in body

def test_count_risk_rows(tmp_path):
    p = tmp_path / "a.md"; p.write_text(SAMPLE, encoding="utf-8")
    _, body = fm.parse_md(str(p))
    assert fm.count_risk_rows(body) == 1

def test_is_blank():
    assert fm.is_blank("（待补充）") and fm.is_blank("") and fm.is_blank(None)
    assert not fm.is_blank("成都")

def test_to_num_and_date():
    assert fm.to_num("2,399") == 2399.0
    assert fm.to_num("（待补充）") is None
    assert str(fm.to_date("2026-05-03")) == "2026-05-03"

def test_first_h1(tmp_path):
    p = tmp_path / "a.md"; p.write_text(SAMPLE, encoding="utf-8")
    _, body = fm.parse_md(str(p))
    assert fm.first_h1(body) == "示例食品项目"
