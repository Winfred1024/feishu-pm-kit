"""
feishu-pm-kit 部署自动化。

offline 函数 (render, scaffold, build_context, render_instance_docs, main --render-only)
可以完整单元测试。

online 函数 (fetch_team, create_base) 调用 lark-cli，无法在没有凭据的环境中单元测试。
online steps verified in Phase 5 against live lark-cli.
"""

import argparse
import json
import shutil
from pathlib import Path

from engine.lib.config import load_config
from engine.lib.lark import lark

KIT = Path(__file__).resolve().parent.parent
TPL = KIT / "templates"


# ---------------------------------------------------------------------------
# Offline helpers
# ---------------------------------------------------------------------------

def render(text: str, ctx: dict) -> str:
    """Replace each {{key}} in *text* with str(ctx[key]). Returns result."""
    for key, value in ctx.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def scaffold(instance_dir: str, domains: list) -> Path:
    """Create instance directory structure.

    Creates:
      - <instance_dir>/<domain>/ for each domain
      - <instance_dir>/.state/
      - <instance_dir>/模板/
      - copies TPL/项目档案模板.md → <instance_dir>/模板/项目档案模板.md
    """
    inst = Path(instance_dir)
    inst.mkdir(parents=True, exist_ok=True)
    for domain in domains:
        (inst / domain).mkdir(exist_ok=True)
    (inst / ".state").mkdir(exist_ok=True)
    tmpl_dir = inst / "模板"
    tmpl_dir.mkdir(exist_ok=True)
    shutil.copy(TPL / "项目档案模板.md", tmpl_dir / "项目档案模板.md")
    return inst


def build_context(cfg) -> dict:
    """Build template rendering context from a Config object."""
    feishu = cfg.feishu

    dm_chat_ids = feishu.get("dm_chat_ids") or {}
    if dm_chat_ids:
        dm_block = "\n".join(f"  - {name} P2P: `{cid}`" for name, cid in dm_chat_ids.items())
    else:
        dm_block = "  (无)"

    team = feishu.get("team") or {}
    if team:
        team_block = "\n".join(f"- {name}: `{oid}`" for oid, name in team.items())
    else:
        team_block = "- (待 bootstrap 拉取)"

    manager_open_ids = feishu.get("manager_open_ids") or []
    if manager_open_ids:
        manager_block = "\n".join(
            f"- {team.get(oid, oid)}: `{oid}`" for oid in manager_open_ids
        )
    else:
        manager_block = "- (无)"

    return {
        "display": cfg.display,
        "group_chat_id": feishu.get("group_chat_id", ""),
        "daily_report_time": cfg.agent.get("daily_report_time", ""),
        "reply_policy": cfg.agent.get("reply_policy", ""),
        "dm_block": dm_block,
        "team_block": team_block,
        "manager_block": manager_block,
    }


def render_instance_docs(cfg, templates_dir: Path = TPL) -> None:
    """Render CLAUDE.md and 说明.md from templates into cfg.dir."""
    ctx = build_context(cfg)
    for tmpl_name, out_name in [("CLAUDE.md.tmpl", "CLAUDE.md"), ("说明.md.tmpl", "说明.md")]:
        tmpl_text = (templates_dir / tmpl_name).read_text(encoding="utf-8")
        rendered = render(tmpl_text, ctx)
        (cfg.dir / out_name).write_text(rendered, encoding="utf-8")


# ---------------------------------------------------------------------------
# Online stubs — NOT unit-tested; verified in Phase 5 against live lark-cli
# ---------------------------------------------------------------------------

def fetch_team(cfg) -> dict:
    """拉群成员 -> {open_id: name}。Phase 5 用 lark-cli base/contact 子命令核对精确路径。"""
    data = lark(cfg, "im", "chat-members", "get",
                "--params", json.dumps({"chat_id": cfg.feishu["group_chat_id"]}), "--page-all")
    out = {}
    for m in (data.get("data", {}).get("items", []) if isinstance(data, dict) else []):
        out[m.get("member_id")] = m.get("name", "")
    return out


