"""What the numbers of a team mean for its owner (v2.1 spec 10 to 13).

Pure functions over what the snapshot already read: the tasks, the
checks of each task, the hand-overs, the journal and the spend. Three
rules run through all of it:

- an automatic check of files and commands and a judgement of content
  are different things and are never summed into one number;
- a result the lead accepted by decision is neither of them;
- a number the data does not support is not shown, and a cost that is
  not known is said to be not known, never shown as zero.
"""
from __future__ import annotations

from . import i18n
from .observability import cost_of, price_per_1m

MACHINE_TYPES = ("test", "file_check", "security_check")

# How much of a long history travels with one snapshot (v2.1 spec 21):
# the newest, and a count of the rest.
CHECK_MARK_LIMIT = 300
PROBLEM_LIMIT = 50
INCIDENT_LIMIT = 50


_money = i18n.money


# ---------------------------------------------------------------- quality (10)

def machine_results(report: dict) -> list[dict]:
    """What the engine's own checks found in one verification.

    Since 2.1.0a7 the engine keeps them under ``machine``, whatever else
    the report holds. Before that they sat under ``criteria`` only when
    the lead decided without a verifier's report; a verifier's report has
    a ``criteria`` of its own, with other fields, and is never read here
    (on a live team its points were counted as failed machine checks).
    """
    stored = report.get("machine")
    if stored is None:
        legacy = report.get("criteria")
        stored = [c for c in legacy if isinstance(c, dict)
                  and "passed" in c and "criterion_id" not in c] \
            if isinstance(legacy, list) else []
    return [c for c in stored if isinstance(c, dict)] if isinstance(stored, list) else []


