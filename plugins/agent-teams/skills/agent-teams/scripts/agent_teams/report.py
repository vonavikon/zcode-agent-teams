"""HTML report of the team's work for a manager (v2.1 spec, section 18).

One self-contained file: a ``<style>`` element in the head, no network,
no script, openable long after the engine has finished. Twelve sections
in the order of the specification, each an element with a stable id. The
technical details live in one ``<details>`` element that is closed by
default, and nothing technical (an identifier, a commit, a branch, a
path of the team's directory) stands before it.

Everything is read from the read-only snapshot the board is built from
(``dashboard_data.snapshot``, advanced level), so the report says what
the board says: the same words, the same states, the same numbers. A
figure is never counted here that ``analytics`` already counts, and none
is invented. Three rules of the board run through every section: a
machine check, the judgement of the checker and a decision of the lead
are different things and are never summed; a cost that is not known is
said in words, never zero; a result the lead accepted by decision is
never shown as a passed check.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

from . import dashboard_data, i18n
from .i18n import duration as _dur
from .i18n import when as _moment_words
_money = i18n.money
from .errors import NotFoundError
from .storage import Store
from .viewmodel import parse_time

# The twelve sections of the specification (18), in their order: the id
# of the element and the key of its heading. The last one is the
# collapsible block of technical details.
SECTIONS = (
    ("sec-goal", "goal"), ("sec-result", "result"), ("sec-done", "done"),
    ("sec-not-done", "not_done"), ("sec-problems", "problems"),
    ("sec-how-solved", "how_solved"), ("sec-quality", "quality"),
    ("sec-cost", "cost"), ("sec-time", "time"), ("sec-team", "team"),
    ("sec-history", "history"), ("sec-tech", "tech"),
)


def _heading(key: str) -> str:
    """The words of a section's heading, in the language of the report."""
    return i18n.t(f"report.section.sec_{key}")

# The feed of the snapshot is a window of the newest events (200 by
# default: enough for a board that polls). A report is written once and
# has to carry the whole journal, so the window is asked as wide as a
# journal can be and the limits of a polling page are lifted
# (``whole=True``: every incident, every mark, every raw record). One
# call that also asks for ``task_events`` gives one consistent snapshot:
# the history of every stage is read together with everything else.
_WHOLE_JOURNAL = 1_000_000

# A tone is always a class of this page, never data: a state is read
# from its words, the colour only repeats them.
_KINDS = frozenset({"idle", "busy", "attention", "done", "problem"})
_AGENT_TONE = {"working": "busy", "verifying": "busy", "waiting": "attention",
               "recovering": "attention", "problem": "problem", "done": "done",
               "free": "idle"}
_SPAN_TONE = {"work": "work", "check": "check", "fix": "fix", "wait": "wait",
              "recovery": "recovery", "done": "done", "stopped": "stopped"}
# The three checkpoints the engine records, by their keys; their words
# are messages.
_CHECKPOINTS = ("started", "submitted", "accepted")


def _esc(value) -> str:
    """Every value that comes from the data passes through here."""
    return html.escape(str(value if value is not None else ""))


def _n(value) -> str:
    """A count from the data as text. A value that is not a whole number
    never reaches the page as markup: it stops the render instead."""
    return str(int(value))


def _list(value) -> list:
    return list(value) if isinstance(value, (list, tuple)) else []


def _grouped(value) -> str:
    """A large number with a space every three digits, as on the board."""
    return f"{int(value):,}".replace(",", " ")





def _local(value, tz=None) -> datetime | None:
    """An ISO timestamp of the engine in the zone of the one who reads
    (the local zone of the machine that writes the report), or None."""
    parsed = parse_time(value)
    return None if parsed is None else parsed.astimezone(tz)


def _fmt(value, pattern: str, tz=None) -> str:
    moment = _local(value, tz)
    return "" if moment is None else moment.strftime(pattern)


def _when(value, tz=None, seconds: bool = False) -> str:
    """25.11.2026 21:29 in Russian, Nov 25, 2026 21:29 in English, or an
    honest sentence when nothing was recorded. With ``seconds`` the
    journal keeps its full precision."""
    moment = _local(value, tz)
    return (_moment_words(moment, seconds=seconds) if moment is not None
            else i18n.t("report.history.when_not_recorded"))


def _zone(value, tz=None) -> str:
    """The zone every time of the report is shown in (UTC+03:00, UTC)."""
    moment = _local(value, tz)
    if moment is None:
        return ""
    offset = moment.strftime("%z")
    if offset in ("", "+0000", "-0000"):
        return "UTC"
    return f"UTC{offset[:3]}:{offset[3:]}"


def _seconds(start, end) -> float | None:
    """From one recorded moment to the next; None when either is unreadable."""
    began, finished = _local(start), _local(end)
    if began is None or finished is None:
        return None
    return max(0.0, (finished - began).total_seconds())



def _reliability(unknown: int) -> str:
    """How far a sum can be trusted, said under every total."""
    return (i18n.t("report.money.reliability.none") if not unknown
            else i18n.t("report.money.reliability", n=unknown))


def _money_rows(sums: dict, unknown: dict) -> list[tuple[str, str, str]]:
    """The lines of one list of sums (by stage, by specialist), the way
    the board makes them: a sum some of whose records have no price keeps
    its known part and says so; one with no priced record at all is "not
    defined", never a zero."""
    sums, unknown = sums or {}, unknown or {}
    rows = []
    for name in list(sums) + [n for n in unknown if n not in sums]:
        value = float(sums.get(name) or 0)
        missing = int(unknown.get(name) or 0)
        note = i18n.t("report.money.note", n=missing) if missing else ""
        rows.append((name, _esc(_money(value)) if value
                     else i18n.t("report.money.undefined"), note))
    return rows


def _money_list(sums: dict, unknown: dict) -> str:
    rows = _money_rows(sums, unknown)
    if not rows:
        return f'<p class="muted">{i18n.t("report.money.none_yet")}</p>'
    return '<ul class="sums">' + "".join(
        f'<li><span class="name">{_esc(name)}</span><span class="value">{text}</span>'
        + (f'<span class="note">{_esc(note)}</span>' if note else "") + "</li>"
        for name, text, note in rows) + "</ul>"


def _badge(state, tone) -> str:
    """A state as a badge. Its tone is a fixed class, never data."""
    css = tone if tone in _KINDS else "idle"
    return f'<span class="state {css}">{_esc(state)}</span>'


def _code(value) -> str:
    return f"<code>{_esc(value)}</code>" if value not in (None, "") else "-"


