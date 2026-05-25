# feishu-pm-kit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把已验证的「Claude Code + lark-cli」飞书项目经理模式产品化为一份共享引擎 + 多实例配置的部署套件,新团队"加一份 config + 跑一条 bootstrap"即可上线。

**Architecture:** 思路 B——`engine/` 一份共享代码,`instances/<名>/` 各持一份 `config.yaml` + 数据目录。引擎默认作用于当前实例目录(`--instance` 可覆盖),运行时状态写实例 `.state/`。Agent 本体是 Claude Code,在实例目录启动加载该实例 CLAUDE.md。

**Tech Stack:** Python 3.12、PyYAML、pytest;飞书 OpenAPI 经宿主机全局 `@larksuite/cli`(lark-cli v1.0.36,命令 `im`/`base`/`contact`,profile 区分实例);spec 见 `docs/specs/2026-05-21-feishu-pm-kit-design.md`。

**关键环境约定:** lark-cli 在 `~/.local/node-v20.17.0-linux-arm64/bin`;非交互调用必须 `export PATH` 含该目录。所有 lark-cli 调用经 `engine/feishu.py:lark()` 统一注入 PATH 与 `--profile`。

---

## 文件结构

| 文件 | 职责 |
|------|------|
| `engine/lib/config.py` | 加载+校验 `config.yaml`,返回 `Config` 对象;解析实例目录与 `.state/` |
| `engine/lib/frontmatter.py` | md frontmatter 解析、§七风险表计数、`is_blank/to_num/to_date/first_h1` |
| `engine/lib/lark.py` | `lark(cfg, *args)`:注入 PATH+`--profile` 调 lark-cli,返回解析后的 JSON |
| `engine/gen_index.py` | 索引生成 + 四项校验(由现有治理脚本泛化为读 config) |
| `engine/feishu.py` | `poll`/`send`/`ws-start|stop|status`(泛化自 poll_feishu.py) |
| `engine/bitable_sync.py` | 项目台账单向 upsert 到飞书多维表格(`base +record-batch-*`) |
| `engine/bootstrap.py` | 一键部署:脚手架、拉成员、建表、渲染 CLAUDE.md、首跑 |
| `engine/health.py` | WS 健康检查 + `--restart` |
| `templates/config.example.yaml` | 配置模板(带注释) |
| `templates/CLAUDE.md.tmpl` | agent 操作手册模板(占位符) |
| `templates/项目档案模板.md` | 项目 frontmatter 模板(取自治理成果) |
| `templates/说明.md.tmpl` | 实例说明模板 |
| `tests/` | pytest 测试,含 `tests/fixtures/instance/`(样板实例) |

**约定的共享接口(各任务须一致):**
- `Config` 属性:`.dir`(Path)`.state_dir`(Path)`.name .display .project_id_prefix .type_code_pos`、`.feishu`(dict: profile, group_chat_id, dm_chat_ids, team, manager_open_ids)、`.bitable`(dict: enabled, app_token, table_id)、`.agent`(dict: daily_report_time, reply_policy, stale_days)、`.pm`(dict: domains, active_stages, final_stages, lead_stage)
- `load_config(instance_dir=".") -> Config`
- `parse_md(path) -> (meta: dict, body: str)`;`count_risk_rows(body) -> int`;`is_blank(v) -> bool`;`to_num(v) -> float|None`;`to_date(v) -> date|None`;`first_h1(body) -> str|None`
- `lark(cfg, *args, parse=True) -> dict|str`

---

## Phase 0 · 仓库脚手架与基础库

### Task 1: 初始化套件仓库与测试环境

**Files:**
- Create: `~/feishu-pm-kit/engine/lib/__init__.py`(空)
- Create: `~/feishu-pm-kit/requirements.txt`
- Create: `~/feishu-pm-kit/.gitignore`
- Create: `~/feishu-pm-kit/pytest.ini`

- [ ] **Step 1: 建目录骨架**

```bash
cd ~/feishu-pm-kit
mkdir -p engine/lib templates instances tests/fixtures
touch engine/lib/__init__.py
```

- [ ] **Step 2: 写 requirements.txt**

```
pyyaml>=6
pytest>=8
```

- [ ] **Step 3: 写 .gitignore**

```
__pycache__/
*.pyc
instances/*/.state/
.pytest_cache/
```

- [ ] **Step 4: 写 pytest.ini**

