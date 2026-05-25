# feishu-pm-kit — 飞书 Agent 项目经理 + 项目管理系统 部署套件 · 设计文档

- **日期**:2026-05-21
- **状态**:已分段评审通过,待进入实现
- **作者**:Claude + 张三
- **目标读者**:套件实现者 / 新团队部署者

---

## 1. 背景与目标

现有 `pm-agent`(示例团队A)与 `pm-agent-oversee`(示例团队B)证明了一种模式可行:**Claude Code 本体 + `CLAUDE.md` 操作手册 + `lark-cli` 飞书通道(WebSocket 长连接为主 + 轮询兜底 + ScheduleWakeup 定时)**,充当飞书业务群里的 AI 项目经理。

但两实例各复制了一份 `poll_feishu.py`、各自硬编码 chat_id / 团队 open_id / 群名,**改一处要改两遍**。

**目标**:把这套已验证的模式产品化为 `feishu-pm-kit`——一份共享引擎驱动多个团队实例,新团队"加一份 config + 跑一条 bootstrap"即可快速上线;配套的"项目管理系统"复用已建成的 markdown + 索引治理体系,并单向镜像到飞书多维表格供团队查看。

## 2. 关键决策

| # | 决策点 | 选择 |
|---|--------|------|
| 1 | Agent 运行形态 | **模板化现有模式**(Claude Code + lark-cli,配置驱动,bootstrap 拉起) |
| 2 | PM 数据底座 | **混合**:markdown frontmatter 为唯一事实源 + **单向**推只读视图到飞书多维表格 |
| 3 | 部署自动化 | **自动可自动的 + 清单引导手动**(飞书应用创建/授权必须手动) |
| 4 | 打包方式 | **思路 B:共享引擎 + 多实例配置**(根治代码重复) |
| 5 | 运行环境 | **宿主机全局安装 `@larksuite/cli`**(弃用 box 依赖),profile 区分实例 |

## 3. 架构与目录布局

一份共享引擎(`engine/`)驱动多个团队实例(`instances/<名>/`),每个实例 = 一份 `config.yaml` + 一个数据目录。Agent 本体是 Claude Code:在实例目录下启动,自动加载该实例 `CLAUDE.md`,即化身该团队项目经理。引擎默认作用于当前实例目录(`--instance PATH` 可覆盖)。

```
feishu-pm-kit/                    # 套件仓库(git)
├── README.md
├── engine/                       # 共享引擎(唯一一份代码)
│   ├── feishu.py                 # 飞书通道:poll/send/ws-*(泛化自 poll_feishu.py)
│   ├── gen_index.py              # 索引生成 + 四项校验(泛化自治理成果)
│   ├── bitable_sync.py           # 单向推项目台账 → 飞书多维表格(只读镜像)
│   ├── bootstrap.py              # 一键部署
│   ├── health.py                 # WS 健康检查 + 自动重启
│   └── lib/{config.py, frontmatter.py}
├── templates/                    # 实例脚手架模板
│   ├── config.example.yaml
│   ├── CLAUDE.md.tmpl
│   ├── 项目档案模板.md
│   └── 说明.md.tmpl
├── instances/                    # 各团队实例(config + 数据)
│   ├── team-alpha/           # 示例团队A(迁自 pm-agent)
│   │   ├── config.yaml
│   │   ├── CLAUDE.md             # 由模板渲染
│   │   ├── 总索引.md  项目档案/ 客户档案/ 月度KPI/ 知识库/
│   │   ├── .governance/report.json
│   │   └── .state/              # 运行时:断点、ws_events.jsonl、ws.log(实例隔离)
│   └── team-beta/        # 示例团队B(迁自 pm-agent-oversee)
└── docs/
    ├── 部署清单.md                # 飞书应用创建/授权 手动步骤
    └── specs/
```

**命名约定**:套件/引擎是代码,用英文(`engine/` `instances/`);实例内业务数据目录沿用中文(`项目档案/` 等),与治理成果一致。

**核心机制**:引擎零硬编码,全部团队差异进 config;运行时状态进实例 `.state/`(取代现有 `/tmp` 的跨实例撞车)。

## 4. config.yaml schema(团队差异唯一落点)