def create_base(cfg):
    """建多维表格 + 项目台账表,返回 (app_token, table_id)。Phase 5 用 --dry-run 核对 base +base-create / +field-create 参数。"""
    app = lark(cfg, "base", "+base-create", "--data",
               json.dumps({"name": f"{cfg.display} 项目台账"}, ensure_ascii=False))
    token = (app.get("data", {}) or {}).get("app", {}).get("app_token") if isinstance(app, dict) else None
    # TODO(Phase5): create 项目台账 table + fields(编号/名称/阶段/项目经理/收入/成本/毛利/最近更新/校验状态) via +field-create
    return token, None


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="feishu-pm-kit 部署工具")
    parser.add_argument("--name", required=True, help="实例名称 (instances/<name>)")
    parser.add_argument("--from", dest="from_dir", default=None,
                        help="从已有目录复制 config.yaml (可选)")
    parser.add_argument("--render-only", action="store_true",
                        help="仅重新渲染文档(迁移时使用),不执行网络操作")
    args = parser.parse_args()

    instance_path = KIT / "instances" / args.name

    if args.render_only:
        cfg = load_config(str(instance_path))
        render_instance_docs(cfg)
        print(f"[bootstrap] render-only done → {instance_path}")
        return

    # --- Full deploy flow ---------------------------------------------------

    config_file = instance_path / "config.yaml"

    # If a source dir was specified, copy its config.yaml first
    if args.from_dir:
        src = Path(args.from_dir) / "config.yaml"
        instance_path.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, config_file)
        print(f"[bootstrap] copied config from {src}")

    # Config must exist before we can proceed
    if not config_file.exists():
        instance_path.mkdir(parents=True, exist_ok=True)
        shutil.copy(TPL / "config.example.yaml", config_file)
        print(f"[bootstrap] 已创建配置模板 → {config_file}")
        print("[bootstrap] 请填写 config.yaml 后重新运行 bootstrap。")
        return

    cfg = load_config(str(instance_path))

    # Scaffold directory structure
    domains = cfg.pm.get("domains", [])
    scaffold(str(instance_path), domains=domains)
    print(f"[bootstrap] scaffold done, domains: {domains}")

    # Online: fetch team members and write back to config
    print("[bootstrap] 拉取群成员...")
    try:
        team = fetch_team(cfg)
        if team:
            import yaml
            raw = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
            raw.setdefault("feishu", {})["team"] = team
            config_file.write_text(
                yaml.dump(raw, allow_unicode=True, default_flow_style=False),
                encoding="utf-8"
            )
            print(f"[bootstrap] team 写回 config ({len(team)} 人)")
            # Reload config after update
            cfg = load_config(str(instance_path))
    except Exception as e:
        print(f"[bootstrap] 警告: 拉取群成员失败 ({e}),跳过")

    # Online: create bitable base + table
    print("[bootstrap] 建多维表格...")
    try:
        app_token, table_id = create_base(cfg)
        if app_token:
            import yaml
            raw = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
            raw.setdefault("bitable", {})["app_token"] = app_token
            if table_id:
                raw["bitable"]["table_id"] = table_id
            config_file.write_text(
                yaml.dump(raw, allow_unicode=True, default_flow_style=False),
                encoding="utf-8"
            )
            print(f"[bootstrap] bitable app_token={app_token} 写回 config")
            cfg = load_config(str(instance_path))
    except Exception as e:
        print(f"[bootstrap] 警告: 建多维表格失败 ({e}),跳过")

    # Render instance docs
    render_instance_docs(cfg)
    print(f"[bootstrap] CLAUDE.md + 说明.md 已渲染")

    print()
    print("=" * 60)
    print("[bootstrap] 部署完成!后续步骤请参阅 docs/部署清单.md:")
    print("  1. 确认飞书应用已发布 + 机器人已入群")
    print("  2. 手工核对 config.yaml 中 team / bitable 字段")
    print("  3. 跑 gen_index.py 生成总索引")
    print("  4. 完成 docs/部署清单.md 中的手动步骤")
    print("=" * 60)


if __name__ == "__main__":
    main()
