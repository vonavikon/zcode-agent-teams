# Testing

Run from the repository root:

    python -m pytest tests

The tests of the schemas (`tests/unit/test_schema_agreement.py`) need
the `jsonschema` package and are skipped without it.

Layers:

- `tests/unit/`: every module in isolation (locking, validation, DAG,
  storage and migrations, events and the hash chain, state machine,
  observability, cost pricing (the right model, the cost stored once),
  the board's words (viewmodel), CLI output (nothing lost in text mode,
  pure ASCII in every mode)). The board's page script is run under Node
  on a fake document (`page_harness.js`): a hostile snapshot, escaping,
  refresh without redraw, outage states, the mode and theme switches,
  the layout of the plan graph and the timeline over recorded events,
  and the cards that say what the numbers mean (a figure with its
  words, a bar that gets its width without a style attribute, nothing
  of the technical level at the simple one). These tests are skipped
  where Node is absent. The numbers themselves are pure functions
  (`test_analytics.py`): a machine check, a judgement and a decision
  are never summed into one; a cost that is not known is never a zero;
  a recovery that did not work is not shown as one that did; a sentence
  about speed or money needs two finished teams of one declared set
  (`test_benchmark.py`). The budget (`test_budget.py`) is enforced
  against a real team: the gate refuses a start, a running executor is
  not stopped, nothing is left behind, the limit can be raised, and the
  command exits with code 2 on `BUDGET_LIMIT`.
- Five engine defects found while running a real team (2026-12-03):
  the lead's hand-over for a specialist whose token was lost
  (`test_submit_for_lead.py`), a check in the environment of the engine
  and an empty result refused by the gate (`test_quality_gate.py`), a
  task branch named after the run (`test_workspaces.py`).
- A live run with real subagents (2026-12-07, 2.1.0a7). Each finding
  is held by a test that failed without its fix: a refusal that names
  its reason and a pulse that reaches the stage of its token
  (`test_control_actions.py`, `test_engine_flows.py`), where the
  quarantined work lies (`test_recovery_fencing.py`), the machine
  results beside the points of a verifier (`test_verification_report.py`,
  `test_analytics.py`), a stopped team that stays stopped to the end
  (`test_control_actions.py`, `test_dashboard_data.py`), and the words
  of the board where no check ran (`test_analytics.py`).
- The cleanup before the release (2026-12-14, 2.1.0a9). Every defect
  the review found is held by a test that failed without its fix;
  `BACKLOG.md` names the file of each. Two guards are new: what a
  reader meets first (`tests/unit/test_repository_hygiene.py`: no
  path of the author's machine, the pointers of the plugin, its
  licence, one version in five places, the help, five READMEs with
  the same sections and links) and the published schema of a
  verification report against the engine
  (`TestThePublishedSchema` in
  `tests/integration/test_verification_report.py`).
- The eight scenarios of v2.1 spec 22.4, end to end
  (`test_e2e_v21.py`): normal work with five specialists and ten
  stages, a failed check accepted the second time, a lost specialist
  replaced, a clash at the integration, the budget, watching a live
  board, a hundred stages on the page, and the ten questions of a
  newcomer answered on the board. Each is judged by what the engine did
  and by what the owner sees.
- Control from the board (`test_control_actions.py`): the pause and its
  gate, the fencing of a cancelled stage, the stop of the whole team
  (every stage not finished is closed, the run is "aborted", what was
  accepted can still be merged), the one door for the actions,
  the server with and without the lead's authority, the origin check,
  the token in no answer, the page's card (confirmations, a number asked
  and checked, what the server answered).
- The command line of the brief (`test_brief_cli.py`): the document it
  answers, ASCII in both modes, exit 1 while something is left, the team
  the engine creates, nothing created from a brief that is not ready.
- Reading while the engine writes (`test_api_under_load.py`): readers
  of both levels and pages polling a real server see whole snapshots
  only, and a read leaves no trace.
- The design record (`test_design_doc.py`): `DESIGN.md` keeps its eight
  sections, its frontmatter speaks the DESIGN.md schema, every colour it
  names is a token of the stylesheet and every colour token of the
  stylesheet is in it, and it carries no long dash.
- The size (`test_scale.py`, `big_team.py`): five, twenty and a hundred
  stages built straight in the team's database through the storage
  methods; what a snapshot carries and what it leaves out; gzip. The
  time assertions are guards against a walk that turns quadratic.
