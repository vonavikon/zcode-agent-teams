# Verification and the quality gate

Flow: executor `claim` (gets the execution token) -> work -> `submit`
(token checked, status `awaiting_verification`, diff captured) ->
verifier subagent reads the criteria and the diff -> lead `verify`
(requires the lead token).

Verification reports (v2.0): a PASS requires a structured report
(schemas/verification-report.schema.json) bound to the current
submission id and commit SHA, with full criterion coverage and
file:line evidence on content criteria; a lead override with an
audited reason is the only exception and still cannot bypass the
machine gate. Evidence is also checked for EXISTENCE in the pinned snapshot: the cited
file must be there, the cited line must exist, `line_end` must not be
before `line_start` or past the end, and the path must stay inside the
snapshot (no absolute paths, no `..`). Structural validation and
existence are separate steps; whether the cited line actually proves
the claim stays with the verifier. The engine validates the report; it
cannot prove the author was independent. It validates with its own code
and never opens the schema file: it reads the fields the schema names,
ignores any other field a verifier adds, and refuses what breaks a rule
the schema states. `TestThePublishedSchema`
(`tests/integration/test_verification_report.py`) keeps the two
together.

The engine runs every command-backed criterion itself (`test`,
`file_check`, `security_check` types) in the snapshot of the submission
with a 120 s timeout, in the environment of the engine: its interpreter
is named by `AGENT_TEAMS_PYTHON` and its folder is first on PATH, so
`python` in a criterion is the interpreter the engine was started from.
Verdict computation:

- a required criterion that failed, a write-set violation recorded at
  submit, or an empty result (an isolated-mode submission that changes
  no file while the task declared `files_write`; the criteria are not
  run on it) overrides a PASS into a FAIL with explicit feedback
  ("Quality Gate override: ..."),
- a FAIL below `max_verification_failures` returns the task to
  `in_progress` with feedback in the executor's mailbox; the execution
  token stays valid for the same attempt,
- a FAIL at the limit blocks the task (`ROUND LIMIT` message); the lead
  decides: `release` (fresh verification cycle, execution retry limit
  applies), redo manually, or `cancel`,
- a specialist that committed its work and was lost (the agent crashed,
  the provider refused it): the lead hands the result over with
  `submit --task <tid> --lead-token <tok> --reason "<why>"`. The reason
  goes into the journal next to the specialist's name,
- every attempt stores the full criterion report in
  `verification_attempts`.

Integration gate (`integrate`, lead token): merges the accepted commit
SHAs into a fresh integration branch, optionally runs `--check CMD`
in the merged tree. Conflicts and failed checks leave the run in
`integration_failed` and the project branch untouched; `--apply` merges
the integration branch into the project branch on success.