def _codes(values, empty: str) -> str:
    return ", ".join(_code(value) for value in _list(values)) or empty


def _dl(rows) -> str:
    """A list of facts. ``rows`` are (term, value) pairs; a value is
    markup the caller built from escaped data, an empty one is left out."""
    return ('<dl class="facts">'
            + "".join(f"<dt>{_esc(term)}</dt><dd>{value}</dd>" for term, value in rows if value)
            + "</dl>")


def _table(head: tuple, rows: list, css: str = "") -> str:
    """A table whose cells the caller already escaped."""
    kind = f' class="{css}"' if css else ""
    out = (f"<table{kind}><thead><tr>"
           + "".join(f"<th>{_esc(name)}</th>" for name in head)
           + "</tr></thead><tbody>")
    for row in rows:
        out += "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
    return out + "</tbody></table>"


def _stats(rows) -> str:
    """A table of figures: (label, value, what it counts)."""
    return '<table class="stats">' + "".join(
        f'<tr><th scope="row">{_esc(label)}'
        + (f'<small>{_esc(note)}</small>' if note else "")
        + f"</th><td>{value}</td></tr>"
        for label, value, note in rows) + "</table>"


# ------------------------------------------------------- what a stage says


def _checks(task: dict) -> str:
    """The checks of one stage in the order their answers came back, in
    the words of the board. A check that stands behind a decision of the
    lead is marked so by the snapshot and is named a decision here."""
    checks = _list(task.get("checks"))
    if not checks:
        return f'<p class="muted">{i18n.t("report.check.none")}</p>'
    lines = []
    for check in checks:
        if check.get("passed"):
            verdict, tone = ((i18n.t("report.check.manual"), "manual") if check.get("manual")
                             else (i18n.t("report.check.passed"), "done"))
        else:
            verdict, tone = i18n.t("report.check.failed"), "problem"
        remark = _esc(check.get("feedback"))
        lines.append(f'<li class="{tone}">{verdict}' + (f": {remark}" if remark else "")
                     + "</li>")
    return '<ol class="checks">' + "".join(lines) + "</ol>"


def _result(task: dict) -> str:
    """What a stage produced, as the board words it: the accepted version
    once the stage is accepted, otherwise the last handed-over version."""
    result = task.get("result") or {}
    if not result.get("handed_over"):
        return i18n.t("report.result.none")
    ready = bool(result.get("ready"))
    text = (i18n.t("report.result.accepted") if ready
            else i18n.t("report.result.intermediate"))
    times = int(result.get("handed_over_count") or 0)
    if times > 1:
        text += i18n.t("report.result.times", n=times)
    files = _codes(result.get("files"), "")
    if not files:
        return text + i18n.t("report.result.empty")
    return text + i18n.t("report.result.files", files=files)


def _title_line(task: dict) -> str:
    """The name of a stage with its state, as every list of stages opens."""
    hint = _esc(task.get("state_hint"))
    badge = _badge(task.get("state"), task.get("kind"))
    return (f'<p class="tt"><b>{_esc(task.get("title"))}</b> '
            f"{badge}"
            + (f' <span class="muted small">{hint}</span>' if hint else "") + "</p>")


def _done_so_far(task: dict) -> str:
    points = task.get("checkpoints") or {}
    reached = [i18n.t(f"report.checkpoint.{key}") for key in _CHECKPOINTS
               if points.get(key)]
    return ", ".join(reached) if reached else i18n.t("report.checkpoint.none")


def _open_stage(task: dict, attention: dict) -> list:
    """The facts of a stage that is not accepted: its next step, and what
    waits for the owner when something does."""
    rows = [("report.stage.executor", _esc(task.get("role"))),
            ("report.stage.next", _esc(task.get("next_step"))),
            ("report.stage.expected",
             _codes(task.get("expected"), i18n.t("report.stage.expected_none"))),
            ("report.stage.done_so_far", _esc(_done_so_far(task)))]
    if (task.get("result") or {}).get("handed_over"):
        rows.append(("report.stage.result", _result(task)))
    if _list(task.get("checks")):
        rows.append(("report.stage.check", _checks(task)))
    item = attention.get(task.get("id"))
    if item:
        # What waits for the owner, in the words of the attention card.
        for term, key in (("report.attention.remarks", "remarks"),
                          ("report.attention.what", "what"),
                          ("report.attention.why", "why"),
                          ("report.attention.tried", "tried"),
                          ("report.attention.action", "action"),
                          ("report.attention.if_nothing", "if_nothing")):
            if item.get(key):
                rows.append((term, _esc(item[key])))
    return [(i18n.t(term), value) for term, value in rows]


# ------------------------------------------------------------ the sections


def _sec_goal(snap: dict) -> str:
    project = snap.get("project") or {}
    goal = str(project.get("goal") or "").strip()
    body = f'<p class="lead"><b>{_esc(project.get("name"))}</b></p>'
    return body + (f"<p>{_esc(i18n.t('report.goal.with', goal=goal))}</p>" if goal
                   else f"<p>{_esc(i18n.t('report.goal.without'))}</p>")


def _sec_result(snap: dict) -> str:
    integration, progress = snap.get("integration") or {}, snap.get("progress") or {}
    steps = "".join(
        f'<li class="{"on" if step.get("done") else ""}"><b>{_esc(step.get("title"))}</b>'
        f"<span>{_esc(step.get('text'))}</span></li>"
        for step in _list(integration.get("steps")))
    conflict = integration.get("conflict")
    trouble = (f'<p class="bad-text"><b>{_esc(i18n.t("report.result.trouble"))}:</b> '
               f"{_esc(conflict.get('title'))}. {_esc(conflict.get('detail'))}</p>"
               if conflict else "")
    if progress.get("total"):
        count = "<p>" + _esc(i18n.t(
            "report.result.count", total=_n(progress["total"]), done=_n(progress["done"]),
            active=_n(progress["active"]), attention=_n(progress["needs_attention"]))) + "</p>"
    else:
        count = f"<p>{_esc(i18n.t('report.result.no_plan'))}</p>"
    produced = []
    for task in _list(snap.get("tasks")):
        result = task.get("result") or {}
        if result.get("ready"):
            files = _codes(result.get("files"), "")
            produced.append(f"<li><b>{_esc(task.get('title'))}</b>: "
                            + (files if files else i18n.t("report.result.no_files"))
                            + "</li>")
    made = ('<ul class="plain">' + "".join(produced) + "</ul>" if produced
            else f'<p class="muted">{i18n.t("report.result.none_accepted")}</p>')
    # A team the lead stopped says so here, first: the counts below are
    # counts of its whole plan, and a reader must know why they are
    # what they are (seen on a live team: "1 of 1 stages", no word of
    # the three that were cancelled with the stop).
    stopped = ("<p>" + _esc(i18n.t(
        "report.result.stopped", done=_n(progress.get("done", 0)),
        total=_n(progress.get("total", 0)),
        cancelled=_n(progress.get("cancelled", 0)))) + "</p>") \
        if progress.get("stopped") else ""
    return (f'<p class="story">{_esc(integration.get("story"))}</p>'
            + stopped
            + (f'<ol class="steps">{steps}</ol>' if steps else "")
            + trouble + count
            + f"<h3>{i18n.t('report.result.made_by')}</h3>" + made)