def quality_view(tasks: list[dict], attempts: list[dict],
                 accepted_by_lead: set[str], titles: dict | None = None,
                 empty: list[str] | None = None, *,
                 mark_limit: int | None = CHECK_MARK_LIMIT,
                 problem_limit: int | None = PROBLEM_LIMIT) -> dict:
    """How far the results of a team can be trusted (v2.1 spec 10).

    Three things are counted apart, because they are different:

    - what the machine checked (commands, files, a security scanner):
      from the criterion results the engine stored with each check;
    - what a checker judged about the content: the verdicts;
    - what the lead accepted by decision, without a check.

    A check that passed on a task the lead accepted by decision was not
    a check: it is left out of the counts of checks.

    ``titles`` names a task by its title in what is shown; without it
    the identifier stands in. ``empty`` names the accepted results that
    have no file in them.
    """
    checks_by_task: dict[str, list[dict]] = {}
    for a in attempts:
        checks_by_task.setdefault(a["task_id"], []).append(a)

    def real_checks(task: dict) -> list[dict]:
        """The checks a result really had. The row the engine writes behind
        a decision of the lead is not one of them."""
        rows = list(checks_by_task.get(task["id"]) or [])
        if task["id"] in accepted_by_lead and rows and rows[-1].get("verdict") == "pass":
            rows = rows[:-1]
        return rows

    handed = [t for t in tasks if checks_by_task.get(t["id"]) or t.get("submitted_at")]
    by_decision = [t for t in handed if t["id"] in accepted_by_lead]
    # Judged, and already checked: a result handed over whose check has
    # not come back yet is neither passed nor failed.
    judged = [t for t in handed if t["id"] not in accepted_by_lead and real_checks(t)]
    first_time = [t for t in judged if real_checks(t)[0].get("verdict") == "pass"]
    # Every check that really happened counts, on a result the lead then
    # took over too: a failed check is a fact, whatever accepted the
    # result in the end.
    checks = [a for t in handed for a in real_checks(t)]
    reworked = [t for t in handed if any(a.get("verdict") == "fail" for a in real_checks(t))]
    passed = len([a for a in checks if a.get("verdict") == "pass"])
    failed = len([a for a in checks if a.get("verdict") == "fail"])

    # What the machine checked, from the latest check of each judged task.
    # One result, one bucket: how it got as far as it did (spec 10.2).
    # A result that passed at first and was then sent back is one that
    # needed rework, like any other.
    clean = {t["id"] for t in first_time
             if not any(a.get("verdict") == "fail" for a in real_checks(t))}
    split = {"first": len(clean), "reworked": len(judged) - len(clean),
             "decision": len(by_decision),
             "awaiting": max(0, len(handed) - len(judged) - len(by_decision))}
    # Every check in the order the answers came back: the strip of marks
    # shows how the checks went, and where one result was sent back more
    # than once.
    ordered = sorted(checks, key=lambda a: a.get("created_at") or "")
    shown_checks = ordered if mark_limit is None else ordered[-mark_limit:]
    timeline = [{"ts": a.get("created_at"), "verdict": a.get("verdict"),
                 "attempt": a.get("attempt"),
                 "task": (titles or {}).get(a["task_id"], a["task_id"])}
                for a in shown_checks]

    machine = {"run": 0, "passed": 0, "failed": 0, "forced": 0}
    for t in judged:
        latest = real_checks(t)[-1]
        report = latest.get("report") if isinstance(latest.get("report"), dict) else {}
        for criterion in machine_results(report):
            machine["run"] += 1
            machine["passed" if criterion.get("passed") else "failed"] += 1
        machine["forced"] += len(report.get("forced_failures") or [])

    # The newest are sent, the others are counted (v2.1 spec 21).
    failed_newest = [a for a in reversed(ordered) if a.get("verdict") == "fail"]
    problems = [{"task": (titles or {}).get(a["task_id"], a["task_id"]),
                 "remark": a.get("feedback") or "",
                 "when": a.get("created_at"), "attempt": a.get("attempt")}
                for a in (failed_newest if problem_limit is None else failed_newest[:problem_limit])]
    awaited = [t for t in tasks if t["status"] in ("in_progress", "awaiting_verification")]

    total = len(judged)
    if not handed:
        story = i18n.t("analytics.quality.story.handed_none")
    elif total == 0:
        if checks:
            story = i18n.t("analytics.quality.story.no_first_time")
        elif len(by_decision) == len(handed):
            story = i18n.t("analytics.quality.story.not_checked")
        else:
            story = i18n.t("analytics.quality.story.awaited")
    elif total == 1:
        story = (i18n.t("analytics.quality.story.one_first") if first_time
                 else i18n.t("analytics.quality.story.one_failed"))
    elif len(first_time) == total:
        story = i18n.t("analytics.quality.story.all_first", n=total)
    else:
        story = i18n.t("analytics.quality.story.some_first",
                       first=len(first_time), total=total)
        if reworked:
            story += i18n.t("analytics.quality.story.reworked", n=len(reworked))
    if handed and by_decision:
        story += i18n.t("analytics.quality.story.by_decision", n=len(by_decision))
    empty = list(empty or [])
    if empty:
        story += i18n.t("analytics.quality.story.empty", n=len(empty))
    return {
        "handed_over": len(handed), "checks": len(checks),
        "passed": passed, "failed": failed,
        "accepted_by_check": len([t for t in judged if t["status"] == "completed"]),
        "accepted_by_decision": len(by_decision),
        "first_time": len(first_time), "reworked": len(reworked), "judged": total,
        "split": split, "timeline": timeline, "empty": empty,
        "timeline_more": max(0, len(checks) - len(timeline)),
        "machine": machine,
        "awaited": [t["title"] for t in awaited],
        "problems": problems, "problems_more": max(0, len(failed_newest) - len(problems)),
        "story": story,
    }



# ------------------------------------------------------------------ budget (11)

def spend_series(usage: list[dict]) -> list[dict]:
    """The spend as it grew, record by record: ``[{"ts", "usd"}]`` with
    the running total (v2.1 spec 11.1, the dynamics of the spend). Only
    records with a price are plotted; the others are not a zero."""
    series, total = [], 0.0
    for record in sorted((r for r in usage if r.get("cost_usd") is not None),
                         key=lambda r: (r.get("recorded_at") or "", r.get("agent_id") or "")):
        total += record["cost_usd"]
        series.append({"ts": record.get("recorded_at"), "usd": round(total, 6)})
    return series


