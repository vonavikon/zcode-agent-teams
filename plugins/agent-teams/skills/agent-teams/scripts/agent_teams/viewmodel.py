"""The user-facing model: raw engine state translated for people.

The dashboard never shows the engine's vocabulary. This module is the
single place that turns tasks, agents, events and runs into the words a
non-technical reader understands (spec v2.1, sections 1.2, 2.1, 2.2).

Two levels exist on purpose. ``simple`` carries human labels and no
identifier longer than a display name; ``advanced`` keeps the technical
fields beside every human one. Both are built from the same snapshot, so
switching the level never changes team state.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import i18n
from .observability import cost_of

# Task status as a reader should see it. Every entry carries the key of
# its words (label and hint, one family per state), a kind and an icon
# name: state is never conveyed by color alone, and a state is keyed by
# its id, never by its words, which change with the language.
TASK_STATE = {
    "pending": {"key": "pending", "kind": "idle", "icon": "circle"},
    "in_progress": {"key": "in_progress", "kind": "busy", "icon": "progress"},
    "awaiting_verification": {"key": "awaiting_verification", "kind": "attention", "icon": "search"},
    "completed": {"key": "completed", "kind": "done", "icon": "check"},
    "blocked": {"key": "blocked", "kind": "problem", "icon": "alert"},
    "cancelled": {"key": "cancelled", "kind": "idle", "icon": "minus"},
}


def _state_words(family: str, key: str) -> dict:
    """The label and the hint of a state, in the language of the context."""
    return {"label": i18n.t(f"viewmodel.{family}.{key}.label"),
            "hint": i18n.t(f"viewmodel.{family}.{key}.hint")}

# The agent's state is not the task's state: an executor whose task is on
# verification is waiting, an executor with nothing claimed is free.
AGENT_STATE = {
    "free": {"icon": "circle"}, "working": {"icon": "progress"},
    "verifying": {"icon": "search"}, "waiting": {"icon": "hourglass"},
    "recovering": {"icon": "refresh"}, "done": {"icon": "check"},
    "problem": {"icon": "alert"},
}

RUN_STATE = {
    "active": {}, "integration_running": {}, "integration_failed": {},
    "apply_pending": {}, "finished": {},
    # The lead stopped the team (engine.op_abort): nothing is in work,
    # and what was accepted is kept.
    "aborted": {},
}

def run_state_words(status: str) -> dict:
    """The words of a run's state: its label and its one line of hint."""
    return _state_words("run_state", status if status in RUN_STATE else "active")


# Event types the feed shows. The title of each is the message of its
# key below; events that carry no meaning for a reader are left out
# rather than translated into noise. The v0.2 names are listed so an old
# log reads the same as a new one. The value says where the words come
# from: the key of the message, which never changes with the language.
EVENT_TEXT = {
    "team_created": "team_created", "run_started": "run_started",
    "run_finished": "run_finished", "task_created": "task_created",
    "task_assigned": "task_assigned", "task_claimed": "task_claimed",
    "task_started": "task_started", "task_submitted": "task_submitted",
    "verification_started": "verification_started",
    # overridden ones are reworded in event_view
    "verification_passed": "verification_passed", "verify_pass": "verify_pass",
    "verification_failed": "verification_failed", "verify_fail": "verify_fail",
    "task_completed": "task_completed", "task_blocked": "task_blocked",
    "round_limit": "round_limit", "task_released": "task_released",
    "task_cancelled": "task_cancelled", "agent_started": "agent_started",
    "agent_finished": "agent_finished", "agent_failed": "agent_failed",
    "agent_timeout": "agent_timeout", "workspace_created": "workspace_created",
    # apply is reworded in event_view
    "workspace_integrated": "workspace_integrated",
    "workspace_conflict": "workspace_conflict",
    "token_usage_recorded": "token_usage_recorded", "task_tokens": "task_tokens",
    "message_sent": "message_sent", "budget_changed": "budget_changed",
    "run_paused": "run_paused", "run_resumed": "run_resumed",
    "lead_token_rotated": "lead_token_rotated", "team_completed": "team_completed",
    "team_aborted": "team_aborted",
}


def _event_title(etype: str) -> str:
    """The title of an event, in the language of the context."""
    return i18n.t(f"viewmodel.event.{EVENT_TEXT[etype]}")


# Actors that stand for a function, not for a specialist. None of these
# names reaches the reader as the raw identifier the engine stores.
_FUNCTION_ACTORS = {"lead": "lead", "recovery": "recovery", "owner": "owner"}
VERIFIER_KEY = "verifier"
_VERIFIER_EVENTS = ("verification_started", "verification_passed",
                    "verification_failed", "verify_pass", "verify_fail")
# How the feed marks an event: a kind sets the tone of its icon, so a
# state is read from the picture and the text, never from color alone.
_EVENT_MARKS = {
    "team_created": ("normal", "circle"), "run_started": ("normal", "circle"),
    "run_finished": ("done", "check"),
    "task_created": ("normal", "circle"), "task_assigned": ("normal", "circle"),
    "task_claimed": ("busy", "progress"), "task_started": ("busy", "progress"),
    "task_submitted": ("busy", "search"), "verification_started": ("busy", "search"),
    "verification_passed": ("done", "check"), "verify_pass": ("done", "check"),
    "verification_failed": ("problem", "alert"), "verify_fail": ("problem", "alert"),
    "task_completed": ("done", "check"),
    "task_blocked": ("problem", "alert"), "round_limit": ("problem", "alert"),
    "task_released": ("normal", "refresh"), "task_cancelled": ("normal", "minus"),
    "agent_started": ("busy", "progress"), "agent_finished": ("done", "check"),
    "agent_failed": ("problem", "alert"), "agent_timeout": ("problem", "alert"),
    "workspace_created": ("busy", "progress"),
    "workspace_integrated": ("done", "check"),
    "workspace_conflict": ("problem", "alert"),
    "token_usage_recorded": ("normal", "circle"), "task_tokens": ("normal", "circle"),
    "message_sent": ("normal", "circle"),
    "budget_changed": ("manual", "refresh"),
    "run_paused": ("attention", "minus"), "run_resumed": ("normal", "refresh"),
    "lead_token_rotated": ("manual", "refresh"),
    "team_completed": ("done", "check"),
    "team_aborted": ("attention", "minus"),
}
# Bookkeeping that would only repeat the line next to it: one claim writes
# three events, a usage record is accounting. The advanced level shows all.
_ADVANCED_ONLY = frozenset({"task_created", "workspace_created", "agent_started",
                            "token_usage_recorded", "task_tokens"})