def _sec_done(snap: dict) -> str:
    progress = snap.get("progress") or {}
    if not progress.get("total"):
        return f"<p>{_esc(i18n.t('report.result.no_plan'))}</p>"
    accepted = [t for t in _list(snap.get("tasks"))
                if (t.get("checkpoints") or {}).get("accepted")]
    if not accepted:
        return f"<p>{_esc(i18n.t('report.done.none'))}</p>"
    stages = []
    for task in accepted:
        rows = [(i18n.t("report.stage.executor"), _esc(task.get("role")))]
        if task.get("description"):
            rows.append((i18n.t("report.stage.description"), _esc(task["description"])))
        rows += [(i18n.t("report.stage.expected"),
                  _codes(task.get("expected"), i18n.t("report.stage.expected_none"))),
                 (i18n.t("report.stage.received"), _result(task)),
                 (i18n.t("report.stage.check"), _checks(task))]
        if task.get("worked_s") is not None:
            rows.append((i18n.t("report.stage.duration"), _esc(_dur(task["worked_s"]))))
        stages.append(f"<li>{_title_line(task)}{_dl(rows)}</li>")
    intro = _esc(i18n.t("report.done.count", done=_n(progress["done"]),
                        total=_n(progress["total"])))
    return f"<p>{intro}</p>" + '<ol class="stages">' + "".join(stages) + "</ol>"


def _sec_not_done(snap: dict) -> str:
    tasks = _list(snap.get("tasks"))
    if not tasks:
        return f"<p>{_esc(i18n.t('report.result.no_plan'))}</p>"
    # What waits for the owner, by stage: the attention card of the board.
    attention = {item.get("task"): item for item in _list(snap.get("attention"))}
    # A cancelled stage is one of them: it was in the plan and was not done.
    open_ = [t for t in tasks if not (t.get("checkpoints") or {}).get("accepted")]
    if not open_:
        return f"<p>{_esc(i18n.t('report.not_done.all'))}</p>"
    stages = [f"<li>{_title_line(task)}{_dl(_open_stage(task, attention))}</li>"
              for task in open_]
    return (f"<p>{_esc(i18n.t('report.not_done.count', n=len(open_)))}</p>"
            + '<ol class="stages">' + "".join(stages) + "</ol>")


def _incidents(snap: dict) -> list[dict]:
    """The problems of the team as the recovery centre reads them, newest
    first (the order of the report); one without a time stands last."""
    return sorted(_list((snap.get("recovery") or {}).get("incidents")),
                  key=lambda item: str(item.get("when") or ""), reverse=True)


def _problem_head(number: int, incident: dict) -> str:
    """One problem named: what, on which stage, when, and whether it waits."""
    stage = incident.get("task")
    where = _esc(i18n.t("report.problem.stage", stage=stage)) if stage \
        else _esc(incident.get("affected"))
    head = f"<b>{number}. {_esc(incident.get('title'))}</b>, {where}"
    when = _when(incident.get("when"))
    if when:
        head += ", " + _esc(when)
    if incident.get("human_needed"):
        head += f", <b>{i18n.t('report.problem.waits')}</b>"
    return head


def _sec_problems(snap: dict) -> str:
    recovery = snap.get("recovery") or {}
    incidents = _incidents(snap)
    if not incidents:
        return f'<p class="story">{_esc(recovery.get("story"))}</p>'
    kinds = ", ".join(f"<b>{_esc(kind.get('title'))}</b> ({_n(kind.get('count'))})"
                      for kind in _list(recovery.get("kinds")))
    repeated = ", ".join(f"{_esc(task)} ({i18n.t('report.problems.repeated_times', n=count)})"
                         for task, count in (recovery.get("repeated") or {}).items())
    lines = []
    for number, incident in enumerate(incidents, 1):
        css = "open" if incident.get("human_needed") else ""
        lines.append(f'<li class="{css}"><p class="tt">{_problem_head(number, incident)}</p>'
                     + (f"<p>{_esc(incident.get('detail'))}</p>"
                        if incident.get("detail") else "") + "</li>")
    return (f'<p class="story">{_esc(recovery.get("story"))}</p>'
            + (f'<p class="small">{_esc(i18n.t("report.problems.by_kind", kinds=kinds))}.</p>'
               if kinds else "")
            + (f'<p class="small muted">'
               f'{_esc(i18n.t("report.problems.repeated", repeated=repeated))}.</p>'
               if repeated else "")
            + '<ol class="incidents">' + "".join(lines) + "</ol>")


def _sec_how_solved(snap: dict) -> str:
    incidents = _incidents(snap)
    if not incidents:
        return f"<p>{_esc(i18n.t('report.how_solved.none'))}</p>"
    lines = []
    for number, incident in enumerate(incidents, 1):
        waiting = bool(incident.get("human_needed"))
        action = _esc(incident.get("action"))
        outcome = _esc(incident.get("outcome")) + (
            i18n.t("report.how_solved.risk") if incident.get("risk_of_loss") else ".")
        rows = [(i18n.t("report.attention.tried"),
                 i18n.t("report.how_solved.system_did",
                        did=_esc(", ".join(_list(incident.get("did"))))) + ".")]
        if incident.get("saved"):
            rows.append((i18n.t("report.how_solved.saved"), _esc(incident["saved"]) + "."))
        rows.append((i18n.t("report.how_solved.outcome"), outcome))
        if waiting:
            rows.append((i18n.t("report.attention.action"), f"<b>{action}</b>"))
        elif incident.get("action"):
            rows.append((i18n.t("report.attention.action"), action))
        css = "open" if waiting else ""
        lines.append(f'<li class="{css}"><p class="tt">{_problem_head(number, incident)}</p>'
                     f"{_dl(rows)}</li>")
    return '<ol class="incidents">' + "".join(lines) + "</ol>"