def budget_view(cost: dict, config: dict, tasks: list[dict]) -> dict:
    """Spend against the agreed budget (v2.1 spec 11.2).

    The state is decided by the rule the engine enforces (the same one
    as ``engine.op_budget``): a budget that is exactly spent is spent.
    The engine watches the limit over the spend it knows; records
    without a price are named here, so the owner sees the limit's reach.
    """
    budget = config.get("budget_usd")
    per_task = config.get("budget_per_task_usd")
    ratio = config.get("budget_warn_ratio", 0.8)
    spent = cost.get("usd", 0.0)
    unknown = cost.get("unknown_records", 0)
    state = "none"
    if budget is not None:
        state = ("limit" if spent >= round(budget, 6)
                 else "warning" if spent >= round(ratio * budget, 6) else "ok")

    by_task = cost.get("by_task") or {}
    over_limit = sorted(title for title, value in by_task.items()
                        if per_task is not None and value >= round(per_task, 6))
    worked = [t for t in tasks if t.get("claimed_at")]
    accepted = [t for t in tasks if t["status"] == "completed"]
    usd_per_task = round(spent / len(worked), 6) if worked and spent else None
    usd_per_result = round(spent / len(accepted), 6) if accepted and spent else None

    if state == "none":
        story = ((i18n.t("analytics.budget.story.none_spent", money=_money(spent))
                  if spent or unknown else i18n.t("analytics.budget.story.none_empty"))
                 + " " + i18n.t("analytics.budget.state.none"))
        if unknown:
            story += i18n.t("analytics.budget.story.unknown_price", n=unknown)
    else:
        left = max(0.0, round(budget - spent, 6))
        story = i18n.t("analytics.budget.story.head", budget=_money(budget),
                       spent=_money(spent), left=_money(left))
        if state != "ok":
            story += " " + i18n.t(f"analytics.budget.state.{state}")
        if unknown:
            story += i18n.t("analytics.budget.story.partial")
    return {
        "budget_usd": budget, "per_task_usd": per_task, "warn_ratio": ratio,
        "spent_usd": spent, "remaining_usd": (max(0.0, round(budget - spent, 6))
                                              if budget is not None else None),
        "spent_text": (_money(spent) if (spent or not unknown)
                       else i18n.t("analytics.money.undefined")),
        "unknown_records": unknown,
        "complete": cost.get("complete", True),
        "state": state, "share": round(spent / budget, 4) if budget else None,
        "over_limit": over_limit,
        "by_task": by_task, "by_role": cost.get("by_role") or {},
        "unknown_by_task": cost.get("unknown_by_task") or {},
        "unknown_by_role": cost.get("unknown_by_role") or {},
        "usd_per_task": usd_per_task, "usd_per_result": usd_per_result,
        "per_task_text": (_money(usd_per_task) if usd_per_task is not None
                          else i18n.t("analytics.money.undefined")),
        "per_result_text": (_money(usd_per_result) if usd_per_result is not None
                            else i18n.t("analytics.money.undefined")),
        "story": story,
    }


def model_rows(usage: list[dict]) -> list[dict]:
    """Tokens and money per model, for the advanced level (v2.1 spec 11.3).

    One row per provider and model, in the order the models first appear
    in the records. The price is the row of the table the cost was priced
    by; a record without a price is counted, never priced at zero.
    """
    rows: dict[tuple, dict] = {}
    for record in usage:
        key = (record.get("provider") or i18n.t("analytics.models.provider_unset"),
               record.get("model") or i18n.t("analytics.models.model_unset"))
        row = rows.get(key)
        if row is None:
            row = rows[key] = {"provider": key[0], "model": key[1], "records": 0,
                               "input_tokens": 0, "output_tokens": 0,
                               "cache_read_tokens": 0, "cache_write_tokens": 0,
                               "usd": 0.0, "unknown": 0, "quality": [],
                               "price_per_1m": price_per_1m(key[1])}
        row["records"] += 1
        for field in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens"):
            row[field] += record.get(field) or 0
        cost, quality = cost_of(record)
        if cost is None:
            row["unknown"] += 1
            continue
        row["usd"] += cost
        if quality not in row["quality"]:
            row["quality"].append(quality)
    for row in rows.values():
        row["usd"] = round(row["usd"], 6)
    return list(rows.values())


# ------------------------------------------------------- problems and recovery (12)

# The events of the journal that are problems. The value is the kind of
# the problem; the title of a kind is the message of its key.
_PROBLEMS = {
    "agent_timeout": "executor", "agent_failed": "executor",
    "verification_failed": "check", "verify_fail": "check",
    "workspace_conflict": "contradiction", "task_blocked": "blocked",
    "round_limit": "blocked",
}
PROBLEM_EVENTS = frozenset(_PROBLEMS)


def _problem_text(kind: str) -> str:
    """The title of a kind of problem, in the language of the context."""
    return i18n.t(f"analytics.problem.{kind}")


