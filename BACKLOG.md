# Backlog

## Done in 2.1.0a9: the cleanup before the release (2026-12-14)

The whole repository was read by fourteen agents before this release.
Four audited one copy of the tree from four sides: what it may leak,
what the five READMEs promise against what the code does, the language
of the code and the documents, and the package that is installed.
Seven then cleaned one zone each. Two reviewed the assembled change
independently, running what they read, and one more checked a list of
what was to stay open. Every finding was checked against the code
before a line was changed, and every fix that changes what the engine
or the page does is held by a test that failed without it.

The reference run. On one prepared team, with the clock stopped, the
released 2.1.0a8 and this version give the same eight snapshots of the
board, the same answers of the seven commands asked and the same three
answers of `inspect`. The two reports differ only where a double full
stop is gone and where three Russian words begin with a small letter.
The help texts differ in the name of the launcher (`ateam.py` is gone,
the help names `team.py`), in the version and in two lines of help
that were corrected. What else differs is listed here.

The engine:

- Two backups taken inside one millisecond wrote one file over the
  other. The second gets a number, and neither overwrites the other.
  The number grows and is never taken back, so the ten backups kept
  are the newest ten: a plain sort of the names put the tenth before
  the second, and from the eleventh on every new backup was deleted
  as it was written (`tests/unit/test_storage.py`).
- A usage record that arrived twice under one key was on its task
  twice. It is on it once, and the answer of `tokens` says that nothing
  was recorded (`recorded` false, reason `duplicate`) where it used to
  look like a success. Zero is accepted, adds nothing and records
  nothing (`tests/integration/test_budget.py`).
- `tokens --add` with a negative number took spend back and opened a
  budget that was spent. It is refused (`test_budget.py`).
- The answer of `recover` said `"quarantined": "None"`, the word None
  in quotes, for a stage put back in the queue with nothing to keep: a
  team without worktrees, or a workspace whose folder is gone. It says
  null (`tests/integration/test_recovery_fencing.py`).
- One lost executor was two timeouts in the metrics: the note that
  says where its files were kept is a second event of the same type.
  One loss is one timeout, with a workspace and without one
  (`test_recovery_fencing.py`).
- The event that blocks a task at the restart limit never reached the
  v0.2 mirror of the journal. It does
  (`tests/integration/test_restart_limit_mirror.py`).
- A claim of a cancelled stage was refused with the bare sentence of
  the state machine. It says what a submit and a pulse say: the lead
  cancelled it, and whether the team was stopped
  (`tests/integration/test_control_actions.py`).
- The reason of a manual acceptance (`--override-reason`) was in the
  journal and in no stored report, since 2.1.0a7 made every report
  non-empty. It travels with the report of the submission and of the
  check (`tests/integration/test_verification_report.py`).
- The v0.2 mirror `tasks.json` carried each acceptance criterion as an
  object where the tools of v0.2 read a line of text (the test of the
  two was the wrong way round since the first commit). It carries the
  line (`tests/integration/test_engine_flows.py`).
- A task with `deps` that is not a list, or without an id, ended in a
  traceback. Each is an error of the specification
  (`tests/unit/test_validation.py`).
- `metrics` labelled the speedup `measured`. The time of the stages
  one after another is a sum nobody ran: the label is `estimated`
  (`tests/unit/test_observability.py`).
- `Mapping` was named in an annotation of `config.py` and never
  imported: a reader of the annotations got `NameError`
  (`tests/unit/test_config.py`).

The gate and the command line:

- `workspace --clean` removed the worktree of the first attempt alone.
  It removes the worktree of every attempt, through the command
  (`tests/integration/test_workspaces.py`).
- The base of the integration was read after the check command had
  run, so a check that moved the branch of the project left the guard
  of apply unarmed. The base is read before the check
  (`tests/integration/test_quality_gate.py`).
- A conflicting file was cut at every space, and a name with a quote
  or a letter outside ASCII came out quoted and escaped. Every name
  comes out whole (`test_quality_gate.py`).
- `init --tasks`, `plan --tasks`, `usage --notification` and
  `verify --report` ended in a traceback on a file that is missing or
  is not JSON. Each is refused in words
  (`tests/unit/test_cli_output.py`).
- `python -I team.py` could not find the package. The launcher puts
  its own folder on the path (`tests/integration/test_cli_smoke.py`).
- `team.py --help` named `ateam.py`, a launcher that is gone, and
  `v0.3`. It names `team.py` and the real version
  (`tests/unit/test_repository_hygiene.py`).

The board and its words:

- The feed of activity never stayed on its newest line: the page asked
  where the reader was, and the function that draws the feed never
  answered. The feed opens on its newest line and stays there for the
  reader who is there, and keeps the place of a reader who went up to
  read the history (`tests/unit/test_dashboard_page.py`; in a real
  browser it opened on its oldest line).
- The search of the graph, the search of the feed and the two selects
  of the feed were the plain controls of the browser, though the
  design record names them pills like the language switch. They are
  (`tests/unit/test_design_doc.py`; measured in a real browser).
- The pill of every specialist was grey: the page read a field the
  server never sends. The pill takes the tone of the state, the tones
  the report uses (`test_dashboard_page.py`).
- The swatch of the share that passed the first time had no colour in
  the legend. It has the green of its share
  (`tests/unit/test_design_doc.py`).
- The stop of a run was read after the record of the run had been cut
  down. It is read while the record is whole
  (`tests/integration/test_dashboard_data.py`).
- Six sentences had one form for every number: "1 usage records",
  "Цена 1 записей", "1 из 3 результатов прошли", "A team of 1
  specialists", "Done 1 of 1 stages" and "Продолжить (1 новых)". Each
  takes the form of its number (`tests/unit/test_analytics.py`,
  `test_benchmark.py`, `test_report_v21.py`, `test_dashboard_page.py`).
