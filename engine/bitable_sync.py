import argparse, json
from engine.lib.config import load_config
from engine.lib import frontmatter as fm
from engine.lib.lark import lark
from engine import gen_index

def _status(fn, warns):
    levels = {w[0] for w in warns if w[2] and fn in w[2]}
    return "🔴" if "ERROR" in levels else ("⚠️待补充" if "WARN" in levels else "✅")

def build_records(cfg, projects, warns):
    out = []
    for p in projects:
        fnm = p.get("__file", "")
        out.append({"fields": {
            "编号": str(p.get("project_id", "")),
            "名称": str(p.get("project_name", "")),
            "阶段": str(p.get("project_stage", "")),
            "项目经理": str(p.get("project_manager", "")),
            "收入": fm.to_num(p.get("my_revenue")),
            "成本": fm.to_num(p.get("my_cost")),
            "毛利": fm.to_num(p.get("my_gross_profit")),
            "最近更新": str(p.get("last_updated", "")),
            "校验状态": _status(fnm, warns),
        }})
    return out

def sync(cfg):
    if not cfg.bitable.get("enabled"):
        return {"skipped": True}
    token, table = cfg.bitable.get("app_token"), cfg.bitable.get("table_id")
    if not (token and table):
        return {"ok": False, "error": "bitable.app_token/table_id 未配置,请先 bootstrap 建表"}
    projects = gen_index.scan_projects(cfg)
    warns = gen_index.validate(cfg, projects)
    records = build_records(cfg, projects, warns)
    existing = lark(cfg, "base", "+record-list", "--app-token", token, "--table-id", table, "--page-all")
    by_code = {}
    for it in (existing.get("data", {}).get("items", []) if isinstance(existing, dict) else []):
        by_code[it.get("fields", {}).get("编号")] = it.get("record_id")
    creates = [r for r in records if r["fields"]["编号"] not in by_code]
    updates = [{"record_id": by_code[r["fields"]["编号"]], **r} for r in records if r["fields"]["编号"] in by_code]
    if creates:
        lark(cfg, "base", "+record-batch-create", "--app-token", token, "--table-id", table,
             "--data", json.dumps({"records": creates}, ensure_ascii=False))
    if updates:
        lark(cfg, "base", "+record-batch-update", "--app-token", token, "--table-id", table,
             "--data", json.dumps({"records": updates}, ensure_ascii=False))
    return {"ok": True, "created": len(creates), "updated": len(updates)}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--instance", default="."); a = ap.parse_args()
    print(json.dumps(sync(load_config(a.instance)), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