def recovery_view(tasks: list[dict], events_by_task: dict[str, list[dict]],
                  budget: dict | None = None, *,
                  limit: int | None = INCIDENT_LIMIT) -> dict:
    """Every problem the team ran into and how it ended (v2.1 spec 12).

    Read from the journal only. A problem is not hidden because it
    repeated, and a recovery that did not work is not shown as one that
    did: the outcome is the state of the task now. ``budget`` is the
    team's view against its budget: a spent budget is a problem too, the
    one the engine answers every new start with.
    """
    by_id = {t["id"]: t for t in tasks}
    incidents: list[dict] = []
    for task_id, events in events_by_task.items():
        task = by_id.get(task_id)
        if task is None:
            continue
        events = [item for item in events if not item.get("bookkeeping")]
        after: dict[int, list[dict]] = {}
        for index, item in enumerate(events):
            after.setdefault(item["seq"], []).extend(events[index + 1:index + 4])
        for item in events:
            kind = _PROBLEMS.get(item.get("type"))
            if not kind:
                continue
            # The block recovery writes and lifts in one step is marked
            # as bookkeeping by the reader's model (the timeout it belongs
            # to is the problem); any other block is a real stop.
            what_followed = after.get(item["seq"], [])
            did = []
            # What the owner cannot lose is said out loud (spec 12).
            saved = None
            if task.get("metadata", {}).get("quarantine_dir"):
                saved = i18n.t("analytics.recovery.saved.quarantine")
            elif kind == "check":
                saved = i18n.t("analytics.recovery.saved.check")
            elif kind == "blocked":
                saved = i18n.t("analytics.recovery.saved.blocked")
            elif kind == "contradiction":
                saved = i18n.t("analytics.recovery.saved.contradiction")
            if any(e["type"] == "task_released" for e in what_followed):
                did.append(i18n.t("analytics.recovery.did.released"))
            if task.get("metadata", {}).get("quarantine_dir"):
                did.append(i18n.t("analytics.recovery.did.quarantine"))
            if kind == "check":
                did.append(i18n.t("analytics.recovery.did.remarks"))
            if kind == "blocked":
                did.append(i18n.t("analytics.recovery.did.blocked"))
            if kind == "contradiction":
                did.append(i18n.t("analytics.recovery.did.contradiction"))
            # What came of it is read from what followed at once, not from
            # the state of the task now: a result that was reworked and
            # handed in again was dealt with, whatever happened later.
            later_types = [e["type"] for e in events if e["seq"] > item["seq"]]
            if kind == "check" and any(t in ("task_submitted", "verification_passed",
                                                "task_completed") for t in later_types):
                outcome = i18n.t("analytics.recovery.outcome.reworked")
                human_needed, risk = False, False
            elif kind == "executor" and "task_claimed" in later_types:
                # Who continued the work is the executor who claimed it
                # next, by name.
                claim = next(e for e in events
                             if e["seq"] > item["seq"] and e["type"] == "task_claimed")
                continued_by = claim.get("specialist") or None
                outcome = (i18n.t("analytics.recovery.outcome.continued", name=continued_by)
                           if continued_by
                           else i18n.t("analytics.recovery.outcome.restarted"))
                human_needed, risk = False, False
            else:
                status = task["status"]
                human_needed = status == "blocked"
                if status == "completed":
                    outcome, risk = i18n.t("analytics.recovery.outcome.accepted"), False
                elif human_needed:
                    outcome = i18n.t("analytics.recovery.outcome.needs_help")
                    risk = bool(task.get("restarts") or task.get("verification_failures"))
                elif status in ("in_progress", "awaiting_verification"):
                    outcome, risk = i18n.t("analytics.recovery.outcome.goes_on"), False
                else:
                    outcome, risk = i18n.t("analytics.recovery.outcome.queued"), False
            incidents.append({
                "task": task["title"], "kind": kind, "title": _problem_text(kind),
                "when": item.get("ts"), "detail": item.get("detail", ""),
                "affected": task["title"],
                "did": did or [i18n.t("analytics.recovery.did.recorded")],
                "saved": saved,
                "risk_of_loss": risk,
                "human_needed": human_needed,
                "action": (i18n.t("analytics.recovery.action.needs_help") if human_needed
                           else i18n.t("analytics.recovery.action.nothing")),
                "outcome": outcome,
            })
    if budget is not None and budget.get("state") == "limit":
        # Not in the journal: the engine refuses the start and writes
        # nothing. It is still the problem the owner has to answer.
        incidents.append({
            "task": None, "kind": "budget", "title": _problem_text("budget"),
            "when": None, "detail": i18n.t("analytics.recovery.budget.detail"),
            "affected": i18n.t("analytics.recovery.budget.affected"),
            "did": [i18n.t("analytics.recovery.did.stopped_starts"),
                    i18n.t("analytics.recovery.did.left_running")],
            "saved": i18n.t("analytics.recovery.saved.budget"),
            "risk_of_loss": False, "human_needed": True,
            "action": i18n.t("analytics.recovery.action.budget"),
            "outcome": i18n.t("analytics.recovery.outcome.needs_budget"),
        })
    # What waits for the owner comes first, the newest of it on top.
    incidents.sort(key=lambda i: (i["human_needed"], i["when"] or ""), reverse=True)
    by_kind: dict[str, int] = {}
    for incident in incidents:
        by_kind[incident["kind"]] = by_kind.get(incident["kind"], 0) + 1
    repeated: dict[str, int] = {}
    for incident in incidents:
        repeated[incident["task"]] = repeated.get(incident["task"], 0) + 1
    open_now = [i for i in incidents if i["human_needed"]]
    resolved = [i for i in incidents if not i["human_needed"]]
    if not incidents:
        story = i18n.t("analytics.recovery.story.none")
    elif open_now:
        waiting = {i["task"] for i in open_now if i["task"]}
        parts = ([i18n.t("analytics.recovery.story.waiting", n=len(waiting))]
                 if waiting else [])
        if any(i["kind"] == "budget" for i in open_now):
            parts.append(i18n.t("analytics.recovery.story.and_budget"))
        what = i18n.t("analytics.recovery.story.and").join(parts)
        story = i18n.t("analytics.recovery.story.open", total=len(incidents), what=what)
    else:
        story = (i18n.t("analytics.recovery.story.resolved", total=len(incidents))
                 if resolved else i18n.t("analytics.recovery.story.count", total=len(incidents)))
    return {
        # The counts are over every incident; the list is the newest.
        "shown": len(incidents) if limit is None else min(len(incidents), limit),
        "more": 0 if limit is None else max(0, len(incidents) - limit),
        "incidents": incidents if limit is None else incidents[:limit],
        "total": len(incidents), "by_kind": by_kind,
        "kinds": [{"kind": kind, "title": _problem_text(kind), "count": by_kind[kind]}
                  for kind in ("budget", "executor", "check", "contradiction", "blocked")
                  if kind in by_kind],
        "repeated": {task: n for task, n in repeated.items() if n > 1},
        "open": len(open_now), "resolved": len(resolved),
        "story": story,
    }