- Six sentences of the report ended with two full stops, and three
  Russian words of its "what is done so far" began with a capital
  where "ещё не начата" begins with a small one
  (`tests/unit/test_report_v21.py`).
- The comparison with a baseline said "in the same time" where the
  sentence around it says "than". It says "no faster"
  (`tests/unit/test_benchmark.py`).
- The Russian warning of the budget said that new tasks might not be
  enough. It says that the budget may not be enough for new tasks.
- A quality of a price called "stored" had words on the page and in
  the report, and the engine never writes it. The words are gone.

Removed, because nothing called them in the released 2.1.0a8: the
launcher `ateam.py` (the package ships `team.py`; the tests name it
now), `quality.merge_branches` (it kept a second copy of the check
logic), `quality.apply_integration`, `verification.report_from_path`,
`workspaces.list_worktrees`, `workspaces.merge_sha`, `report._fmt`, the fields
`WorkspaceInfo.base_commit`, `WorkspaceDiff.head_commit` and
`WorkspaceDiff.raw_status`, `statemachine.ACTIVE_STATUSES`,
`TERMINAL_STATUSES` and `status_values()`,
`locking.StateLock.LOCK_RELPATH`, the function `lines` of the page and
the second argument of `renderTeam`, the parameter `warnings` of two
checks of the specification (nothing listened to it), the stylesheet
rules nothing wears (`.table`, `.stage > .tech`, the rule of `h1`),
and eight messages that no running code asks for (one of them was
asked for in a branch that could never run). `engine.workspaces_ref`
and `quality.integration_base_of` went with the code that called them:
the engine imports the module directly, and the base of the
integration comes from the result of the check.

The package a reader installs:

- The plugin carries its own copy of the licence
  (`plugins/agent-teams/LICENSE`). Before, only the root of the
  repository had one.
- The manifest and the marketplace say "worktrees per attempt of a
  task", as the engine does; they said "per task".
- The description of the plugin, in the manifest, in the marketplace and
  at the head of the playbook, says "an acceptance gate before
  integration" where it said "machine-checked acceptance criteria": a
  criterion may be a person's confirmation, and the lead may accept with
  a reason. The READMEs say the same since this release.
- The prompt of a teammate used two placeholders it never introduced.
  It uses the two it introduces.
- The playbook says to read `python3` for `python` where the machine
  has no `python`, and that the engine needs `git`.
- `examples/README.md` says which examples run on today's engine and
  which are records of early runs; `demo-run-v1` says that its script
  does not run unchanged.
- `.DS_Store` is ignored.

The READMEs (five languages, the same sections in the same order, and
the same links in the same order):

- Three sections for a reader who does not read code: what the plugin
  does for them, why it is useful, and what is proven and what is not.
- What promised more than the engine does is put right, in the five
  languages. A result is checked before it is accepted, and not always
  by a machine (a criterion may be a person's confirmation, and the
  lead may override with a reason). The lead, not the engine, creates
  the team after the yes of the owner. A lost stage goes back to the
  queue within the restart limits. The engine needs `git` beside
  Python. Two live runs with model agents are recorded in the
  repository, not three, and nothing is said of planted defects that
  no document records. The VirusTotal badge is bound to the tarball of
  2.1.0a6 and says so. The speedup is an estimate and not a
  measurement. A worktree belongs to an attempt of a task.
- Four sentences said less, or more, in one language than in the
  others; they say the same now. The header of the English README is
  laid out as the headers of the four translations.
- `PRODUCT.md` says that the board prints its address and that only
  `--open` opens the browser, and that the page loads two scripts. It
  names `SPEC.md` as the contract of the engine where it spoke of
  specifications in private notes, and it no longer gives a number of
  tests that had grown old.
- `docs/observability.md` says what `.mcp.example.json` in the root is
  for; nothing did.

`SPEC.md` says where it stands: the comments in the code cite two
working specifications that are not published, and this document is
right where they disagree. Its sections stand in the order of their
numbers (17 and 18 came after 19 to 22). What had drifted from the
code is corrected: the list of the modules (six were missing), what
the next attempt may start from (the draft a failed one left, never
trusted), the quality flag of a cost (`estimated` or `unknown`;
nothing is ever `actual`), where the authority battery runs, the
words of the filters of the plan graph, the four states of the budget
(it said three), the fact that the engine checks a report with its own
code and does not open the schema file, and the behaviour this release
adds.

`DESIGN.md`: the text of the pill "in work" is Cobalt, as the
stylesheet has it (the record named the blue that it itself forbids
for text).

Guards:

- `tests/unit/test_repository_hygiene.py`: what a reader meets first.
  No path into the home folder of a user, on a POSIX system or on
  Windows, whole or cut after the name; every file the plugin points
  to is installed with it, a relative pointer included; the licence
  travels with the plugin; the version is the same in the five places
  that carry it; the help names the program that exists and its
  version; the five READMEs have the same sections in the same order
  (each written out) and lead to the same places in the same order.
- `TestThePublishedSchema`
  (`tests/integration/test_verification_report.py`): a report the
  engine accepts satisfies the published schema, a rule the schema
  states on its own fields is a rule of the engine, and a field the
  schema does not name is ignored, as it always was.
- Five tests that guarded less than their names say were made to
  guard: the clean of a task goes through the command, the duplicate
  of a usage record is counted in the journal, a loss without a
  workspace is counted too, a folder given as a file is refused, and
  zero tokens are accepted.

Closed from the lists below:

- `quality.merge_branches`: removed.
- The status "verifying" of the old list: no task of this engine ever
  has it (`verify` asks for `awaiting_verification`). The word names
  the state of the checker on the board, and a status of the legacy
  `team_v02.py`.
- The round limit off by one: fixed before this release and held by
  `test_block_on_second_fail_then_release`.
- The empty `metrics` of the snapshot: the field is gone. The numbers
  of the board come from the data of the snapshot itself.

## Open, found in the review of 2.1.0a9 (2026-12-14)

The owner's decision:

- A stage the lead cancelled, and the other stages of the same
  specialist. The engine closes that one stage and lets the specialist
  claim its next one (a test holds it). The playbook and the two
  prompts of an executor tell the specialist to stop and to claim
  nothing more. As written, one cancelled stage most likely ends the
  work of that specialist until the lead sends it again. Proposed: the
  prompts say what the engine says (stop working on that stage; only a
  stopped team means claim nothing).
- `.github/workflows/vt-scan.yml` packs the `.git/` folder into the
  tarball it sends to VirusTotal, counts an engine that did not
  analyse the file as "clean", and declares no `permissions`. The fix
  is three lines; it cannot be checked without a run on GitHub, and
  the scans have been made from the server since 30 November. Fix it,
  or drop the workflow for the script of the server.
- The seventh state of a specialist, "Recovering", has a word, a
  colour and a place in the order of the board, and nothing produces
  it. Remove it, or let the board say it while recovery passes a stage
  on.
- `.env`, `.mcp.json` and `.tmp-*/` in `.gitignore` match nothing the
  repository reads or writes.

Found, to fix in a later version:

- The guard of `apply` does not compare the branch of the integration
  with the recorded `integration_commit_sha`: a check command that
  moves that branch (a commit, a reset) is applied at whatever the
  branch points to then. The guard is also skipped when no base is
  recorded (a run left by an older engine). Proposed: fast-forward to
  the recorded SHA, and refuse when the base is missing.
- The "Problems" figure of the comparison of teams counts the
  `task_blocked` lines that recovery writes for one lost executor, and
  the note of the archive: one loss shows as two or three where the
  recovery card lists one (`dashboard_data.benchmark_view`). The rule
  is in `viewmodel.event_view`; the comparison does not use it.
- The page draws the eight newest incidents of the recovery centre
  and can say that the newest fifty are shown (`app.js` against
  `analytics.PROBLEM_LIMIT`); from nine to fifty incidents it says
  nothing.
- The snapshot carries fields that neither the page nor the report
  reads (`paused`, the number of the run, three figures of the
  comparison, `needs_attention`, `started_at`, `finished_at`, `since`).
- `collect_metrics` reads the table of checks three times per stage
  and the table of hand-overs twice.
- `init --tasks` and `plan --tasks` accept `--lang` and ignore it.
- The legacy `team_v02.py`: `langfuse` on a team with no tasks ends in
  a Python error; a task is blocked on the third failed check (the
  off-by-one the engine of today does not have); a journal line or a
  mailbox file that is valid JSON in a wrong shape ends in `KeyError`.
  The old engine has no tests.
- The structure check of the plugin in `ci.yml` names six files; the
  suite covers the rest today.
- `DESIGN.md` against the stylesheet, beyond what the test holds. A
  review of the record against the page found these places; each is to
  be measured before it is corrected: the goal of a card is cut on one
  line in the record and on two in the page; the name of a specialist
  has no weight of 600 in the page; the bar of the distribution is
  Cobalt and Flint, not Signal Blue and Quartz; four sizes of text
  differ by half a pixel to five; the record quotes "37 more" where
  the page says "more 37"; the header on a phone, as the record tells
  it, has no language switch in its first row (the same in
  `SPEC.md`).
- Comments that cite "spec N" without saying which of the two
  unpublished specifications they mean: the note at the top of
  `SPEC.md` says that this document wins where they disagree.
- Seven commits of 25 November 2026 are authored
  `demo <demo@example.invalid>`: a name that is nobody's, not a secret.

## Done in 2.1.0a8: the playing demo, and what it showed (2026-12-10)

The third stage of the owner's list: a board that can be watched
alive. `examples/playing-demo/play.py` builds a small project and a
team in a new folder, starts the board with the right to act, and
plays a story through the engine step by step, with a pause after every
step. In `full` a result is sent back by the check and reworked, a
specialist stops answering and the lead gives the stage to another one,
the lead cancels a stage, and four results are assembled into the
project; in `stop` the lead stops the team in the middle of the work
and the one result accepted before the stop is assembled all the same.
There is no model and no network: the specialists are the script
speaking through the engine, and everything else is the engine's own
(`examples/playing-demo/README.md` says what is real and what is not).
Eleven tests play it (`tests/integration/test_playing_demo.py`), one of
them reading the board over HTTP while the story plays.

Watching the board through the story showed two faults of the board,
fixed in the same version:

- A specialist who is not in the plan had no card. One who took the
  stage of a specialist the lead had to set free worked without a
  card, and the stage stayed on the card of the one who was set free,
  "in work" under "ready for the next stage" (the reader was told that
  a lost specialist was free and that the stage was being worked on by
  them). A stage is now on the card of the specialist who holds it;
  the one who took it has a card numbered with the others of the role;
  and the one who was set free is read as a loss of the team
  ("stopped responding; the work goes on without them"), with a hint
  that says nothing waits for the reader's decision. A specialist who
  was lost and came back to a stage is read by that stage, as anyone
  else. The recovery incident names the one who continued by their
  role and number, where it said the generic specialist before.