- `tests/security/`: path rules (absolute, traversal, reserved
  directories, symlink escapes, case collisions). The authority battery
  (forged lead token, executor self-verify, stale execution token, wrong
  owner, verifier-role claim) is `TestAuthority` in
  `tests/integration/test_engine_flows.py`.
- `tests/concurrency/`: real multi-process suites: counter contention
  under the lock, crash release through the OS, killed SQLite
  transactions, concurrent event writers with chain verification.
- `tests/integration/`: spec scenarios A-F end to end, workspace
  isolation on real git repositories, the machine quality gate, the
  integration gate (including a real merge conflict), CLI subprocess
  smoke tests with exit codes. The board: the read-only snapshot over a
  real git-backed team, the HTTP server through raw requests (wrong
  `Host`, write methods, traversal, bounds), the files of a result (the
  accepted version and not the folder's current one, only the files of
  the result, text never as a page, size limits), and `team.py ui` as a
  real process that announces its address and stops on Ctrl-C; and the
  read-only comparison of the teams of one project. The playing demo
  (`examples/playing-demo/play.py`): both stories in both languages
  through the engine, the journal they leave and the terminal they
  print, and a reader of the board that reads it over HTTP while the
  story plays.

CI (`.github/workflows/ci.yml`): ubuntu, macos and windows times Python
3.10-3.15, plus a vermin check that the engine stays 3.10-compatible.

The same matrix on one machine: a virtual environment per interpreter
(3.10 to 3.15), `python -m pytest tests` in each (`pytest.ini` already
asks for the short output; a second `-q` would hide the line with the
number of tests), and
`vermin -t=3.10- --no-tips plugins/agent-teams/skills/agent-teams/scripts`
from one of them. It covers the interpreters and one operating system;
the other two are seen by CI alone.

The clock of the machine (2026-12-07). A test waits for the engine,
never for the machine: no test passes or fails by how quick the
machine is. What was a bound of the machine (a readiness within five or
ten seconds, an answer of the board within ten) is a wait with a
ceiling of a minute or more, and a ceiling is there to end a real hang,
not to measure the machine. The short numbers that remain are not
waits on the machine: a third of a second and half a second are the
patience of a process that must be refused a lock another process
holds, and ten seconds are what a killed child is given to be reaped
and its lock to be taken back. What a slow or loaded machine
does was injected on purpose (`tests/slowmachine.py`, loaded with
`-p tests.slowmachine` and `SLOW=1`): a stall before every lock of the
state (`SLOW_ENTER`), and a late start of every child process the tests
start (`SLOW_CHILD`). On the suite as it was, the first failed three
tests (a second on the clock for a refusal; a holder that let go after
a fixed span), and the second failed five and kept the whole run from
ending (a holder nobody killed went on living). With the suite as it
is, both pass, and a child a test leaves behind is ended by the suite.
So does the whole suite (2026-12-14, 1568 tests): with every child
process twelve seconds late, and with the stall of 3.5 seconds (run in
eight parts at once, since the suite takes 2104 locks in the process of
the tests, each 3.5 seconds late; the slowest of the eight parts then
takes about forty minutes).
The rules that came of it:

- "fast" is read from what was raised, not from the clock;
- a child that holds something holds it until the test says so;
- the readiness of a child is waited for (`conftest.wait_until`), not
  guessed in seconds;
- a guard against a slow walk measures the time the process worked
  (`time.process_time`), not the time of the clock;
- a reader a test needs between two writes is waited for, not hoped
  for.

Two guards still measure the machine, and say so: the snapshot of a
hundred stages and the light poll (`tests/integration/test_scale.py`)
must take under three seconds of the time the process worked, for work
that takes four hundredths of a second on the machine this was written
on. They are guards against a walk that turns quadratic; a processor
would have to be some seventy times slower before they stand in the
way.

What the plugin does not do: it does not slow a process started through
the command line (the tests wait for those with a ceiling of a minute
or more, save the stop of the board, twenty seconds), and it does not
slow a lock taken inside a child. A child it cannot slow (its target
is a lambda or a function nested in another one, which travels into
the child as a copy, not as a name) is named at the end of the run,
and the run ends as failed: a late start that quietly skipped a child
would let the run say more than it saw.

What is deliberately absent: no test calls an LLM or the network; the
Langfuse uploader is exercised only through its idempotency and error
paths.