```yaml
instance:
  name: team-alpha
  display: 示例团队A
  project_id_prefix: QXCDC26      # 编号 = prefix + 5位序号
  type_code_pos: 5                # 编号中 Z/C(正式/测试)位
feishu:
  profile: default                # lark-cli --profile(凭据存 profile,不入库)
  app_note: "见 docs/部署清单.md"
  group_chat_id: oc_xxx
  dm_chat_ids: {张三: oc_xxx, 李四: oc_xxx}
  team: {ou_xxx: 王五, ...}        # open_id->名字(bootstrap 自动拉取)
  manager_open_ids: [ou_xxx, ...] # 日报@对象
bitable:
  enabled: true
  app_token: ""                   # bootstrap 建表后回填
  table_id: ""
agent:
  daily_report_time: "18:30"
  reply_policy: at_or_relevant    # 只回 @机器人 或职责相关
  stale_days: 14
pm:
  domains: [项目档案, 客户档案, 月度KPI, 知识库]
  active_stages: [勘验, 报价, 合同, 施工中]
  final_stages: [完结, 中止]
  lead_stage: 线索
```

驱动关系:`instance/pm` → gen_index;`feishu` → feishu.py;`bitable` → bitable_sync;`agent` + `feishu.team/manager` → 渲染 CLAUDE.md。
凭据(app secret)只存 lark-cli profile,绝不进 config/git。`lib/config.py` 加载时 fail-fast 校验必填项。

## 5. 引擎模块

约定:默认作用于当前实例目录,`--instance PATH` 覆盖;运行时状态写实例 `.state/`。

| 模块 | 职责 | 命令接口 | 依赖 |
|------|------|----------|------|
| `lib/config.py` | 加载+校验 config,解析路径 | (被调用) | PyYAML |
| `lib/frontmatter.py` | frontmatter 解析、§七风险表行数、is_blank/to_num/to_date | (被调用) | — |
| `feishu.py` | 飞书通道封装 | `poll`;`send --to <群\|chat_id> --text/--markdown`;`ws-start/ws-stop/ws-status` | lark-cli, config |
| `gen_index.py` | 索引生成 + 四项校验 | `gen_index [--check]` | config, frontmatter |
| `bitable_sync.py` | 单向推飞书多维表格 | `bitable_sync` | lark-cli, config, frontmatter |
| `bootstrap.py` | 一键部署 | `bootstrap --name <实例> [--from <dir>]` | lark-cli, config, templates |
| `health.py` | WS 健康检查 + 重启 | `health [--restart]` | config, feishu |

- `feishu.py poll` 替代现有 poll_feishu.py:断点 → `.state/.last_*_id`,群/私信/team 全读 config,输出格式不变。
- `bitable_sync` 字段映射:`project_id→编号` `name→名称` `stage→阶段` `manager→项目经理` `收入/成本/毛利` `last_updated→最近更新` `校验状态(✅/⚠️/🔴,取 report.json)`;按编号 upsert,表头标注"系统生成勿手改"。
- `health.py` 把"每日 WS 健康检查"脚本化;`--restart` 自动拉起死进程。
- 隔离性:引擎只读;所有可变状态在各实例目录内。

## 6. bootstrap 部署流程

### 阶段 0 · 手动前置(docs/部署清单.md 引导,bootstrap 检测缺失则暂停)
1. 飞书开放平台创建企业自建应用 → app_id/secret
2. 开机器人能力 + 权限(im:message, im:chat, bitable:app, contact:user.id 等)
3. 发布应用 + 设可用范围
4. 机器人拉进目标业务群
5. 注册 lark-cli profile:`lark-cli auth login --app-id … --app-secret … --profile <名>`

### 阶段 1 · `python engine/bootstrap.py --name <实例>`(自动)
1. 交互收集:display、project_id_prefix、日报时间、profile(或 `--from` 跳过)
2. 校验 profile 可用(只读 API)
3. 定位群:列机器人所在群供选 / 手填 group_chat_id
4. 拉群成员 → 生成 team open_id↔名字映射写入 config
5. 创建多维表格 + 「项目台账」表(预置列),回填 app_token/table_id
6. 脚手架数据目录(项目档案/ 客户档案/ 月度KPI/ 知识库/ 模板/ 说明.md .state/)
7. 渲染 CLAUDE.md(注入团队名单/群名/职责/回复策略/日报时间)
8. 首跑 gen_index + bitable_sync(空库也跑通端到端)
9. 打印"下一步"指引

### 阶段 2 · 启动 agent(手动一次)
`cd instances/<实例> && claude` → 加载 CLAUDE.md → agent 执行 `feishu.py ws-start` + Monitor 监听 + ScheduleWakeup(poll 兜底 + 日报)。

工程保障:bootstrap **幂等**(实例存在则修复/更新,不覆盖数据);`--from ~/pm-agent` 支持迁移现有实例(导入数据 + 抽取硬编码进 config)。

## 7. 运行时数据流

三条并行环路(均由实例内 Claude Code 维持):