def _sec_quality(snap: dict) -> str:
    quality = snap.get("quality") or {}
    machine, split = quality.get("machine") or {}, quality.get("split") or {}
    first = int(quality.get("first_time") or 0)
    rows = [
        (i18n.t("report.quality.handed_over"), _n(quality["handed_over"]),
         i18n.t("report.quality.handed_over_note")),
        (i18n.t("report.quality.first_time"), _n(first),
         i18n.t("report.quality.first_time_note")),
        (i18n.t("report.quality.reworked"), _n(quality["reworked"]),
         i18n.t("report.quality.reworked_note")),
        (i18n.t("report.quality.by_decision"), _n(quality["accepted_by_decision"]),
         i18n.t("report.quality.by_decision_note")),
        (i18n.t("report.quality.awaiting"), _n(split.get("awaiting") or 0),
         i18n.t("report.quality.awaiting_note")),
    ]
    out = [f'<p class="story">{_esc(quality.get("story"))}</p>', _stats(rows)]
    if machine.get("run"):
        out.append(f"<h3>{i18n.t('report.quality.machine')}</h3>" + _stats([
            (i18n.t("report.quality.check_machine"), _n(machine["run"]),
             i18n.t("report.quality.machine_note")),
            (i18n.t("report.quality.checks_passed"), _n(machine["passed"]), ""),
            (i18n.t("report.quality.machine_failed"), _n(machine["failed"]), "")]))
    else:
        out.append(f"<h3>{i18n.t('report.quality.machine')}</h3>"
                   f'<p class="muted">{i18n.t("report.quality.machine_none")}</p>')
    if quality.get("checks"):
        out.append(f"<h3>{i18n.t('report.quality.judged')}</h3>" + _stats([
            (i18n.t("report.quality.check_machine"), _n(quality["checks"]),
             i18n.t("report.quality.judged_note")),
            (i18n.t("report.quality.checks_passed"), _n(quality["passed"]), ""),
            (i18n.t("report.quality.checks_failed"), _n(quality["failed"]), "")]))
    else:
        out.append(f"<h3>{i18n.t('report.quality.judged')}</h3>"
                   f'<p class="muted">{i18n.t("report.quality.judged_none")}</p>')
    # Every check in the order the answers came back, one line each.
    marks = []
    for mark in _list(quality.get("timeline")):
        passed = mark.get("verdict") == "pass"
        key = "report.quality.mark_title" if passed else "report.quality.mark_title_failed"
        marks.append(f'<li class="{"done" if passed else "problem"}">'
                     + _esc(i18n.t(key, when=_when(mark.get("ts")),
                                   task=mark.get("task"),
                                   n=mark.get("attempt") if isinstance(mark.get("attempt"), int)
                                   else 0)) + "</li>")
    if marks:
        out.append(f'<h3>{i18n.t("report.quality.in_order")}</h3>'
                   f'<ol class="marks">' + "".join(marks) + "</ol>")
    problems = _list(quality.get("problems"))
    if problems:
        out.append(f'<h3>{i18n.t("report.quality.problems_found")}</h3>'
                   '<ul class="plain">' + "".join(
            f'<li><b>{_esc(problem.get("task"))}</b>: '
            f'{_esc(problem.get("remark") or i18n.t("report.quality.no_remark"))} '
            f'<span class="muted">({_esc(_when(problem.get("when")))})</span></li>'
            for problem in problems) + "</ul>")
    if _list(quality.get("empty")):
        out.append('<p class="bad-text">'
                   + _esc(i18n.t("report.quality.empty_result",
                                 tasks=", ".join(quality["empty"]))) + "</p>")
    if _list(quality.get("awaited")):
        out.append(f"<h3>{i18n.t('report.quality.still_waiting')}</h3>"
                   '<ul class="plain">' + "".join(
            f"<li>{_esc(title)}</li>" for title in quality["awaited"]) + "</ul>")

    return "".join(out)


def _sec_cost(snap: dict) -> str:
    budget = snap.get("budget") or {}
    # The story of the budget is the engine's, with one exception. When no
    # record has a price, its sentence about the spend names the known part,
    # a zero, while the spend itself is "не определена". A cost that is not
    # known is never a zero on this page: then the section opens with the
    # words of the board for the spend and for the state of the budget.
    if budget.get("spent_text") == i18n.t("analytics.money.undefined"):
        state_key = "analytics.budget.state.%s" % budget.get("state")
        opening = _esc(i18n.t("report.cost.spent_undefined",
                              state=i18n.t(state_key)))
    else:
        opening = _esc(budget.get("story"))
    # Every sum of records says how many of them have no price.
    unknown = int(budget.get("unknown_records") or 0)
    unpriced = f" {_reliability(unknown)}" if unknown else ""
    rows = [
        (i18n.t("report.cost.spent"), _esc(budget.get("spent_text")), _reliability(unknown)),
        (i18n.t("report.cost.budget"),
         i18n.t("analytics.money.unset") if budget.get("budget_usd") is None
         else _esc(_money(budget["budget_usd"])), ""),
        (i18n.t("report.cost.left"),
         i18n.t("report.cost.no_limit") if budget.get("remaining_usd") is None
         else _esc(_money(budget["remaining_usd"])), ""),
        (i18n.t("report.cost.per_task"), _esc(budget.get("per_task_text")),
         i18n.t("report.cost.per_task_note") + unpriced),
        (i18n.t("report.cost.per_result"), _esc(budget.get("per_result_text")),
         i18n.t("report.cost.per_result_note") + unpriced),
        (i18n.t("report.cost.limit"),
         i18n.t("report.tech.value_unset") if budget.get("per_task_usd") is None
         else _esc(_money(budget["per_task_usd"])),
         i18n.t("report.cost.limit_note")),
    ]
    out = [f'<p class="story">{opening}</p>' if opening else "", _stats(rows)]
    share = budget.get("share")
    if budget.get("budget_usd") is not None and share is not None:
        # Both shares are numbers of the snapshot, shown as percentages.
        out.append("<p>" + _esc(i18n.t(
            "report.cost.share", share=round(100 * share),
            warn=round(100 * (budget.get("warn_ratio") or 0)))) + "</p>")
    over = _list(budget.get("over_limit"))
    if over and budget.get("per_task_usd") is not None:
        out.append('<p class="bad-text">'
                   + _esc(i18n.t("report.cost.over_limit",
                                 limit=_money(budget["per_task_usd"]),
                                 tasks=", ".join(over))) + "</p>")
    out.append(f'<div class="duo"><div><h3>{i18n.t("report.cost.by_task")}</h3>'
               + _money_list(budget.get("by_task"), budget.get("unknown_by_task"))
               + f'</div><div><h3>{i18n.t("report.cost.by_role")}</h3>'
               + _money_list(budget.get("by_role"), budget.get("unknown_by_role"))
               + "</div></div>")
    return "".join(out)


