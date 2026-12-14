# agent-teams engine specification

This document is the single source of truth for the engine's behavior.
README files describe the product, SKILL.md the lead's playbook, docs/
the mechanism details; when they disagree with this file, this file wins.

Comments in the code and the documents under `docs/` cite two working
specifications that are not published: the hardening spec and the v2.1
spec. Their section numbers are not the numbers of this document. Where
a comment and this document disagree, this document is right and the
comment is stale.

## Versioning

| Artifact | Where | Current |
|---|---|---|
| Plugin | plugin.json, marketplace.json | 2.1.0a9 |
| Engine | agent_teams/version.py ENGINE_VERSION | 2.1.0a9 |
| Task specification format | agent_teams/version.py SPEC_VERSION | 1.1 |
| SQLite schema | storage.SCHEMA_VERSION (PRAGMA user_version) | 4 |
| Verification report | verification.REPORT_SCHEMA_VERSION | 1.0 |

The versions evolve independently; every change to behavior bumps the
engine version, every storage change adds a migration.

## 1. Purpose and scope

The engine lets one lead session run a team of subagents over a shared
code base with an acceptance loop enforced technically: the artifact
that passed verification is byte-for-byte the artifact integrated into
the project. Out of scope: sandboxing a hostile executor with arbitrary
machine access (see Security model).

## 2. System architecture

Package `agent_teams/`: cli (entry team.py), engine (operations),
statemachine + storage (state), locking (OS file lock), validation
(spec checks), workspaces (git worktrees, snapshots), quality (machine
gate, integration merge), verification (report validation),
observability (usage, cost, metrics), report (the document for a
manager), onboarding (a brief in plain words), langfuse (export),
viewmodel (the reader's words), analytics (what the numbers mean:
quality, budget, problems, integration, the comparison of teams),
planview (the plan as a graph and the timeline), events (the journal
and its hash chain), config (the limits of a team), i18n (the words in
two languages), errors (the codes the command line exits with),
version, dashboard_data + dashboard_server and dashboard/ (the
read-only board, section 16). The v0.2 single-file
engine remains as team_v02.py for legacy teams.

Team directory `.agent-teams/<team>/`: state.db (SQLite, WAL), locks/
(OS lock), backups/, tasks/<task>/attempts/<n>/workspace (per-attempt
worktrees), tasks/<task>/quarantine/ (fenced attempts),
integration/workspace, verify-ws (ephemeral), and v0.2 mirrors
(tasks.json, inbox/, events.jsonl).

## 3. Roles and permissions

Lead (the main session): holds the lead token printed once by init and
stored hashed; applies verdicts, releases, cancels, recovers,
integrates, applies, overrides. Executors (subagents): claim with a
per-attempt execution token printed once, heartbeat, submit. Verifiers
(read-only subagents): check and return structured reports; they hold
no tokens and cannot change state. A free-text `--by` value is an actor
record and grants nothing.

## 4. Task specification

JSON with optional title (the name of the team for people), goal (what
it is for), config and agents, and a non-empty tasks array
(schemas/tasks.schema.json). The config may carry a budget (section 17)
and declare a benchmark (section 18). A task may carry a description (what it
is about). These three are words for people: optional, shown by the
board as they are (specification format 1.1; older specifications stay
valid). Validated before creation: unique ids,
name patterns, acceptance criteria (structured with types
test/code_review/file_check/security_check/documentation/manual, or
legacy strings), dependency DAG (unknown deps, cycles rejected), path
rules (no absolute/traversal/reserved paths, symlink escape detection),
write overlaps (error unless ordered by deps or explicitly allowed with
a reason).

A task without an id is refused like one with a bad id
(E_TASK_ID_INVALID), and `deps` that is not a list is an error of
the field (E_TASK_FIELD_TYPE): neither ends in a traceback (since
2.1.0a9). A tasks file that cannot be read, or is not JSON, is
refused in words by `init --tasks` and `plan --tasks` (since
2.1.0a9).
## 5. State machine

Task statuses: pending, in_progress, awaiting_verification, completed,
blocked, cancelled; completed and cancelled are terminal. Every
transition checks the edge, the initiator role, guards on the previous
status, and appends a hash-chained event. The lead may cancel a stage
that is pending or already in work (since 2.1.0a5, v2.1 spec 17): the
attempt is fenced as recovery fences a lost executor. The lead may also
hand a result over for a specialist whose execution token was lost
(in_progress -> awaiting_verification with the lead as the initiator,
since 2.1.0a6): the event names the specialist and the lead's reason.
Failed verdicts count immediately: the Nth failed round blocks the task
(max_verification_failures, default 2). Recovery events (timeout,
quarantine) are events and attempt records, not task statuses.