# The longest remark of a checker the reader is shown in full.
REMARK_LIMIT = 500


def _event_meta(event: dict) -> dict:
    meta = event.get("metadata")
    return meta if isinstance(meta, dict) else {}


def _times(n: int | None) -> str:
    """A count with the right ending: 1 time, 2 times, 5 times."""
    if n is None:
        return i18n.t("viewmodel.times.unknown")
    return i18n.t("viewmodel.times", n=n)


def _remark(text) -> str:
    return str(text or "")[:REMARK_LIMIT]


def parse_time(value: str | None) -> datetime | None:
    """An ISO timestamp of the engine as an aware datetime.

    The engine writes UTC with a zone. A timestamp without one (an older
    row, a hand edit, a SQLite ``datetime()``) is read as UTC: that is
    the clock the engine keeps. Anything unreadable is None, never a
    crash: one bad cell must not take the whole board down.
    """
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _ago(iso: str | None, now: datetime) -> int | None:
    """Seconds since an ISO timestamp; None when the timestamp is absent."""
    then = parse_time(iso)
    if then is None:
        return None
    return max(0, int((now - then).total_seconds()))


def _task_state(task: dict, now: datetime, threshold_s: float) -> dict:
    """The task's state as a reader should see it.

    An executor silent for longer than ``threshold_s`` (the engine's own
    heartbeat limit) makes the task "not answering": it is still
    ``in_progress`` for the engine, but "in work" would be a lie to the
    reader, and the attention card already asks about it.
    """
    state = dict(TASK_STATE.get(task["status"], TASK_STATE["pending"]))
    silent_s = _silent_s(task, now)
    if silent_s is not None and silent_s > threshold_s:
        state = {"key": "silent", "kind": "problem", "icon": "alert"}
    words = _state_words("task_state", state["key"])
    return {**words, "state_key": state["key"], "kind": state["kind"], "icon": state["icon"]}


def _silent_s(task: dict, now: datetime) -> int | None:
    """How long the executor of a task has been silent.

    Heartbeat is the honest signal when it exists. Tasks that were never
    claimed have no silence at all, which is different from zero.
    """
    if task.get("status") not in ("in_progress", "awaiting_verification"):
        return None
    return _ago(task.get("heartbeat_at") or task.get("claimed_at"), now)


# Role vocabulary. The spec says roles are defined by the task and its
# context, so a known lens maps to a proper role and anything else falls
# back to the generic specialist rather than exposing a raw word. A role
# is keyed by its id; its name and its line of work are messages.
_ROLE_BY_LENS = {
    "security": "security", "docs": "docs", "documentation": "docs",
    "docs-commands": "docs", "docs-behavior": "analyst", "docs-i18n": "docs",
    "translations": "docs", "ux": "ux", "engine": "engine", "engine-api": "engine",
    "storage": "developer", "workspaces": "developer", "verification": "developer",
    "platform": "platform", "behavior": "analyst", "correctness": "developer",
    "robustness": "engineer", "performance": "performance", "coverage": "analyst",
    "synthesis": "analyst",
}
_ROLES = frozenset({"security", "docs", "ux", "engine", "developer", "platform",
                    "analyst", "engineer", "performance", "specialist", "verifier"})
# How a criterion is checked, in the reader's words. The machine checks
# (a command, a file, a security scanner) are kept apart from judgement
# of content: they do not mean the same thing (spec 10.3).
_CRITERION_HOW = ("test", "file_check", "security_check", "code_review",
                  "documentation", "manual")


def role_key(task: dict | None = None) -> str:
    """The role of a task as its key; the generic specialist when unknown."""
    lens = (task or {}).get("lens")
    return _ROLE_BY_LENS.get(str(lens).lower(), "specialist") if lens else "specialist"


def role_name(task: dict | None = None) -> str:
    """A human role derived from the task, never from a raw identifier."""
    return i18n.t(f"viewmodel.role.{role_key(task)}")


def role_does(role: str) -> str:
    """What the role is responsible for, in one line. ``role`` is its key."""
    return i18n.t(f"viewmodel.role_does.{role if role in _ROLES else 'specialist'}")


def _next_step(task: dict, by_id: dict | None, silent: bool = False) -> str:
    """What happens to a task next, from its status and its dependencies."""
    status = task["status"]
    if status == "completed":
        return i18n.t("viewmodel.next_step.completed")
    if status == "cancelled":
        return i18n.t("viewmodel.next_step.cancelled")
    if status == "blocked":
        return i18n.t("viewmodel.next_step.blocked")
    if status == "awaiting_verification":
        return i18n.t("viewmodel.next_step.check")
    if status == "in_progress":
        if silent:
            return i18n.t("viewmodel.next_step.silent")
        return i18n.t("viewmodel.next_step.works")
    waiting = []
    for dep in task.get("deps") or []:
        dep_task = (by_id or {}).get(dep)
        if dep_task is None or dep_task.get("status") not in ("completed", "cancelled"):
            waiting.append(dep_task["title"] if dep_task
                           else i18n.t("viewmodel.next_step.another_stage"))
    if waiting:
        return i18n.t("viewmodel.next_step.waits", stages=", ".join(waiting))
    return i18n.t("viewmodel.next_step.waits_executor")


