# agent-teams：ZCode 的智能体团队

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![VirusTotal: v2.1.0a6 tarball, 0 of 62 flagged](https://img.shields.io/badge/VirusTotal-v2.1.0a6_tarball%3A_0_of_62_flagged-brightgreen)](https://www.virustotal.com/gui/file/bb38aa9e682db4511ca98d058d6d2c8f252c8eb170fd3f61f8dfcf0fd5265a1b)

[English](README.md) · [Русский](README.ru.md) · **中文** · [Español](README.es.md) · [Français](README.fr.md)

把一项任务交给一支 AI 专家团队，并在不读代码的情况下掌握它的进展：用平常话描述您想要什么，确认计划，在看板上观看，最后拿到一份在验收前经过检查的结果，以及一份可以给负责人看的报告。

把 [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams) 的做法移植到 ZCode，并由引擎而不是智能体的自律来约束验收循环：多个智能体在互相隔离的 git worktree 中开发同一份代码库，每个结果在集成前都要经过验收门禁。

## 它能为您做什么

| 您的情况 | 引擎做什么 |
|---|---|
| 有任务，还没有计划 | 它只问眼下要紧的那一个问题，用文字展示计划，并由 lead 在您同意之后才创建团队 |
| 工作正在进行 | 每位专家在自己的隔离工作区里工作，只写分给它的文件。写到范围之外，检查不通过 |
| 专家交付工作 | 由别人检查：准则里的命令由引擎自己运行，判定只由 lead 作出。通过检查的内容逐字节进入最终结果 |
| 您打开看板 | 能看到团队现在在做什么、完成了多少、每位专家在做什么、什么在等您决定、预算花了多少。用平常话表达，可选英语或俄语，另有一个技术细节层 |
| 您需要介入 | 在看板上：暂停、让某个阶段再试一次、取消某个阶段、停止团队（已通过的仍会组装）、提高预算。有后果的操作会先请求确认 |
| 某位专家不再响应 | 工作不会丢失：阶段回到队列（在重试次数上限内），失败尝试的文件夹保留下来，看板会显示 |
| 钱快用完 | 引擎守住团队预算和单个阶段的上限。用完之后不再开始新工作，看板会说明原因 |
| 工作结束 | 一份文件形式的报告，十二个部分，可以直接展示给负责人 |

## 为什么有用

- **作为工具。** 适合能拆成独立部分的工作：同一个对象从多个角度评审（安全、性能、覆盖），同一个 bug 的多种假设，按层实现。您的注意力放在决策上，而不是过程上。
- **作为保险。** 看板只显示引擎记录过的内容。不知道的成本就写不知道。
- **作为基础。** 把 Claude Code Agent Teams 的做法移植到 ZCode。MIT 许可证，不联网，无依赖：只需要 Python 3.10 和 git。

## 已证明的和尚未证明的

已由实际运行证明：

- 仓库记录了两次使用模型智能体的实际运行。2026 年 11 月 25 日，两个执行者和两个独立验收者把引擎自身的一处改动送过了验收与集成。2026 年 12 月 7 日，一支四个阶段的团队在已发布的引擎上运行：验收者发现了一个真实缺陷，lead 接手了掉线专家的工作，团队是在一个执行者仍在运行时从看板上停止的。第二次运行暴露的问题自 2.1.0a7 起已修复，每一项都有测试守住。
- 1568 个自动化测试，在 macOS 上，Python 3.10 到 3.15。
- 一百个阶段、二十位专家的看板在浏览器里约半秒打开。

尚未证明：

- 看板对没有技术背景的人是否清楚：五人访谈还没有做。2.1 系列以 alpha 版本发布，2.1.0 要等这次访谈。
- 两个、三个或五个执行者相对一个是否划算：对比还没有运行。
- Windows 和 Linux：最近的改动只在 macOS 上运行过。
- 美元以外的货币。
- 手持手机，以及屏幕阅读器。

## 包含什么

- **状态机与 SQLite 状态**：任务状态的每次变更都是 `state.db` 中带 hash 链的保护性迁移；不会丢失更新，审计轨迹完整，自动备份与迁移
- **隔离的工作区**：任务的每次尝试各有一个 git worktree 和分支，记录 base commit，未提交的工作在崩溃和 release 后仍然保留
- **写入控制**：实际 diff 与任务的 `files_write` 比对；集合之外的任何写入都会让门禁失败
- **不可变的执行**：submit 要求干净的 worktree，钉住不可变快照（git ref + SQLite），验收针对快照进行；通过验收的就是被逐字节集成的同一份代码
- **机器验收门禁**：带验证命令的准则由引擎亲自执行；必需准则失败会推翻 PASS 判定。PASS 还需要结构化的验收报告（或有审计的 lead override）。executor 从不自行验收：判定需要 lead 令牌，提交需要 execution 令牌
- **集成门禁与 apply**：被接受的 SHA 按 DAG 顺序合并进集成分支并可选检查；apply 是独立的快进步骤，脏项目或基线移动会拒绝
- **恢复与隔离**：租约、心跳和整次尝试的超时；丢失的尝试被隔离（令牌作废、worktree 进入隔离区并保留），在限额内重新入队
- **可观测性**：来自子智能体通知的 token 用量、带可信度标记的成本、包含「团队对比单智能体」的运行指标、自包含的 HTML 报告和幂等的 Langfuse 导出
- **给非技术负责人的实时看板**：`team.py ui` 提供一个只读页面并打印它的地址（`--open` 会同时打开浏览器）：计划示意图、时间是怎样度过的、每位专家当前在做什么、哪些事在等负责人决定以及原因、结果可信到什么程度、支出与预算的对比、出现过的问题及各自的结局，以及每项结果被接受时的文件，用通俗的话展示；页面本身不改变任何东西，只有 lead 以这项权限启动它时，负责人才可以在上面操作（见下一条）。看板默认以英文打开，页眉中的切换项可改为俄语，服务器端的文字随之切换
- **说到做到的预算**：为团队约定总预算和单任务上限；预算用尽后不再开始新工作（退出码 2，`BUDGET_LIMIT`），正在运行的执行者不会被中止，看板会说明原因
- **用平常话交代任务**：说出您想要什么；引擎只问当下要紧的那一个问题，用平常话展示计划，得到您的同意后才创建团队（`team.py plan --brief`、`init --brief`）
- **负责人可以在看板上操作**：lead 授权后，可以暂停和继续、允许某个阶段再试一次、取消某个阶段、停止整个团队、请求检查、合并、应用、提高预算；有后果的操作先确认；lead 的令牌永远不会到达页面
- **给负责人的报告**：一个文件，平常话，十二个部分，可以直接展示；技术细节折叠在末尾


角色：lead 是 ZCode 主会话；teammate 和 verifier 是子智能体（角色档案在 `agents/`）。

## 安装

先克隆仓库（`git clone https://github.com/vonavikon/zcode-agent-teams.git`）。在 ZCode 中：Plugin Marketplace → Add → Add Plugin Marketplace → 填写克隆目录（marketplace.json 位于其根目录）。然后 Personal → zcode-agent-teams → agent-teams → Install。

Skill 会以 `agent-teams` 的名字出现。引擎只需要 Python 3.10+ 和 git，无其他依赖（仅标准库）。看板没有登录，默认只在启动它的那台机器上应答。Langfuse 导出还需要 `LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`，以及可选的 `LANGFUSE_HOST`（支持 self-hosted；trace 走 OTLP 端点，events_only 模式即可）。

## 工作方式

```
lead: tasks.json (validated: DAG, paths, write overlaps)
  └─ team.py init                     prints the LEAD TOKEN once
  └─ spawn teammates (Agent tool, background)      ← 2-5 agents
       └─ teammate: claim (execution token, worktree) → work → submit
            └─ lead spawns a verifier (read-only) on each VERIFICATION REQUEST
                 ├─ engine runs command-backed criteria itself
                 ├─ PASS → verify --verdict pass --report report.json --lead-token ...
                 └─ FAIL → verify --verdict fail --feedback "..." --lead-token ... → executor fixes
                      (2nd FAIL by default → blocked: the lead releases it or handles it)
  └─ team.py integrate --lead-token ... [--check CMD] [--apply]
  └─ team.py status → all completed; report --out run.html; metrics; langfuse
  └─ team.py ui → the address of the live read-only board for the owner

```

## 用法示例

- **N 个 lens 做评审**：针对同一个对象做 security、performance 和 coverage 评审，每个 lens 写入自己的输出文件
- **竞争性假设**：N 个独立调查者研究同一个 bug，辩论单独作为一个任务。防止锚定在第一个假设上
- **按层并行实现**：按互不重叠的文件拆分，`deps` 决定各批次顺序，集成门禁负责合并结果

## 什么时候不需要团队

任务有先后顺序、只改一个文件、依赖很多：一个会话或一个子智能体更划算。每多一个 teammate，token 消耗线性增加。`metrics` 给出的是加速倍数的估算：各任务耗时之和除以总耗时，并不是只用一个智能体跑出来的结果。

## 目录结构

```
plugins/agent-teams/
  .zcode-plugin/plugin.json          manifest (skills + agents)
  agents/                            executor and verifier role profiles
  skills/agent-teams/SKILL.md        the lead playbook
  skills/agent-teams/references/     teammate and verifier prompts
  skills/agent-teams/scripts/
    team.py                          engine CLI
    team_v02.py                      legacy v0.2 engine for old teams
    agent_teams/                     the package (engine, storage, locks,
                                     validation, workspaces, quality,
                                     observability, report, langfuse)
                                     + dashboard/ (the board page)
DESIGN.md                           看板的视觉体系：令牌、组件、规则
PRODUCT.md                          what the product is for and what is proven
SPEC.md                             the contract of the engine
BACKLOG.md                          what is done and what is open
docs/                                architecture, state machine, security,
                                     workspace isolation, verification,
                                     observability, cost model, testing,
                                     troubleshooting, i18n,
                                     usability protocol
schemas/tasks.schema.json            JSON Schema for the task spec
schemas/verification-report.schema.json  JSON Schema for a verification report
tests/                               unit, security, concurrency (real
                                     processes), integration scenarios
marketplace.json                     installation catalog
examples/                            task examples and run artifacts

```

## 兼容性

由 v0.2 引擎创建的团队（没有 `state.db` 的 JSON 文件）仍通过 `team_v02.py` 运行；旧引擎不在测试覆盖范围内。新团队使用 `team.py` 和 SQLite 引擎。v0.2 镜像（`tasks.json`、`inbox/`、`events.jsonl`）在每次变更时仍然会写入。

## 许可证

MIT