Run statuses: active, integration_running, integration_failed,
apply_pending, finished, aborted. A run never claims "finished" until
apply (or a shared-mode integrate) actually landed. `aborted` is a run
the lead stopped (`abort`, since 2.1.0a6): every task that was not
finished is cancelled as `cancel` would cancel it, and the run is
closed; the results accepted before can still be integrated, and the
run is never resumed: to go on, the team is built again. The stop is a
fact of the run and outlives the statuses that follow it (since
2.1.0a7): `stopped_at` on the run's record and a `team_aborted` event.
A stopped team whose accepted results were then merged and applied is
`finished`, and the board, the report and the comparison say that it
was stopped and that part of its plan was cancelled.

A claim of a cancelled task is refused with the sentence a submit and
a pulse get (`TASK_CANCELLED`), not with the bare sentence of the
state machine (since 2.1.0a9).
## 6. Execution lifecycle

init validates, records the run base commit (HEAD of the git project),
creates the lead token; from a brief in plain words it makes the
specification first (section 19). claim checks roles and dependencies,
prints the
execution token, creates the per-attempt workspace and branch from the
task's last verified checkpoint or the run base, sets the lease.
heartbeat refreshes the lease of the stage its token belongs to (since
2.1.0a7): an executor may hold two stages in work at once, one
returned by a failed check and the next it took, and each token
reaches its own stage; the row of the agent names only the last stage
it touched. submit demands a clean worktree
(staged/unstaged/untracked rejected with the file list, gitignored
files exempt) whose HEAD descends from the task base, pins an immutable
snapshot, and moves to awaiting_verification. An isolated-mode
submission that changes no file while the task declared `files_write`
is an empty result: the submit says so and the gate refuses a PASS on
it (section 9). The lead can hand a committed result over for a
specialist whose token was lost, the agent crashed or the provider
refused it (`submit --lead-token --reason`, since 2.1.0a6): the same
rules hold as for the specialist's own submit, and the journal names
the specialist and the lead's reason. With uncommitted files in the
specialist's workspace there is nothing to hand over: the refusal is
worded for the lead and names the two ways (to commit in that
workspace, vouching for the work, or to let the stage be redone
through `recover`). recover requeues tasks on
lease expiry, heartbeat timeout or execution timeout, fences the old
attempt (dead token, quarantined directory), respecting the restart
limit; it is idempotent. Its answer says where the workspace of each
fenced attempt was kept (`quarantined`), and git forgets the moved
worktree at once (since 2.1.0a7).

A refusal names its reason (since 2.1.0a7). A `claim` on a stopped
team is refused with `STOPPED` (`TEAM_STOPPED`) before anything is
made for the attempt. A submit, a pulse or the lead's hand-over for a
stage the lead cancelled says that, and says whether the team was
stopped (`TASK_CANCELLED`): its execution token is dead, and nothing
can be handed over or kept alive for it. A pulse whose token fits no
stage in work names the stages that are. An executor that reads a
reason stops; one that reads "not allowed" looks for a way around.

## 7. Workspace isolation

One worktree and branch per execution attempt under
tasks/<task>/attempts/<n>/. The actual diff of a submission is compared
against files_write; violations fail the gate. Fenced attempts move to
quarantine/ and stay inspectable for manual salvage. The next attempt
may continue from the commit a failed attempt left (the draft), but the
draft is never trusted: what the attempt changes is judged against
the trusted base of the task (section 8).

A task with dependencies starts from its dependency base: the accepted
SHAs of its parents, composed in topological order, recorded as
`dependency_base` (`[{task, accepted_commit_sha}]`). Parents that
changed different lines of one file compose; parents that changed
the same lines are a conflict, detected at claim BEFORE the executor
gets a workspace: the claim is rejected naming the file and both
parents, the task stays pending and nothing accepted is touched.
Independent tasks never see each other's files.

`workspace --clean` removes the worktree of every attempt of the
task, not of the first alone (since 2.1.0a9).
## 8. Immutable snapshots

Every submit pins its commit: a git ref
refs/agent-teams/<team>/<task>/<submission-id> protects it from garbage
collection, and SQLite records submission id, SHAs, branch, changed
files and the verification status. Machine checks and verifier review
run against an ephemeral clean worktree at the pinned SHA, never the
executor's live directory. After a PASS the accepted SHA is pinned on
the task; changing branches afterwards cannot alter what integrates.

Version notions of a task (schema v4): `trusted_base_commit` (the run
base or the last ACCEPTED result), `draft_checkpoint_commit` (the
commit a failed attempt left; kept for continuation, never trusted)
and `accepted_commit_sha`. A new attempt may continue from a draft,
but its changes are always judged against the trusted base, so a
violation found earlier cannot be hidden by a retry. Every attempt
records the base it used, bound to a SHA.