def number_duplicates(names: dict[str, str]) -> dict[str, str]:
    """Tell specialists of one role apart: a name that repeats gets a number."""
    count: dict[str, int] = {}
    for name in names.values():
        count[name] = count.get(name, 0) + 1
    seen: dict[str, int] = {}
    out = {}
    for key, name in names.items():
        seen[name] = seen.get(name, 0) + 1
        out[key] = f"{name} {seen[name]}" if count[name] > 1 else name
    return out


def _actor_name(event_type, actor, roles: dict | None, meta: dict,
                task_id=None) -> str:
    """Who did it, as a role.

    An executor with tasks of different lenses wears several hats: on a
    task's own event it is named by THAT task, so the feed and the task
    card say the same name. ``roles`` is keyed by (agent id, task id)
    with a (agent id, None) entry for the specialist as a whole.
    """
    if actor in _FUNCTION_ACTORS:
        return i18n.t(f"viewmodel.actor.{actor}")
    if event_type in _VERIFIER_EVENTS or (event_type in ("task_blocked", "round_limit")
                                          and "failures" in meta):
        # The gate writes the block at the verification limit.
        return i18n.t(f"viewmodel.role.{VERIFIER_KEY}")
    if not actor:
        return ""
    named = (roles or {})
    return named.get((actor, task_id)) or named.get((actor, None)) \
        or i18n.t("viewmodel.role.specialist")


def task_view(task: dict, *, level: str = "simple", now: datetime | None = None,
              attempts: list[dict] | None = None,
              titles: dict | None = None, threshold_s: float = 900.0,
              by_id: dict | None = None) -> dict:
    """One task as the dashboard shows it.

    ``titles`` turns the ids of the tasks this one depends on into their
    titles; without it the dependency stays a raw id in ``tech`` only.

    An executor that stopped answering for longer than ``threshold_s``
    (the engine's own heartbeat limit) is shown as such. The task is
    still ``in_progress`` for the engine, but "in work" would be a lie
    to the reader, and the attention card already asks about it.
    """
    now = now or datetime.now(timezone.utc)
    meta = task.get("metadata") or {}
    deps = list(task.get("deps") or [])
    silent_s = _silent_s(task, now)
    state = _task_state(task, now, threshold_s)
    silent = state["state_key"] == "silent"
    view = {
        "id": task["id"],
        "title": task["title"],
        "state_key": state["state_key"],
        "state": state["label"],
        "state_hint": state["hint"],
        "kind": state["kind"],
        "icon": state["icon"],
        "role": role_name(task),
        "attempt": task.get("attempt", 0),
        "failed_checks": task.get("verification_failures", 0),
        "needs_attention": task["status"] == "blocked",
        # Started and not finished yet, whatever the executor's condition.
        "active": task["status"] in ("in_progress", "awaiting_verification"),
        "changed_files": list(meta.get("changed_files") or []),
        "violations": list(meta.get("workspace_violations") or []),
        "deps": [(titles or {}).get(d, "") for d in deps] if titles is not None else deps,
        "silent_s": silent_s,
        "silent": silent,
        "started_at": task.get("claimed_at"),
        "finished_at": task.get("completed_at"),
        # What is expected and how it is judged, in words (spec 4.4, 8.1).
        "description": ((task.get("spec") or {}).get("description") or ""),
        "expected": list(task.get("files_write") or []),
        "criteria": [{"text": str(c.get("description") or ""),
                      "how": i18n.t(f"viewmodel.criterion_how.{c.get('type')}"
                                    if c.get("type") in _CRITERION_HOW
                                    else "viewmodel.criterion_how.manual")}
                     for c in (task.get("acceptance") or []) if isinstance(c, dict)],
        "next_step": _next_step(task, by_id, silent),
        # The checkpoints the engine really records; no percentage is
        # invented between them (spec 4.2: no precision beyond the data).
        "checkpoints": {
            "started": bool(task.get("claimed_at") or task.get("attempt")),
            "submitted": bool(task.get("submitted_at"))
                         or task["status"] in ("awaiting_verification", "completed"),
            "accepted": task["status"] == "completed",
        },
    }
    if task["status"] == "completed" and attempts and any(a.get("manual") for a in attempts):
        # "Checked and accepted" would be a lie: a decision accepted it.
        view["state_hint"] = i18n.t("viewmodel.task_state.completed.by_decision")
    started, finished = parse_time(task.get("claimed_at")), parse_time(task.get("completed_at"))
    if started:
        view["worked_s"] = max(0, int(((finished if task["status"] == "completed"
                                        and finished else now) - started).total_seconds()))
    else:
        view["worked_s"] = None
    if attempts is not None:
        view["checks"] = [{
            "n": a.get("attempt"),
            "passed": a.get("verdict") == "pass",
            "manual": bool(a.get("manual")),  # accepted by a decision, not by a check
            "feedback": _remark(a.get("feedback")),
        } for a in attempts]
    if level == "advanced":
        view["tech"] = {
            "task_id": task["id"], "status": task["status"],
            "assignee": task.get("assignee"), "owner": task.get("owner"),
            "lens": task.get("lens"),
            "branch": task.get("branch"), "base_commit": task.get("base_commit"),
            "trusted_base_commit": task.get("trusted_base_commit"),
            "draft_checkpoint_commit": task.get("draft_checkpoint_commit"),
            "accepted_commit_sha": task.get("accepted_commit_sha"),
            "head_commit": task.get("head_commit"),
            "workspace_path": task.get("workspace_path"),
            "files_read": task.get("files_read"), "files_write": task.get("files_write"),
            "acceptance": task.get("acceptance"),
            "deps": deps, "restarts": task.get("restarts"),
            "criteria": task.get("acceptance"),
            "heartbeat_at": task.get("heartbeat_at"),
            "lease_expires_at": task.get("lease_expires_at"),
        }
    return view