def _spans(spans) -> str:
    """The time of one stage by what it was doing: every span from the
    moment it began and for how long it ran."""
    items = _list(spans)
    if not items:
        return f'<span class="muted">{i18n.t("report.time.no_records")}</span>'
    lines = []
    for span in items:
        length = _seconds(span.get("from"), span.get("to"))
        tone = _SPAN_TONE.get(span.get("kind"), "wait")
        how_long = (i18n.t("report.time.span_for", duration=_dur(length))
                    if length is not None else "")
        lines.append(f'<li><i class="sw sw-{tone}"></i>'
                     + _esc(i18n.t("report.time.span", text=span.get("text"),
                                    **{"from": _when(span.get("from")),
                                       "for": how_long})) + "</li>")
    return '<ul class="spans">' + "".join(lines) + "</ul>"


def _sec_time(snap: dict) -> str:
    run, timeline = snap.get("run") or {}, snap.get("timeline") or {}
    finished = bool(snap.get("finished"))
    rows = [(i18n.t("report.time.started"), _esc(_when(snap.get("created_at"))))]
    if finished and run.get("finished_at"):
        rows.append((i18n.t("report.time.finished"), _esc(_when(run["finished_at"]))))
    else:
        state = run.get("state") or i18n.t("report.time.no_state")
        rows.append((i18n.t("report.time.goes_on"),
                     _esc(i18n.t("report.time.current_state", state=state))))
    took = (i18n.t("report.time.took", duration=_dur(snap.get("elapsed_s") or 0))
            if finished else i18n.t("report.time.in_work", duration=_dur(snap.get("elapsed_s") or 0)))
    rows.append((i18n.t("report.time.duration"), _esc(took)))
    worked = {t.get("id"): t.get("worked_s") for t in _list(snap.get("tasks"))}
    table = []
    for line in _list(timeline.get("rows")):
        spent = worked.get(line.get("id"))
        badge = _badge(line.get("state"), line.get("kind"))
        table.append((
            f"<b>{_esc(line.get('title'))}</b><br>{badge}",
            _spans(line.get("spans")),
            _esc(_dur(spent)) if spent is not None else "-"))
    out = [_dl(rows)]
    if table:
        out.append(_table((i18n.t("report.time.stage"), i18n.t("report.time.busy_with"),
                           i18n.t("report.time.worked")), table, "time"))
        if not finished:
            out.append(f'<p class="muted small">{i18n.t("report.time.open_span")}</p>')
    else:
        out.append(f"<p>{_esc(i18n.t('report.result.no_plan'))}</p>")
    return "".join(out)


def _sec_team(snap: dict) -> str:
    agents = _list(snap.get("agents"))
    if not agents:
        return f'<p class="muted">{i18n.t("report.team.none")}</p>'
    cards = []
    for agent in agents:
        name, state = agent.get("name"), agent.get("state")
        rows = [(i18n.t("report.team.doing"), _esc(agent.get("doing")))]
        if agent.get("checks") is not None:
            # The checker is counted by its checks, never by stages.
            checks = i18n.t("report.team.checks_done", n=int(agent["checks"]))
            if agent.get("completed"):
                checks += i18n.t("report.team.accepted_by_check", n=int(agent["completed"]))
            rows.append((i18n.t("report.team.contribution"), _esc(checks)))
        else:
            # The stages of the specialist, each with its state (and with
            # the role it wears there, when a specialist wears several).
            stages = "".join(
                f"<li>{_esc(t.get('title'))}: {_esc(t.get('state'))}"
                + (i18n.t("report.team.as_role", role=t.get("role"))
                   if t.get("role") != name else "")
                + "</li>"
                for t in _list(agent.get("tasks")))
            share = _esc(i18n.t("report.team.share", done=_n(agent["completed"]),
                                total=_n(agent["total"])))
            rows.append((i18n.t("report.team.contribution"),
                         share + (f'<ul class="inline">{stages}</ul>' if stages else "")))
        if agent.get("worked_s") is not None:
            rows.append((i18n.t("report.team.worked"), _esc(_dur(agent["worked_s"]))))
        note = ""
        if agent.get("checks") is not None:
            note = f'<p class="muted small">{i18n.t("report.team.checker_note")}</p>'
        hint = _esc(agent.get("state_hint"))
        tone = _AGENT_TONE.get(agent.get("state_key"), "idle")
        cards.append(f'<li><p class="tt"><b>{_esc(name)}</b> '
                     f"{_badge(state, tone)}"
                     + (f' <span class="muted small">{hint}</span>' if hint else "")
                     + f'</p><p class="does">{_esc(agent.get("does"))}</p>'
                     f"{_dl(rows)}{note}</li>")
    return '<ul class="team">' + "".join(cards) + "</ul>"


def _sec_history(snap: dict) -> str:
    tasks = _list(snap.get("tasks"))
    if not tasks:
        return f"<p>{_esc(i18n.t('report.result.no_plan'))}</p>"
    history = snap.get("task_events") or {}
    blocks = []
    for task in tasks:
        events = sorted(_list(history.get(task.get("id"))),
                        key=lambda item: item.get("seq") or 0)   # oldest first
        lines = []
        for event in events:
            detail = str(event.get("detail") or "").rstrip(".")
            who = (_esc(event["specialist"]) if event.get("specialist") else "")
            lines.append(f'<li><time>{_esc(_when(event.get("ts")))}</time>'
                         + (f'<span class="who">{who}</span>' if who else "")
                         + f"<span>{_esc(event.get('title'))}"
                         + (f". {_esc(detail)}" if detail else "") + "</span></li>")
        body = ('<ol class="history">' + "".join(lines) + "</ol>" if lines
                else f'<p class="muted">{i18n.t("report.history.no_events")}</p>')
        badge = _badge(task.get("state"), task.get("kind"))
        blocks.append(f'<h3>{_esc(task.get("title"))} '
                      f"{badge}</h3>{body}")
    return "".join(blocks)