```ini
[pytest]
testpaths = tests
python_files = test_*.py
```

- [ ] **Step 5: 安装依赖并确认 pytest 可用**

Run: `cd ~/feishu-pm-kit && export PATH="$HOME/.local/node-v20.17.0-linux-arm64/bin:$PATH"; python3 -m pip install -r requirements.txt -q && python3 -m pytest --version`
Expected: 打印 `pytest 8.x`

- [ ] **Step 6: git init + 首次提交**

```bash
cd ~/feishu-pm-kit && git init -b main
git config user.name "<your-name>" && git config user.email "you@example.com"
git add -A && git commit -m "chore: 套件脚手架与测试环境"
```

---

### Task 2: `engine/lib/frontmatter.py`

**Files:**
- Create: `engine/lib/frontmatter.py`
- Test: `tests/test_frontmatter.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_frontmatter.py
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
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_frontmatter.py -v`
Expected: FAIL（`ModuleNotFoundError: engine.lib.frontmatter`）

- [ ] **Step 3: 实现 frontmatter.py**

```python
# engine/lib/frontmatter.py
import datetime
import yaml

def parse_md(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                meta = {}
            return (meta if isinstance(meta, dict) else {}), parts[2]
    return {}, text

def first_h1(body):
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None

def is_blank(v):
    if v is None:
        return True
    s = str(v).strip()
    return s == "" or "待补充" in s

def to_num(v):
    try:
        return float(str(v).replace(",", "").replace("元", "").strip())
    except (ValueError, AttributeError):
        return None

def to_date(v):
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.datetime.strptime(str(v).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None

def count_risk_rows(body):
    rows, in_sec = 0, False
    for ln in body.splitlines():
        if ln.startswith("## "):
            in_sec = ("七" in ln and "风险" in ln)
            continue
        if in_sec and ln.strip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            joined = "".join(cells)
            if not joined or set(joined) <= set("-:"):
                continue
            if any(h in joined for h in ("时间", "事件类型", "描述", "处置", "成本影响")):
                continue
            rows += 1
    return rows
```

- [ ] **Step 4: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_frontmatter.py -v`
Expected: PASS（5 passed）

- [ ] **Step 5: 提交**

```bash
git add engine/lib/frontmatter.py tests/test_frontmatter.py
git commit -m "feat(lib): frontmatter 解析与字段工具"
```

---

### Task 3: `engine/lib/config.py` + 配置模板

**Files:**
- Create: `engine/lib/config.py`
- Create: `templates/config.example.yaml`
- Test: `tests/test_config.py`、`tests/fixtures/instance/config.yaml`

- [ ] **Step 1: 写样板实例配置(测试夹具)**

```yaml
# tests/fixtures/instance/config.yaml
instance:
  name: demo
  display: 演示团队
  project_id_prefix: QXCDC26
  type_code_pos: 5
feishu:
  profile: default
  group_chat_id: oc_demo
  dm_chat_ids: {张三: oc_dm}
  team: {ou_a: 甲, ou_b: 乙}
  manager_open_ids: [ou_a]
bitable: {enabled: true, app_token: "", table_id: ""}
agent: {daily_report_time: "18:30", reply_policy: at_or_relevant, stale_days: 14}
pm:
  domains: [项目档案, 客户档案, 月度KPI, 知识库]
  active_stages: [勘验, 报价, 合同, 施工中]
  final_stages: [完结, 中止]
  lead_stage: 线索
```

- [ ] **Step 2: 写失败测试**

```python
# tests/test_config.py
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
```

- [ ] **Step 3: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_config.py -v`
Expected: FAIL（`ModuleNotFoundError`）

- [ ] **Step 4: 实现 config.py**

```python
# engine/lib/config.py
import os
from pathlib import Path
import yaml

class ConfigError(Exception):
    pass

REQUIRED = [
    ("instance", "name"), ("instance", "project_id_prefix"),
    ("feishu", "profile"), ("feishu", "group_chat_id"),
]

class Config:
    def __init__(self, data, instance_dir):
        self.dir = Path(instance_dir).resolve()
        self.state_dir = self.dir / ".state"
        inst = data.get("instance", {})
        self.name = inst.get("name")
        self.display = inst.get("display", self.name)
        self.project_id_prefix = inst.get("project_id_prefix")
        self.type_code_pos = int(inst.get("type_code_pos", 5))
        self.feishu = data.get("feishu", {})
        self.bitable = data.get("bitable", {})
        self.agent = data.get("agent", {})
        self.pm = data.get("pm", {})
        self._raw = data

def load_config(instance_dir="."):
    path = Path(instance_dir) / "config.yaml"
    if not path.exists():
        raise ConfigError(f"找不到 {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    missing = [f"{a}.{b}" for a, b in REQUIRED
               if not (data.get(a) or {}).get(b)]
    if missing:
        raise ConfigError("config 缺必填项: " + ", ".join(missing))
    cfg = Config(data, instance_dir)
    cfg.state_dir.mkdir(exist_ok=True)
    return cfg
```