def _stages_of(agent: dict, tasks: list[dict]) -> list[dict]:
    """The stages of one specialist's card: every stage the specialist
    holds or held, and those the plan gives them that nobody holds yet.

    A stage belongs to the card of the one who holds it. Seen on the
    playing demo (2026-12-10): the specialist the lead had to set free
    kept the stage on their card, read "in work" there under "ready for
    the next stage", and the one who had taken it had no card at all.
    """
    who = agent["id"]
    return [t for t in tasks if t.get("owner") == who
            or (t.get("assignee") == who and not t.get("owner"))]


def _set_free(agent: dict, tasks: list[dict], lost: bool) -> bool:
    """True for a specialist who was lost and holds no stage any more:
    the lead passed their work on, and they are not free for the next
    stage either."""
    return lost and not any(t.get("owner") == agent["id"] for t in tasks)


def _agent_state(agent: dict, tasks: list[dict], *, stale_s: int | None,
                 threshold_s: float, stopped: bool = False,
                 lost: bool = False, finished: bool = False) -> tuple[str, str]:
    """The agent's own state and one line about what it is doing.

    The engine keeps three agent statuses (idle, running,
    waiting_verification), so what the agent is doing is read from its
    tasks; the heartbeat is the only signal that it stopped responding.
    ``lost`` says the engine timed this specialist out, and ``finished``
    that the run came to its end: there is no next stage then either.
    """
    mine = [t for t in tasks if t.get("owner") == agent["id"]
            and t["status"] in ("in_progress", "awaiting_verification")]
    if stale_s is not None and stale_s > threshold_s and mine:
        return "problem", i18n.t("viewmodel.agent_doing.stopped")
    if any(t["status"] == "awaiting_verification" for t in mine):
        t = next(t for t in mine if t["status"] == "awaiting_verification")
        return "waiting", i18n.t("viewmodel.agent_doing.waits_check", title=t["title"])
    if any(t["status"] == "in_progress" for t in mine):
        t = next(t for t in mine if t["status"] == "in_progress")
        return "working", i18n.t("viewmodel.agent_doing.works", title=t["title"])
    stages = _stages_of(agent, tasks)
    blocked = [t for t in stages if t["status"] == "blocked"]
    if blocked and not mine:
        return "problem", i18n.t("viewmodel.agent_doing.stopped_stage", title=blocked[0]["title"])
    if _set_free(agent, tasks, lost):
        return "problem", i18n.t("viewmodel.agent_doing.set_free")
    # The stages that count for this specialist: every one of them in a
    # team the lead stopped, the ones that were left in any other.
    counted = stages if stopped else [t for t in stages if t["status"] != "cancelled"]
    done = [t for t in counted if t["status"] == "completed"]
    if done and len(done) == len(counted):
        return "done", i18n.t("viewmodel.agent_doing.all_done")
    if stopped:
        # Seen on a live team: after the stop every specialist read
        # "ready for the next stage", and there is none.
        return "free", i18n.t("viewmodel.agent_doing.free_stopped")
    if finished:
        # Seen on the playing demo: under "the final version is ready" a
        # specialist read "ready for the next stage".
        return "free", i18n.t("viewmodel.agent_doing.free_finished")
    return "free", i18n.t("viewmodel.agent_doing.free")


def _free_hint(stopped: bool, finished: bool) -> str:
    """The hint of a specialist who is free in a team that has no next stage."""
    return i18n.t("viewmodel.agent_state.free.hint_stopped" if stopped
                  else "viewmodel.agent_state.free.hint_finished")


def agent_view(agent: dict, tasks: list[dict], *, level: str = "simple",
               now: datetime | None = None, threshold_s: float = 900.0,
               name: str | None = None, stopped: bool = False,
               lost: bool = False, finished: bool = False) -> dict:
    """One specialist as the dashboard shows it.

    ``name`` overrides the role name (a numbered one when two
    specialists share a role). ``stopped`` says the lead stopped the
    team: its cancelled stages are then part of what the card shows,
    and nobody in it is "ready for the next stage". ``lost`` says the
    engine timed this specialist out: one who was set free and holds
    nothing is a loss of the team, not a specialist free for the next
    stage. ``finished`` says the run came to its end: nobody in it is
    "ready for the next stage" either."""
    now = now or datetime.now(timezone.utc)
    # Silence is read from the agent's open tasks, the same signal the
    # engine's recovery uses. The agent row keeps its own heartbeat
    # column, but nothing fills it when a task is merely claimed.
    open_tasks = [t for t in tasks if t.get("owner") == agent["id"]
                  and t["status"] in ("in_progress", "awaiting_verification")]
    silences = [s for s in (_silent_s(t, now) for t in open_tasks) if s is not None]
    silent = min(silences) if silences else None  # a free agent is not silent
    key, doing = _agent_state(agent, tasks, stale_s=silent, threshold_s=threshold_s,
                              stopped=stopped, lost=lost, finished=finished)
    words = _state_words("agent_state", key)
    if key == "free" and (stopped or finished):
        words["hint"] = _free_hint(stopped, finished)
    if _set_free(agent, tasks, lost):
        words["hint"] = i18n.t("viewmodel.agent_state.problem.hint_set_free")
    mine = _stages_of(agent, tasks)
    live = [t for t in mine if t["status"] != "cancelled"]
    counted = mine if stopped else live
    starts = [parse_time(t.get("claimed_at")) for t in open_tasks]
    starts = [start for start in starts if start]
    view = {
        "name": name or role_name(mine[0] if mine else None),
        "does": role_does(role_key(mine[0] if mine else None)),
        # The key of the state beside its word: the word changes with the
        # language of the reader, the key never.
        "state_key": key,
        "state": words["label"],
        "state_hint": words["hint"],
        "icon": AGENT_STATE[key]["icon"],
        "doing": doing,
        "silent_s": silent,
        "worked_s": max(0, int((now - min(starts)).total_seconds())) if starts else None,
        "completed": len([t for t in mine if t["status"] == "completed"]),
        "total": len(counted),
        "checks": None,
        "tasks": [{"id": t["id"], "title": t["title"], "role": role_name(t),
                   "state": _task_state(t, now, threshold_s)["label"],
                   "kind": _task_state(t, now, threshold_s)["kind"]}
                  for t in counted],
    }
    if level == "advanced":
        view["tech"] = {"agent_id": agent["id"], "role": agent.get("role"),
                        "status": agent.get("status"),
                        "current_task": agent.get("current_task"),
                        "heartbeat_at": agent.get("heartbeat_at"),
                        "restarts": agent.get("restarts")}
    return view