def _plain(value) -> str:
    """A value of the config as text: a word as it is, the rest as JSON."""
    if value is None:
        return i18n.t("report.tech.value_unset")
    if isinstance(value, str):
        return value or "-"
    return json.dumps(value, ensure_ascii=False)


def _sec_tech(snap: dict) -> str:
    """What only a technical reader needs. It stands inside the one
    collapsible section of the page, after everything said in words."""
    tech = snap.get("tech") or {}
    run_tech = (snap.get("run") or {}).get("tech") or {}
    build = (snap.get("integration") or {}).get("tech") or {}
    out = [f"<h3>{i18n.t('report.tech.team_and_run')}</h3>", _dl([
        (i18n.t("report.tech.team_id"), _code(snap.get("team"))),
        (i18n.t("report.tech.project_dir"), _code((snap.get("project") or {}).get("root"))),
        (i18n.t("report.tech.run_id"), _code(run_tech.get("run_id"))),
        (i18n.t("report.tech.run_status"), _code(run_tech.get("status"))),
        (i18n.t("report.tech.level"), _code(snap.get("level"))),
    ])]
    if any(build.get(key) for key in ("branch", "base_commit", "commit_sha", "merged",
                                      "conflict")):
        merged = "; ".join(
            f"{_esc(m.get('task'))}: {_esc(m.get('sha'))}" if isinstance(m, dict)
            else _esc(m) for m in _list(build.get("merged")))
        clash = _esc(_plain(build["conflict"])) if build.get("conflict") else ""
        out.append(f"<h3>{i18n.t('report.tech.integration')}</h3>" + _dl([
            (i18n.t("report.tech.branch"), _code(build.get("branch"))),
            (i18n.t("report.tech.base_commit"), _code(build.get("base_commit"))),
            (i18n.t("report.tech.commit"), _code(build.get("commit_sha"))),
            (i18n.t("report.tech.merged"), merged),
            # The clash exactly as the engine wrote it (v2.1 spec 13).
            (i18n.t("report.tech.conflict"), clash),
        ]))
    stages = []
    for task in _list(snap.get("tasks")):
        own = task.get("tech") or {}
        stages.append((
            _code(task.get("id")), _esc(task.get("title")), _code(own.get("status")),
            _esc(task.get("state")), _code(own.get("assignee")), _code(own.get("branch")),
            _code((task.get("result") or {}).get("version"))))
    head = (i18n.t("report.tech.stage_id"), i18n.t("report.tech.stage_title"),
            i18n.t("report.tech.stage_status"), i18n.t("report.tech.stage_state"),
            i18n.t("report.tech.stage_assignee"), i18n.t("report.tech.stage_branch"),
            i18n.t("report.tech.stage_version"))
    out.append(f"<h3>{i18n.t('report.tech.stages')}</h3>"
               + (_table(head, stages, "wide") if stages
                  else f"<p>{i18n.t('report.result.no_plan')}</p>"))
    out.append(f"<h3>{i18n.t('report.tech.config')}</h3>" + _table(
        (i18n.t("report.tech.param"), i18n.t("report.tech.value")),
        [(_code(key), _esc(_plain(value)))
         for key, value in (tech.get("config") or {}).items()], "config"))
    models = _list((snap.get("cost") or {}).get("models"))
    if models:
        rows = []
        for model in models:
            price = model.get("price_per_1m") or {}
            spent = (_esc(_money(model["usd"])) if model.get("usd")
                     else i18n.t("report.money.undefined"))
            unknown = int(model.get("unknown") or 0)
            if unknown:
                unpriced = i18n.t("report.tech.records_without_price", n=unknown)
                spent += f' <span class="muted">({unpriced})</span>'
            rows.append((
                _esc(model.get("model")), _esc(model.get("provider")), _n(model["records"]),
                f"{_grouped(model['input_tokens'])} / {_grouped(model['output_tokens'])}",
                f"{_grouped(model['cache_read_tokens'])} / {_grouped(model['cache_write_tokens'])}",
                (f"{_esc(_money(price['input']))} / {_esc(_money(price['output']))} / "
                 f"{_esc(_money(price['cache_read']))}" if price
                 else i18n.t("report.tech.no_price")),
                spent,
                _esc(", ".join(i18n.t(f"report.price.{q}") if q in ("estimated", "stored", "unknown")
                               else q for q in _list(model.get("quality")))) or "-"))
        out.append(f"<h3>{i18n.t('report.tech.models')}</h3>" + _table(
            (i18n.t("report.tech.model"), i18n.t("report.tech.provider"),
             i18n.t("report.tech.records"), i18n.t("report.tech.tokens"),
             i18n.t("report.tech.cache"), i18n.t("report.tech.price_1m"),
             i18n.t("report.tech.spend"), i18n.t("report.tech.price_quality")),
            rows, "wide"))
    events = sorted(_list(snap.get("events")), key=lambda item: item.get("seq") or 0)
    if events:
        journal = [(_n(e.get("seq")), _esc(_when(e.get("ts"), seconds=True)),
                    _code(e.get("type")), _esc(e.get("task")) or "-",
                    _code((e.get("tech") or {}).get("actor_id")), _esc(e.get("title")))
                   for e in events]
        out.append(f"<h3>{i18n.t('report.tech.journal')}</h3>"
                   f'<p class="muted small">{i18n.t("report.tech.journal_count", n=len(events))}</p>'
                   + _table((i18n.t("report.tech.seq"), i18n.t("report.tech.time"),
                             i18n.t("report.tech.event_type"), i18n.t("report.tech.stage_of_event"),
                             i18n.t("report.tech.actor"), i18n.t("report.tech.entry")),
                            journal, "journal"))
    else:
        out.append(f"<h3>{i18n.t('report.tech.journal')}</h3>"
                   f'<p class="muted">{i18n.t("report.tech.no_events")}</p>')
    return "".join(out)


# ----------------------------------------------------------------- the page