A rename or a copy is judged on BOTH of its paths: moving a file out
of a forbidden location is a violation of that location. The git
output is parsed NUL-separated, so names with spaces and non-ASCII
characters are handled correctly.

Two backups taken inside one millisecond keep two files: the second
gets a number, and neither overwrites the other. The number grows
and is never taken back, so the ten backups kept are the newest
ten (since 2.1.0a9).
## 9. Acceptance and verification

The engine runs command-backed criteria itself (test, file_check,
security_check) in the snapshot with a timeout; a failed required
criterion, a write-set violation or an empty result overrides any PASS
into a FAIL. A PASS verdict additionally requires a structured verification report
validated against the current submission: ids, commit SHA, full
criterion coverage, evidence with file:line for content criteria,
verdict consistency. The shape of the report is written down in
`schemas/verification-report.schema.json`. The engine checks a report
with its own code and does not open that file: it reads the fields the
schema names, ignores any other field a verifier adds, and refuses
what breaks a rule the schema states on its own fields (a test holds
the two together, `TestThePublishedSchema` in
`tests/integration/test_verification_report.py`). A lead override
(--override-reason) bypasses the report requirement, is audited, and
still cannot bypass the machine gate. In shared mode a PASS needs no
report (there is no snapshot to bind one to), and a reason given there
is recorded as the same decision. The engine validates reports; it
cannot prove the author was independent.

The command-backed criteria and the integration check run in the
environment of the engine (since 2.1.0a6): the interpreter the engine
runs under is named by `AGENT_TEAMS_PYTHON` and its folder is first on
PATH, so `python -m pytest` uses the environment the engine was
started from and not whatever python3 the machine has first. A check
that fails for a missing module or tool ends with one line saying
which interpreter ran it and how to name another; when a failed
required criterion turns a PASS into a FAIL, that line reaches the
executor whole behind what the check said (cut to two hundred signs,
since 2.1.0a7). A criterion must
still prove that the new artefact exists in the snapshot
(`test -f <new file> && ...`) before running tests that existed before
the task: the engine cannot know what "new" means for a task.

An empty result is an isolated-mode submission that changes no file
while the task declared `files_write` (since 2.1.0a6). The submit
returns `empty: true` with a warning, the journal line says it, and
the gate overrides a PASS into a FAIL without running the criteria:
on an unchanged base they would pass, and that is how an empty
snapshot was once accepted. The lead's override does not bypass it.
A task with no `files_write` (a review, a research) is not judged so:
an empty result is its normal result.

The engine writes a manual acceptance as two journal events: the
decision of the lead, then the state change it caused. The second has
the type and the shape of a passed check. Whatever reads the journal
for a person (the board does) must show the decision once and never
"check passed" for it.

What the machine checked in one verification is kept under `machine`
in the report of that verification, whether a verifier's report came
or not (since 2.1.0a7). A verifier's report has a `criteria` of its
own, with other fields, and is never read as machine checks: the
board counts what the machine ran from `machine` alone.

`verify --report` with a file that cannot be read is refused in
words as a wrong usage, never with a traceback; so is the
notification file of `usage` (since 2.1.0a9). The reason of a lead
override is kept with the report stored for the submission and for
the check, not in the journal alone (since 2.1.0a9).
## 10. Recovery and heartbeat

heartbeat_timeout_s bounds the silence between heartbeats;
execution_timeout_s bounds one attempt's total duration (heartbeats
cannot extend it); the lease is the claim-time reservation refreshed by
heartbeats, each for the stage of its token. A pulse that reaches no
stage is refused with its reason (section 6), never as a stale token
alone. Recovery fires on any of the three, is idempotent, preserves
mailbox history, and keeps quarantined work for manual salvage.

The restart limit reaches the v0.2 mirror of the journal like any
other event, and the answer of recover names the kept folder only when
one was kept: a requeued stage without a workspace, or whose
workspace folder is gone, says null (since 2.1.0a9). One loss is one timeout in the metrics: the note that says
where the files were kept is a second event of the same type and is
not counted (since 2.1.0a9).
## 11. Integration and apply

integrate merges the accepted SHAs in topological DAG order into a
fresh integration branch, optionally running a check command in the
merged tree; what the check said, passed or failed, is kept on the
event of the integration (since 2.1.0a7), so the board can tell a
merged result that passed a check from one that never had it (section
16); conflicts and failed checks stop at integration_failed and
never touch task snapshots or the project branch. A stage the owner
cancelled does not stand in the way of the rest: what was accepted is
integrated. apply fast-forwards
the project branch to the integration branch, refusing a dirty project
or a moved base (re-integrate is the documented path); a failed apply
never finishes the run.