def verifier_view(tasks: list[dict], attempts: list[dict],
                 manual_tasks: set[str] | None = None, *,
                 stopped: bool = False, finished: bool = False) -> dict:
    """The checker as a specialist of the team (spec 5.1).

    The engine keeps no agent row for a checker without tasks of its
    own; what it did is in the verification attempts. A result the lead
    accepted by decision is not the checker's doing: the engine records
    it as a passed attempt, and it is left out of the count here.
    ``stopped`` says the lead stopped the team and ``finished`` that the
    run came to its end: the checker then waits for nothing.
    """
    waiting = [t for t in tasks if t["status"] == "awaiting_verification"]
    key = "verifying" if waiting else "free"
    words = _state_words("agent_state", key)
    if (stopped or finished) and key == "free":
        words["hint"] = _free_hint(stopped, finished)
    # Only the checks the checker really made: an attempt the engine
    # records behind a decision of the lead is not one, whatever its
    # verdict says.
    real = [a for a in attempts if a.get("task_id") not in (manual_tasks or set())]
    return {
        "name": i18n.t(f"viewmodel.role.{VERIFIER_KEY}"),
        "does": role_does(VERIFIER_KEY),
        "state_key": key,
        "state": words["label"], "state_hint": words["hint"],
        "icon": AGENT_STATE[key]["icon"],
        "doing": (i18n.t("viewmodel.agent_doing.checks", title=waiting[0]["title"])
                  if waiting else i18n.t("viewmodel.agent_doing.free_stopped" if stopped
                                         else "viewmodel.agent_doing.free_finished" if finished
                                         else "viewmodel.agent_doing.waits_results")),
        "silent_s": None, "worked_s": None,
        "completed": len([a for a in real if a.get("verdict") == "pass"]),
        "total": len(real), "checks": len(real), "tasks": [],
    }