_CSS = """
  /* The tokens of the board, light only: the report is a document to
     print and to forward. Names follow DESIGN.md. */
  :root { color-scheme: only light;
    --paper: #F2F2F0; --porcelain: #FFFFFF; --mist: #F7F7F5;
    --shell: rgba(0, 0, 0, 0.06); --hairline: rgba(0, 0, 0, 0.08);
    --ink: #1D1D1F; --slate: #5F5F64; --gray: #86868B;
    --accent: #007AFF;
    --blue: #0060CC; --blue-soft: rgba(0, 122, 255, 0.12);
    --amber: #9A4A00; --amber-soft: rgba(255, 149, 0, 0.16);
    --moss: #176F2F; --moss-soft: rgba(52, 199, 89, 0.16);
    --brick: #BC1A10; --brick-soft: rgba(255, 59, 48, 0.12);
    --neutral-soft: rgba(0, 0, 0, 0.05);
    --r-md: 16px; --r-sm: 12px; }
  * { box-sizing: border-box; }
  body { margin: 0; padding: 2rem 1.25rem 4rem; background: var(--paper); color: var(--ink);
         font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", sans-serif;
         font-size: 16px; line-height: 1.55; -webkit-font-smoothing: antialiased; }
  ::selection { background: color-mix(in srgb, var(--accent) 26%, transparent); }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  main { max-width: 62rem; margin: 0 auto; }
  h1 { font-size: 1.875rem; line-height: 1.2; letter-spacing: -0.02em; margin: .1rem 0 .2rem; overflow-wrap: anywhere; }
  h2 { font-size: 1.2rem; letter-spacing: -0.01em; margin: 0 0 .9rem; }
  h3 { font-size: 1.0625rem; margin: 1.4rem 0 .45rem; }
  header h3, section > h3:first-of-type { margin-top: 1rem; }
  p { margin: .3rem 0 .75rem; }
  a { color: var(--blue); text-underline-offset: .15em; }
  a:hover { color: var(--ink); }
  code { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-size: .88em;
         background: var(--mist); border: 1px solid var(--hairline); padding: .05rem .35rem;
         border-radius: 6px; overflow-wrap: anywhere; }
  .head, section, details { background: var(--porcelain); border: 1px solid var(--shell);
                            border-radius: var(--r-md); padding: 1.25rem 1.5rem; margin: 1rem 0; }
  /* What the document is stands under its name, as the first line about it. */
  .kicker { margin: 0 0 .15rem; color: var(--slate); }
  .meta { color: var(--slate); font-size: .92rem; margin: .1rem 0; }
  .muted, small, .note { color: var(--slate); }
  .small { font-size: .88rem; }
  .story { font-size: 1.06rem; }
  .lead { font-size: 1.12rem; margin: 0 0 .3rem; }
  .bad-text { color: var(--brick); }
  .foot { color: var(--slate); font-size: .85rem; margin: 1.5rem 0 0; }
  /* The status pill of the board, in the same five states and colours. */
  .state { display: inline-block; padding: .02rem .6rem; border-radius: 999px; font-size: .82rem;
           font-weight: 600; vertical-align: .1em; }
  .idle { background: var(--neutral-soft); color: var(--slate); }
  .busy { background: var(--blue-soft); color: var(--blue); }
  .attention { background: var(--amber-soft); color: var(--amber); }
  .done { background: var(--moss-soft); color: var(--moss); }
  .problem { background: var(--brick-soft); color: var(--brick); }
  .manual { background: var(--amber-soft); color: var(--amber); }
  .toc { margin: 1rem 0 0; padding: .8rem 1rem .9rem; background: var(--mist); border: 1px solid var(--hairline);
         border-radius: var(--r-sm); }
  .toc p { margin: 0 0 .3rem; font-weight: 600; font-size: .92rem; }
  /* Each line of the contents carries its own number; the list adds none. */
  .toc ol { margin: 0; padding: 0; list-style: none; columns: 2; column-gap: 2rem; font-size: .92rem; }
  .toc li { break-inside: avoid; padding: .08rem 0; }
  .facts { display: grid; grid-template-columns: minmax(9rem, 13rem) minmax(0, 1fr); gap: .15rem 1rem;
           margin: .5rem 0 .1rem; }
  .facts dt { color: var(--slate); }
  .facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
  .tt { margin: 0 0 .1rem; }
  .does { margin: 0 0 .1rem; color: var(--slate); }
  ul.plain, ol.stages, ul.team { list-style: none; padding: 0; margin: .4rem 0; }
  .stages > li, .team > li { border-top: 1px solid var(--hairline); padding: .75rem 0 .25rem; }
  .stages > li:first-child, .team > li:first-child { border-top: 0; padding-top: .1rem; }
  /* A check in the order its answer came back: one line, one tile, in the
     colour of its verdict. The number is the list's, the text has none. */
  ol.checks, ol.marks { margin: 0; padding: 0; list-style: decimal inside; display: grid; gap: 4px; }
  ol.checks li, ol.marks li { padding: .35rem .7rem .35rem .4rem; border-radius: var(--r-sm); }
  ol.checks li.problem, ol.marks li.problem { background: var(--brick-soft); color: var(--brick); }
  ol.checks li.done, ol.marks li.done { background: var(--moss-soft); color: var(--moss); }
  ol.checks li.manual { background: var(--amber-soft); color: var(--amber); }
  ol.steps { list-style: none; padding: 0; margin: .7rem 0; display: grid; gap: .4rem; }
  ol.steps li { display: flex; justify-content: space-between; gap: 1rem; padding: .5rem .9rem;
                border-radius: var(--r-sm); background: var(--mist); border: 1px solid var(--hairline); }
  ol.steps li.on { background: var(--moss-soft); border-color: transparent; }
  /* A problem as a whole box with an edge on every side: a problem that
     waits is brick on its tint, one that was dealt with is mist. Each is
     named with its own number in the text, so the list adds none. */
  ol.incidents { padding: 0; margin: .6rem 0; list-style: none; display: grid; gap: .5rem; }
  ol.incidents > li { padding: .7rem .9rem; border-radius: var(--r-sm); background: var(--mist);
                      border: 1px solid var(--hairline); }
  ol.incidents > li > p:last-child { margin-bottom: 0; }
  ol.incidents > li.open { background: var(--brick-soft); border-color: color-mix(in srgb, var(--brick) 25%, transparent); }
  table { border-collapse: collapse; width: 100%; font-size: .92rem; margin: .5rem 0;
          font-variant-numeric: tabular-nums; }
  th, td { text-align: left; vertical-align: top; padding: .4rem .7rem .4rem 0;
           border-bottom: 1px solid var(--hairline); }
  thead th { color: var(--slate); font-weight: 600; }
  table.stats { max-width: 40rem; }
  table.stats th { font-weight: 500; }
  table.stats small { display: block; font-size: .8rem; }
  table.wide, table.journal { font-size: .85rem; }
  table.journal td:first-child { white-space: nowrap; color: var(--slate); }
  ul.sums { list-style: none; padding: 0; margin: .3rem 0; }
  ul.sums li { display: flex; flex-wrap: wrap; gap: .15rem .6rem; padding: .25rem 0;
               border-bottom: 1px solid var(--hairline); }
  ul.sums .name { flex: 1 1 10rem; }
  ul.sums .value { font-weight: 600; white-space: nowrap; }
  ul.sums .note { font-size: .85rem; flex-basis: 100%; }
  ul.inline { margin: .1rem 0 .2rem; padding-left: 1.1rem; }
  ul.inline li { margin: .05rem 0; }
  .duo { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 0 2rem; }
  ul.spans { list-style: none; margin: 0; padding: 0; }
  ul.spans li { display: flex; align-items: baseline; gap: .45rem; }
  /* The swatches of a time span are the board's: one colour for one meaning. */
  .sw { flex: none; width: .55rem; height: .75rem; border-radius: 3px; display: inline-block;
        background: var(--gray); align-self: center; }
  .sw-work { background: var(--blue); }
  .sw-check, .sw-fix { background: var(--amber); }
  .sw-wait { background: var(--gray); }
  .sw-recovery { background: var(--blue-soft); border: 1px dashed var(--blue); }
  .sw-done { background: var(--moss); }
  .sw-stopped { background: var(--brick); }
  /* A line of the journal: when, who, what, each in its own column, so a
     long note wraps under itself and never under the time. */
  ol.history { list-style: none; padding: 0; margin: .3rem 0; }
  ol.history li { display: grid; grid-template-columns: 10.6rem 13rem minmax(0, 1fr); gap: .1rem .7rem;
                  padding: .25rem 0; border-bottom: 1px solid var(--hairline); font-size: .93rem; }
  ol.history li > span:last-child { grid-column: 3; min-width: 0; overflow-wrap: anywhere; }
  ol.history time { color: var(--slate); }
  ol.history .who { color: var(--slate); overflow-wrap: anywhere; }
  summary { font-size: 1.2rem; font-weight: 600; letter-spacing: -0.01em; cursor: pointer;
            border-radius: var(--r-sm); }
  details[open] summary { margin-bottom: .9rem; }
  @media (max-width: 640px) {
    body { padding: 1rem .75rem 3rem; }
    .head, section, details { padding: 1rem; }
    .facts { grid-template-columns: 1fr; gap: 0; }
    .facts dd { margin-bottom: .5rem; }
    .toc ol { columns: 1; }
    ol.steps li { flex-direction: column; gap: .1rem; }
    ol.history li { grid-template-columns: 1fr; }
    ol.history li > span:last-child { grid-column: 1; }
  }
  @media print {
    body { background: #fff; padding: 0; font-size: 12px; }
    .head, section, details { border: 0; padding: 0; margin: 1.2rem 0; }
    .toc { display: none; }
    a { color: inherit; }
  }
"""