- [ ] **Step 5: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_config.py -v`
Expected: PASS（2 passed）

- [ ] **Step 6: 写 templates/config.example.yaml**(内容同 Step 1 夹具,但值改为占位+注释,见 spec 第 4 段;`name/display/group_chat_id` 注明"部署时填")

- [ ] **Step 7: 提交**

```bash
git add engine/lib/config.py templates/config.example.yaml tests/test_config.py tests/fixtures/instance/config.yaml
git commit -m "feat(lib): config 加载与校验"
```

---

## Phase 1 · 索引引擎泛化

### Task 4: `engine/gen_index.py`(由治理脚本泛化为读 config)

**来源:** 现有 `~/pm-agent/工具/gen_index.py`(已验证可用)。本任务=搬入 engine 并去硬编码:常量 `STALE_DAYS / ACTIVE_STAGES / FINAL_STAGES / ID_RE / 域列表` 改为从 `Config` 读取,frontmatter 工具改 import `lib.frontmatter`。

**Files:**
- Create: `engine/gen_index.py`
- Test: `tests/test_gen_index.py`、`tests/fixtures/instance/项目档案/QXCDC2600001_demo.md`

- [ ] **Step 1: 放一个夹具项目档案**

```markdown
<!-- tests/fixtures/instance/项目档案/QXCDC2600001_demo.md -->
---
project_id: QXCDC2600001
project_name: 演示项目
project_type: C
project_stage: 中止
project_manager: 甲
last_updated: 2026-05-03
my_revenue: 2399
my_cost: 4694
my_gross_profit: -2295
risk_event_count: 0
client_company: 演示公司
project_address: 成都
project_source: 资源方
---
# 演示项目
## 七、风险异常事件
| 时间 | 事件类型 | 描述 | 处置 | 成本影响 |
|---|---|---|---|---|
```

- [ ] **Step 2: 写失败测试**

```python
# tests/test_gen_index.py
from engine.lib.config import load_config
from engine import gen_index

FIX = "tests/fixtures/instance"

def test_scan_and_validate():
    cfg = load_config(FIX)
    projects = gen_index.scan_projects(cfg)
    assert len(projects) == 1
    warns = gen_index.validate(cfg, projects)
    errs = [w for w in warns if w[0] == "ERROR"]
    assert errs == []          # 毛利-2295=2399-4694 一致;编号合法;risk=0

def test_id_regex_uses_prefix():
    cfg = load_config(FIX)
    assert gen_index.id_pattern(cfg).match("QXCDC2600001")
    assert not gen_index.id_pattern(cfg).match("WRONG26X00001")
```

- [ ] **Step 3: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_gen_index.py -v`
Expected: FAIL（`ImportError` / `AttributeError`）

- [ ] **Step 4: 实现 engine/gen_index.py**

要点(在现有脚本基础上改造,完整搬运 render_* 函数,以下列出关键差异):

```python
# engine/gen_index.py（核心改造片段）
import re, sys, json, argparse, datetime
from engine.lib.config import load_config
from engine.lib import frontmatter as fm

def id_pattern(cfg):
    # QXCDC26 -> ^QXCD[ZC]26\d{5}$ ；用 prefix 推导:去掉类型位生成正则
    pre = cfg.project_id_prefix       # e.g. QXCDC26 (含一个类型位 C 在第5位)
    head = pre[:cfg.type_code_pos-1]  # QXCD
    tail = pre[cfg.type_code_pos:]    # 26
    return re.compile(rf"^{re.escape(head)}[ZC]{re.escape(tail)}\d{{5}}$")

def scan_projects(cfg):
    import glob, os
    recs = []
    for path in sorted(glob.glob(str(cfg.dir / "项目档案" / "*.md"))):
        if os.path.basename(path) == "索引.md":
            continue
        meta, body = fm.parse_md(path)
        meta["__file"] = os.path.basename(path)
        meta["__risk_rows"] = fm.count_risk_rows(body)
        recs.append(meta)
    return recs

def validate(cfg, projects):
    # 与治理脚本同逻辑,但 ACTIVE/FINAL 取 cfg.pm，STALE 取 cfg.agent["stale_days"]，
    # id 正则取 id_pattern(cfg)，type_code_pos 取 cfg.type_code_pos。
    ...
```

