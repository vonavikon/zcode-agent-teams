"""Command-line interface of the engine.

Every command exits 0 on success and with the error class code on failure
(see errors.py). ``--json`` prints the result of any command as JSON.

The output is pure ASCII in every mode, JSON included: a non-ASCII
character written into a pipe on Windows with the system code page
raises and kills the command (findings-robust R-11).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import dashboard_server, engine, i18n, version
from .errors import EngineError, UsageError


def _add_common(sp, *, lang=False):
    """The arguments every command takes: where the project is, which
    team, and (for a command that speaks to a person) in what language.
    ``lang`` is created afresh for every parser that asks for it: an
    action shared by two parsers turns up in both."""
    sp.add_argument("--project-root", default=".")
    sp.add_argument("--team", required=True)
    if lang:
        sp.add_argument("--lang", default=i18n.DEFAULT_LANG, choices=i18n.LANGS,
                        help="language of the words written for a person (default: %(default)s)")


def _print_result(result, *, json_mode=False) -> None:
    if json_mode:
        print(json.dumps(result, indent=2))
        return
    if isinstance(result, dict):
        if "lead_token" in result:
            print(f"OK team {result['team']}: {result['tasks']} tasks, {result['dir']}")
            for warning in result.get("warnings", []):
                print(f"warning: {warning}")
            print(f"lead token (shown once, keep it in the lead session): "
                  f"{result['lead_token']}")
            return
        if "execution_token" in result:
            print(f"OK claim {result['task']} -> {result['owner']} "
                  f"(attempt {result['attempt']})")
            print(f"execution token (pass it to the executor, shown once): "
                  f"{result['execution_token']}")
            if result.get("workspace"):
                print(f"workspace={result['workspace']}")
            return
        if any(isinstance(v, (dict, list)) for v in result.values()):
            # A result that carries a diff, a cost breakdown or a graph is
            # a document, not a status line. It is printed whole: a text
            # line with the nested part left out would read as success
            # and show nothing.
            print(json.dumps(result, indent=2))
            return
        print("OK " + " ".join(f"{k}={v}" for k, v in result.items()))
    else:
        print(json.dumps(result, indent=2))


def _status_text(status: dict) -> None:
    run = status["run"]
    run_txt = f"run #{run['number']} ({run['status']})" if run else "no run"
    print(f"team {status['team']} (created {status['created']}), {run_txt}")
    for t in status["tasks"]:
        print(f"  {t['id']:<24} {t['status']:<24} failed rounds "
              f"{t['failed_rounds']}  tokens {t['tokens']:<7} "
              f"{(t['owner'] or t['assignee']):<16} {t['title']}")
    for agent, count in sorted(status["unread"].items()):
        print(f"  mailbox {agent}: {count} unread")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="team.py",
        description=f"agent-teams engine v{version.ENGINE_VERSION}: shared state in SQLite, "
                    "acceptance gate, lead and execution tokens")
    sub = p.add_subparsers(dest="cmd", required=True)
    json_flag = argparse.ArgumentParser(add_help=False)
    json_flag.add_argument("--json", action="store_true",
                           help="print the result as JSON")

    sp = sub.add_parser("init", parents=[json_flag],
                        help="create a team from a tasks file, or from a brief in plain words")
    sp.add_argument("--team", required=True)
    source = sp.add_mutually_exclusive_group(required=True)
    source.add_argument("--tasks", help="the task specification (JSON)")
    source.add_argument("--brief", help="a brief in plain words (v2.1 spec 14): it becomes "
                         "the specification once nothing is missing and nothing is wrong")
    sp.add_argument("--project-root", default=".")
    sp.add_argument("--lang", default=i18n.DEFAULT_LANG, choices=i18n.LANGS,
                    help="language of the words written for the owner (default: %(default)s)")
    sp.set_defaults(fn=_cmd_init)

    sp = sub.add_parser("claim", parents=[json_flag], help="executor claims a pending task")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--by", required=True)
    sp.set_defaults(fn=_cmd_claim)

    sp = sub.add_parser("submit", parents=[json_flag],
                        help="executor sends the task to the gate; the lead can "
                             "send it for a specialist whose token was lost")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--by", help="the specialist who hands the result over")
    sp.add_argument("--token",
                    help="execution token printed by claim")
    sp.add_argument("--lead-token",
                    help="the lead's way: hand the result over for the "
                         "specialist who owns the task")
    sp.add_argument("--reason", default="",
                    help="with --lead-token, required: why (written into the journal)")
    sp.set_defaults(fn=_cmd_submit)

    sp = sub.add_parser("verify", parents=[json_flag], help="lead applies the gate verdict")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--verdict", choices=["pass", "fail"], required=True)
    sp.add_argument("--feedback", default="")
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--by", default="verifier",
                    help="recorded actor name, not an authority")
    sp.add_argument("--report", default="",
                    help="path to the verifier's JSON report")
    sp.add_argument("--override-reason", default="",
                    help="lead override: accept without a report, with an "
                         "audited reason")
    sp.set_defaults(fn=_cmd_verify)

    sp = sub.add_parser("release", parents=[json_flag], help="lead returns a blocked task to pending")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--reason", default="")
    sp.set_defaults(fn=_cmd_release)

    sp = sub.add_parser("cancel", parents=[json_flag],
                        help="lead closes one task, pending or in work")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--reason", default="")
    sp.set_defaults(fn=_cmd_cancel)

    sp = sub.add_parser("abort", parents=[json_flag],
                        help="lead stops the whole team: every task not finished is "
                             "cancelled and the run is closed as stopped")
    _add_common(sp)
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--reason", default="")
    sp.set_defaults(fn=_cmd_abort)

    sp = sub.add_parser("recover", parents=[json_flag], help="requeue tasks whose lease expired")
    _add_common(sp)
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--task", default="")
    sp.set_defaults(fn=_cmd_recover)

    sp = sub.add_parser("heartbeat", parents=[json_flag], help="executor refreshes its lease")
    _add_common(sp)
    sp.add_argument("--by", required=True)
    sp.add_argument("--token", required=True)
    sp.set_defaults(fn=_cmd_heartbeat)

    sp = sub.add_parser("tokens", parents=[json_flag], help="record token usage for a task")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--add", type=int, default=0,
                    help="tokens to add to the task (zero or more)")
    sp.add_argument("--by", default="lead")
    sp.add_argument("--model", default="")
    sp.add_argument("--dedup-key", default="")
    sp.set_defaults(fn=_cmd_tokens)

    sp = sub.add_parser("message", parents=[json_flag], help="send a mailbox message")
    _add_common(sp)
    sp.add_argument("--to", required=True)
    sp.add_argument("--by", required=True)
    sp.add_argument("--text", required=True)
    sp.set_defaults(fn=_cmd_message)

    sp = sub.add_parser("read", parents=[json_flag], help="read your unread messages")
    _add_common(sp)
    sp.add_argument("--for", dest="for_", required=True)
    sp.set_defaults(fn=_cmd_read)

    sp = sub.add_parser("status", parents=[json_flag], help="task statuses and unread counters")
    _add_common(sp, lang=True)
    sp.set_defaults(fn=_cmd_status)

    sp = sub.add_parser("inspect", parents=[json_flag], help="one task with attempts and events")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.set_defaults(fn=_cmd_inspect)

    sp = sub.add_parser("integrate", parents=[json_flag], help="merge accepted task branches, "
                                         "run the integration gate")
    _add_common(sp)
    sp.add_argument("--lead-token", required=True)
    sp.add_argument("--check", default="",
                    help="shell command to run in the merged tree")
    sp.add_argument("--apply", action="store_true",
                    help="merge the integration branch into the project branch")
    sp.set_defaults(fn=_cmd_integrate)

    sp = sub.add_parser("metrics", parents=[json_flag], help="run metrics and cost")
    _add_common(sp)
    sp.set_defaults(fn=_cmd_metrics)

    sp = sub.add_parser("usage", parents=[json_flag], help="record usage from a notification file")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument("--agent", required=True)
    sp.add_argument("--notification", required=True)
    sp.set_defaults(fn=_cmd_usage)

    sp = sub.add_parser("plan", parents=[json_flag],
                        help="validate a spec and show the DAG, or review a brief in plain words")
    source = sp.add_mutually_exclusive_group(required=True)
    source.add_argument("--tasks", help="the task specification (JSON)")
    source.add_argument("--brief", help="a brief in plain words: the answer says what to ask "
                         "the owner, what is written wrongly, and shows the plan to confirm")
    sp.add_argument("--project-root", default=".")
    sp.add_argument("--lang", default=i18n.DEFAULT_LANG, choices=i18n.LANGS,
                    help="language of the words written for the owner (default: %(default)s)")
    sp.set_defaults(fn=_cmd_plan)

    sp = sub.add_parser("graph", parents=[json_flag], help="ASCII graph of task statuses")
    _add_common(sp)
    sp.set_defaults(fn=_cmd_graph)

    sp = sub.add_parser("agents", parents=[json_flag], help="agents with roles and states")
    _add_common(sp)
    sp.set_defaults(fn=_cmd_agents)

    sp = sub.add_parser("logs", parents=[json_flag], help="recent events")
    _add_common(sp)
    sp.add_argument("--task", default="")
    sp.add_argument("--limit", type=int, default=40)
    sp.set_defaults(fn=_cmd_logs)

    sp = sub.add_parser("diff", parents=[json_flag], help="changed files of a submitted task")
    _add_common(sp)
    sp.add_argument("--task", required=True)
    sp.set_defaults(fn=_cmd_diff)

    sp = sub.add_parser("cost", parents=[json_flag], help="cost breakdown per task")
    _add_common(sp)
    sp.set_defaults(fn=_cmd_cost)

    sp = sub.add_parser("workspace", parents=[json_flag], help="list worktrees or clean one")
    _add_common(sp)
    sp.add_argument("--clean", default="", help="task id to clean")
    sp.set_defaults(fn=_cmd_workspace)

    sp = sub.add_parser("report", parents=[json_flag], help="write the HTML run report")
    _add_common(sp)
    sp.add_argument("--out", required=True)
    sp.add_argument("--lang", default=i18n.DEFAULT_LANG, choices=i18n.LANGS,
                    help="language of the report (default: %(default)s)")
    sp.set_defaults(fn=_cmd_report)

    sp = sub.add_parser("apply", parents=[json_flag], help="apply the validated integration "
                                      "branch to the project (fast-forward)")
    _add_common(sp)
    sp.add_argument("--lead-token", required=True)
    sp.set_defaults(fn=_cmd_apply)

    sp = sub.add_parser("langfuse", parents=[json_flag], help="export the run to Langfuse")
    _add_common(sp)
    sp.add_argument("--name", default="")
    sp.set_defaults(fn=_cmd_langfuse)

    sp = sub.add_parser("budget", parents=[json_flag],
                        help="show the budget and the spend, or change the budget as the lead")
    _add_common(sp)
    sp.add_argument("--lead-token", default="",
                    help="with it the given limits are set (an audited decision)")
    sp.add_argument("--usd", default=None,
                    help="the budget of the team in USD, or 'none' for no limit")
    sp.add_argument("--per-task", dest="per_task", default=None,
                    help="the limit of one task in USD, or 'none' for no limit")
    sp.add_argument("--warn-ratio", dest="warn_ratio", default=None,
                    help="the share of the budget from which the board warns (0 to 1)")
    sp.set_defaults(fn=_cmd_budget)

    sp = sub.add_parser("ui", parents=[json_flag],
                        help="open the web dashboard of a team: read-only, "
                             "unless --lead-token lets the owner act")
    _add_common(sp)
    sp.add_argument("--host", default=dashboard_server.DEFAULT_HOST,
                    help="address to bind (default: this machine only)")
    sp.add_argument("--port", type=int, default=dashboard_server.DEFAULT_PORT)
    sp.add_argument("--open", action="store_true",
                    help="open the dashboard in the default browser")
    sp.add_argument("--lead-token", dest="lead_token", default="",
                    help="lets the owner act from the board (v2.1 spec 17); the "
                         "token stays in the memory of this process. Use "
                         "--lead-token-file where other processes may read the "
                         "command line")
    sp.add_argument("--lead-token-file", dest="lead_token_file", default="",
                    help="read the lead token from this file instead of the "
                         "command line")
    sp.set_defaults(fn=_cmd_ui)

    for name, fn, what in (
            ("pause", _cmd_pause, "stop new tasks from starting; work in progress goes on"),
            ("resume", _cmd_resume, "let new tasks start again after a pause")):
        sp = sub.add_parser(name, parents=[json_flag], help=what)
        _add_common(sp)
        sp.add_argument("--lead-token", default="")
        if name == "pause":
            sp.add_argument("--reason", default="")
        sp.set_defaults(fn=fn)

    return p


def _brief(path: str) -> dict:
    """The brief as its file holds it: a mapping of human words."""
    try:
        brief = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot read --brief: {exc}") from exc
    except ValueError as exc:
        raise UsageError(f"--brief is not valid JSON: {exc}") from exc
    if not isinstance(brief, dict):
        raise UsageError("--brief must be a JSON object with the fields of the brief")
    return brief


def _with_spec_file(spec: dict, work):
    """Write a specification to a temporary file, hand the file to ``work``
    (an engine operation) and remove it after, whatever happened."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8",
                                     delete=False) as handle:
        json.dump(spec, handle, ensure_ascii=False)
        spec_path = Path(handle.name)
    try:
        return work(spec_path)
    finally:
        spec_path.unlink(missing_ok=True)