def _header(snap: dict) -> str:
    project, run = snap.get("project") or {}, snap.get("run") or {}
    state = run.get("state") or i18n.t("report.time.no_state")
    hint = run.get("hint")
    zone = _zone(snap.get("now"))
    contents = "".join(
        f'<li><a href="#{section_id}">{number}. {_esc(_heading(key))}</a></li>'
        for number, (section_id, key) in enumerate(SECTIONS, 1))
    # The name of the work is the title; what the document is follows it.
    return (f'<header class="head"><h1>{_esc(project.get("name"))}</h1>'
            f'<p class="kicker">{i18n.t("report.header.kind")}</p>'
            f'<p class="meta">{_esc(i18n.t("report.header.state"))}: <b>{_esc(state)}</b>'
            + (f" ({_esc(hint)})" if hint else "")
            + f'.</p><p class="meta">{_esc(i18n.t("report.header.made_at"))}: '
            f'{_esc(_when(snap.get("now")))}</p>'
            + (f'<p class="meta">{_esc(i18n.t("report.header.zone", zone=zone))}</p>'
               if zone else "")
            + f'<nav class="toc" aria-label="{i18n.t("report.header.contents")}">'
            f'<p>{i18n.t("report.header.contents")}</p><ol>{contents}</ol></nav>'
            "</header>")


def _page(snap: dict) -> str:
    """The whole document from one snapshot, in the language of the
    snapshot (``lang``, English when it says none)."""
    with i18n.use(snap.get("lang")):
        return _told(snap)


def _told(snap: dict) -> str:
    told = (_sec_goal, _sec_result, _sec_done, _sec_not_done, _sec_problems,
            _sec_how_solved, _sec_quality, _sec_cost, _sec_time, _sec_team, _sec_history)
    if len(told) + 1 != len(SECTIONS):
        raise RuntimeError("the report must have one builder for every section but the last")
    parts = []
    for number, ((section_id, key), build) in enumerate(zip(SECTIONS, told), 1):
        parts.append(f'<section id="{section_id}"><h2>{number}. {_esc(_heading(key))}</h2>'
                     f"{build(snap)}</section>")
    last, (section_id, key) = len(SECTIONS), SECTIONS[-1]
    parts.append(f'<details id="{section_id}"><summary>{last}. {_esc(_heading(key))}</summary>'
                 f"{_sec_tech(snap)}</details>")
    name = _esc((snap.get("project") or {}).get("name"))
    return (
        f'<!DOCTYPE html>\n<html lang="{i18n.current()}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(i18n.t('report.header.title', name=name))}</title>\n"
        f"<style>\n{_CSS}</style>\n"
        f"</head>\n<body>\n<main>\n{_header(snap)}\n" + "\n".join(parts)
        + f'\n<footer class="foot">{i18n.t("report.footer")}</footer>\n'
        "</main>\n</body>\n</html>\n")


def render_from(project_root, team: str, lang: str | None = None) -> str:
    """The report of one team as one HTML document, read-only.

    Everything comes from the read-only snapshot the board is built
    from: nothing in the team's state is touched, so the board can serve
    the report while the engine works (v2.1 spec 17: export the report).
    """
    snap = dashboard_data.snapshot(project_root, team, level="advanced",
                                   event_limit=_WHOLE_JOURNAL, parts=("task_events",),
                                   whole=True, lang=lang)
    return _page(snap)


def render_report(store: Store, team: str, lang: str | None = None) -> str:
    """The report of one team; the project root is read from its row."""
    row = store.get_team(team)
    if row is None:
        raise NotFoundError(f"team not found in state database: {team}")
    return render_from(row["project_root"], team, lang=lang)


def write_report(store: Store, team: str, out_path: Path, lang: str | None = None) -> Path:
    """Write the report of one team to a file, in the language asked for."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_report(store, team, lang=lang), encoding="utf-8")
    return out_path