实现细则:把治理版 `gen_index.py` 的 `validate / render_master / render_projects_index / render_simple_index / main` 全量搬入;凡引用常量处替换为 `cfg.pm["active_stages"]` 等;`main()` 改为 `argparse`(`--instance` 默认 `.`、`--check`),开头 `cfg = load_config(args.instance)`。

- [ ] **Step 5: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_gen_index.py -v`
Expected: PASS（2 passed）

- [ ] **Step 6: 端到端生成确认**

Run: `cd ~/feishu-pm-kit && python3 -m engine.gen_index --instance tests/fixtures/instance && ls tests/fixtures/instance/总索引.md`
Expected: 打印"🔴 ERROR 0",生成 `总索引.md`

- [ ] **Step 7: 提交**

```bash
git add engine/gen_index.py tests/test_gen_index.py "tests/fixtures/instance/项目档案/QXCDC2600001_demo.md"
git commit -m "feat(engine): gen_index 泛化为读 config"
```

---

## Phase 2 · 飞书通道

### Task 5: `engine/lib/lark.py` + `engine/feishu.py poll`

**Files:**
- Create: `engine/lib/lark.py`、`engine/feishu.py`
- Test: `tests/test_feishu_poll.py`

- [ ] **Step 1: 写失败测试(monkeypatch lark 调用)**

```python
# tests/test_feishu_poll.py
from engine.lib.config import load_config
from engine import feishu

FIX = "tests/fixtures/instance"

def test_get_new_after_breakpoint():
    msgs = [{"message_id": "m3"}, {"message_id": "m2"}, {"message_id": "m1"}]
    assert [m["message_id"] for m in feishu.get_new(msgs, "m1")] == ["m2", "m3"]
    assert [m["message_id"] for m in feishu.get_new(msgs, None)] == ["m1", "m2", "m3"]

def test_poll_uses_config(monkeypatch):
    cfg = load_config(FIX)
    calls = {}
    def fake_fetch(c, chat_id, **kw):
        calls.setdefault("ids", []).append(chat_id)
        return [{"message_id": "m1", "sender": {"id": "ou_b", "sender_type": "user"},
                 "create_time": "1", "msg_type": "text",
                 "content": '{"text":"hi"}'}]
    monkeypatch.setattr(feishu, "fetch_messages", fake_fetch)
    out = feishu.poll(cfg)
    assert "oc_demo" in calls["ids"]            # 群
    assert out["group"][0]["sender"] == "乙"     # open_id->名字映射来自 config.team
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_feishu_poll.py -v`
Expected: FAIL（`ModuleNotFoundError`）

- [ ] **Step 3: 实现 lib/lark.py**

```python
# engine/lib/lark.py
import os, json, subprocess

NODE_BIN = os.path.expanduser("~/.local/node-v20.17.0-linux-arm64/bin")

def lark(cfg, *args, parse=True):
    env = {**os.environ,
           "PATH": NODE_BIN + ":" + os.environ.get("PATH", ""),
           "LARK_CLI_NO_PROXY": "1", "HTTPS_PROXY": "", "https_proxy": ""}
    cmd = ["lark-cli", *args, "--profile", cfg.feishu["profile"]]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if not parse:
        return r.stdout
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "raw": r.stdout, "stderr": r.stderr}
```

- [ ] **Step 4: 实现 feishu.py(poll 部分)**

```python
# engine/feishu.py
import os, json, argparse
from engine.lib.config import load_config
from engine.lib.lark import lark

def fetch_messages(cfg, chat_id, page_size=30):
    data = lark(cfg, "im", "+chat-messages-list", "--chat-id", chat_id,
                "--page-size", str(page_size), "--sort", "desc", "--as", "bot")
    return data.get("data", {}).get("messages", []) if isinstance(data, dict) else []

def get_new(messages, last_id):
    if not messages:
        return []
    if not last_id:
        return list(reversed(messages))
    new = []
    for m in messages:
        if m["message_id"] == last_id:
            break
        new.append(m)
    return list(reversed(new))