# ------------------------------------------------------------ integration (13)

def integration_view(tasks: list[dict], run: dict | None, events: list[dict], *,
                     stopped: bool = False, checked: bool = False) -> dict:
    """How the parts become the whole result (v2.1 spec 13).

    Three states are kept apart: a result accepted, the results
    integrated, the changes applied to the project. The run's status is
    the engine's own record of the last two.

    ``stopped`` says the lead stopped the team (it outlives the
    statuses that follow the stop). ``checked`` says a check command
    ran on the merged result and passed: without it nothing here says
    the result was checked, because nothing was.
    """
    live = [t for t in tasks if t["status"] != "cancelled"]
    accepted = [t for t in live if t["status"] == "completed"]
    status = (run or {}).get("status", "active")
    stopped = stopped or status == "aborted"
    # A clash between results, as the view model words it (a write
    # outside the allowed zone has the same event type and other words).
    # A clash between results, as the view model words it. The event of a
    # write outside the allowed zone has the same type and other words,
    # so the one wanted here is the one titled as a clash of results.
    clash_title = i18n.t("viewmodel.event.merge_failed.title")
    conflict = next((e for e in reversed(events)
                     if e["type"] == "workspace_conflict"
                     and str(e.get("title") or "") == clash_title), None)
    if status == "finished":
        integrated = applied = True
    elif status == "apply_pending":
        integrated, applied = True, False
    elif status == "integration_failed":
        integrated = applied = False
    else:
        integrated = applied = False
    if not live and stopped:
        # Every stage was cancelled with the stop: the plan was not empty.
        state, story = "empty", i18n.t("analytics.integration.story.stopped_empty")
    elif not live:
        state, story = "empty", i18n.t("analytics.integration.story.empty")
    elif applied:
        state = "applied"
        story = i18n.t("analytics.integration.story.stopped_applied" if stopped
                       else "analytics.integration.story.applied")
    elif integrated:
        state = "ready"
        story = i18n.t("analytics.integration.story.stopped_ready" if stopped
                       else "analytics.integration.story.ready_checked" if checked
                       else "analytics.integration.story.ready")
    elif status == "integration_failed":
        state = "conflict"
        story = i18n.t("analytics.integration.story.conflict")
    elif len(accepted) == len(live):
        state = "collecting"
        if status == "aborted":
            # Every stage that remained was accepted, the others were
            # cancelled with the stop: said so, not "all are accepted".
            story = i18n.t("analytics.integration.story.stopped",
                           accepted=len(accepted), total=len(tasks))
        else:
            story = i18n.t("analytics.integration.story.collecting_all")
    else:
        state = "collecting"
        story = i18n.t("analytics.integration.story.collecting",
                       accepted=len(accepted), total=len(live))
    # The stages a stopped team counts are every stage of its plan. A
    # share over the stages that were left reads as the whole of it
    # (seen on a live team: "1 of 1" where three of four were cancelled).
    counted = len(tasks) if stopped else len(live)
    return {
        "state": state, "story": story,
        "accepted": len(accepted), "total": counted,
        "steps": [
            {"key": "accepted", "title": i18n.t("analytics.integration.step.accepted"),
             "done": len(accepted) == len(live) and bool(live),
             "text": i18n.t("analytics.integration.step.count",
                            accepted=len(accepted), total=counted)},
            {"key": "integrated", "title": i18n.t("analytics.integration.step.integrated"),
             "done": integrated,
             "text": i18n.t("analytics.integration.step.yes" if integrated
                            else "analytics.integration.step.not_yet")},
            {"key": "applied", "title": i18n.t("analytics.integration.step.applied"),
             "done": applied,
             "text": i18n.t("analytics.integration.step.yes" if applied
                            else "analytics.integration.step.not_yet")},
        ],
        "conflict": {"title": conflict["title"], "detail": conflict.get("detail", ""),
                     "when": conflict.get("ts")} if conflict else None,
    }