The base of the integration is the HEAD the integration branch was
built from, read before the check command ran (since 2.1.0a9): a
check that moves the project branch leaves the guard of apply armed.
A conflicting file is named whole: a name with spaces, a quote or a
letter outside ASCII is one name (since 2.1.0a9).
## 12. Security model

Enforced: name and path validation, OS-level state lock, hashed tokens,
per-attempt fencing, immutable snapshots, SHA-bound integration,
machine-checked acceptance, hash-chained audit log. Not a boundary: a
local executor with arbitrary shell and filesystem access can read or
edit local data; the mechanisms make the workflow reliable against
mistakes, races and stale executors, not against an attacker on the
machine.

The budget is changed only by the lead, with the lead token, as an
audited decision (section 17); an executor's token cannot move a limit.
The board can change it only where the lead lent it the authority
(section 20), and then through the same operation.

The board (`team.py ui`, section 16) is read-only by construction: it
opens state.db with `mode=ro` and `PRAGMA query_only`, answers GET
to every reader and POST to one address only, and only where the lead
lent it the authority (section 20), and selects a whitelist of columns
(a token hash is never read).
The project root is fixed by the command that started the server; a
request can name a team inside it, never a path. While bound to
loopback, a `Host` header that names another machine is refused (DNS
rebinding). The page carries a CSP without any inline or remote
source, and every value from the wire is escaped or forced to a number
before it reaches the markup. It is still a local page without
authentication: whoever sits at the machine reads what the lead reads.

## 13. Observability

Usage from subagent notifications (both telemetry formats) or manual
entry, idempotent by dedup key; absent numbers stay absent. Cost with
a quality flag is computed once, when the record is written, and
stored with it: it is the price of the day the work was done, and a
later change of the price table never rewrites the history. The flag
is `estimated` or `unknown`: every price comes from the table built
into the engine, so no cost is `actual`. Every reader (`cost`,
`metrics`, the report, the board) reports the stored value. Of the price table's names the longest one
that matches the model wins (`glm-5.3-flash` has its own price, though
`glm-5.3` is a substring of it). Metrics
cover execution (attempts, submissions, first-submit lag, fix time),
verification (first-pass rate, required criteria, violations,
overrides), recovery (timeouts, blocks, quarantine) and integration
(conflicts, applies), with source-quality labels for the speedup
comparison. Self-contained HTML report; idempotent Langfuse export.

`tokens --add` refuses a negative number (since 2.1.0a9): usage is
only added, and a spent budget cannot be opened by taking spend
back. A record that arrives under a dedup key already recorded
changes nothing, and the answer says so: `recorded` is false with
the reason `duplicate`. Zero is accepted, adds nothing and records
nothing. `metrics` labels the speedup `estimated`: the time of the
stages one after another is a sum, not a run (it said `measured`).
## 14. Compatibility and migration

v0.2 teams (JSON files, no state.db) run through team_v02.py. New
engine features arrive through SQLite migrations (schema v3 adds
submissions, accepted SHA, integration SHAs) that never delete history.
The JSON mirrors and the CLI command set stay backward compatible;
strictness changes (clean submit, report requirement) are engine
version 2.0.0 behavior and are documented as such. Schema v4 adds
nullable columns only (`trusted_base_commit`,
`draft_checkpoint_commit`, `dependency_base_json` on tasks;
`evidence_status`, `evidence_notes_json` on submissions); migrations
run one statement at a time and never drop history.

## 15. Testing strategy