def _read(p):
    try: return open(p).read().strip()
    except OSError: return None
def _write(p, v): open(p, "w").write(v + "\n")

def _norm(cfg, m):
    sid = m.get("sender", {}).get("id", "")
    return {"id": m["message_id"],
            "sender": cfg.feishu.get("team", {}).get(sid, m.get("sender", {}).get("name", "未知")),
            "sender_id": sid, "time": m.get("create_time", ""),
            "content": (lambda c: (json.loads(c).get("text", c) if c.startswith("{") else c))(m.get("content", "")),
            "type": m.get("msg_type", "text")}

def poll(cfg):
    result = {"group": [], "dm": {}}
    bp = cfg.state_dir / ".last_msg_id"
    gm = fetch_messages(cfg, cfg.feishu["group_chat_id"])
    if gm: _write(str(bp), gm[0]["message_id"])
    for m in get_new(gm, _read(str(bp))):
        if m.get("sender", {}).get("sender_type") == "app": continue
        result["group"].append(_norm(cfg, m))
    for name, cid in cfg.feishu.get("dm_chat_ids", {}).items():
        dbp = cfg.state_dir / f".last_dm_{name}_id"
        dm = fetch_messages(cfg, cid)
        if dm: _write(str(dbp), dm[0]["message_id"])
        result["dm"][name] = [_norm(cfg, m) for m in get_new(dm, _read(str(dbp)))
                              if m.get("sender", {}).get("sender_type") != "app"]
    return result

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["poll", "send", "ws-start", "ws-stop", "ws-status"])
    ap.add_argument("--instance", default=".")
    ap.add_argument("--to"); ap.add_argument("--text"); ap.add_argument("--markdown")
    args = ap.parse_args()
    cfg = load_config(args.instance)
    if args.cmd == "poll":
        print(json.dumps(poll(cfg), ensure_ascii=False, indent=2))
    # send / ws-* 在 Task 6 实现

if __name__ == "__main__":
    main()
```

- [ ] **Step 5: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_feishu_poll.py -v`
Expected: PASS（2 passed）

- [ ] **Step 6: 提交**

```bash
git add engine/lib/lark.py engine/feishu.py tests/test_feishu_poll.py
git commit -m "feat(engine): feishu poll + lark 调用封装"
```

---

### Task 6: `feishu.py` send / ws-* 子命令

**Files:**
- Modify: `engine/feishu.py`
- Test: `tests/test_feishu_send.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_feishu_send.py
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
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_feishu_send.py -v`
Expected: FAIL（`AttributeError: mention`）

- [ ] **Step 3: 在 feishu.py 增加 send / ws-* / mention**

```python
# 在 engine/feishu.py 顶部 import 后补:
from engine.lib.lark import lark   # 供测试 monkeypatch 用本模块名

def mention(open_id, name):
    return f'<at user_id="{open_id}">{name}</at>'

def _resolve_to(cfg, to):
    return cfg.feishu["group_chat_id"] if to in (None, "group") else to

def send(cfg, to=None, text=None, markdown=None):
    chat = _resolve_to(cfg, to)
    args = ["im", "+messages-send", "--as", "bot", "--chat-id", chat]
    if markdown is not None:
        args += ["--markdown", markdown]
    else:
        args += ["--msg-type", "text", "--content", json.dumps({"text": text or ""}, ensure_ascii=False)]
    return lark(cfg, *args)

WS_LOG = "ws.log"; WS_EVENTS = "ws_events.jsonl"; WS_PID = "ws.pid"

def ws_start(cfg):
    import subprocess
    ev = cfg.state_dir / WS_EVENTS; lg = cfg.state_dir / WS_LOG; pid = cfg.state_dir / WS_PID
    if pid.exists() and _proc_alive(int(pid.read_text() or 0)):
        return {"ok": True, "msg": "already running"}
    env = {**os.environ, "PATH": os.path.expanduser("~/.local/node-v20.17.0-linux-arm64/bin")+":"+os.environ.get("PATH",""), "LARK_CLI_NO_PROXY":"1"}
    cmd = ["lark-cli","event","+subscribe","--as","bot",
           "--event-types","im.message.receive_v1,im.message.recalled_v1",
           "--compact","--profile",cfg.feishu["profile"]]
    with open(ev,"a") as fo, open(lg,"a") as fl:
        p = subprocess.Popen(cmd, stdout=fo, stderr=fl, env=env, start_new_session=True)
    pid.write_text(str(p.pid)); return {"ok": True, "pid": p.pid}

def _proc_alive(pid):
    try: os.kill(pid, 0); return True
    except (OSError, ValueError): return False

def ws_status(cfg):
    pid = cfg.state_dir / WS_PID
    alive = pid.exists() and _proc_alive(int(pid.read_text() or 0))
    return {"ok": True, "running": alive}

def ws_stop(cfg):
    pid = cfg.state_dir / WS_PID
    if pid.exists() and _proc_alive(int(pid.read_text() or 0)):
        os.kill(int(pid.read_text()), 15)
    return {"ok": True}
```

