# agent-teams：ZCode 的智能体团队

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![VirusTotal](https://img.shields.io/badge/VirusTotal-0%2F62_clean-brightgreen)](https://www.virustotal.com/gui/file/bb38aa9e682db4511ca98d058d6d2c8f252c8eb170fd3f61f8dfcf0fd5265a1b)

[English](README.md) · [Русский](README.ru.md) · **中文** · [Español](README.es.md) · [Français](README.fr.md)

把 [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams) 的做法移植到 ZCode，并由引擎而不是智能体的自律来约束验收循环：多个智能体在互相隔离的 git worktree 中开发同一份代码库，每个结果在集成前都要通过机器校验的门禁。

## 包含什么

- **状态机与 SQLite 状态**：任务状态的每次变更都是 `state.db` 中带 hash 链的保护性迁移；不会丢失更新，审计轨迹完整，自动备份与迁移
- **隔离的工作区**：每个任务一个 git worktree 和分支，记录 base commit，未提交的工作在崩溃和 release 后仍然保留
- **写入控制**：实际 diff 与任务的 `files_write` 比对；集合之外的任何写入都会让门禁失败
- **不可变的执行**：submit 要求干净的 worktree，钉住不可变快照（git ref + SQLite），验收针对快照进行；通过验收的就是被逐字节集成的同一份代码
- **机器验收门禁**：带验证命令的准则由引擎亲自执行；必需准则失败会推翻 PASS 判定。PASS 还需要结构化的验收报告（或有审计的 lead override）。executor 从不自行验收：判定需要 lead 令牌，提交需要 execution 令牌
- **集成门禁与 apply**：被接受的 SHA 按 DAG 顺序合并进集成分支并可选检查；apply 是独立的快进步骤，脏项目或基线移动会拒绝
- **恢复与隔离**：租约、心跳和整次尝试的超时；丢失的尝试被隔离（令牌作废、worktree 进入隔离区并保留），在限额内重新入队
- **可观测性**：来自子智能体通知的 token 用量、带可信度标记的成本、包含「团队对比单智能体」的运行指标、自包含的 HTML 报告和幂等的 Langfuse 导出
- **给非技术负责人的实时看板**：`team.py ui` 在浏览器中打开一个只读页面：计划示意图、时间是怎样度过的、每位专家当前在做什么、哪些事在等负责人决定以及原因、结果可信到什么程度、支出与预算的对比、出现过的问题及各自的结局，以及每项结果被接受时的文件，用通俗的话展示；页面无法改变运行状态。看板默认以英文打开，页眉中的切换项可改为俄语，服务器端的文字随之切换
- **说到做到的预算**：为团队约定总预算和单任务上限；预算用尽后不再开始新工作（退出码 2，`BUDGET_LIMIT`），正在运行的执行者不会被中止，看板会说明原因
- **用平常话交代任务**：说出您想要什么；引擎只问当下要紧的那一个问题，用平常话展示计划，得到您的同意后才创建团队（`team.py plan --brief`、`init --brief`）

- **负责人可以在看板上操作**：负责人授权后，可以暂停和继续、允许某个阶段再试一次、取消某个阶段、停止整个团队、请求检查、合并、应用、提高预算；有后果的操作先确认；lead 的令牌永远不会到达页面
- **给负责人的报告**：一个文件，平常话，十二个部分，可以直接展示；技术细节折叠在末尾


角色：lead 是 ZCode 主会话；teammate 和 verifier 是子智能体（角色档案在 `agents/`）。

## 安装

在 ZCode 中：Plugin Marketplace → Add → Add Plugin Marketplace → 填写本仓库的目录（marketplace.json 位于根目录）。然后 Personal → zcode-agent-teams → agent-teams → Install。

Skill 会以 `agent-teams` 的名字出现。引擎只需要 Python 3.10+，无其他依赖（仅标准库）。Langfuse 导出还需要 `LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`，以及可选的 `LANGFUSE_HOST`（支持 self-hosted；trace 走 OTLP 端点，events_only 模式即可）。

## 工作方式

```
lead: tasks.json (validated: DAG, paths, write overlaps)
  └─ team.py init                     prints the LEAD TOKEN once
  └─ spawn teammates (Agent tool, background)      ← 2-5 agents
       └─ teammate: claim (execution token, worktree) → work → submit
            └─ lead spawns a verifier (read-only) on each VERIFICATION REQUEST
                 ├─ engine runs command-backed criteria itself
                 ├─ PASS → verify --verdict pass --report report.json --lead-token ...
                 └─ FAIL → verify --verdict fail --feedback "..." → executor fixes
                      (2nd FAIL by default → blocked → release or handle)
  └─ team.py integrate --lead-token ... [--check CMD] [--apply]
  └─ team.py status → all completed; report --out run.html; metrics; langfuse
  └─ team.py ui → live read-only board in the browser for the owner

```

## 用法示例

- **N 个 lens 做评审**：针对同一个对象做 security、performance 和 coverage 评审，每个 lens 写入自己的输出文件
- **竞争性假设**：N 个独立调查者研究同一个 bug，辩论单独作为一个任务。防止锚定在第一个假设上
- **按层并行实现**：按互不重叠的文件拆分，`deps` 决定各批次顺序，集成门禁负责合并结果

## 什么时候不需要团队

任务有先后顺序、只改一个文件、依赖很多：一个会话或一个子智能体更划算。每多一个 teammate，token 消耗线性增加；实际收益看 `metrics`。

## 目录结构

```
plugins/agent-teams/
  .zcode-plugin/plugin.json          manifest (skills + agents)
  agents/                            executor and verifier role profiles
  skills/agent-teams/SKILL.md        the lead playbook
  skills/agent-teams/references/     teammate and verifier prompts
  skills/agent-teams/scripts/
    team.py                          engine CLI (v1.0)
    team_v02.py                      legacy v0.2 engine for old teams
    agent_teams/                     the package (engine, storage, locks,
                                     validation, workspaces, quality,
                                     observability, report, langfuse)
                                     + dashboard/ (the board page)
DESIGN.md                           看板的视觉体系：令牌、组件、规则
docs/                                architecture, state machine, security,
                                     workspace isolation, verification,
                                     observability, cost model, testing,
                                     troubleshooting
schemas/tasks.schema.json            JSON Schema for the task spec
tests/                               unit, security, concurrency (real
                                     processes), integration (scenarios A-F)
marketplace.json                     installation catalog
examples/                            task examples and run artifacts

```

## 兼容性

由 v0.2 引擎创建的团队（没有 `state.db` 的 JSON 文件）仍通过 `team_v02.py` 运行。新团队使用 `team.py` 和 SQLite 引擎。v0.2 镜像（`tasks.json`、`inbox/`、`events.jsonl`）在每次变更时仍然会写入。

## 许可证

MIT
