"""Machine-checkable acceptance criteria and the integration gate.

Spec sections 7.1-7.3: criteria of type test / file_check /
security_check carry a shell command; the engine runs them itself and a
required criterion that fails blocks PASS regardless of what the lead or
the verifier subagent says. Write-set violations recorded at submit force
a FAIL the same way. The integration gate merges accepted task branches
into one integration branch, runs an optional check command and refuses
to declare the team complete on conflicts or regressions.

Both run in the environment of the engine (``check_environment``): a
criterion that says ``python`` gets the interpreter the engine runs
under, and one that fails for a missing module or tool says so.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ExternalError

CHECK_TIMEOUT_S = 120
COMMAND_TYPES = ("test", "file_check", "security_check")
# What of a check's output is kept, and the room left for the hint that
# may follow it.
OUTPUT_LIMIT = 2000
HINT_ROOM = 600

# What a missing module or a missing tool looks like in the output of a
# check, in the shells the engine runs under.
_MISSING_MODULE = re.compile(r"No module named ['\"]?([\w.\-]+)")
# bash and zsh say "command not found", the sh of Ubuntu and Debian
# (dash) says "not found", cmd.exe "is not recognized as an internal or
# external command".
_MISSING_TOOL = re.compile(
    r"command not found"
    r"|^\S+:\s+(?:\d+: )?\S+: not found"
    r"|is not recognized as an internal or external command",
    re.MULTILINE)


@dataclass(frozen=True)
class CriterionResult:
    id: str
    type: str
    command: str
    passed: bool
    exit_code: int | None
    output: str
    required: bool = True

    def to_dict(self) -> dict:
        return {"id": self.id, "type": self.type, "command": self.command,
                "passed": self.passed, "exit_code": self.exit_code,
                "required": self.required, "output": self.output[:OUTPUT_LIMIT + HINT_ROOM]}


def check_environment() -> dict:
    """The environment a criterion and a check command run in (spec 9).

    The interpreter the engine runs under is named by
    AGENT_TEAMS_PYTHON and its folder is first on PATH. A criterion
    written as ``python -m pytest`` then uses the environment the engine
    was started from, where its dependencies are, and not whatever
    python3 the machine happens to have first.
    """
    env = dict(os.environ)
    interpreter = sys.executable
    if interpreter:
        folder = os.path.dirname(os.path.abspath(interpreter))
        env["PATH"] = os.pathsep.join(p for p in (folder, env.get("PATH")) if p)
        env["AGENT_TEAMS_PYTHON"] = interpreter
    return env


def _cut_with_hint(raw: str) -> str:
    """The output of a failed check, cut to what is kept, with one line
    at the end when it failed for a missing module or tool: the reader
    is told what that means instead of hunting for it in the PATH. The
    line is looked for in the whole output (it may be printed after a
    long report) and written after the cut, so it is never cut away."""
    kept = raw[:OUTPUT_LIMIT]
    found = _MISSING_MODULE.search(raw)
    if found:
        return (f"{kept}\n[agent-teams] the interpreter that ran this check "
                f"({sys.executable}) has no module {found.group(1)!r}. Start "
                "the engine from the environment where it is installed, or "
                "name that interpreter in the criterion: "
                "\"$AGENT_TEAMS_PYTHON\" -m ...")
    if _MISSING_TOOL.search(raw):
        return (f"{kept}\n[agent-teams] the tool is not on the PATH of the "
                f"engine's environment. The interpreter of the engine is first "
                f"there ({os.path.dirname(os.path.abspath(sys.executable or ''))}) "
                "and is named by $AGENT_TEAMS_PYTHON; install the tool into that "
                "environment or name its full path in the criterion.")
    return kept


def working_directory(task: dict, project_root: Path) -> Path:
    ws = task.get("workspace_path")
    if ws and Path(ws).exists():
        return Path(ws)
    return Path(project_root).resolve()


def run_checks(task: dict, project_root: Path) -> list[CriterionResult]:
    """Run every command-backed acceptance criterion of the task."""
    results = []
    for criterion in task.get("acceptance", []):
        if not isinstance(criterion, dict):
            continue  # legacy string criteria are for the human/LLM gate
        if criterion.get("type") not in COMMAND_TYPES:
            continue
        command = criterion.get("verification", "")
        if not command:
            results.append(CriterionResult(
                criterion.get("id", "?"), criterion.get("type", ""), "",
                passed=False, exit_code=None,
                output="criterion has no verification command",
                required=criterion.get("required", True)))
            continue
        try:
            proc = subprocess.run(
                command, shell=True, cwd=str(working_directory(task,
                                                                project_root)),
                capture_output=True, text=True, timeout=CHECK_TIMEOUT_S,
                env=check_environment())
            raw = (proc.stdout + proc.stderr).strip()
            output = _cut_with_hint(raw) if proc.returncode != 0 else raw[:OUTPUT_LIMIT]
            results.append(CriterionResult(
                criterion.get("id", "?"), criterion.get("type", ""), command,
                passed=proc.returncode == 0, exit_code=proc.returncode,
                output=output,
                required=criterion.get("required", True)))
        except subprocess.TimeoutExpired:
            results.append(CriterionResult(
                criterion.get("id", "?"), criterion.get("type", ""), command,
                passed=False, exit_code=None,
                output=f"timed out after {CHECK_TIMEOUT_S}s",
                required=criterion.get("required", True)))
        except OSError as exc:
            results.append(CriterionResult(
                criterion.get("id", "?"), criterion.get("type", ""), command,
                passed=False, exit_code=None, output=str(exc),
                required=criterion.get("required", True)))
    return results


def forced_failures(task: dict, project_root: Path) -> tuple[list[str],
                                                              list[dict]]:
    """Everything that blocks a PASS: an empty result, write-set
    violations and failed required machine criteria. Returns (reasons,
    criterion results)."""
    reasons: list[str] = []
    meta = task.get("metadata", {})
    if meta.get("empty_result") and task.get("files_write"):
        # Nothing was delivered for the files the task promised. The
        # criteria are not run: on an unchanged base they would pass,
        # and a PASS on nothing is the one verdict the gate exists for.
        reasons.append(
            "the result is empty: the submission changes no file, the task "
            "promised " + ", ".join(task["files_write"]))
        return reasons, []
    for path in meta.get("workspace_violations", []):
        reasons.append(f"write outside files_write: {path}")
    results = run_checks(task, project_root)
    for result in results:
        if result.required and not result.passed:
            # What the check said is cut; the line of the engine that
            # follows it (which interpreter ran it) is kept whole. Seen on
            # a live team: cut at two hundred signs, the executor read
            # "Start the " and nothing more.
            body, sep, hint = result.output.partition("\n[agent-teams]")
            reason = (f"required criterion {result.id} failed "
                      f"(exit {result.exit_code}): {body.strip()[:200]}")
            if sep:
                reason += "\n[agent-teams]" + hint
            reasons.append(reason)
    return reasons, [r.to_dict() for r in results]


def _git(args: list[str], cwd: Path, *, check: bool = True
         ) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=180)
    if check and proc.returncode != 0:
        raise ExternalError(f"git {' '.join(args[:2])} failed: "
                            f"{proc.stderr.strip()[:300]}")
    return proc


def integration_base_of(project_root: Path, team: str) -> str:
    """The project HEAD an integration branch was built from."""
    return _git(["rev-parse", "HEAD"], project_root).stdout.strip()


def integration_branch_name(team: str) -> str:
    """The branch the results of a team are merged on."""
    return f"agent-teams/{team}/integration"


def merge_shas(project_root: Path, team_root: Path, team: str,
               shas: list[str], *, check_command: str = ""
               ) -> dict:
    """Integration gate over immutable accepted SHAs (hardening spec 5).

    Same contract as the former branch merge: a fresh integration
    branch and worktree, sequential merges, an optional check command;
    conflicts and failed checks change nothing that was accepted.
    ``check`` is what the check command said when one was given (its
    exit code and output, passed or failed) and ``None`` without one.
    """
    integration_branch = integration_branch_name(team)
    workspace = team_root / "integration" / "workspace"
    # The worktree holds a checkout ref: remove it before deleting the
    # branch, or the deletion silently fails and the recreate explodes.
    _git(["worktree", "remove", "--force", str(workspace)], project_root,
         check=False)
    _git(["branch", "-D", integration_branch], project_root, check=False)
    base = _git(["rev-parse", "HEAD"], project_root).stdout.strip()
    _git(["branch", integration_branch, base], project_root)
    _git(["worktree", "add", str(workspace), integration_branch], project_root)

    integrated: list[str] = []
    try:
        for sha in shas:
            proc = _git(["merge", "--no-edit", sha], workspace, check=False)
            if proc.returncode != 0:
                conflicts = _git(["diff", "--name-only", "--diff-filter=U"],
                                 workspace).stdout.split()
                _git(["merge", "--abort"], workspace, check=False)
                return {"ok": False, "integrated": integrated,
                        "conflicts": {"sha": sha,
                                      "files": [f.replace("\\", "/")
                                                for f in conflicts]},
                        "check": None, "workspace": str(workspace)}
            integrated.append(sha)
        check_result = None
        if check_command:
            try:
                proc = subprocess.run(check_command, shell=True,
                                      cwd=str(workspace), capture_output=True,
                                      text=True, timeout=CHECK_TIMEOUT_S,
                                      env=check_environment())
                raw = (proc.stdout + proc.stderr)
                output = _cut_with_hint(raw) if proc.returncode != 0 else raw[:OUTPUT_LIMIT]
                if proc.returncode != 0:
                    return {"ok": False, "integrated": integrated,
                            "conflicts": None,
                            "check": {"exit_code": proc.returncode,
                                      "output": output},
                            "workspace": str(workspace)}
                # A check that ran and passed is a fact of the integration
                # like one that failed. Until 2.1.0a7 nothing said it had
                # run, and the board, which never runs a check itself,
                # could not tell a merged result that passed one from one
                # that never had it.
                check_result = {"exit_code": 0, "output": output}
            except (subprocess.TimeoutExpired, OSError) as exc:
                check_result = {"exit_code": None, "output": str(exc)[:500]}
                return {"ok": False, "integrated": integrated, "conflicts": None,
                        "check": check_result, "workspace": str(workspace)}
        return {"ok": True, "integrated": integrated, "conflicts": None,
                "check": check_result, "workspace": str(workspace)}
    finally:
        pass


def merge_branches(project_root: Path, team_root: Path, team: str,
                   branches: list[str], *, check_command: str = ""
                   ) -> dict:
    """Integration gate: merge accepted branches into a fresh integration
    worktree, optionally run a check command there.

    Returns {"ok": bool, "integrated": [...], "conflicts": [...],
    "check": {...}, "workspace": path}. On any failure the integration
    branch is removed; accepted task branches are never touched.
    """
    integration_branch = integration_branch_name(team)
    workspace = team_root / "integration" / "workspace"
    _git(["branch", "-D", integration_branch], project_root, check=False)
    base = _git(["rev-parse", "HEAD"], project_root).stdout.strip()
    _git(["branch", integration_branch, base], project_root)
    _git(["worktree", "remove", "--force", str(workspace)], project_root,
         check=False)
    _git(["worktree", "add", str(workspace), integration_branch], project_root)

    integrated: list[str] = []
    try:
        for branch in branches:
            proc = _git(["merge", "--no-edit", branch], workspace, check=False)
            if proc.returncode != 0:
                conflicts = _git(["diff", "--name-only", "--diff-filter=U"],
                                 workspace).stdout.split()
                _git(["merge", "--abort"], workspace, check=False)
                return {"ok": False, "integrated": integrated,
                        "conflicts": {"branch": branch,
                                      "files": [f.replace("\\", "/")
                                                for f in conflicts]},
                        "check": None, "workspace": str(workspace)}
            integrated.append(branch)
        check_result = None
        if check_command:
            try:
                proc = subprocess.run(check_command, shell=True,
                                      cwd=str(workspace), capture_output=True,
                                      text=True, timeout=CHECK_TIMEOUT_S,
                                      env=check_environment())
                raw = (proc.stdout + proc.stderr)
                output = _cut_with_hint(raw) if proc.returncode != 0 else raw[:OUTPUT_LIMIT]
                if proc.returncode != 0:
                    return {"ok": False, "integrated": integrated,
                            "conflicts": None,
                            "check": {"exit_code": proc.returncode,
                                      "output": output},
                            "workspace": str(workspace)}
                # A check that ran and passed is a fact of the integration
                # like one that failed. Until 2.1.0a7 nothing said it had
                # run, and the board, which never runs a check itself,
                # could not tell a merged result that passed one from one
                # that never had it.
                check_result = {"exit_code": 0, "output": output}
            except (subprocess.TimeoutExpired, OSError) as exc:
                check_result = {"exit_code": None, "output": str(exc)[:500]}
                return {"ok": False, "integrated": integrated, "conflicts": None,
                        "check": check_result, "workspace": str(workspace)}
        return {"ok": True, "integrated": integrated, "conflicts": None,
                "check": check_result, "workspace": str(workspace)}
    finally:
        pass


def cleanup_integration(project_root: Path, team_root: Path, team: str,
                        *, keep_branch: bool) -> None:
    workspace = team_root / "integration" / "workspace"
    _git(["worktree", "remove", "--force", str(workspace)], project_root,
         check=False)
    if not keep_branch:
        _git(["branch", "-D", f"agent-teams/{team}/integration"],
             project_root, check=False)


def apply_integration(project_root: Path, team: str) -> dict:
    """Merge the integration branch into the project's current branch."""
    proc = _git(["merge", "--no-edit", f"agent-teams/{team}/integration"],
                project_root, check=False)
    if proc.returncode != 0:
        _git(["merge", "--abort"], project_root, check=False)
        raise ExternalError(
            "applying the integration branch failed, the merge was aborted: "
            f"{proc.stderr.strip()[:300]}")
    return {"applied": True}