1. **入站消息环(实时)**:飞书群/私信 → `feishu.py ws-start`(WS)→ `.state/ws_events.jsonl` → agent Monitor 监听 → 按 reply_policy 判断 → `feishu.py send --markdown`(含@)。兜底:ScheduleWakeup 周期 `feishu.py poll`(断点防重)。
2. **PM 数据环(事件驱动)**:进度变动(群里报 / 改 项目档案/*.md frontmatter)→ agent 更新 md → `gen_index`(刷新索引/看板/report.json)→ `bitable_sync`(单向推台账)→ 团队在飞书看到更新。表格只读,改数据走"群里说 / 改 md"。
3. **节律环(定时)**:日报(到点 → 读 report.json+索引 → 进行中/阻塞/待补充/僵尸 → 发群@manager);健康自检(周期 health.py,WS 死则重启+群报告)。

**错误处理**:lark-cli 失败 → 重试+记 .state,持续失败群报警;WS 断 → health --restart;gen_index 有 ERROR → 不阻断推送但标 🔴 + 日报点名;config 非法 → fail-fast。

## 8. PM 数据模型

复用治理成果:项目 md frontmatter 为唯一事实源,四项校验(必填/占位、公式一致性、新鲜度、命名编号)。泛化点:`project_id_prefix`/阶段集/业务域改由 config 提供,每个团队用自己的编号体系,互不冲突。详见各实例 `模板/项目档案模板.md` 与治理 spec(`pm-agent/.governance/specs/2026-05-21-索引治理-design.md`)。

## 9. 迁移现有两实例
- `pm-agent` → `instances/team-alpha/`:`bootstrap --name team-alpha --from ~/pm-agent`,导入已治理的数据 + 抽 CLAUDE.md/poll_feishu.py 硬编码进 config。
- `pm-agent-oversee` → `instances/team-beta/`:同上,profile=oversee。
- 验收:两实例由同一 engine 驱动,索引/日报/表格同步正常。

## 10. 范围外 / YAGNI
- 不做独立常驻 Bot 服务 / docker 交付(已选模板化现有模式)。
- 多维表格**单向**镜像,不做双向同步(避免冲突)。
- 不做 Web 管理界面;部署的人工步骤不强求 API 全自动。
- 不合并 pm-agent 与 oversee 的业务逻辑差异之外的东西;agent 智能由 Claude Code 提供,引擎只管通道与数据。

## 11. 风险与注意
- **lark-cli 依赖**:目标机器需装好 lark-cli 并能注册 profile;wzy 当前 PATH 未直接暴露 lark-cli(可能在 .config / 别名),实现前先确认其安装方式与多维表格子命令是否齐全。
- **飞书权限**:多维表格创建、群成员读取需对应 scope,阶段 0 清单须覆盖。
- **多实例资源**:多个 Claude Code 实例常驻同一台机器,注意 CPU/内存与各自 WS 进程隔离。


## 12. lark-cli 排查结论与环境决策(2026-05-21 补)

**排查结论**
- lark-cli = 官方 `@larksuite/cli`,Lark/Feishu OpenAPI 客户端。
- **已按决策装到宿主机全局**:v1.0.36,路径 `~/.local/node-v20.17.0-linux-arm64/bin/lark-cli`,在交互 shell 的 PATH 内;**非交互 ssh / 定时任务调用需显式 export PATH**。
- 凭据/profile 存宿主 `~/.lark-cli/config.json`;`--profile` 在该 store 内选实例配置。
- 授权流程:`lark-cli config init --new`(阻塞并输出验证 URL,需浏览器打开完成)——即阶段 0 手动步骤 5。

**多维表格命令更正**(原文 `bitable` → 实际 `base`)
- 建表:`lark-cli base +base-create`、`+field-create` / `+field-list`(建/查列)
- 写:`+record-upsert`(单条 upsert)、`+record-batch-create` / `+record-batch-update`(批量)
- 读:`+record-list` / `+record-search`、`+data-query`(聚合/筛选)
- 故 `bitable_sync.py` 用 `base +record-batch-*` / `+record-upsert` 实现单向 upsert;bootstrap 建表用 `base +base-create` + `+field-create`。

**环境决策(决策 #5)**:引擎运行环境 = 宿主机全局 lark-cli,弃用 box 沙箱依赖。

**现有实例凭据迁移**:box 里已有 profile 在 `~/containers/<box>/home/<user>/.lark-cli/config.json`;迁移时复制到宿主 `~/.lark-cli/`(或在宿主重跑 `config init`)。

**风险更新**:原第 11 节"lark-cli 依赖"风险已消除(宿主机 v1.0.36 装好、`base` 命令验证可用)。