Unit (every module), security (path rules; the authority battery is
`TestAuthority` in the tests of the engine's flows),
concurrency (real multi-process contention, crash release, killed
transactions), integration (spec scenarios A-F, immutable execution,
recovery and fencing, verification reports, workspace lifecycle, CLI
subprocess smoke with exit codes). The board is tested at four layers:
the reader's words (viewmodel), the read-only snapshot over a real
git-backed team, the HTTP server (raw requests, wrong Host, write
methods, traversal), and the page script itself, run under Node on a
fake document with a hostile snapshot. The budget is tested against a
real team: the gate refuses a start, a running executor is not stopped,
nothing is left behind, the limit can be raised; the numbers are tested
as pure functions (three things never summed into one, a cost that is
not known is never a zero, a recovery that did not work is not shown as
one that did). The eight scenarios of v2.1 spec 22.4 run end to end on
real git repositories through the engine and are judged twice, by what
the engine did and by what the owner sees on the board; readers of both
levels and three pages polling a real server read while the engine
writes; five, twenty and a hundred stages are built and read (the time
assertions are guards against a walk that turns quadratic, not
benchmarks). No test passes or fails by how quick the machine is: it
waits for the engine (a readiness, what was raised, a reader between
two writes) under a ceiling that ends a real hang, and what a slow
machine does is injected on purpose (`tests/slowmachine.py`,
`docs/testing.md`). CI: ubuntu,
macos, windows x Python 3.10-3.15 plus vermin, schema validation and
manifest checks; 1000+ tests, no LLM or network in the suite.

## 16. Dashboard (the board)

`team.py ui --team <id> [--host] [--port] [--open]` serves a read-only
board for a reader who does not know the engine's vocabulary. It binds
to 127.0.0.1, prints its address, and runs until interrupted. Its visual
system (tokens, components, rules) is recorded in `DESIGN.md` at the
root; the stylesheet is the source of truth and the record follows it. It stops
on Ctrl-C however it was started: a process a script left in the
background inherits the interrupt as ignored, and the command takes it
back, because it promised to stop on it.

It shows the project, its goal and when the work began; overall
progress in whole tasks (equal weight: the engine has no size estimate);
what is happening now (with the time on the task and the latest word
about it); the specialists (one card each, with its responsibility, its
state, what it is doing and its count of tasks; the busy first); the
plan (each stage with its state, what it waits for, what comes next,
the expected result, and the three checkpoints the engine records:
started, handed over, accepted); what needs the owner's decision (each
item says what happened, why it matters, what the system tried, what is
needed and what happens otherwise); and the activity feed. The clock of
a team stops with its run.

A specialist or a stage opens a sheet with its details and its history:
what the stage is about, what is expected, how it is judged (a machine
check and a judgement of content are told apart), who does it, what is
done, the checks with the checker's remarks. An open sheet stays open
across refreshes and follows the data.

Two levels are built from one snapshot: `simple` (roles and titles, no
identifier longer than a display name, bookkeeping events left out) and
`advanced` (the technical fields beside every human one). Switching the
level reads the same state and changes nothing.

The words are the engine's facts, never a guess:

- A task is "in work" only while its executor answers. One silent for
  longer than the team's own `heartbeat_timeout_s` is shown as not
  answering, in the task, in its next step and in its specialist alike.
- No checkpoint, percentage or count is shown that the engine did not
  record.
- The checker is a specialist too, counted by its checks; a result the
  lead accepted by decision is not counted as the checker's.
- An executor with tasks of different lenses is named, on each task,
  by that task's role.
- A stage is on the card of the specialist who holds it (since
  2.1.0a8). One who is not in the plan, and took the stage of a
  specialist the lead had to set free, has a card of their own, numbered
  with the others of the role. The one who was set free is not "ready
  for the next stage": they are read as a loss of the team, and nothing
  on their card waits for the reader's decision (a stage of theirs that
  is stopped is still told as stopped, on the card of the one who holds
  it).
- A run that came to its end has no next stage either (since 2.1.0a8):
  in a finished team no specialist reads "ready for the next stage",
  and the checker does not read "waiting for results to check"; they
  say that the team has finished its work.
- A manual acceptance is shown as one decision (section 9).
- The remark of the checker travels with the failed check and with the
  stop it caused, into the feed and into the attention card.
- Counts in the texts come from the task (`verification_failures`,
  `restarts`), not from a sentence written in advance.
- A block that recovery writes and releases in one step is not shown as
  a stop: nothing is waited from the reader.
- A cost that is not known is said to be not known.
- The simple level keeps what a line of the feed is made of: a
  hand-over says for whom and why, an empty result says it is empty
  (since 2.1.0a7).
- Nothing says "checked" where no check ran (since 2.1.0a7): the
  results are "merged into one", and "passed the final check" only
  when a check command ran on the merged tree (`integrate --check`;
  from the board none does).
- A stopped team is one to the end (since 2.1.0a7): while its accepted
  part waits to be applied, and after it is applied, the header, the
  progress and the words of the integration say that the team was
  stopped and that the cancelled stages are not in the result, in the
  card of attention too, and its accepted results are counted over
  every stage of the plan. The snapshot says it as a fact
  (`run.stopped`).