并在 `main()` 的分支补:`send` → `print(send(cfg, args.to, args.text, args.markdown))`;`ws-start/ws-stop/ws-status` → 调对应函数并打印。

- [ ] **Step 4: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_feishu_send.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: 提交**

```bash
git add engine/feishu.py tests/test_feishu_send.py
git commit -m "feat(engine): feishu send 与 WebSocket 管理"
```

---

## Phase 3 · 多维表格同步

### Task 7: `engine/bitable_sync.py`

**Files:**
- Create: `engine/bitable_sync.py`
- Test: `tests/test_bitable_sync.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_bitable_sync.py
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
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_bitable_sync.py -v`
Expected: FAIL（`ModuleNotFoundError`）

- [ ] **Step 3: 实现 bitable_sync.py**

```python
# engine/bitable_sync.py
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
    # 拉现有记录,按「编号」决定 create/update(单向 upsert)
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
```

> 注:`base +record-batch-create/update` 的精确 `--data` 字段名以 `lark-cli base +record-batch-create --help` 为准,实现时先 `--dry-run` 验证 payload 形状。

- [ ] **Step 4: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_bitable_sync.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: 提交**

```bash
git add engine/bitable_sync.py tests/test_bitable_sync.py
git commit -m "feat(engine): 多维表格单向 upsert 同步"
```

---

## Phase 4 · 部署、模板、健康检查

### Task 8: 实例模板文件

**Files:**
- Create: `templates/CLAUDE.md.tmpl`、`templates/说明.md.tmpl`、`templates/项目档案模板.md`

- [ ] **Step 1: 写 CLAUDE.md.tmpl**

以现有 `pm-agent/CLAUDE.md` 为蓝本,把团队/群/职责段中的具体值替换为占位符:`{{display}}` `{{group_chat_id}}` `{{team_block}}`(由 bootstrap 渲染 open_id↔名字清单)`{{manager_block}}` `{{daily_report_time}}` `{{reply_policy}}`;命令示例统一改为 `python3 ../../engine/feishu.py …` 与 `python3 ../../engine/gen_index.py`。

- [ ] **Step 2: 写 项目档案模板.md**

直接取治理成果:`~/pm-agent/模板/项目档案模板.md` 的内容(完整 9 节 + frontmatter),`project_id` 占位写成 `{{prefix前缀}}{Z|C}{NNNNN}`。

- [ ] **Step 3: 写 说明.md.tmpl**

取治理成果 `~/pm-agent/说明.md`,路径里的 `工具/gen_index.py` 改为 `../../engine/gen_index.py --instance .`。

- [ ] **Step 4: 提交**

```bash
git add templates/
git commit -m "feat(templates): 实例脚手架模板"
```

---

### Task 9: `engine/bootstrap.py`

**Files:**
- Create: `engine/bootstrap.py`
- Test: `tests/test_bootstrap.py`

- [ ] **Step 1: 写失败测试(只测可纯函数化的脚手架/渲染,不测网络)**

```python
# tests/test_bootstrap.py
from engine import bootstrap

def test_render_template():
    out = bootstrap.render("你好 {{display}} 群 {{group_chat_id}}",
                           {"display": "演示", "group_chat_id": "oc_x"})
    assert out == "你好 演示 群 oc_x"

def test_scaffold_creates_domains(tmp_path):
    inst = tmp_path / "inst"
    bootstrap.scaffold(str(inst), domains=["项目档案", "客户档案"])
    assert (inst / "项目档案").is_dir()
    assert (inst / "客户档案").is_dir()
    assert (inst / ".state").is_dir()
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_bootstrap.py -v`
Expected: FAIL（`ModuleNotFoundError`）

