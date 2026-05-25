#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PM-Agent 文档索引生成 + 治理校验 (单一事实源:各项目 md frontmatter)

流水线:扫描解析 → 内存登记表 → 四项校验 → 渲染产出
产出:总索引.md / 各业务域 索引.md / .governance/report.json

用法:
  python3 -m engine.gen_index                         # 生成 + 校验 + 写文件
  python3 -m engine.gen_index --check                 # 只校验,不写,有 ERROR 退出非零
  python3 -m engine.gen_index --instance /path/to/   # 指定实例目录
"""
import sys, re, json, datetime, argparse

from engine.lib import frontmatter as fm
from engine.lib.config import load_config

TODAY = datetime.date.today()
GEN_HEADER = "> 🤖 由 engine/gen_index.py 自动生成,请勿手改 · 生成于 {ts}\n"

# 字段名列表 — 与业务无关,保持为模块常量
REQ_ALWAYS = ["project_id", "project_name", "client_company", "project_address",
              "project_type", "project_source", "project_stage", "project_manager",
              "last_updated"]
REQ_FINAL = ["start_date", "end_date", "contract_area_sqm", "my_revenue", "my_cost",
             "tech_conclusion", "business_conclusion", "is_success_case"]
TS_RE = re.compile(r"_\d{6}_\d{4}\.md$")        # 残留时间戳旧版


# ---------- 配置衍生 ----------

def id_pattern(cfg):
    """根据 config 的 project_id_prefix 和 type_code_pos 生成项目编号正则。"""
    pre = cfg.project_id_prefix          # e.g. QXCDC26 (type char at position type_code_pos)
    head = pre[:cfg.type_code_pos - 1]   # QXCD
    tail = pre[cfg.type_code_pos:]       # 26
    return re.compile(rf"^{re.escape(head)}[ZC]{re.escape(tail)}\d{{5}}$")


# ---------- 登记表 ----------

def scan_projects(cfg):
    recs = []
    pdir = cfg.dir / cfg.pm["domains"][0]
    for path in sorted(pdir.glob("*.md")):
        if path.name == "索引.md":
            continue
        meta, body = fm.parse_md(str(path))
        meta["__file"] = path.name
        meta["__path"] = str(path)
        meta["__risk_rows"] = fm.count_risk_rows(body)
        recs.append(meta)
    return recs


def list_md(cfg, domain):
    d = cfg.dir / domain
    out = []
    if not d.is_dir():
        return out
    for path in sorted(d.glob("*.md")):
        if path.name == "索引.md":
            continue
        meta, body = fm.parse_md(str(path))
        out.append({"file": path.name,
                    "title": fm.first_h1(body) or path.stem,
                    "last_updated": meta.get("last_updated")})
    return out


# ---------- 校验 ----------

def validate(cfg, projects):
    warns = []  # (level, domain, file, field, msg)  level: ERROR / WARN
    active_stages = set(cfg.pm["active_stages"])
    final_stages = set(cfg.pm["final_stages"])
    stale_days = cfg.agent.get("stale_days", 14)
    id_re = id_pattern(cfg)

    def W(level, f, field, msg):
        warns.append((level, "项目", f, field, msg))

    seen_ids = {}
    for p in projects:
        fn = p.get("__file", "?")
        stage = str(p.get("project_stage", "")).strip()
        # V1 必填/占位
        for field in REQ_ALWAYS:
            if fm.is_blank(p.get(field)):
                W("WARN", fn, field, "必填字段缺失/待补充")
        if stage in final_stages:
            for field in REQ_FINAL:
                if fm.is_blank(p.get(field)):
                    W("WARN", fn, field, f"{stage}项目缺该字段")
        # V2 公式/一致性
        rev = fm.to_num(p.get("my_revenue"))
        cost = fm.to_num(p.get("my_cost"))
        gp = fm.to_num(p.get("my_gross_profit"))
        if None not in (rev, cost, gp) and abs(gp - (rev - cost)) > 0.5:
            W("ERROR", fn, "my_gross_profit", f"毛利应={rev-cost:g} 实为{gp:g}")
        sr = fm.to_num(p.get("my_should_receive"))
        diff = fm.to_num(p.get("my_revenue_diff"))
        if None not in (rev, sr, diff) and abs(diff - (rev - sr)) > 0.5:
            W("ERROR", fn, "my_revenue_diff", f"差异应={rev-sr:g} 实为{diff:g}")
        rec = p.get("risk_event_count")
        if rec is not None and fm.to_num(rec) is not None and int(fm.to_num(rec)) != p["__risk_rows"]:
            W("ERROR", fn, "risk_event_count", f"应={p['__risk_rows']}(§七表行数) 实为{rec}")
        pid = str(p.get("project_id", ""))
        ptype = str(p.get("project_type", "")).strip()
        if len(pid) >= cfg.type_code_pos and ptype and pid[cfg.type_code_pos - 1] != ptype:
            W("ERROR", fn, "project_type",
              f"id 第{cfg.type_code_pos}位 {pid[cfg.type_code_pos-1]} 与 project_type {ptype} 不符")
        # V3 新鲜度
        lu = fm.to_date(p.get("last_updated"))
        if stage in active_stages and lu and (TODAY - lu).days > stale_days:
            W("WARN", fn, "last_updated", f"进行中项目已 {(TODAY-lu).days} 天未更新(僵尸预警)")
        # V4 命名/编号
        if not id_re.match(pid):
            W("ERROR", fn, "project_id", f"编号 {pid!r} 不符合 {id_re.pattern}")
        elif not fn.startswith(pid + "_"):
            W("ERROR", fn, "__file", f"文件名应以 {pid}_ 开头")
        seen_ids.setdefault(pid, []).append(fn)
    for pid, files in seen_ids.items():
        if len(files) > 1:
            warns.append(("ERROR", "项目", ", ".join(files), "project_id", f"编号重复:{pid}"))
    # 残留时间戳旧版(全库扫)
    for path in cfg.dir.rglob("*.md"):
        if TS_RE.search(path.name):
            warns.append(("ERROR", "命名", str(path.relative_to(cfg.dir)), "__file", "残留带时间戳旧版"))
    return warns


# ---------- 渲染 ----------

def status_cell(fn, warns):
    levels = {w[0] for w in warns if w[2] and fn in w[2]}
    if "ERROR" in levels:
        return "🔴飘红"
    if "WARN" in levels:
        return "⚠️待补充"
    return "✅"


def cell(v):
    return "(缺)" if fm.is_blank(v) else str(v)


def render_projects_index(cfg, projects, warns, ts):
    active_stages = set(cfg.pm["active_stages"])
    final_stages = set(cfg.pm["final_stages"])
    lead_stage = cfg.pm["lead_stage"]

    L = [f"# {cfg.display} 项目索引\n", GEN_HEADER.format(ts=ts), "\n"]
    by = {"active": [], "final": [], "lead": [], "other": []}
    for p in projects:
        s = str(p.get("project_stage", "")).strip()
        if s in active_stages:
            by["active"].append(p)
        elif s in final_stages:
            by["final"].append(p)
        elif s == lead_stage:
            by["lead"].append(p)
        else:
            by["other"].append(p)

    L.append("## 进行中(勘验/报价/合同/施工中)\n\n")
    if by["active"]:
        L.append("| 编号 | 名称 | 阶段 | 项目经理 | 最近更新 | 状态 | 链接 |\n|---|---|---|---|---|---|---|\n")
        for p in by["active"]:
            fn = p["__file"]
            L.append(f"| {cell(p.get('project_id'))} | {cell(p.get('project_name'))} | "
                     f"{cell(p.get('project_stage'))} | {cell(p.get('project_manager'))} | "
                     f"{cell(p.get('last_updated'))} | {status_cell(fn, warns)} | [→]({fn}) |\n")
    else:
        L.append("(当前无)\n")

    L.append("\n## 已完结 / 已中止\n\n")
    if by["final"]:
        L.append("| 编号 | 名称 | 阶段 | 收入 | 成本 | 毛利 | 成功案例 | 状态 | 链接 |\n"
                 "|---|---|---|---|---|---|---|---|---|\n")
        ti = tc = tg = 0.0
        for p in by["final"]:
            fn = p["__file"]
            r = fm.to_num(p.get("my_revenue"))
            c = fm.to_num(p.get("my_cost"))
            g = fm.to_num(p.get("my_gross_profit"))
            if r:
                ti += r
            if c:
                tc += c
            if g:
                tg += g
            sc = {True: "✅", False: "❌"}.get(p.get("is_success_case"), "(缺)")
            L.append(f"| {cell(p.get('project_id'))} | {cell(p.get('project_name'))} | "
                     f"{cell(p.get('project_stage'))} | {cell(p.get('my_revenue'))} | "
                     f"{cell(p.get('my_cost'))} | {cell(p.get('my_gross_profit'))} | "
                     f"{sc} | {status_cell(fn, warns)} | [→]({fn}) |\n")
        L.append(f"\n合计(仅含已填项):收入 {ti:g} / 成本 {tc:g} / 毛利 {tg:g}\n")
    else:
        L.append("(当前无)\n")

    L.append(f"\n## 销售{lead_stage}\n\n")
    if by["lead"]:
        L.append("| 编号 | 名称 | 来源 | 联系人 | 链接 |\n|---|---|---|---|---|\n")
        for p in by["lead"]:
            fn = p["__file"]
            contact = " / ".join(
                x for x in [str(p.get("contact_name", "")).strip(),
                             str(p.get("contact_phone", "")).strip()]
                if x and "待补充" not in x
            ) or "(待补充)"
            L.append(f"| {cell(p.get('project_id'))} | {cell(p.get('project_name'))} | "
                     f"{cell(p.get('project_source'))} | {contact} | [→]({fn}) |\n")
    else:
        L.append("(当前无)\n")

    if by["other"]:
        L.append("\n## 其他/未分类阶段\n\n")
        for p in by["other"]:
            L.append(f"- {cell(p.get('project_id'))} {cell(p.get('project_name'))} "
                     f"(阶段:{cell(p.get('project_stage'))}) [→]({p['__file']})\n")
    return "".join(L)


def render_simple_index(title, domain, items, ts):
    L = [f"# {title}\n", GEN_HEADER.format(ts=ts), "\n"]
    if items:
        L.append("| 文件 | 标题 | 最近更新 |\n|---|---|---|\n")
        for it in items:
            lu = it.get("last_updated") or "—"
            L.append(f"| [{it['file']}]({it['file']}) | {it['title']} | {lu} |\n")
    else:
        L.append("(暂无)\n")
    return "".join(L)


def render_master(cfg, projects, warns, counts, ts):
    active_stages = set(cfg.pm["active_stages"])
    final_stages = set(cfg.pm["final_stages"])
    lead_stage = cfg.pm["lead_stage"]
    domains = cfg.pm["domains"]   # first domain is always 项目档案

    errs = sum(1 for w in warns if w[0] == "ERROR")
    wns = sum(1 for w in warns if w[0] == "WARN")
    perr = {}
    pwn = {}
    for lv, dom, *_ in warns:
        (perr if lv == "ERROR" else pwn)[dom] = (perr if lv == "ERROR" else pwn).get(dom, 0) + 1

    L = [f"# 📋 {cfg.display} 文档总索引\n", GEN_HEADER.format(ts=ts), "\n## 健康看板\n\n"]
    L.append("| 业务域 | 数量 | 🔴错误 | ⚠️告警 |\n|---|---|---|---|\n")

    # First domain (项目档案) carries error/warn counts; others show — for errors
    first_domain = domains[0]
    L.append(f"| [{first_domain}]({first_domain}/索引.md) | {counts.get(first_domain, 0)} | "
             f"{perr.get('项目', 0)} | {pwn.get('项目', 0)} |\n")
    for domain in domains[1:]:
        L.append(f"| [{domain}]({domain}/索引.md) | {counts.get(domain, 0)} | — | — |\n")

    total = sum(counts.values())
    L.append(f"| **合计** | {total} | **{errs}** | **{wns}** |\n")
    L.append("\n### ⚠️ 需要关注\n\n")
    shown = [w for w in warns if w[0] == "ERROR"] + [w for w in warns if w[0] == "WARN"]
    if shown:
        for lv, dom, f, field, msg in shown[:15]:
            icon = "🔴" if lv == "ERROR" else "⚠️"
            L.append(f"- {icon} [{dom}] {f} · `{field}`:{msg}\n")
        if len(shown) > 15:
            L.append(f"- … 其余 {len(shown)-15} 条见 `.governance/report.json`\n")
    else:
        L.append("- ✅ 暂无\n")

    L.append("\n## 导航\n\n")
    na = sum(1 for p in projects if str(p.get("project_stage", "")).strip() in active_stages)
    nf = sum(1 for p in projects if str(p.get("project_stage", "")).strip() in final_stages)
    nl = sum(1 for p in projects if str(p.get("project_stage", "")).strip() == lead_stage)
    L.append(f"- 📁 [{first_domain}]({first_domain}/索引.md) — "
             f"进行中 {na} / 完结中止 {nf} / {lead_stage} {nl}\n")
    for domain in domains[1:]:
        count = counts.get(domain, 0)
        L.append(f"- 📁 [{domain}]({domain}/索引.md) — {count} 份\n")
    return "".join(L)


# ---------- main ----------

def main():
    parser = argparse.ArgumentParser(description="PM-Agent 文档索引生成 + 治理校验")
    parser.add_argument("--instance", default=".", help="实例目录路径 (含 config.yaml)")
    parser.add_argument("--check", action="store_true", help="只校验,不写文件")
    args = parser.parse_args()

    cfg = load_config(args.instance)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    domains = cfg.pm["domains"]
    first_domain = domains[0]  # 项目档案

    projects = scan_projects(cfg)
    domain_items = {}
    for domain in domains[1:]:
        domain_items[domain] = list_md(cfg, domain)

    counts = {first_domain: len(projects)}
    for domain in domains[1:]:
        counts[domain] = len(domain_items[domain])

    warns = validate(cfg, projects)

    errs = [w for w in warns if w[0] == "ERROR"]
    wns = [w for w in warns if w[0] == "WARN"]

    # Print summary (same format as original)
    parts = [f"{first_domain} {len(projects)}"]
    for domain in domains[1:]:
        parts.append(f"{domain} {counts[domain]}")
    print("扫描:" + " / ".join(parts))
    print(f"校验:🔴 ERROR {len(errs)} · ⚠️ WARN {len(wns)}")
    for lv, dom, f, field, msg in warns:
        print(f"  [{lv}] {dom} {f} {field}: {msg}")

    if not args.check:
        def w(rel, content):
            path = cfg.dir / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"  写出 {rel}")

        w("总索引.md", render_master(cfg, projects, warns, counts, ts))
        w(f"{first_domain}/索引.md", render_projects_index(cfg, projects, warns, ts))
        for domain in domains[1:]:
            w(f"{domain}/索引.md",
              render_simple_index(f"{domain}索引", domain, domain_items[domain], ts))

        report = {
            "generated_at": ts,
            "summary": {"errors": len(errs), "warns": len(wns), **counts},
            "items": [{"level": lv, "domain": dom, "file": f, "field": fld, "msg": msg}
                      for lv, dom, f, fld, msg in warns]
        }
        w(".governance/report.json", json.dumps(report, ensure_ascii=False, indent=2))

    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