def _from_brief(args) -> dict:
    """Review the brief and, when it is ready, check its specification
    against the real project the way the engine does before a team is
    made (v2.1 spec 14.3): what the engine sees only on a real disk is
    said in words, with the engine's text beside it. ``--lang`` is the
    language of every word written for the owner."""
    from .onboarding import review

    lang = getattr(args, "lang", None)
    with i18n.use(lang):
        answer = review(_brief(args.brief), lang=lang)
        if not answer["ok"]:
            return answer
        checked = _with_spec_file(
            answer["spec"], lambda path: engine.op_plan(Path(args.project_root), path))
        if not checked["ok"]:
            answer["ok"] = False
            answer["spec"] = None
            answer["problems"] = answer["problems"] + [
                {"stage": None, "what": i18n.t("cli.brief.rejected"), "detail": text}
                for text in checked["errors"]]
        answer["warnings"] = checked["warnings"]
        return answer


def _json_file(option: str, path: str):
    """A JSON file the command line was given, read whole. A file that
    cannot be read, or is not JSON, is a wrong usage said in words, never
    a traceback (it was one on ``--report``, ``--tasks`` and
    ``--notification``)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot read {option}: {exc}") from exc
    except ValueError as exc:
        raise UsageError(f"{option} is not valid JSON: {exc}") from exc


def _cmd_init(args):
    if getattr(args, "brief", None):
        answer = _from_brief(args)
        if not answer["ok"]:
            first = answer["problems"][0]["what"] if answer["problems"] else "the plan is not ready"
            what = answer["question"] or first
            raise UsageError(
                "the brief is not ready. "
                + ("Question for the owner: " if answer["question"] else "Problem in the brief: ")
                + json.dumps(what, ensure_ascii=True),
                detail={"question": answer["question"], "problems": answer["problems"]})
        result = _with_spec_file(
            answer["spec"],
            lambda path: engine.op_init(Path(args.project_root), args.team, path))
        # What the owner agreed to, for the record of the lead.
        result["summary"] = answer["plan"]["summary"]
        return result
    _json_file("--tasks", args.tasks)
    return engine.op_init(Path(args.project_root), args.team,
                          Path(args.tasks))


def _cmd_claim(args):
    return engine.op_claim(Path(args.project_root), args.team, args.task,
                           args.by)


def _cmd_submit(args):
    root, team, task = Path(args.project_root), args.team, args.task
    if args.lead_token and (args.by or args.token):
        raise UsageError("submit takes one way: either --by with --token (the "
                         "specialist's) or --lead-token with --reason (the lead's)")
    if args.lead_token:
        return engine.op_submit_for(root, team, task, args.lead_token,
                                    args.reason)
    if not args.by or not args.token:
        raise UsageError("submit needs --by and --token (the specialist's "
                         "way) or --lead-token with --reason (the lead's)")
    return engine.op_submit(root, team, task, args.by, args.token)


def _cmd_verify(args):
    report = _json_file("--report", args.report) if args.report else None
    return engine.op_verify(Path(args.project_root), args.team, args.task,
                            args.verdict, args.feedback, args.lead_token,
                            by=args.by, report=report,
                            override_reason=args.override_reason)


def _cmd_release(args):
    return engine.op_release(Path(args.project_root), args.team, args.task,
                             args.lead_token, args.reason)


def _cmd_cancel(args):
    return engine.op_cancel(Path(args.project_root), args.team, args.task,
                            args.lead_token, args.reason)


def _cmd_abort(args):
    return engine.op_abort(Path(args.project_root), args.team,
                           args.lead_token, args.reason)


def _cmd_recover(args):
    return engine.op_recover(Path(args.project_root), args.team,
                             args.lead_token, args.task or None)


def _cmd_heartbeat(args):
    return engine.op_heartbeat(Path(args.project_root), args.team, args.by,
                               args.token)


def _cmd_tokens(args):
    return engine.op_tokens(Path(args.project_root), args.team, args.task,
                            args.add, args.by, args.model or None,
                            "manual", args.dedup_key or None)


def _cmd_message(args):
    return engine.op_message(Path(args.project_root), args.team, args.to,
                             args.by, args.text)


def _cmd_read(args):
    return engine.op_read(Path(args.project_root), args.team, args.for_)


def _cmd_status(args):
    status = engine.op_status(Path(args.project_root), args.team)
    if args.json:
        status = dict(status)
        status["lang"] = getattr(args, "lang", i18n.DEFAULT_LANG)
        return status
    _status_text(status)
    return None


def _cmd_inspect(args):
    return engine.op_inspect(Path(args.project_root), args.team, args.task)


def _cmd_integrate(args):
    return engine.op_integrate(Path(args.project_root), args.team,
                               args.lead_token, args.check, apply=args.apply)


def _cmd_metrics(args):
    return engine.op_metrics(Path(args.project_root), args.team)


def _cmd_usage(args):
    _json_file("--notification", args.notification)
    return engine.op_usage(Path(args.project_root), args.team, args.task,
                           args.agent, Path(args.notification))


def _cmd_plan(args):
    if getattr(args, "brief", None):
        answer = _from_brief(args)
        # The answer is a document: printed whole, and it exits with 1 when
        # something is still to ask or to fix, so the lead can branch on it.
        return {**answer, "_exit": 0 if answer["ok"] else 1}
    _json_file("--tasks", args.tasks)
    return engine.op_plan(Path(args.project_root), Path(args.tasks))


def _cmd_graph(args):
    return engine.op_graph(Path(args.project_root), args.team)


def _cmd_agents(args):
    return engine.op_agents(Path(args.project_root), args.team)


def _cmd_logs(args):
    return engine.op_logs(Path(args.project_root), args.team, args.limit,
                          args.task or None)


def _cmd_diff(args):
    return engine.op_diff(Path(args.project_root), args.team, args.task)


def _cmd_cost(args):
    return engine.op_cost(Path(args.project_root), args.team)


def _cmd_workspace(args):
    return engine.op_workspace(Path(args.project_root), args.team,
                               args.clean or None)


def _cmd_report(args):
    return engine.op_report(Path(args.project_root), args.team,
                            Path(args.out), lang=getattr(args, "lang", None))


def _cmd_apply(args):
    return engine.op_apply(Path(args.project_root), args.team,
                           args.lead_token)


def _cmd_langfuse(args):
    from .langfuse import op_langfuse

    return op_langfuse(Path(args.project_root), args.team, args.name)


def _limit(text, what: str):
    """A money limit from the command line: a number, 'none', or absent."""
    if text is None:
        return engine.KEEP
    if text.strip().lower() in ("none", "off"):
        return None
    try:
        return float(text)
    except ValueError:
        raise UsageError(f"{what} must be a number or 'none', got {text!r}") from None


def _cmd_budget(args):
    result = engine.op_budget(Path(args.project_root), args.team, args.lead_token or None,
                              usd=_limit(args.usd, "--usd"),
                              per_task=_limit(args.per_task, "--per-task"),
                              warn_ratio=_limit(args.warn_ratio, "--warn-ratio"))
    if args.json:
        return result
    money = lambda value: "not set" if value is None else engine._usd(value)   # noqa: E731
    spent = engine._usd(result["spent_usd"])
    print(f"team {result['team']}: budget {money(result['budget_usd'])}, spent {spent},"
          f" left {money(result['remaining_usd'])}")
    warn = result["budget_warn_ratio"]
    print(f"warning from {warn:.0%} of the budget; limit of one task "
          f"{money(result['budget_per_task_usd'])}")
    if result["unknown_records"]:
        records = ("usage record carries" if result["unknown_records"] == 1
                   else "usage records carry")
        print(f"note: {result['unknown_records']} {records} no price; "
              "the limit is watched over the known spend only")
    if result["state"] == "limit":      # the engine decides where the team stands
        print("LIMIT REACHED: no new attempt starts until the lead raises the budget "
              "(--usd <new limit> --lead-token <tok>); running executors are not stopped")
    elif result["state"] == "warning":
        print("warning: the budget is nearly spent")
    for task_id in result["tasks_at_limit"]:
        print(f"task {task_id}: its limit is spent ({engine._usd(result['tasks'][task_id])}"
              f" of {engine._usd(result['budget_per_task_usd'])})")
    return None


def _cmd_ui(args):
    token = args.lead_token
    if args.lead_token_file:
        if token:
            raise UsageError("give the lead token once: --lead-token or --lead-token-file")
        try:
            token = Path(args.lead_token_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise UsageError(f"cannot read --lead-token-file: {exc}") from exc
    return dashboard_server.op_ui(Path(args.project_root), args.team,
                                  host=args.host, port=args.port,
                                  open_browser=args.open, json_mode=args.json,
                                  out=sys.stdout, lead_token=token or None)


def _cmd_pause(args):
    result = engine.op_pause(Path(args.project_root), args.team, args.lead_token,
                             args.reason)
    if not args.json:
        if result["already"]:
            print(f"OK team {args.team} is paused already")
            return
    return result


def _cmd_resume(args):
    result = engine.op_resume(Path(args.project_root), args.team, args.lead_token)
    if not args.json:
        if result["already"]:
            print(f"OK team {args.team} is not paused")
            return
    return result


def _known_options(parser: argparse.ArgumentParser) -> set[str]:
    found = set(parser._option_string_actions)
    for action in parser._actions:
        if isinstance(getattr(action, "choices", None), dict):   # the subcommands
            for sub in action.choices.values():
                found |= _known_options(sub)
    return found


def carry_values(argv: list[str], options: set[str]) -> list[str]:
    """Join a token that starts with a dash to its option with ``=``.

    A lead token of a team created before 2.1.0a3 may start with a dash.
    On a command line such a value reads as the next option and the
    command refuses its own token (``expected one argument``);
    ``--lead-token=-abc`` is unambiguous. A real option that follows a
    token left out is left alone, so its usage error stays.
    """
    out: list[str] = []
    index = 0
    while index < len(argv):
        item = argv[index]
        following = argv[index + 1] if index + 1 < len(argv) else None
        if item in ("--lead-token", "--token") and following is not None \
                and following.startswith("-") and following != "-" and following not in options:
            out.append(item + "=" + following)
            index += 2
            continue
        out.append(item)
        index += 1
    return out


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    args = parser.parse_args(carry_values(argv, _known_options(parser)))
    json_mode = getattr(args, "json", False)
    try:
        result = args.fn(args)
    except EngineError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        if exc.detail:
            print(json.dumps(exc.detail), file=sys.stderr)
        return exc.code
    except BrokenPipeError:
        return 0
    if result is None:
        return 0
    # A command may say with which code it ends after a document is printed.
    code = result.pop("_exit", None) if isinstance(result, dict) else None
    _print_result(result, json_mode=json_mode)
    return 0 if code is None else code


if __name__ == "__main__":
    sys.exit(main())