The API answers `/api/status` (has anything changed), `/api/snapshot`
(the whole board), `/api/events` (with a cursor: `after` for what is
new, `before` for reading further back), `/api/tasks`,
`/api/tasks/<id>` (one task with its history), `/api/agents`,
`/api/cost`, `/api/metrics`, `/api/recovery`, `/api/integration`,
`/api/artifacts` (the files of every result), `/api/benchmark` (only
for a team that declared one, section 18),
`/api/report` (the document for a manager, as a file to keep, section
21), `/api/results/<task>/<file>` (one file of a task's result) and
`/api/health`; and POST `/api/actions`, where the lead's authority is
lent (section 20). The last fields of a snapshot (v2.1 spec 16.3) are read
with the same connection and the same whitelists as the rest. The page polls `/api/status` every 3
seconds and takes a whole snapshot only when something changed (or once
in a while, so its clocks stay true): a refresh stays light.

The plan as a graph (v2.1 spec 6). Tasks run left to right in the order
of their dependencies; the column is the length of the longest chain
before a task, tasks that can run in parallel share a column. The
layout is computed by the engine side (`planview.plan_layout`), is
stable for the same plan and needs nothing from the reader. The reader
zooms (wheel or buttons), drags, searches by title and filters (All,
Not finished, Problems only); what a filter hides stays in place, only
faded, so the shape does not jump. The position, the zoom and the
filters survive refreshes. In the technical level a node also names its
id and branch. A node opens the sheet of its task.

The timeline (v2.1 spec 7) is drawn from the journal only: every span
of a task runs from one recorded event to the next, and is named by what
the task was doing in between (work, check, rework, waiting, recovery,
done, stopped). A task with no events has no span. Nothing is placed on
the timeline that the engine did not record.

The result of a task (v2.1 spec 8.5) can be opened from its sheet. Only
a file the task's latest hand-over consists of can be read, and only as
that hand-over pinned it: from its commit in a git project, so the
board shows the version that was accepted even after the folder moved
on. Text is served as text (never as a page of the board's own origin),
a picture as a picture, anything else as a download, each within a size
limit, under a policy that lets the file do nothing. In shared mode
(no git) the engine keeps no diff of a result: the files the task
declared are what the board shows.

The activity feed (v2.1 spec 9) is filtered by type, by specialist, by
stage and by time, searched by text, held by a pause that counts what
came in since, and read further back through the `before` cursor. A
line about a stage opens that stage.

Four cards say what the numbers mean (v2.1 spec 10 to 13; the rules
are in section 18): the quality of the results, the spend against the
budget, the problems and how each ended, and how the parts become the
whole result. A fifth one, the comparison of teams, exists only for a
team that declared a benchmark.

A figure always comes with the words that say what it counts, and with
the endings its number needs (1 проверка, 2 проверки, 5 проверок). A bar
gets its width through the style object of the page, never through a
style attribute, which the policy refuses. What waits for the owner
stands first, in the attention card and in the list of problems alike.

On a phone the page is one column; the header stays two short rows (the
name with the goal, then the state with the mode and the theme) because
it is sticky and a taller one hid a quarter of the screen. Nothing in
the page pushes it sideways: the filters of the activity feed take the
width of the screen, not the width of the longest name of a stage
(since 2.1.0a7).

The texts of the board come from one dictionary: the board opens in
English and a field in its header switches it to Russian; the words of
the server follow the request (`?lang=`, `docs/i18n.md`, 2026-12-02).

The card of actions (v2.1 spec 17, section 20) offers what the engine
would accept right now, in words, and asks for a yes where there are
consequences; it also offers the report (section 21), which needs no
authority and is there on a read-only board too.

The pill of a specialist takes the tone of their state (since
2.1.0a9): busy, attention, problem, done or idle, the tones the
report uses too. Before, the page read a field the server never sent,
and every pill was grey. The stop of a run is read from the record
of the run and from the journal. The swatch of a share in the legend
of the results has the colour of its share in the bar.
The feed of activity opens on its newest line and stays there for the
reader who is there; a reader who went up to read the history keeps
their place (since 2.1.0a9). The search of the graph, the search of
the feed and the two selects of the feed are fields of one family
with the language switch (since 2.1.0a9). A sentence that counts
takes the form of its number, one included (since 2.1.0a9).
## 17. Budget control

A team may agree a budget in its config, or set it later as the lead:
`team.py budget --usd <n> --per-task <n> --warn-ratio <0..1>
--lead-token <tok>`. `none` removes a limit; a value the command does
not mention stays as it is. Without the lead token the command only
shows the budget and where the team stands against it. The keys:

- `budget_usd`: the budget of the team; no limit when absent;
- `budget_per_task_usd`: the limit of one task; no limit when absent;
- `budget_warn_ratio`: the share of the budget from which the board
  warns (default 0.8).

The engine enforces the limits at one place, `claim`, before a
workspace is made: when the known spend reached the budget, or the
known spend of the task reached its limit, the claim is refused with
exit code 2 and a message that starts with `BUDGET_LIMIT`. Only new
work is refused: an attempt that is already running is never stopped,
and nothing is left behind, because the check runs before anything is
created. A limit counts what is known: records without a price do not
add to the spend and are named on the board, so the owner sees how far
the limit really reaches. Both sides are compared at the precision of
the price table (six decimal places): a budget that is exactly spent is
spent, whatever the floating point says.

Changing the budget is a decision of the lead and is written to the
journal (`budget_changed`). The board shows four states, decided by
the rule the engine enforces: no budget, within the budget, warning at
the agreed share, limit reached. A spent budget is also a problem of
the recovery centre: the engine refuses the start and writes nothing,
but it is the problem the owner has to answer.

The behaviour at the limit is the one the specification describes
(block new starts, stop nothing running, say why) and is not a setting.

## 18. What the numbers mean

Rules that hold for every figure; the functions are in
`agent_teams/analytics.py`, pure over what the snapshot read.

Quality (v2.1 spec 10). An automatic check of files and commands, a
judgement of content by the checker, and a result the lead accepted by
decision are three different things and are never summed into one
number. Each handed-over result falls in one bucket: passed the check
first time, after rework (a result that passed at first and was then
sent back is one of these), accepted by decision, still being checked.
The checks are shown in the order their answers came back, one mark
each. Every check is read from the latest check of its task; a check
recorded behind a decision of the lead is not a check. A defect is
named by the title of its task. What the machine checked is read
from `machine` in the report of that check (section 9): the points of
a verifier are never counted as machine checks.

Spend (v2.1 spec 11). The spend is in USD, by the price of the models
at the moment of work; the board names the currency beside the figures
(a currency of the reader's choice would need an exchange rate the
engine cannot know offline; BACKLOG). Every sum carries its
reliability: the records without a price are counted per team, per
stage and per specialist, a stage with no priced record is "not
defined" and never zero, and a sum with unpriced records says so under
itself. The average per task counts the tasks that started; the price
of an accepted result counts all attempts, rework included. The
technical level adds a block per model: input and output tokens, cache
read and write, the price per 1M tokens the cost was priced by, and
the quality of the price.

Problems (v2.1 spec 12). A problem is read from the journal; what came
of it is read from what followed at once, not from the state of the
task now, so a rework that was handed in again is shown as dealt with
whatever happened later. A problem is not hidden because it repeated,
and a recovery that did not work is not shown as one that did. Each
one says what happened, when, to which stage, what the system did,
what cannot be lost, how it ended, whether a person is needed and what
that person can do. The executor who claimed the task next is the one
who continued the work, by name. A block that recovery writes and lifts
in one step is not a problem. Two types of the specification have no
event of their own in this engine and are shown where the engine does
record them: missing data is a stage waiting for another one (the
attention card), and a clash between results is a problem of the
integration.

Integration (v2.1 spec 13). Three states are kept apart: a result
accepted, the results integrated, the changes applied to the project.
The last two are the run's own record. No commit is shown at the simple
level; the technical level names the integration branch, the base, the
resulting commit, the merged commits and the clash as the engine wrote
it. A clash is not said to be resolving itself: the specification's
example sentence is worded as what is true here, the sources are kept
and the integration has to be started again. A stopped team whose
part was applied is not shown as one that finished its plan (since
2.1.0a7), and nothing here says "checked" where no check ran.

The comparison of teams (v2.1 spec 19). Only teams that declare one
benchmark in their config (`benchmark: {"name", "executors"}`) are
compared, and only under the same name: the same tasks, models and
conditions are the owner's responsibility, the declaration says they
hold. A sentence about speed or money is made only from teams that
finished the whole set (at least two), against the smallest of them; a
team the lead stopped did not finish the set, whatever was accepted
and applied (since 2.1.0a7);
without them the board says there is nothing to compare and shows the
rows it has. Money is compared only when the spend of both teams is
complete. Attempts, problems and clashes between results are counted
for every team: a decision of the lead is neither a check nor an
attempt.

## 19. A task in plain words

A person who is not technical does not write a specification (v2.1
spec 14). The lead talks with the owner and fills a brief: a small
JSON document of human words, documented field by field in
`agent_teams/onboarding.py`. `team.py plan --brief brief.json` answers
it with one document:

- `questions`, the most important first, and `question`, the first of
  them: the one to ask the owner now. Only four gaps are critical and
  only they are asked: what to ask the team, at least one stage, the
  files a stage must produce, and how to see that it is done;
- `problems`: what is written wrongly, in words, each naming its stage;
- `plan`: what will be done, for the confirmation: the stages with
  their specialists and their order, the budget, the constraints, and a
  summary sentence;
- `spec`: the task specification, only when nothing is left to ask or
  to fix.

Everything else in a brief may be absent (the budget, the date, the
result in words, the quality, the constraints, the materials): the
system can start safely without it, so it is never asked for. No
message of the engine is ever shown as a question: the brief is checked
with the engine's own rules (paths, cycles, files two stages change,
and the whole specification), and what they report becomes a problem in
words with the engine's text kept beside it in `detail`.

`plan` exits with 0 when the brief is ready and with 1 while something
is left; the answer is printed whole, as a document, pure ASCII in
every mode. `team.py init --team <id> --brief brief.json` turns a ready
brief into the team; a brief that is not ready creates nothing and says
which question to ask the owner. The specification is checked against
the real project once more before the team is made (a link that leaves
the project, two names that differ by letter case).

## 20. Control from the board

`team.py ui --lead-token <tok>` (or `--lead-token-file <path>`) lends
the board the lead's authority. The token stays in the memory of that
process: it is in no response, no page and no log. Without it the board
is read-only as before and a POST is refused like every write method.

The page asks `POST /api/actions` with one action; the server accepts it
only from the board's own origin (a request with another `Origin` is
refused), only as JSON, and only up to a small size; every action goes
through `engine.op_action` under the engine's lock and with its checks,
so the board never edits state itself:

- `pause` and `resume`: a paused team refuses every new `claim` with
  `PAUSED` before anything is made; work in progress goes on. The pause
  is a fact of the run, kept in the run's own record, and both are in
  the journal;
- `retry`: the lead's release of a blocked stage;
- `cancel`: a stage is closed; one that is in work has its attempt
  fenced (token dead, workspace in quarantine, specialist free);
- `abort` (since 2.1.0a6): the whole team is stopped in one decision.
  Every stage that is not finished is cancelled as `cancel` would
  cancel it and the run is closed as `aborted`; the header says
  "Stopped", the progress counts every stage (a stopped team is never
  "all done" over what was left of its plan), and the board offers
  nothing more to a stopped team, except the merge of the results that
  were accepted before. The stop stays a fact of the run once that
  merge is applied (section 5): the run is then `finished`, and the
  board says what part of the plan it is (since 2.1.0a7);
- `request_check`: the board runs no agent. It leaves the lead a
  message in the team's mailbox;
- `integrate` and `apply`: the integration gate and the apply, as from
  the command line; no check command runs from the board, and its
  words do not say one did;
- `budget`: the lead's budget operation with a new sum.

An action with consequences (`pause`, `cancel`, `abort`, `integrate`,
`apply`, `budget`) needs `confirm: true`, and the page asks the owner
first. The
engine decides again when the action is done; a refusal is worded for
the owner by its kind (the state moved, the budget is spent, the board
has no authority), and the engine's text reaches the technical reader
only. Which actions are offered is read from the state by
`viewmodel.actions_view`, with the same edges the state machine allows.