- [ ] **Step 3: 实现 bootstrap.py**

```python
# engine/bootstrap.py
import argparse, re, shutil
from pathlib import Path
from engine.lib.lark import lark

KIT = Path(__file__).resolve().parent.parent
TPL = KIT / "templates"

def render(text, ctx):
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text

def scaffold(instance_dir, domains):
    d = Path(instance_dir); d.mkdir(parents=True, exist_ok=True)
    for dom in domains:
        (d / dom).mkdir(exist_ok=True)
    (d / ".state").mkdir(exist_ok=True)
    (d / "模板").mkdir(exist_ok=True)
    shutil.copy(TPL / "项目档案模板.md", d / "模板" / "项目档案模板.md")
    return d

def fetch_team(cfg_like_profile, group_chat_id):
    """拉群成员 -> {open_id: name}。cfg_like_profile 是含 feishu.profile 的轻对象。"""
    data = lark(cfg_like_profile, "im", "chat-members", "get",
                "--params", f'{{"chat_id":"{group_chat_id}"}}', "--page-all")
    out = {}
    for m in (data.get("data", {}).get("items", []) if isinstance(data, dict) else []):
        out[m.get("member_id")] = m.get("name", "")
    return out

def create_base(cfg_like_profile, name):
    """建多维表格 + 项目台账表,返回 (app_token, table_id)。字段以 base +base-create / +field-create。"""
    app = lark(cfg_like_profile, "base", "+base-create", "--data",
               f'{{"name":"{name} 项目台账"}}')
    token = app.get("data", {}).get("app", {}).get("app_token") if isinstance(app, dict) else None
    # 默认表 table_id 从返回取;列(编号/名称/阶段/项目经理/收入/成本/毛利/最近更新/校验状态)用 +field-create 逐个建
    ...
    return token, None

# main(): argparse --name [--from DIR]；交互收集 → scaffold → (在线)fetch_team/create_base 回填 config →
#   渲染 CLAUDE.md/说明.md → 首跑 gen_index + bitable_sync → 打印下一步与部署清单缺失项。
```

> 在线步骤(fetch_team/create_base、回填 config、首跑)放进 `main()`,实现时对每个 lark 调用先 `--dry-run` 核对参数;`--help` 确认 `im chat-members get` 与 `base +base-create` 的精确路径/字段。纯函数(`render`/`scaffold`)由上面测试覆盖。

- [ ] **Step 4: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_bootstrap.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: 写 docs/部署清单.md**(阶段0手动步骤:建应用→权限→发布→拉群→`lark-cli config init --new` 授权)并提交

```bash
git add engine/bootstrap.py tests/test_bootstrap.py docs/部署清单.md
git commit -m "feat(engine): bootstrap 部署 + 部署清单"
```

---

### Task 10: `engine/health.py`

**Files:**
- Create: `engine/health.py`
- Test: `tests/test_health.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_health.py
import time
from engine.lib.config import load_config
from engine import health

FIX = "tests/fixtures/instance"

def test_event_freshness(tmp_path):
    f = tmp_path / "ws_events.jsonl"; f.write_text("{}\n")
    assert health.fresh(str(f), max_age_h=24) is True

def test_event_stale(tmp_path):
    f = tmp_path / "ws_events.jsonl"; f.write_text("{}\n")
    import os; old = time.time() - 99*3600; os.utime(f, (old, old))
    assert health.fresh(str(f), max_age_h=24) is False
```

- [ ] **Step 2: 运行确认失败**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_health.py -v`
Expected: FAIL（`ModuleNotFoundError`）

- [ ] **Step 3: 实现 health.py**

```python
# engine/health.py
import argparse, os, time, json
from engine.lib.config import load_config
from engine import feishu

def fresh(events_path, max_age_h=24):
    if not os.path.exists(events_path):
        return False
    return (time.time() - os.path.getmtime(events_path)) < max_age_h * 3600

def check(cfg, restart=False):
    st = feishu.ws_status(cfg)
    ev = cfg.state_dir / "ws_events.jsonl"
    ok = st["running"] and fresh(str(ev))
    if not ok and restart:
        feishu.ws_start(cfg)
        return {"ok": False, "action": "restarted"}
    return {"ok": ok, "running": st["running"], "fresh": fresh(str(ev))}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--instance", default="."); ap.add_argument("--restart", action="store_true")
    a = ap.parse_args(); print(json.dumps(check(load_config(a.instance), a.restart), ensure_ascii=False))

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 运行确认通过**