- In a finished team the checker still read "waiting for results to
  check", and a specialist whose stage the lead had cancelled "ready
  for the next stage", under "the final version is ready". It is the
  fault 2.1.0a7 fixed for a stopped team, seen here in a team that came
  to its end. In a finished team they now say that the team has
  finished its work.

## Done after 2.1.0a7: tests that wait for the engine, not for the machine (2026-12-07)

The second stage of the owner's list. No failure was caught by chance:
65 runs under a load average of 5 to 33 all passed. The first 45 were
of the two folders that hold the suspicious tests, the suite as it was
under Python 3.12 and as it is now under 3.10 and 3.12. The other 20
were of a wider part of 122 tests (the locks, the hundred stages, the
board while the engine writes and its server), as it was under 3.12 and
as it is now under 3.15, the two hunts run at once. The dependencies on
the clock were found by reading and shown by injection
(`tests/slowmachine.py`): a stall of 3.5 seconds before every lock of
the state failed three tests, and a child process starting twelve
seconds late failed five and kept the whole run from ending. With the
changes below both runs pass.

- "Fails fast" for a nested lock is read from the exception raised,
  not from a second on the clock.
- A child that holds the lock holds it until the test says so; a fixed
  span could be over before a slow parent got around to waiting.
- The readiness of a child is waited for (`tests/conftest.py`,
  `wait_until`); five and ten seconds were bounds of the machine.
- A process a test leaves behind is ended by the suite: one holder
  left alive kept the interpreter from exiting.
- The guard against a walk that turns quadratic measures the time the
  process worked, not the time of the clock.
- Eight processes taking one lock 200 times each wait with the patience
  of the test, not with the engine's default of ten seconds.
- A reader a test needs between two writes is waited for after each
  task; a local client of the board waits a minute, not ten seconds.
- The slow machine slows every child process a test starts, whatever
  function it was given. Its first version went by a list of three
  names and missed two of the five (the eight writers of the store and
  the eight takers of the lock). A child it cannot slow, because its
  target is a lambda or a function nested in another one, is named at
  the end of the run, and the run ends as failed.
- The suite runs without a warning. The English fixture of the report
  tests is a class method, as pytest asks (an error from pytest 10 on,
  and CI installs the newest pytest). A dead process in a test of the
  lock is started as a command and no longer with `os.fork`, which is
  deprecated in a process where a thread is alive; whether the warning
  came depended on a thread of an earlier test still finishing.

The whole suite under the slow machine on 2026-12-10, 1490 tests: with
every child process twelve seconds late, all pass (21 children), and
with a stall of 3.5 seconds before every lock, all pass too (run in
eight parts at once; the longest took 25 minutes).

Not verified: Windows and Linux, where the three CI jobs run; a process
started through the command line is not slowed by the plugin (the tests
wait for those with a ceiling of a minute or more); the injection shows
the race windows, not how often a real machine hits them.

## Done in 2.1.0a7: what a live run showed (2026-12-07)

Found on 2026-12-07 by running a real team on the released 2.1.0a6:
four stages, real subagents as executors and one as a verifier, the
board with the lead's authority. What worked is in the notes of the
run (the hand-over for a lost specialist, `recover`, a verifier that
caught a real defect, a criterion that runs in the environment of the
engine, the stop of a team with a live executor, the merge and the
apply of what was accepted). What did not is below; each finding was
confirmed against the engine or the board before anything was changed,
and each is held by a test that failed without its fix.

The engine:

- A refusal names its reason. A `claim` on a stopped team is refused
  with `STOPPED` before anything is made for the attempt; a submit, a
  pulse or the lead's hand-over for a cancelled stage says that the
  lead cancelled it, and whether the team was stopped
  (`TASK_CANCELLED`). Before: "not allowed" and "invalid or stale
  execution token", and a live executor went looking for a better
  token and kept writing into a workspace that had been moved away.
- A pulse reaches the stage of its token. An executor may hold two
  stages in work at once (one returned by a failed check and the next
  it took); the row of the agent named only the last, and the pulse of
  the first was refused as stale. A token that fits no stage in work
  says which stages are.
- `recover` says where the workspace of each lost executor was kept
  (`quarantined`). Before, the field was always empty and the files
  had to be found through the journal.
- The lead's hand-over of a dirty workspace is worded for the lead:
  the specialist left N files uncommitted, and there are two ways (to
  commit in its workspace if you vouch for the work, or to let
  `recover` redo the stage). Before, the lead was told to "commit your
  work first".
- A worktree moved to quarantine is forgotten by git at once (a
  cancelled stage, a stop, a recovery). Before, `git worktree list`
  carried it as prunable until somebody pruned.