def event_view(event: dict, *, level: str = "simple", titles: dict | None = None,
               roles: dict | None = None, quarantined: bool = False,
               after_override: bool = False, archive_note: bool = False) -> dict | None:
    """One feed item, or None when the event means nothing to a reader.

    ``titles`` maps a task id to its title and ``roles`` an
    (agent id, task id) pair to a role name, so no raw identifier reaches
    the simple level.
    ``quarantined`` says that the workspace of this task's previous
    attempt was archived. ``after_override`` marks the journal half of a
    manual acceptance (the engine writes two events for one decision).
    ``archive_note`` marks the other line the engine writes for one lost
    executor: after the timeout it records the archive of the workspace
    under the same event type. One loss is one line for a reader.
    """
    etype = event.get("event_type")
    if etype not in EVENT_TEXT or (level != "advanced" and etype in _ADVANCED_ONLY):
        return None
    text = _event_title(etype)
    if etype == "agent_timeout" and archive_note:
        if level != "advanced":
            return None
        return {"seq": event.get("seq"), "ts": event.get("timestamp"),
                "title": i18n.t("viewmodel.event.archive_note.title"),
                "type": etype, "kind": "normal", "icon": "refresh",
                "specialist": i18n.t("viewmodel.actor.recovery"),
                "task": (titles or {}).get(event.get("task_id")),
                "detail": i18n.t("viewmodel.event.archive_note.detail"),
                "bookkeeping": True}
    meta = _event_meta(event)
    if after_override:
        # The engine records a manual acceptance twice: the decision of
        # the lead, then the state change it caused. The second event has
        # the type and the shape of a passed check. A reader must never
        # see "check passed" for work that was accepted without one.
        if level != "advanced":
            return None
        return {"seq": event.get("seq"), "ts": event.get("timestamp"),
                "title": i18n.t("viewmodel.event.manual_accept.title"), "type": etype,
                "kind": "manual", "icon": "refresh",
                "specialist": _actor_name(etype, event.get("actor_id"), roles, meta,
                                          event.get("task_id")),
                "task": (titles or {}).get(event.get("task_id")),
                "detail": i18n.t("viewmodel.event.manual_accept.detail"),
                "tech": {"event_id": event.get("event_id"), "run_id": event.get("run_id"),
                         "hash": event.get("hash"), "task_id": event.get("task_id"),
                         "actor_id": event.get("actor_id"), "metadata": meta}}
    reason = str(meta.get("reason") or "")
    # Recovery blocks a task and releases it back to the queue in one
    # step. Nothing is waited from the reader, so the alarming half of the
    # pair is left out: the timeout and the release lines tell it all.
    transitional = etype == "task_blocked" and reason.lower().startswith("executor lost")
    if transitional and level != "advanced":
        return None
    actor = event.get("actor_id")
    task_id = event.get("task_id")
    kind, mark = _EVENT_MARKS.get(etype, ("normal", "circle"))
    item = {
        "seq": event.get("seq"), "ts": event.get("timestamp"),
        "title": text, "type": etype, "kind": kind, "icon": mark,
        "specialist": _actor_name(etype, actor, roles, meta, task_id),
        "task": (titles or {}).get(task_id),
    }
    # The engine uses one event type for two different situations. A write
    # outside the declared zone is not a clash between results.
    if etype == "workspace_conflict":
        files = meta.get("violations") or []
        if files:
            item["title"] = i18n.t("viewmodel.event.conflict_files.title")
            item["detail"] = i18n.t("viewmodel.event.conflict_files.detail",
                                    files=", ".join(str(f) for f in files[:5]))
        elif meta.get("conflicts"):
            item["title"] = i18n.t("viewmodel.event.merge_failed.title")
            item["detail"] = i18n.t("viewmodel.event.merge_failed.detail")
        else:
            item["title"] = i18n.t("viewmodel.event.merge_clash.title")
    if transitional:
        item["title"] = i18n.t("viewmodel.event.executor_lost.title")
        item["kind"], item["icon"] = "normal", "refresh"
        item["detail"] = i18n.t("viewmodel.event.executor_lost.detail")
        # A journal line that only repeats the timeout: nothing counts it.
        item["bookkeeping"] = True
    elif etype in ("task_blocked", "round_limit"):
        item["detail"] = _blocked_explanation(
            reason, failures=meta.get("failures"))[0]
        # The remark that exhausted the checks is written on this event,
        # not on a "failed" one: the reader must not have to look for it.
        if meta.get("feedback"):
            item["detail"] += i18n.t("viewmodel.event.blocked_remark",
                                     remark=_remark(meta["feedback"]))
    # The lead hands a result over for a specialist whose token was lost:
    # said so, with the reason the lead gave.
    if etype == "task_submitted" and meta.get("empty_result"):
        item["detail"] = i18n.t("viewmodel.event.empty_result.detail")
    if etype == "task_submitted" and meta.get("on_behalf_of"):
        item["detail"] = i18n.t(
            "viewmodel.event.submitted_for.detail",
            name=_actor_name(etype, meta["on_behalf_of"], roles, meta, task_id),
            reason=str(meta.get("reason") or ""))
    # The same event type can mean different things; metadata tells them
    # apart. A manual acceptance must never read as a passed check.
    if etype in ("verification_passed", "verify_pass") and meta.get("override"):
        item["title"] = i18n.t("viewmodel.event.overridden.title")
        item["detail"] = i18n.t("viewmodel.event.overridden.detail")
        item["kind"] = "manual"  # accepted, but not by a check: amber, not green
    if etype == "workspace_integrated" and meta.get("applied"):
        item["title"] = i18n.t("viewmodel.event.applied.title")
        item["detail"] = i18n.t("viewmodel.event.applied.detail")
    if etype == "agent_timeout" and quarantined:
        item["detail"] = i18n.t("viewmodel.event.quarantined.detail")
    if etype == "task_released" and actor == "lead":
        item["detail"] = i18n.t("viewmodel.event.released_by_lead.detail")
    if etype == "team_aborted" and meta.get("reason"):
        # Why the lead stopped the team, when the lead said it.
        item["detail"] = str(meta["reason"])
    if etype in ("verification_failed", "verify_fail") and meta.get("feedback"):
        item["detail"] = i18n.t("viewmodel.event.remarks.detail",
                                remark=_remark(meta["feedback"]))
    if etype == "lead_token_rotated":
        item["detail"] = i18n.t("viewmodel.event.key_rotated.detail")
    if level == "advanced":
        item["tech"] = {"event_id": event.get("event_id"), "run_id": event.get("run_id"),
                        "hash": event.get("hash"), "task_id": task_id,
                        "actor_id": actor, "metadata": meta}
    return item


def _blocked_explanation(reason: str, *, failures: int | None = None,
                         restarts: int | None = None) -> tuple[str, str, str, str]:
    """Why a task is blocked, in the reader's words.

    Returns (title, what happened, what the system tried, what to do).
    The reason is written by the engine and matched on its fixed part;
    the counts come from the task, not from the sentence, so the text
    stays true when the lead changes the limits. The fallback is honest
    about not knowing the exact cause.
    """
    text = (reason or "").lower()
    if "restart limit" in text or "timed out" in text:
        # The counter stops at the limit; the block comes on the timeout
        # after it.
        times = _times(restarts + 1 if restarts is not None else None)
        return (i18n.t("viewmodel.blocked.restart.title", times=times),
                i18n.t("viewmodel.blocked.restart.what", times=times),
                i18n.t("viewmodel.blocked.restart.tried"),
                i18n.t("viewmodel.blocked.restart.action"))
    if "verification" in text:
        times = _times(failures)
        what = (i18n.t("viewmodel.blocked.verification.what_once") if failures == 1
                else i18n.t("viewmodel.blocked.verification.what", times=times))
        return (i18n.t("viewmodel.blocked.verification.title", times=times), what,
                i18n.t("viewmodel.blocked.verification.tried"),
                i18n.t("viewmodel.blocked.verification.action"))
    if "conflict" in text or "dependency" in text:
        return (i18n.t("viewmodel.blocked.conflict.title"),
                i18n.t("viewmodel.blocked.conflict.what"),
                i18n.t("viewmodel.blocked.conflict.tried"),
                i18n.t("viewmodel.blocked.conflict.action"))
    return (i18n.t("viewmodel.blocked.unknown.title"),
            i18n.t("viewmodel.blocked.unknown.what"),
            i18n.t("viewmodel.blocked.unknown.tried"),
            i18n.t("viewmodel.blocked.unknown.action"))


