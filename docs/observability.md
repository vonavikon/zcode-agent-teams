# Observability

Token usage comes from what the runtime actually provides:

- `usage --notification FILE`: parses the `<usage>` block of a subagent
  completion notification (both the `subagent_tokens: N` and the
  `<subagent_tokens>N</subagent_tokens>` formats), recorded idempotently
  through a dedup key,
- `tokens --add N --model M`: manual entry,
- absent numbers stay absent; the engine never invents values.

`metrics` computes the run set plus the hardening counters
(attempts, submissions, first-submit lag, fix time, first-pass rate,
overrides, timeouts, quarantine, integration conflicts and applies),
with source-quality labels on the speedup comparison: task success rate, verification pass and
fail rates, average rework rounds, average task duration, restarts and
recovery rate, tokens per task, cost per task and per successful task,
wall time versus the sequential estimate, and the speedup number
(multi-agent vs single-agent).

`report --out FILE` writes a self-contained HTML report for a manager
from the board's own snapshot: no Langfuse and no network needed.

Langfuse export (`langfuse`): one trace per run, a span per task and per
verification attempt, a score per verdict, models and cost in the trace
metadata. Idempotent per run through the exports table payload hash;
retries with backoff; re-uploading an unchanged run is a no-op.
`.mcp.example.json` in the root of the repository shows how an assistant
tool can be pointed at a Langfuse project over MCP (the address and the
credentials there are placeholders); the engine does not read that file.