- What the machine checked is kept under `machine` in the report of a
  verification, beside the points of a verifier. Before, with a
  verifier's report it was dropped, and the board counted the
  points of the verifier as failed machine checks (live: "two failed
  checks" out of the verifier's two points).
- The line that says which interpreter ran a failed check reaches the
  executor whole through the gate. Before, the reason was cut at two
  hundred signs and the executor read "Start the " and nothing more.

The board and the report:

- A stopped team stays stopped to the end. While its accepted part
  waits to be applied, and after it is applied (the run is then
  `finished`), the header, the progress, the words of the integration
  and the report say that the team was stopped and how many stages
  were cancelled. Before: "All the stages are done. The result is
  ready", and the report counted only the stages that were left
  ("Finished: 1 of 1 stages"), with no word of those cancelled with
  the stop. The card of attention said "the team finished the work"
  while the result waited to be applied, and the step "Results
  accepted" counted "1 of 1": both count every stage of the plan now.
  The cards of the specialists, the checker's too, said "ready for the
  next stage" after the stop and had lost their cancelled stages ("done
  0 of 0"): in a stopped team a card keeps every stage of its
  specialist and says the team is stopped. The card of attention said
  that nothing waited for the owner while accepted results waited to be
  merged, and called the stopped team one that "manages on its own":
  an item now says what was accepted and what happens if nothing is
  done.
- Four sentences of the quality card had no singular form in English,
  the language the product opens in: "1 results were accepted by a
  decision of the team lead" (seen on a live team).
- The comparison of teams does not count a stopped team as one that
  finished the set, whatever was accepted and applied.
- Nothing says "checked" where no check ran: from the board the
  results are "merged into one"; "passed the final check" is said only
  when `integrate --check` ran. The engine keeps what a passed check
  said on the event of the integration (it kept nothing before, so a
  merge with a check and one without left the same record).
- The simple level of the feed keeps the line of a hand-over (for
  whom, why) and of an empty result. Before, both said nothing.
- On a phone (390px) the page no longer scrolls sideways: the filters
  of the feed take the width of the screen and not the width of the
  longest name of a stage.

The playbook says what an executor does on such a refusal (it stops
and finds no other token), and that one name means one process.

## Open, found in the live run (2026-12-07)

- The stop from the board can go without a reason, and a live executor
  never learns why: the journal says "stopped by the lead" and nothing
  more. Proposed: the board asks for a reason when the owner stops the
  team, and the refusal of the engine repeats it to the executors. The
  owner's decision.
- An executor that is working when its team is stopped learns it only
  at its next command: its workspace has been moved away, the write
  fails, and it is left to guess. Proposed: a short note where the
  workspace was, saying that the team was stopped. Whether anything may
  be left in a folder that was moved aside is the owner's decision.
- A stage that waits for a slow check is shown as "not answering"
  after `heartbeat_timeout_s` (the rule of section 16: a stage is in
  work only while its executor answers): the executor has handed the
  result in and has no reason to send a pulse. Seen with a check of
  about a minute. Proposed: a stage on check is not judged by the
  pulse of its executor. The owner's decision.
- Two executors started under one name are two processes with one row:
  the engine cannot tell them apart and the board shows one
  specialist. The playbook says one process per name. Whether the
  engine should refuse a second claim under a name that already has a
  stage in work is open: an obedient executor may hold two stages too.
- The VirusTotal badge is bound to the commit of 2.1.0a6 (`1857a8e`);
  the tarball of this release has not been scanned.

## Done in 2.1.0a6: five engine defects from a real team (2026-12-03)

Found on 2026-11-25 by driving the engine as a lead; each one cost
real time or produced a wrong verdict.

- An empty result is not a result. An isolated-mode submission that
  changes no file while the task declared `files_write` (the case: a
  criterion that existed before the task passed on a hand-over pinned
  to the base, and the lead accepted it by decision) is said by the
  submit (`empty: true`, a warning), named in the feed, and the gate
  overrides a PASS into a FAIL without running the criteria. The lead's
  override does not bypass it. A task with no `files_write` (a review,
  a research) is not judged so.
- A task branch is named after the run too:
  `agent-teams/<team>/<task>/a<attempt>-<run id>`. A team built again
  under the same name starts clean; stale registrations of worktrees
  are pruned before a new one is added.
- The lead can hand a result over for a specialist whose execution
  token was lost: `submit --task <tid> --lead-token <tok> --reason
  "<why>"`. The committed work goes to the gate as it stands, under
  the lead's authority; the journal and the feed name the specialist
  and the reason.
- A team can be stopped as a whole: `abort --lead-token [--reason]`
  and the board's "Stop the team". Every stage not finished is
  cancelled as `cancel` does it (one in work is fenced, its specialist
  set free), the run is closed as `aborted`, the header says
  "Stopped". What passed the gate before can still be merged; a
  stopped team is not resumed, it is built again. (Half of this
  defect was closed in 2.1.0a5: `cancel` of a stage in work.)
- Machine criteria and the integration check run in the environment of
  the engine: its interpreter is first on PATH and named by
  `AGENT_TEAMS_PYTHON`, so `python -m pytest` uses the environment the
  engine was started from. A check that fails for a missing module or
  tool ends with a line saying which interpreter ran it. The rule for
  a criterion stays: prove the new file exists before running tests
  that existed before the task.

## Done after the polish pass: two languages, and three decisions of the owner (2026-12-02)

- One dictionary for every word of the product
  (`agent_teams/messages/`, `docs/i18n.md`): the board, the report, the
  brief and the answers of the engine. The board opens in English and a
  field in the header switches it to Russian; the choice is remembered
  and every request names it. The command line takes `--lang`
  (`init`, `plan`, `report`, `status`), the board `?lang=` in its
  address.
- A test keeps the page and the five modules that speak free of any
  word outside the dictionary; a real team driven through the engine is
  shown by the page in English without one Russian letter.
- A list longer than twenty rows (the plan, the specialists, what needs
  attention, what happens now, the timeline) shows its first twenty and
  a button with the number of the rest; one click opens the rest.
- The column of names of the timeline is as wide as the card can give
  (172 to 256px; it was 172), the diagram no longer scrolls sideways on
  a desktop window, and a name is cut by the width of its letters in
  the real font, not after 26 signs of any alphabet.
- The header keeps one row on a desktop window in both languages, and
  two rows on a phone, with the language switch beside the name.
- Seen on the owner's demo team, and fixed the same day: the goal of the
  project was cut in the header (the switch had taken its room); it now
  takes a second line. The count of what a row of the timeline does not
  draw stood on the bars and could not be read; it stands under them.
  The column of names is as wide as its widest whole name needs, and
  the plot gets the rest: every name of the demo team is whole down to
  a window of 1180px.
- In the technical block the key of a field is Ink and its value Slate.

## Done after v2.1.0a5: the polish pass (2026-11-27)

The look of the board and of the report, with the Impeccable plugin, in
the scope the owner chose: the look only, every word as it was, WCAG AA.
The owner's answers that set the pass: the primary language of the
product is English (the translation is other work), and the report takes
the tokens of the board (decided here).

- Every text keeps 4.5:1 or more in both themes. Two inks of text and
  the four state inks moved (the state inks are one token each, so a dot
  and its word change together); on a tint the quiet text is the main
  ink, thinned; the placeholder of a search, the zero share of a legend
  and the letter of an avatar are covered too. Counted with the WCAG
  formula and counted again on the built page, in both themes, on the
  demo team and on a team of a hundred stages: nothing under the floor.
- A phone keeps 32px or more on every control; a group of chips that
  wraps stops pretending to be one pill.
- Every control has its hover, press and unavailable look; the rows that
  open a sheet (a specialist, a stage, a node, a file) signal it one way:
  the accent on the edge.
- The plan graph was drawn at a third of its size on a hundred stages,
  on a desk too: the browser fitted the drawing a second time through
  its viewBox. The box is in pixels now; the reader pans and zooms, and
  the words never go under 75%.
- Before the first answer the ring showed a full green circle beside
  "0%". The bar is not drawn until the first answer, and quiet bars mark
  the lists that are coming.
- The report: no list numbered twice ("1. 1. Цель проекта"), a problem
  is a whole box and not a bar on one side, the journal of a stage is in
  three columns, the name of the work is the title.
- The detector of the plugin, run once at the end: three advisories and
  nothing that has to be fixed (a radius off the scale, two type steps
  the record did not list); all three are closed.

Left open on purpose:

- The glass header stays: it is the look the owner accepted. The plugin
  reads a blurred translucent bar as a fashion of its own time; the
  decision to change it is the owner's.
- A name of a stage is cut after 26 signs in the timeline (the full name
  is in the tooltip and in the sheet).
- The technical block sets a key and its value in one colour.
- Nobody has read the board with a screen reader, and nobody has held
  it on a phone (the board listens on 127.0.0.1).

## Done in v2.1.0a5: the product behind the spec (2026-11-26)

The last milestone of the v2.1 specification (14, 17, 18, 20, 21, 22).

- A task in plain words (14): the lead fills a brief with the owner,
  `team.py plan --brief` answers one question at a time (only four gaps
  are critical), shows the plan to confirm and builds the specification;
  `team.py init --brief` creates the team only after the owner's yes.
- Control from the board (17): with `--lead-token` the lead lends the
  board its authority; the token stays in the memory of the server. The
  owner can pause and resume, allow one more attempt, cancel a stage
  (one in work has its attempt fenced), ask for a check (a message to
  the lead), integrate, apply and raise the budget, with a confirmation
  where there are consequences. Every action is one engine operation.
- The report for a manager (18): twelve sections in one file, built
  from the board's own snapshot with the limits lifted; a link on the
  board, `GET /api/report`.
- Size and speed (21): a block is written only when its markup changed,
  a snapshot carries the newest of everything and a count of the rest,
  gzip for browsers. A hundred stages: first picture 394 to 515 ms in a
  real browser, a change on screen about 250 ms after the poll that saw
  it.
- Tests (22): the eight scenarios end to end, reading while the engine
  writes, the keyboard, every state, the command line of the brief.
- A kit for the session with real people (20): the protocol
  (`docs/usability-protocol.md`) and `examples/usability-demo/prepare.py`.
  The session itself has not been run: it needs five people.

How it was built: the first time since milestone 1 that the engine ran a
team for its own development. Two executors built the report and the
onboarding module with disjoint files through the engine; two
independent verifiers passed them on reports bound to the pinned
submissions; the engine integrated the accepted commits with a check in
the merged tree and applied them. Both executors lost their model stream
after submitting; their work was already in git.

Found on the way, none of them seen by the unit tests that existed:

- One lost executor was two problems on the board. The engine writes a
  loss twice under one event type (the timeout, then the archive of the
  workspace). The second line is a note now.
- A result that failed a real check, was reworked and was then accepted
  by the lead's decision lost its failed check. The checks that really
  happened count now, whatever accepted the result in the end.
- A real stop after two failed checks never reached the list of problems
  if the same stage had lost a specialist earlier: the rule that a lifted
  block is no problem was written too wide. The board asked for help
  about the budget alone while the attention card asked about the stage.
- A board started with the lead's authority showed no actions until the
  next change: the page learned the right only from the poll. The
  snapshot says it now.
- A stage accepted by decision was captioned "checked and accepted".
- `team.py ui` did not stop on Ctrl-C when a script had started it in
  the background (the interrupt was inherited as ignored).
- The snapshot carried the whole journal in its timeline marks and its
  incidents: 1540 KB for a hundred stages, where the page shows a
  window.

How three places of the specification were read (so the owner can say no):

- The "start screen" of 14.1 is the conversation with the lead session:
  the owner describes the task in words, the lead fills the brief, the
  engine asks the one question that matters. The board has no text field
  for a new task, and a team has to exist before a board can be opened.
- The plan of 14.2 has stages and no subtasks: a stage is the unit the
  engine knows. The plan in words that the owner confirms is made by the
  lead session from the document `plan --brief` answers (the command
  prints the document itself).
- "Approve the final result" of 17 is the apply step: once the results
  are integrated the board offers to apply them to the project, and
  asks first.
- The technical level of the integration (13) names the branch, the base
  and the resulting commit, the merged commits and the clash as the
  engine wrote it, and the files of each result. A line diff is not
  drawn on the board: `team.py diff --task` gives it.

Open after this milestone:

- The session with five people (20): the owner's.
- The visual system is recorded in `DESIGN.md` and the product in
  `PRODUCT.md`; the polish pass is done (see above).
- The page's blocks are rewritten as a whole when their markup changes;
  a stage list that changes in one row is rewritten entirely. At a
  hundred stages it costs about 200 ms, well inside the target; a finer
  update would be work for a size nobody has asked for.

## Done in v2.1.0a4: what the numbers mean (2026-11-25)

Budget control (v2.1 spec 11.2) in the engine: `budget_usd`,
`budget_per_task_usd` and `budget_warn_ratio` in the config, the
`team.py budget` command for the lead, a gate in `claim` that refuses
new work once the budget is spent and stops nothing running. Four cards
on the board (v2.1 spec 10 to 13): the quality of the results, the
spend against the budget, the problems and how each ended, the
integration; and the comparison of teams for a declared benchmark
(v2.1 spec 19), with a sentence about speed or money only from two
finished teams of one set.

The first cut was checked against the text of the specification before
it was called done, and five gaps were found and closed:

- The quality card had figures but neither the distribution of the
  results nor the checks in their order, and a found defect was named
  by the identifier of its task instead of its title.
- Every sum per stage and per specialist was shown as the whole truth
  while some of its records had no price; a stage with no priced record
  was not shown at all. Now each sum says what it leaves out, and such
  a stage is "not defined".
- The technical level had no tokens and no price per model (v2.1 spec
  11.3).
- A spent budget was on the attention card and on the money card, but
  not among the problems of the recovery centre: the engine refuses the
  start and writes no event.
- The comparison measured time, money and first-pass results only;
  attempts, problems and clashes between results were not counted.

Found on the way:

- On a phone the sticky header grew to four rows (an oval that hid a
  quarter of the screen) as soon as the goal needed two lines. The
  start and the elapsed time are on the "now" card anyway; the header
  is two short rows now. The screenshots of the earlier milestone had
  been taken and not looked at closely enough.
- Two tables of eight and nine columns hid their last columns behind
  the edge of the card. Both are a block per row now (a model, a team):
  every measure is visible at any width.
- A pinned hand-over that changed no file was shown with the files the
  task declared, as if the result had them. It is an empty result: the
  task's sheet says so, and the quality card names it (the item from
  v2.1.0a3 below).