def attention_items(tasks: list[dict], run: dict | None, *,
                    now: datetime | None = None, threshold_s: float = 900.0,
                    remarks: dict | None = None,
                    budget: dict | None = None, stopped: bool = False) -> list[dict]:
    """Everything that genuinely waits for a human decision.

    Each item answers the five questions of spec 4.5: what happened, why
    it matters, what the system tried, what the user has to do, and what
    happens if nothing is done. ``remarks`` maps a task id to the last
    remark of its checker. ``stopped`` says the lead stopped the team:
    what waits to be applied is then a part of its plan.
    """
    now = now or datetime.now(timezone.utc)
    items: list[dict] = []
    for t in tasks:
        if t["status"] != "blocked":
            continue
        _, what, tried, action = _blocked_explanation(
            t.get("blocked_reason") or "",
            failures=t.get("verification_failures"), restarts=t.get("restarts"))
        items.append({
            "kind": "blocked", "task": t["id"], "title": t["title"],
            "icon": "alert",
            "what": what,
            "why": i18n.t("viewmodel.attention.blocked.why"),
            "tried": tried,
            "action": action,
            "remarks": _remark((remarks or {}).get(t["id"])),
            "if_nothing": i18n.t("viewmodel.attention.blocked.if_nothing"),
            "since": t.get("blocked_at"),
        })
    if run and run.get("status") == "integration_failed":
        items.append({
            "kind": "integration", "task": None, "icon": "alert",
            "title": i18n.t("viewmodel.attention.integration.title"),
            "what": i18n.t("viewmodel.attention.integration.what"),
            "why": i18n.t("viewmodel.attention.integration.why"),
            "tried": i18n.t("viewmodel.attention.integration.tried"),
            "action": i18n.t("viewmodel.attention.integration.action"),
            "remarks": "",
            "if_nothing": i18n.t("viewmodel.attention.integration.if_nothing"),
            "since": run.get("finished_at"),
        })
    if stopped and run and run.get("status") == "aborted" and any(
            t["status"] == "completed" for t in tasks):
        # Seen on a live team: the card said nothing waited for the
        # owner while accepted results waited to be merged.
        items.append({
            "kind": "stopped", "task": None, "icon": "check",
            "title": i18n.t("viewmodel.attention.stopped.title"),
            "what": i18n.t("viewmodel.attention.stopped.what"),
            "why": i18n.t("viewmodel.attention.stopped.why"),
            "tried": i18n.t("viewmodel.attention.stopped.tried"),
            "action": i18n.t("viewmodel.attention.stopped.action"),
            "remarks": "",
            "if_nothing": i18n.t("viewmodel.attention.stopped.if_nothing"),
            "since": run.get("finished_at"),
        })
    if run and run.get("status") == "apply_pending":
        items.append({
            "kind": "apply", "task": None, "icon": "check",
            "title": i18n.t("viewmodel.attention.apply.title"),
            "what": i18n.t("viewmodel.attention.apply.what_stopped" if stopped
                           else "viewmodel.attention.apply.what"),
            "why": i18n.t("viewmodel.attention.apply.why"),
            "tried": i18n.t("viewmodel.attention.apply.tried"),
            "action": i18n.t("viewmodel.attention.apply.action"),
            "remarks": "",
            "if_nothing": i18n.t("viewmodel.attention.apply.if_nothing"),
            "since": run.get("finished_at"),
        })
    if budget and budget.get("state") == "limit":
        money = budget.get("spent_text", i18n.t("viewmodel.money.undefined"))
        items.append({
            "kind": "budget", "task": None,
            "title": i18n.t("viewmodel.attention.budget.title"),
            "icon": "alert",
            "what": i18n.t("viewmodel.attention.budget.what", money=money),
            "why": i18n.t("viewmodel.attention.budget.why"),
            "tried": i18n.t("viewmodel.attention.budget.tried"),
            "action": i18n.t("viewmodel.attention.budget.action"),
            "remarks": "",
            "if_nothing": i18n.t("viewmodel.attention.budget.if_nothing"),
            "since": None,
        })
    for t in tasks:
        silent = _silent_s(t, now)
        if t["status"] == "in_progress" and silent is not None and silent > threshold_s:
            items.append({
                "kind": "silent", "task": t["id"], "title": t["title"],
                "icon": "hourglass",
                "what": i18n.t("viewmodel.attention.silent.what"),
                "why": i18n.t("viewmodel.attention.silent.why"),
                "tried": i18n.t("viewmodel.attention.silent.tried"),
                "action": i18n.t("viewmodel.attention.silent.action"),
                "remarks": "",
                "if_nothing": i18n.t("viewmodel.attention.silent.if_nothing"),
                "since": t.get("heartbeat_at"),
            })
    return items


def progress(tasks: list[dict], *, stopped: bool = False) -> dict:
    """Overall progress in whole tasks.

    Progress is counted over tasks, not over internal operations, so the
    number reflects the volume of user-visible work. Tasks carry equal
    weight: the engine has no size estimate, and a fake one would make
    the percentage look more precise than the data.

    A stage the owner cancelled one by one is not in the way of the
    rest and is left out of the count. A team the lead stopped is
    another story (``stopped``): every stage is counted, because "all
    done, the result is ready" would be a lie about the stages that
    were cancelled with the stop. ``stopped`` is a fact of the run, not
    of its status: it holds after the accepted results are merged and
    applied too (seen on a live team: the run then said "all done" over
    the one stage that was left).
    """
    live = [t for t in tasks if t["status"] != "cancelled"]
    cancelled = len(tasks) - len(live)
    done = len([t for t in live if t["status"] == "completed"])
    active = len([t for t in live if t["status"] in ("in_progress", "awaiting_verification")])
    blocked = len([t for t in live if t["status"] == "blocked"])
    total = len(tasks) if stopped else len(live)
    return {"done": done, "active": active, "needs_attention": blocked,
            "cancelled": cancelled if stopped else 0, "stopped": stopped,
            "total": total, "percent": round(100 * done / total) if total else 0}