Run: `cd ~/feishu-pm-kit && python3 -m pytest tests/test_health.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: 提交**

```bash
git add engine/health.py tests/test_health.py
git commit -m "feat(engine): WS 健康检查与自动重启"
```

---

## Phase 5 · 迁移现有两实例

### Task 11: 迁移 pm-agent → instances/team-alpha

**Files:**
- Create: `instances/team-alpha/config.yaml`(据 `pm-agent/CLAUDE.md` + `工具/poll_feishu.py` 的硬编码填:group_chat_id、dm_chat_ids、team、manager_open_ids、prefix=QXCDC26、profile=default)
- Move: `pm-agent` 下数据目录 → `instances/team-alpha/`(项目档案/ 客户档案/ 月度KPI/ 知识库/ 模板/ 说明.md .governance/)

- [ ] **Step 1: 复制飞书凭据到宿主机**

```bash
mkdir -p ~/.lark-cli
cp ~/containers/<box>/home/<user>/.lark-cli/config.json ~/.lark-cli/config.json
export PATH="$HOME/.local/node-v20.17.0-linux-arm64/bin:$PATH"
lark-cli config show
```
Expected: 显示已配置的 app(非 "not configured")

- [ ] **Step 2: 建实例目录并迁数据**

```bash
cd ~/feishu-pm-kit
mkdir -p instances/team-alpha
cp -a ~/pm-agent/项目档案 ~/pm-agent/客户档案 ~/pm-agent/月度KPI ~/pm-agent/知识库 ~/pm-agent/模板 ~/pm-agent/说明.md ~/pm-agent/.governance instances/team-alpha/
```

- [ ] **Step 3: 写 config.yaml**(用 spec 第 4 段的 team-alpha 实例值,team 取自 pm-agent CLAUDE.md 的 open_id 清单)

- [ ] **Step 4: 跑 gen_index 验证(不依赖网络)**

Run: `cd ~/feishu-pm-kit && python3 -m engine.gen_index --instance instances/team-alpha --check; echo "退出码 $?"`
Expected: "🔴 ERROR 0",退出码 0

- [ ] **Step 5: 渲染 CLAUDE.md**

Run: `cd ~/feishu-pm-kit && python3 -m engine.bootstrap --name team-alpha --from ~/pm-agent --render-only`
Expected: 生成 `instances/team-alpha/CLAUDE.md`

- [ ] **Step 6: 提交**

```bash
git add instances/team-alpha
git commit -m "feat(instances): 迁入示例团队A实例"
```

---

### Task 12: 迁移 pm-agent-oversee → instances/team-beta + 联调

**Files:**
- Create: `instances/team-beta/config.yaml`(profile=oversee,group_chat_id/team 取自 pm-agent-oversee/CLAUDE.md)

- [ ] **Step 1: 复制 oversee 凭据**(若在另一 box,定位其 `.lark-cli/config.json` 并以 `--profile oversee` 形式合并到宿主 `~/.lark-cli`)

- [ ] **Step 2: 建实例 + config.yaml**(参照 Task 11;数据目录:oversee 暂无项目档案则建空域)

- [ ] **Step 3: 在线联调一个实例**(需阶段0已就绪)

Run:
```bash
cd ~/feishu-pm-kit && export PATH="$HOME/.local/node-v20.17.0-linux-arm64/bin:$PATH"
python3 -m engine.feishu poll --instance instances/team-alpha | head -20
```
Expected: 输出群/私信新消息 JSON(无凭据错误)

- [ ] **Step 4: 多维表格首次同步(在表已建/配置后)**

Run: `python3 -m engine.bitable_sync --instance instances/team-alpha`
Expected: `{"ok": true, "created": N, ...}`,飞书多维表格出现项目台账

- [ ] **Step 5: 提交并打 tag**

```bash
git add instances/team-beta
git commit -m "feat(instances): 迁入示例团队B实例"
git tag v0.1.0
```

---

## 验收标准
- `python3 -m pytest` 全绿(frontmatter/config/gen_index/feishu/bitable/bootstrap/health)
- 两实例由同一 `engine/` 驱动,`gen_index --check` 退出码 0
- `feishu poll` 拉到真实消息;`bitable_sync` 在飞书生成项目台账
- 新团队上线路径:阶段0清单 → `bootstrap --name <新>` → `cd instances/<新> && claude`