## 21. The report for a manager

`GET /api/report` and `team.py report --out FILE` give the same
document (v2.1 spec 18): one HTML file with a style of its own, no
script, nothing external, openable long after the engine has finished.
It is built from the read-only snapshot the board is built from, with
the limits of a polling page lifted (`snapshot(whole=True)`): so it
says what the board says. Twelve sections, in the order of the
specification, each an element with a stable id (`sec-goal` to
`sec-history`), and the technical details in one `<details>` element
that is closed by default (`sec-tech`): no identifier, commit, branch
or path of the team's directory stands before it. A section with
nothing to say says so in one sentence. A team the lead stopped says
so first in the section on its result, with how many stages were
accepted and how many cancelled (since 2.1.0a7).

## 22. Size and speed

The whole journal is never loaded at once (v2.1 spec 21). With one
snapshot travel: the newest 200 lines of the feed, the last ten marks
of every stage on the timeline and a count of the older ones, the exact
totals of the problems and their newest fifty incidents, the newest
fifty defects; at the technical level the newest two hundred raw
records of each kind. A browser that accepts gzip gets a big answer
packed. The page writes a block only when its markup changed: a refresh
that moved one card redraws that card alone.

Measured on this machine on a hundred stages, twenty specialists, five
thousand lines of journal and two thousand usage records
(`tests/integration/big_team.py`): the picture is built in 36 ms at the
simple level and 43 ms at the technical one; it weighs 765 KB and
956 KB, 40 KB and 62 KB on the wire; the light poll answers in 37 ms;
in a real browser the first picture stands 394 to 515 ms after the
navigation began, and a change is on screen about 250 ms after the poll
that saw it (55 ms to fetch, 192 ms to the first paint). The tests of
the suite guard against a walk that turns quadratic; they are not
benchmarks.