- Figures took no notice of their number ("1 проверок", "Цена 1 запись
  неизвестна"). The words take their endings from the figure now.
- A money limit compared at the precision of floating point: a budget
  that was exactly spent was not enforced. Both sides are compared at
  the precision of the price table.
- In shared mode (no git) a PASS given with an override reason was not
  recorded as a decision of the lead: the engine marked it only when
  there was a snapshot to bind a report to, and the board counted it as
  a passed check. A reason given is the lead's decision in any mode now.
- The checker's card counted an attempt recorded behind a decision of
  the lead among its checks ("1 of 1" for a team whose only acceptance
  was a decision). Its checks are the ones it really made.
- `team.py ui` did not stop on Ctrl-C when a script had started it in
  the background: a non-interactive shell leaves SIGINT ignored in such
  a child, Python keeps what it inherits, and the process sat in its
  select forever. The command takes the signal back now. Found because
  two test suites started as background jobs failed four tests each
  that pass in the foreground; the first guess (load) was wrong, a
  stack dump of the stuck process showed the select loop.

## Done in v2.1.0a2: the board for a non-technical owner (2026-11-25)

`team.py ui` (spec 16): a read-only local page with the plan, what is
happening, what needs the owner's decision and why, and the activity
feed, in plain words; two levels from one snapshot. Tested at four
layers: the words, the read-only snapshot over a git-backed team, the
HTTP server, and the page script under Node.

Defects found and fixed on the way:

- A flash model was priced as its parent. The price table was searched
  by substring in dictionary order, and "glm-5.3" comes before
  "glm-5.3-flash": on input a flash model cost 6 times too much. The
  longest matching name wins now.
- No cost was ever stored. `cost_usd` stayed NULL, every reader
  recomputed from the current price table, and the manual `tokens`
  command bypassed the only writer there was. The cost is stored when
  the record is written and reported from there by `cost`, `metrics`,
  the report and the board.
- The CLI dropped nested data in text mode: `diff`, `cost`, `graph`
  and `workspace` printed `OK task=a` and nothing else. A nested result
  is printed whole now, and every command accepts `--json`.
- A trap worth knowing: a `--json` flag shared by all subcommands is
  one argparse action object, and `set_defaults(json=True)` on two
  commands switched JSON on for all of them. Caught by a test before
  the release; text stays the default everywhere.
- SKILL.md told the lead to PASS without the verifier's report, which
  a git project rejects (the first finding of the docs audit).
- `main` was red on Windows since v2.1.0a1 and nobody looked: the
  rename tests built `double "quote".txt`, a name Windows refuses, and
  the whole file errored at setup. Such names are skipped there now.
  Found only because the next pull request read its own CI results.
- The board's server resolved its own address into a domain name at
  start. A network lookup the board does not need; on the CI runners of
  macOS it took longer than the test's patience. Removed: the board
  answers by address and works offline.

Found while checking the first cut of this milestone against the text
of the spec (it was not complete, and said so only after that check):

- The list of specialists was not on the board at all, though the spec
  puts "understandable specialist cards" in this milestone. Added, with
  the checker as a specialist and a sheet per specialist.
- The header had no project name, goal or start time. The spec format
  takes optional `title`, `goal` and a task `description` now (1.1).
- A stage said neither what comes next nor what result is expected.
  Added, with the three checkpoints the engine records.
- Every poll took the whole snapshot. Now a light "has anything
  changed?" comes first (spec 16.3).
- An executor with tasks of different lenses was named by its first
  task on every line of the feed, while the task card named it by its
  own role. On a task's event the task's role wins.

## Done in v2.1.0a3: seeing the work (2026-11-25)

The plan as a left-to-right graph (zoom, drag, search, filters, the
position kept across refreshes), a timeline drawn only from the
journal, the files of a result opened as they were accepted, and an
activity feed with filters by type, specialist, stage and time, a
pause, search and reading further back.

Found on the way:

- A result accepted with nothing in it is shown as such ("handed over,
  no files"), not as a missing result: the board of the demo team
  revealed a task accepted by decision whose executor had produced no
  file at all. Worth a line of its own in the quality dashboard (M4).
- Two executors with one role are told apart by a number on their cards
  and on every line of the feed.
- On Python 3.10 the status "413 Content Too Large" carries another
  name in the standard library; the board's server used the 3.11 name
  and crashed there. Caught by running the new suites on a real 3.10.
- A lead token could start with a dash: `secrets.token_urlsafe` draws
  its first character from an alphabet where that happens once in 64.
  On a command line `--lead-token -abc` reads as a missing value, and
  the engine refused its own token with `expected one argument`. So one
  team in 64 could not be led by the playbook, and in CI it looked like
  a test failing at random (it did, on `main`, right after a release
  that had passed 17 of 17 on its branch). New tokens start with a
  letter or a digit, and the command line now carries a dash-leading
  value to the engine for the teams that already exist.

## Open, found while building the board (2026-11-25)

- Money is shown in USD with the currency named beside the figures. A
  currency of the reader's choice (v2.1 spec 11.1) needs an exchange
  rate the engine cannot know offline: a rate in the config, set by the
  owner, would do; not built.
- Two problem types of v2.1 spec 12.1 have no event of their own in
  this engine: missing data (shown where the engine records it, as a
  stage waiting for another one) and a clash between results (shown as
  a problem of the integration). If the engine learns to record them,
  the recovery centre should tell them apart.
- The behaviour at the budget limit is the one the specification
  describes and is not a setting (v2.1 spec 11.2 lists it among the
  settings). A second behaviour would need a reason to exist.
- The comparison of 1, 2, 3 and 5 executors (v2.1 spec 19) has its
  machinery and no campaign yet: it needs real runs of one declared
  set. Until then the card says there is nothing to compare.
- The technical block under each card is one line per field, the key
  and the value in two colours since 2026-12-02. Readable enough for a
  technical reader; a table would be kinder.
- The board has no authentication and binds to loopback by design. An
  owner who is not at the machine needs a proxy with authentication in
  front of it; not built.
- What a line of the plan graph means ("the result of stage X is
  needed for stage Y") is its tooltip today. A reader on a phone has
  no tooltip; the list below the graph says the same in its "после"
  line, and a visible label on the line would be better.
- In shared mode (no git) the engine keeps no diff of a result, so the
  board shows the files the task declared. A result that wrote another
  file is not seen there.
- Two quirks of the journal that every human-facing reader has to
  know. A schema change could remove the need:
  - a manual acceptance is two `verification_passed` events, the
    decision (with `override`) and then the transition (without);
  - recovery of a lost executor writes `task_blocked` and releases the
    task in the same step.

## Done in the production hardening (2026-11-24, v1.1.0 - v2.0.0)

- v1.1.0: immutable execution (clean submit, pinned snapshots,
  verification against the snapshot, accepted SHA, DAG-ordered SHA
  integration, separate apply, single run base)
- v1.2.0: recovery and fencing (dual timeouts, per-attempt workspaces
  and branches, quarantine, dead old tokens, idempotent recovery)
- v1.3.0: enforced verification reports (schema, submission binding,
  coverage and evidence rules, audited lead overrides)
- v1.4.0: observability counters, source-quality labels, report
  sections for submissions, recovery and integration
- v2.0.0: SPEC.md, explicit versioning, docs and README x5 updates,
  schema and manifest CI checks

The engine received 30 findings in its first run (examples/demo-run/findings-*.md).

## Done in v0.2.1 (2026-11-23)

- English translation of the whole repository and of all engine output. The output is pure ASCII now, which also closes the Windows pipe encoding issue (findings-robust R-11)
- README in five languages: en, ru, es, fr, zh
- Localized marketplace and plugin manifest metadata (ru, es, fr, zh-CN)
- Repository topics on GitHub

## Done in v0.2.0 (2026-10-30)

- Read-modify-write races on tasks.json and the mailbox: one state lock `.state.lock` (O_EXCL, retries, reclaim of a lock that is stale for more than 2 h) on all mutations + atomic writes through a unique tmp file (pid + uuid): findings-code M1/M2, findings-robust R-1/R-2/R-7
- Path traversal: team, agent and task id names are validated with the regex `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`: findings-code M4, findings-robust R-6
- Orphaned states: the `release` subcommand returns a task to pending: findings-code M3, findings-robust R-3
- Windows PermissionError on replace: a retry with a growing delay: findings-robust R-4
- Corrupt events.jsonl lines do not crash the langfuse upload: findings-robust R-5
- Round limit enforcement: after failed verification rounds a task goes to `blocked` and a ROUND LIMIT feedback goes to the mailbox: findings-robust R-9
- Economics: `tokens --task --add N`, counters in tasks.json and status, total tokens in the trace metadata and in the span

## Minor (open)

Empty since 2.1.0a9: its three items are closed in the section of that
version at the top of this file.

## Distribution

- `zcode plugins validate` in CI
