# agent-teams: agent teams for ZCode

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![VirusTotal: v2.1.0a6 tarball, 0 of 62 flagged](https://img.shields.io/badge/VirusTotal-v2.1.0a6_tarball%3A_0_of_62_flagged-brightgreen)](https://www.virustotal.com/gui/file/bb38aa9e682db4511ca98d058d6d2c8f252c8eb170fd3f61f8dfcf0fd5265a1b)

**English** · [Русский](README.ru.md) · [中文](README.zh.md) · [Español](README.es.md) · [Français](README.fr.md)

Hand a task to a team of AI specialists and keep it under control without reading code: describe what you want in plain words, confirm the plan, watch the board, and get a result that was checked before it was accepted, with a report you can show to a manager.

A port of the [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams) approach to ZCode, with the acceptance loop enforced by the engine instead of agent discipline: several agents work in isolated git worktrees over one code base, every result goes through the acceptance gate before integration.

## What it does for you

| Your situation | What the engine does |
|---|---|
| You have a task and no plan | It asks the one question that matters now, shows the plan in words, and the lead creates the team only after your yes |
| The work is running | Each specialist works in its own isolated workspace and writes only to the files it was given. A write outside them fails the check |
| A specialist hands in work | Somebody else checks it: the engine runs the criteria commands itself, and only the lead gives the verdict. What passed goes into the result byte for byte |
| You open the board | You see what the team is doing now, how much is done, what each specialist is doing, what waits for your decision, and how much of the budget is spent. Plain words, in English or in Russian, with a second level for the technical details |
| You need to step in | From the board: pause, one more attempt of a stage, cancel a stage, stop the team (what was accepted is still assembled), raise the budget. An action with consequences asks first |
| A specialist stops answering | No work is lost: the stage goes back to the queue (within the restart limits), the folder of the failed attempt is kept, and the board shows it |
| The money is running out | The engine holds the budget of the team and the limit per stage. When it is spent, no new work starts, and the board says why |
| The work is finished | A report in one file, twelve sections, fit to show a manager |

## Why it is useful

- **As a tool.** For work that divides into independent parts: one object reviewed in several lenses (security, performance, coverage), competing hypotheses about one bug, implementation by layers. Your attention goes to the decisions, not to the process.
- **As a safety net.** The board shows only what the engine recorded. A cost that is not known is said to be not known.
- **As a base to build on.** A port of the Claude Code Agent Teams approach to ZCode. MIT license, no network, no dependencies: Python 3.10 and git are all it needs.

## What is proven, and what is not

Proven by runs:

- Two live runs with model agents are recorded in the repository. On 25 November 2026 two executors and two independent verifiers took a change of the engine itself through acceptance and integration. On 7 December 2026 a team of four stages ran on the released engine: a verifier caught a real defect, the lead handed over the work of a lost specialist, and the team was stopped from the board while an executor was alive. What the second run showed to be wrong is fixed since 2.1.0a7, each finding held by a test.
- 1568 automated tests on macOS, with Python 3.10 to 3.15.
- The board of a hundred stages and twenty specialists opens in a browser in about half a second.

Not proven yet:

- That the board is clear to people without a technical background: a session with five people has not been run. The 2.1 line is published as alpha releases, and 2.1.0 waits for that session.
- Whether two, three or five executors pay off against one: the comparison has not been run.
- Windows and Linux: the latest changes were run on macOS only.
- A currency other than the US dollar.
- A phone in the hand, and a screen reader.

## What is inside

- **State machine and SQLite state**: every task status change is a guarded, hash-chained transition in `state.db`; no lost updates, full audit trail, automatic backups and migrations
- **Isolated workspaces**: one git worktree and branch per attempt of a task, base commit recorded, uncommitted work survives crashes and releases
- **Write-set control**: the actual diff is compared against the task's `files_write`; any write outside the set fails the gate
- **Immutable execution**: submit demands a clean worktree, pins an immutable snapshot (git ref + SQLite), and verification runs against that snapshot; what passed is byte-for-byte what integrates
- **Machine acceptance gate**: criteria with a verification command are run by the engine itself; a failed required criterion overrides a PASS verdict. A PASS additionally requires a structured verification report (or an audited lead override). The executor never verifies its own work: verdicts require the lead token, submissions the execution token
- **Integration gate and apply**: accepted commit SHAs merge in DAG order into an integration branch with an optional check; apply is a separate fast-forward step that refuses a dirty project or a moved base
- **Recovery and fencing**: lease, heartbeat and execution timeouts; lost attempts are fenced (dead token, quarantined workspace kept for salvage) and requeued within restart limits
- **Observability**: token usage from subagent notifications, cost with explicit quality flags, run metrics including the multi-agent vs single-agent comparison, a self-contained HTML report and an idempotent Langfuse export
- **Live board for a non-technical owner**: `team.py ui` serves a read-only page and prints its address (`--open` also opens the browser) with the plan as a graph, how the time went, what each specialist is doing now, what waits for the owner's decision and why, how far the results can be trusted, the spend against the budget, the problems and how each ended, and the files of every result as they were accepted, in plain words; it changes nothing by itself and lets the owner act only when the lead started it with that authority (next point). The board opens in English; a field in its header switches it to Russian, and the words of the server follow
- **A budget that holds**: agree a budget for the team and a limit per task; once it is spent, no new work starts (exit code 2, `BUDGET_LIMIT`), running executors are not stopped, and the board says why
- **A task in plain words**: describe what you want; the engine asks the one question that matters now, shows the plan in words, and builds the team only after your yes (`team.py plan --brief`, `init --brief`)
- **The owner can act from the board**: when the lead lends it authority, pause and resume, allow one more attempt of a stage, cancel a stage, stop the whole team, ask for a check, integrate, apply, raise the budget, each with a confirmation where there are consequences; the lead token never reaches the page
- **A report for a manager**: one file in plain words, twelve sections, fit to show; the technical details are folded at its end

Roles: the lead is the main ZCode session; teammates and verifiers are subagents (role profiles ship in `agents/`).

## Installation

Clone the repository (`git clone https://github.com/vonavikon/zcode-agent-teams.git`). ZCode → Plugin Marketplace → Add → Add Plugin Marketplace → point to the directory of the clone (marketplace.json is in its root). Then Personal → zcode-agent-teams → agent-teams → Install.

The skill appears as `agent-teams`. The engine needs Python 3.10+ and git, and nothing else (standard library only). The board has no sign-in and answers, by default, only on the machine where it was started. The Langfuse export additionally needs `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and optionally `LANGFUSE_HOST` (self-hosted works; traces go to the OTLP endpoint, so the events_only mode is enough).

## How it works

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

## Recipes

- **Review in N lenses**: security, performance and coverage over one object, each lens writes its own output file
- **Competing hypotheses**: N independent investigators of one bug, the debate is a separate task. Guards against anchoring on the first hypothesis
- **Parallel implementation by layers**: a split into non-overlapping files, `deps` set the order of waves, the integration gate merges the result

## When a team is not needed

Sequential tasks, edits to one file, many dependencies: one session or one subagent is cheaper. Tokens grow linearly with each teammate. `metrics` gives an estimate of the speedup, the sum of the task durations divided by the wall time, not a run with one agent.

## Structure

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
DESIGN.md                           the visual system of the board: tokens, components, rules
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

## Compatibility

Teams created by the v0.2 engine (JSON files without `state.db`) keep working through `team_v02.py` (the legacy engine is not covered by the test suite). New teams use `team.py` and the SQLite engine. The v0.2 mirrors (`tasks.json`, `inbox/`, `events.jsonl`) are still written for every mutation.

## License

MIT
