# Troubleshooting

- `team not found ... (run init first)` - the team directory has no
  `state.db`; for teams created by the v0.2 engine use `team_v02.py`.
- `state lock is not reentrant` - the same process holds the lock for
  that team already; do not nest engine calls in one process.
- `lock not acquired within Ns; holder: ...` - another process holds the
  state lock. The message names the owner, pid and age. The OS releases
  the lock when that process exits; do not delete the lock file.
- `error: argument --lead-token: expected one argument` - the token of
  this team starts with a dash (possible for teams created before
  2.1.0a3, once in 64). Write it glued to the option:
  `--lead-token=<token>`. Since 2.1.0a3 the command accepts both forms,
  and new tokens never start with a dash.
- `invalid or stale execution token` - submit/heartbeat needs the token
  printed by the CURRENT claim; after a release and a new claim the old
  token is void by design. Since 2.1.0a7 a pulse whose token fits none
  of the stages in work says so and names them (`it belongs to no task
  in work of <name>: a, b`): an executor with two stages in hand holds
  two tokens, and each is for its own stage.
- `task ... was cancelled by the lead` (a submit, a pulse, the lead's
  hand-over) or `STOPPED: the lead stopped team ...` (a claim) - the
  lead cancelled the stage, or stopped the whole team; the token of
  that stage is dead by design. There is nothing to retry and no other
  token to find: the executor stops and says so to the lead. After a
  stop nothing is resumed; to go on, the lead builds the team again.
- The specialist's token is lost, but its work is committed in its
  workspace - the lead hands it over:
  `team.py submit --team <id> --task <tid> --lead-token <tok> --reason "<why>"`.
  The same rules hold (a clean worktree, a HEAD on the task's base);
  the journal says for whom and why. `SUBMIT_REJECTED_DIRTY_WORKTREE`
  says that the specialist left files uncommitted: commit them in its
  workspace if you vouch for the work, or let `recover` redo the stage.
  Nothing to hand over (no commit): `recover`, a new claim, and the
  work is redone; `recover` keeps the uncommitted files in quarantine
  and its answer says where (`quarantined`).
- `Quality Gate override: the result is empty` - the submission changes
  no file while the task declared `files_write`. The executor commits
  real work and submits again (the same token stays valid); if the
  stage is not needed after all, `cancel` it.
- `No module named ...` or `... not found` in a criterion - it ran
  with the interpreter of the engine (first on PATH, named by
  `$AGENT_TEAMS_PYTHON`). Start the engine from the environment where
  the tool is installed, or name that interpreter in the criterion:
  `"$AGENT_TEAMS_PYTHON" -m pytest ...`.
- `team ... is not in work ...; there is nothing to stop` from `abort` -
  the run is finished, already stopped, or already at its integration
  or apply. `nothing to stop` - every task is finished: `integrate`
  instead. A stopped team is not resumed; build it again to go on.
- `this command requires --lead-token` / `invalid lead token` - the lead
  token is printed once by init and stored hashed; if lost, there is no
  recovery path by design: start a new run or a new team.
- `SUBMIT_REJECTED_DIRTY_WORKTREE` - commit your work, then resubmit;
  the message lists the files. `SUBMIT_REJECTED_DETACHED_HEAD` - your
  HEAD left the task's base; redo the work on top of it.
- `VERIFICATION_REPORT_MISSING` - a PASS needs `--report` or an
  audited `--override-reason`.
- `APPLY_REJECTED_DIRTY_PROJECT` / `APPLY_REJECTED_BASE_MOVED` -
  clean or re-integrate against the new base, then apply again.
- `task ...: status change blocked -> in_progress is not allowed` from
  `claim` - the verification limit was hit: `release` (respecting the
  execution retry limit), fix manually, or `cancel`.
- `cannot integrate: tasks not completed` - finish or cancel every task
  first.
- Integration conflicts: the conflicting files are listed; resolve them
  in a task branch (or rework the overlap) and integrate again. Task
  branches and the project branch are never touched by a failed gate.
- `PAUSED` (exit code 2) on a `claim` - the lead paused the team (or
  the owner did from the board). It is not a fault of the executor:
  executors already running are not stopped. When the work may go on:
  `team.py resume --team <id> --lead-token <tok>`.
- `the brief is not ready. Question for the owner: ...` from
  `team.py init --brief`, or exit code 1 from `team.py plan --brief` -
  nothing was created. Ask the owner that one question and write the
  answer into the brief; `problems` in the answer of `plan` say what is
  written wrongly.
- The board shows no buttons under "What you can do" ("Что можно
  сделать" in Russian) - the board was started without the lead's
  authority and is read-only (the report can still be downloaded). The
  lead restarts it with `--lead-token-file`.
  `a request from another origin is refused` - the request did not come
  from the board's own page; open the address exactly as it was printed.
- `BUDGET_LIMIT` (exit code 2) on a `claim` - the budget of the team,
  or the limit of this task, is spent. It is not a fault of the
  executor: executors already running are not stopped and nothing was
  left behind. Ask the owner; with the owner's word the lead raises the
  limit: `team.py budget --usd <n>` (or `--per-task <n>`)
  `--lead-token <tok>`. The board names how many records have no price:
  the limit does not count them.
- The board shows a stage's cost as "not defined" - none of its records
  has a price (an unknown model or a notification without numbers).
  It is not a zero; `team.py cost` lists the records.
- "Team comparison" ("Сравнение команд" in Russian) says there is
  nothing to compare - the card exists only for a team that declares
  `benchmark` in its config, and a sentence about speed or money needs
  at least two teams of that set that finished it.
- `team.py ui`: `port ... is already in use` - another board (or another
  program) holds the port: pass `--port`, or `--port 0` for any free
  one. `team ... has no state ...; run init first` - the board needs a
  team that exists.
- The board says the connection is lost - the `team.py ui` process is
  not running any more: restart it; the page keeps the last state it
  saw and says so. `unknown Host` - open the address exactly as it was
  printed (`127.0.0.1`), not through another name.
- The board, the report or the comparison says the team was stopped,
  after its accepted part was applied - that is right (since
  2.1.0a7): the stop is a fact of the run. "Finished" there means
  finished after a stop; the cancelled stages are not in the project.
- The board says the results are "merged into one" and not "checked" -
  no check command ran on the merged tree (from the board none can).
  To have one: `team.py integrate --check "<command>" --lead-token <tok>`.
- `database ... newer engine version` - the team was created by a newer
  engine; upgrade the plugin.
- `no git repository` with workspace `worktree` - switch the config to
  `auto` or `shared`, or init the repository.
- SQLite `database is locked` - another engine process is mid-transaction
  on a different lock path; the busy timeout is 10 s, retries are safe:
  a command that already went through is refused or harmless (the
  exceptions are `tokens --add` without `--dedup-key` and `message`:
  they count again).