def cost_view(usage: list[dict], *, task_of: dict | None = None,
              role_of: dict | None = None) -> dict:
    """Spend in plain terms. An unknown cost is reported as unknown, never
    as zero money (spec 11.2).

    A cost stored with the record is the price of the moment the work
    was done; a record without one is estimated here. ``task_of`` and
    ``role_of`` name a usage record's task and specialist; with them the
    spend is also broken down by task and by role.
    """
    tokens = sum(u.get("total_tokens") or 0 for u in usage)
    known = 0.0
    unknown = 0
    by_task: dict[str, float] = {}
    by_role: dict[str, float] = {}
    # Every sum carries its own reliability: how many of its records had
    # no price (spec 11.1), so a sum is never read as the whole truth.
    unknown_task: dict[str, int] = {}
    unknown_role: dict[str, int] = {}
    for u in usage:
        cost, _quality = cost_of(u)
        task = (task_of or {}).get(u.get("task_id"))
        role = (role_of or {}).get(u.get("agent_id"))
        if cost is None:
            unknown += 1
            if task:
                unknown_task[task] = unknown_task.get(task, 0) + 1
            if role:
                unknown_role[role] = unknown_role.get(role, 0) + 1
            continue
        known += cost
        if task:
            by_task[task] = by_task.get(task, 0.0) + cost
        if role:
            by_role[role] = by_role.get(role, 0.0) + cost
    out = {"tokens": tokens, "usd": round(known, 6), "unknown_records": unknown,
           "complete": unknown == 0, "quality": "estimated" if known else "unknown"}
    if task_of is not None or role_of is not None:
        out["by_task"] = {k: round(v, 6) for k, v in sorted(by_task.items())}
        out["by_role"] = {k: round(v, 6) for k, v in sorted(by_role.items())}
        out["unknown_by_task"] = unknown_task
        out["unknown_by_role"] = unknown_role
    return out


# ------------------------------------------------------ what the owner can do (17)

def actions_view(tasks: list[dict], *, run: dict | None = None, paused: bool = False,
                 budget_state: str = "none") -> list[dict]:
    """What the owner can do from the board right now (v2.1 spec 17).

    Read from the state only: an action is offered when the engine would
    accept it (the same edges the state machine allows). ``confirm`` is
    the sentence the owner agrees to first; empty when there is nothing
    to regret. ``ask`` names a number the owner has to give. The engine
    decides again when the action is done: this list is an offer, not a
    promise.
    """
    actions: list[dict] = []
    status = (run or {}).get("status", "active")
    if status == "active":
        actions.append({"key": "resume" if paused else "pause", "task": None,
                        "label": i18n.t("viewmodel.action.resume.label" if paused
                                        else "viewmodel.action.pause.label"),
                        "confirm": "" if paused
                        else i18n.t("viewmodel.action.pause.confirm")})
        # The whole team in one decision, next to the pause it is kin to:
        # offered while there is a stage to stop.
        if any(t["status"] not in ("completed", "cancelled") for t in tasks):
            actions.append({"key": "abort", "task": None,
                            "label": i18n.t("viewmodel.action.abort.label"),
                            "confirm": i18n.t("viewmodel.action.abort.confirm")})
    for t in tasks:
        title, state = t["title"], t["status"]
        if state == "blocked":
            actions.append({"key": "retry", "task": t["id"], "confirm": "",
                            "label": i18n.t("viewmodel.action.retry.label", title=title)})
        if state in ("pending", "in_progress", "awaiting_verification") and status == "active":
            actions.append({"key": "cancel", "task": t["id"],
                            "label": i18n.t("viewmodel.action.cancel.label", title=title),
                            "confirm": (i18n.t("viewmodel.action.cancel.confirm_in_work")
                                        if state != "pending"
                                        else i18n.t("viewmodel.action.cancel.confirm"))})
        if state == "awaiting_verification":
            actions.append({"key": "request_check", "task": t["id"], "confirm": "",
                            "label": i18n.t("viewmodel.action.request_check.label", title=title)})
    live = [t for t in tasks if t["status"] != "cancelled"]
    accepted = [t for t in live if t["status"] == "completed"]
    if status == "active" and live and len(accepted) == len(live):
        actions.append({"key": "integrate", "task": None,
                        "label": i18n.t("viewmodel.action.integrate.label"),
                        "confirm": i18n.t("viewmodel.action.integrate.confirm")})
    elif status == "integration_failed":
        actions.append({"key": "integrate", "task": None,
                        "label": i18n.t("viewmodel.action.integrate_again.label"),
                        "confirm": i18n.t("viewmodel.action.integrate_again.confirm")})
    elif status == "aborted" and accepted:
        # A stopped team keeps what passed the check: it can be merged.
        actions.append({"key": "integrate", "task": None,
                        "label": i18n.t("viewmodel.action.integrate.label"),
                        "confirm": i18n.t("viewmodel.action.integrate_stopped.confirm")})
    if status == "apply_pending":
        actions.append({"key": "apply", "task": None,
                        "label": i18n.t("viewmodel.action.apply.label"),
                        "confirm": i18n.t("viewmodel.action.apply.confirm")})
    if budget_state == "limit":
        actions.append({"key": "budget", "task": None,
                        "label": i18n.t("viewmodel.action.budget.label"),
                        "ask": i18n.t("viewmodel.action.budget.ask"), "confirm": ""})
    return actions