# ---------------------------------------------------------------- benchmark (19)

def benchmark_compare(name: str, teams: list[dict], this_team: str) -> dict:
    """Compare teams that ran one declared set of tasks (v2.1 spec 19).

    A team declares the benchmark it runs in its config
    (``benchmark: {"name", "executors"}``). Only teams with the same
    name are comparable, and a sentence about speed or money is made
    only from teams that finished. Without two of them the answer is
    that there is nothing to compare: no estimate stands in for a
    measurement.

    Each row of ``teams`` is ``{"team", "executors", "finished",
    "duration_s", "spent_usd", "cost_complete", "accepted", "total",
    "first_time", "judged"}``.
    """
    rows = sorted((t for t in teams if t.get("executors")), key=lambda t: t["executors"])
    done = [t for t in rows if t.get("finished") and (t.get("duration_s") or 0) > 0]
    out = {"name": name, "rows": rows, "statement": None, "note": None}
    if not rows:
        out["note"] = i18n.t("analytics.benchmark.note.none")
        return out
    if len(done) < 2:
        out["note"] = i18n.t("analytics.benchmark.note.too_few")
        return out
    one = done[0]
    mine = next((t for t in done if t["team"] == this_team), done[-1])
    if mine is one:
        out["note"] = i18n.t("analytics.benchmark.note.reference")
        return out
    faster = 1 - mine["duration_s"] / one["duration_s"]
    share = round(abs(faster) * 100)
    speed = (i18n.t("analytics.benchmark.speed.same") if abs(faster) < 0.02 else
             i18n.t("analytics.benchmark.speed.faster" if faster > 0
                    else "analytics.benchmark.speed.slower", share=share))
    executors = i18n.t("analytics.benchmark.executors", n=one["executors"])
    sentence = i18n.t("analytics.benchmark.statement", mine=mine["executors"],
                      speed=speed, executors=executors)
    if mine.get("cost_complete") and one.get("cost_complete") and one.get("spent_usd"):
        change = mine["spent_usd"] / one["spent_usd"] - 1
        share = round(abs(change) * 100)
        money = (i18n.t("analytics.benchmark.money.same") if abs(change) < 0.02 else
                 i18n.t("analytics.benchmark.money.up" if change > 0
                        else "analytics.benchmark.money.down", share=share))
        sentence += i18n.t("analytics.benchmark.money_join") + money
    else:
        sentence += "; " + i18n.t("analytics.benchmark.money.unknown")
    if mine.get("judged") and one.get("judged"):
        sentence += i18n.t("analytics.benchmark.quality",
                           mine_first=mine["first_time"], mine_judged=mine["judged"],
                           one_first=one["first_time"], one_judged=one["judged"])
    out["statement"] = sentence + "."
    return out
