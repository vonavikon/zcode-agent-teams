"""Quality gate (spec sections 9 and 11): machine checks and the
integration gate."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from agent_teams import engine, quality
from agent_teams.errors import ExternalError, StateRejected


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


@pytest.fixture
def git_project(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / ".gitkeep").write_text("", encoding="utf-8")
    (tmp_path / ".gitignore").write_text(".agent-teams/\n", encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "test")
    (tmp_path / "README.md").write_text("base\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def pass_ok(project, team, tid, lead, by="v", reason="test acceptance"):
    return engine.op_verify(project, team, tid, "pass", "", lead, by=by,
                            override_reason=reason)


def init_team(project, tasks):
    spec_file = project / "spec.json"
    spec_file.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")
    created = engine.op_init(project, "t", spec_file)
    git(project, "add", "-A")
    git(project, "commit", "-qm", "team spec")
    return created


def checked_task(tid, command, **kw):
    base = {"id": tid, "title": f"title {tid}", "assignee": "w1",
            "files_read": [], "files_write": [f"out/{tid}.md"],
            "acceptance": [
                {"id": "AC-1", "description": "machine check",
                 "type": "test", "verification": command},
                {"id": "AC-2", "description": "human judgement",
                 "type": "code_review"},
            ],
            "deps": []}
    base.update(kw)
    return base


def complete(project, tid, assignee="w1"):
    claim = engine.op_claim(project, "t", tid, assignee)
    ws = Path(claim.get("workspace", project))
    target = ws / "out" / f"{tid}.md"
    if target.parent != ws:
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"work {tid}\n", encoding="utf-8")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", f"work {tid}")
    engine.op_submit(project, "t", tid, assignee, claim["execution_token"])
    return claim


class TestMachineGate:
    def test_pass_blocked_by_failing_required_criterion(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 3")])
        lead = created["lead_token"]
        complete(git_project, "a")
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "in_progress"  # forced FAIL
        messages = engine.op_read(git_project, "t", "w1")
        assert "Quality Gate override" in messages[0]["text"]
        assert "AC-1" in messages[0]["text"]
        report = engine.op_inspect(git_project, "t", "a")
        attempt = report["attempts"][0]
        assert attempt["verdict"] == "fail"
        assert "Quality Gate override" in attempt["feedback"]

    def test_the_hint_reaches_the_executor_whole_through_the_gate(self, git_project):
        """Seen on a live team: the reason of the forced failure was cut at
        two hundred signs, in the middle of the line that says which
        interpreter to name; the executor read "Start the " and no more."""
        created = init_team(git_project, [
            checked_task("a", "python3 -c \"import no_such_module_zz\"")])
        lead = created["lead_token"]
        complete(git_project, "a")
        assert pass_ok(git_project, "t", "a", lead)["status"] == "in_progress"
        end = "name that interpreter in the criterion: \"$AGENT_TEAMS_PYTHON\" -m ..."
        assert engine.op_read(git_project, "t", "w1")[0]["text"].rstrip().endswith(end)
        assert engine.op_inspect(git_project, "t", "a")["attempts"][0]["feedback"] \
            .rstrip().endswith(end)

    def test_pass_allowed_when_machine_green(self, git_project):
        (git_project / "check.py").write_text(
            "import sys\nsys.exit(0)\n", encoding="utf-8")
        git(git_project, "add", "-A")
        git(git_project, "commit", "-qm", "check")
        created = init_team(git_project,
                            [checked_task("a", "python3 check.py")])
        lead = created["lead_token"]
        complete(git_project, "a")
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "completed"

    def test_optional_criterion_does_not_block(self, git_project):
        task_spec = checked_task("a", "exit 3")
        task_spec["acceptance"][0]["required"] = False
        created = init_team(git_project, [task_spec])
        lead = created["lead_token"]
        complete(git_project, "a")
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "completed"

    def test_violation_blocks_pass(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        claim = engine.op_claim(git_project, "t", "a", "w1")
        ws = Path(claim["workspace"])
        (ws / "out" / "a.md").write_text("ok\n", encoding="utf-8")
        (ws / "evil.txt").write_text("outside\n", encoding="utf-8")
        git(ws, "add", "-A")
        git(ws, "commit", "-qm", "work")
        engine.op_submit(git_project, "t", "a", "w1", claim["execution_token"])
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "in_progress"
        messages = engine.op_read(git_project, "t", "w1")
        assert "write outside files_write: evil.txt" in messages[0]["text"]

    def test_command_runs_in_task_workspace(self, git_project):
        (git_project / "check.py").write_text(
            "import sys, pathlib\n"
            "ok = pathlib.Path('out/a.md').exists()\n"
            "sys.exit(0 if ok else 5)\n", encoding="utf-8")
        git(git_project, "add", "-A")
        git(git_project, "commit", "-qm", "check")
        created = init_team(git_project,
                            [checked_task("a", "python3 check.py")])
        lead = created["lead_token"]
        complete(git_project, "a")  # writes out/a.md in the workspace
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "completed"


class TestIntegrationGate:
    def test_successful_integration(self, git_project):
        created = init_team(git_project, [
            checked_task("a", "exit 0"), checked_task("b", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a", "w1")
        pass_ok(git_project, "t", "a", lead)
        complete(git_project, "b", "w1")
        pass_ok(git_project, "t", "b", lead)

        (git_project / "itest.py").write_text(
            "import sys, pathlib\n"
            "sys.exit(0 if pathlib.Path('out/b.md').exists() else 9)\n",
            encoding="utf-8")
        git(git_project, "add", "-A")
        git(git_project, "commit", "-qm", "itest")

        result = engine.op_integrate(git_project, "t", lead,
                                     check_command="python3 itest.py")
        assert result["ok"] is True
        merged_shas = {entry["sha"] for entry in result["merged"]}
        assert len(merged_shas) == 2
        # the merged tree has both tasks' files
        ws = Path(result["workspace"])
        assert (ws / "out" / "a.md").exists()
        assert (ws / "out" / "b.md").exists()
        # nothing applied to the project yet: the run waits for apply
        status = engine.op_status(git_project, "t")
        assert status["run"]["status"] == "apply_pending"
        assert not (git_project / "out" / "a.md").exists()
        applied = engine.op_apply(git_project, "t", lead)
        assert applied == {"applied": True, "run": "finished"}
        assert (git_project / "out" / "a.md").exists()
        assert engine.op_status(git_project, "t")["run"]["status"] == "finished"

    def test_apply_merges_into_project(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a", "w1")
        pass_ok(git_project, "t", "a", lead)
        result = engine.op_integrate(git_project, "t", lead, apply=True)
        assert result["applied"] is True
        assert (git_project / "out" / "a.md").exists()

    def test_conflict_stops_integration(self, git_project):
        # two tasks on the same file: allowed explicitly, run in parallel,
        # guaranteed merge conflict
        spec = {"config": {"allow_write_overlaps": True,
                           "allow_write_overlaps_reason": "test conflict"},
                "tasks": [checked_task("a", "exit 0",
                                       files_write=["out/shared.md"]),
                          checked_task("b", "exit 0",
                                       files_write=["out/shared.md"])]}
        spec_file = git_project / "spec.json"
        spec_file.write_text(json.dumps(spec), encoding="utf-8")
        created = engine.op_init(git_project, "t", spec_file)
        lead = created["lead_token"]
        for tid, text in (("a", "version A\n"), ("b", "version B\n")):
            claim = engine.op_claim(git_project, "t", tid, "w1")
            ws = Path(claim["workspace"])
            (ws / "out" / "shared.md").write_text(text, encoding="utf-8")
            git(ws, "add", "-A")
            git(ws, "commit", "-qm", tid)
            engine.op_submit(git_project, "t", tid, "w1",
                             claim["execution_token"])
            pass_ok(git_project, "t", tid, lead)
        result = engine.op_integrate(git_project, "t", lead)
        assert result["ok"] is False
        assert result["conflicts"]["files"] == ["out/shared.md"]
        assert result["conflicts"]["sha"]
        # the run stops at integration_failed: the team is not completed
        status = engine.op_status(git_project, "t")
        assert status["run"]["status"] == "integration_failed"
        # and the project branch is untouched
        assert not (git_project / "out" / "shared.md").exists()

    @pytest.mark.parametrize("name", [
        pytest.param("shared file.md", id="space"),
        pytest.param("отчёт.md", id="cyrillic"),
        pytest.param('a"b.md', id="quote"),
        pytest.param(" spacé md .txt", id="accent-and-spaces")])
    def test_a_conflicting_file_is_named_whatever_its_name_holds(
            self, git_project, name):
        """The list of conflicting files used to be read line by line:
        git quotes a name that holds a space, a quote or a letter outside
        ASCII, so "out/shared file.md" came out as two files and a
        Cyrillic name as octal escapes with a slash for every backslash."""
        target = "out/" + name
        spec = {"config": {"allow_write_overlaps": True,
                           "allow_write_overlaps_reason": "test conflict"},
                "tasks": [checked_task("a", "exit 0", files_write=[target]),
                          checked_task("b", "exit 0", files_write=[target])]}
        spec_file = git_project / "spec.json"
        spec_file.write_text(json.dumps(spec), encoding="utf-8")
        lead = engine.op_init(git_project, "t", spec_file)["lead_token"]
        for tid, text in (("a", "version A\n"), ("b", "version B\n")):
            claim = engine.op_claim(git_project, "t", tid, "w1")
            ws = Path(claim["workspace"])
            (ws / target).write_text(text, encoding="utf-8")
            git(ws, "add", "-A")
            git(ws, "commit", "-qm", tid)
            engine.op_submit(git_project, "t", tid, "w1",
                             claim["execution_token"])
            pass_ok(git_project, "t", tid, lead)
        result = engine.op_integrate(git_project, "t", lead)
        assert result["ok"] is False
        assert result["conflicts"]["files"] == [target]

    def test_the_base_is_the_one_the_integration_was_built_on(self, git_project):
        """The base of the integration used to be read again after the
        check command had run: a check that moved the project's HEAD made
        the run record the new HEAD as its base, and the guard against a
        moved base never fired."""
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a", "w1")
        pass_ok(git_project, "t", "a", lead)
        base = git(git_project, "rev-parse", "HEAD").strip()

        moves_head = f'git -C "{git_project}" commit --allow-empty -qm moved'
        result = engine.op_integrate(git_project, "t", lead,
                                     check_command=moves_head)

        assert result["ok"] is True
        assert git(git_project, "rev-parse", "HEAD").strip() != base
        with pytest.raises(StateRejected, match="APPLY_REJECTED_BASE_MOVED"):
            engine.op_apply(git_project, "t", lead)

    def test_failed_check_stops_integration(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a", "w1")
        pass_ok(git_project, "t", "a", lead)
        result = engine.op_integrate(git_project, "t", lead,
                                     check_command="exit 7")
        assert result["ok"] is False
        assert result["check"]["exit_code"] == 7
        status = engine.op_status(git_project, "t")
        assert status["run"]["status"] == "integration_failed"

    def test_incomplete_team_rejected(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        with pytest.raises(StateRejected, match="not completed"):
            engine.op_integrate(git_project, "t", lead)

    def test_lead_token_required(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        with pytest.raises(Exception):
            engine.op_integrate(git_project, "t", "forged")

    def test_shared_mode_finishes_without_merge(self, tmp_path):
        (tmp_path / "out").mkdir()
        spec = {"tasks": [{
            "id": "a", "title": "t", "assignee": "w1", "files_write": [],
            "acceptance": ["done"], "deps": []}]}
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps(spec), encoding="utf-8")
        created = engine.op_init(tmp_path, "t", spec_file)
        lead = created["lead_token"]
        claim = engine.op_claim(tmp_path, "t", "a", "w1")
        engine.op_submit(tmp_path, "t", "a", "w1", claim["execution_token"])
        pass_ok(tmp_path, "t", "a", lead)
        result = engine.op_integrate(tmp_path, "t", lead)
        assert result == {"ok": True, "mode": "shared", "applied": False}
        assert engine.op_status(tmp_path, "t")["run"]["status"] == "finished"


class TestTheEnvironmentOfACheck:
    """A criterion runs with the interpreter of the engine (spec 9).

    Found while running a real team: the engine was started from an
    environment with pytest in it, the criterion said ``python -m
    pytest``, and the machine's own python3 (without pytest) ran it.

    Every check here is Python in double quotes with single-quoted
    strings, which reads the same in a POSIX shell and in cmd.exe.
    """

    PROBE = ("python -c \"import sys, os; print(os.path.realpath(sys.executable)); "
             "print(os.path.realpath(os.environ['AGENT_TEAMS_PYTHON'])); "
             "print(os.environ['PATH'].split(os.pathsep)[0])\"")
    HOME = ("python -c \"import os; print('home=' + (os.environ.get('HOME') "
            "or os.environ.get('USERPROFILE') or ''))\"")

    def run(self, command: str) -> dict:
        task = {"acceptance": [{"id": "AC-1", "type": "test", "verification": command}]}
        return quality.run_checks(task, Path.cwd())[0].to_dict()

    def test_the_engine_s_interpreter_is_first_on_path_and_named(self):
        folder = os.path.dirname(os.path.abspath(sys.executable))
        beside = os.path.join(folder, "python" + (".exe" if os.name == "nt" else ""))
        if not os.path.exists(beside):
            pytest.skip("the interpreter of the engine is not named python")
        result = self.run(self.PROBE)
        assert result["passed"] is True, result["output"]
        real = os.path.realpath(beside)
        assert result["output"].splitlines() == [real, real, folder]

    def test_the_environment_of_the_caller_is_kept(self):
        home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
        result = self.run(self.HOME)
        assert result["passed"] is True, result["output"]
        assert result["output"] == f"home={home}"

    def test_a_missing_module_is_explained(self):
        result = self.run("python -c \"import no_such_module_zz\"")
        assert result["passed"] is False and result["exit_code"] == 1
        output, hint = result["output"].split("[agent-teams]")
        assert "No module named" in output
        assert "'no_such_module_zz'" in hint and "$AGENT_TEAMS_PYTHON" in hint
        assert sys.executable in hint

    def test_a_missing_tool_is_explained(self):
        result = self.run("no-such-tool-zz --version")
        assert result["passed"] is False
        assert "[agent-teams]" in result["output"]
        assert "$AGENT_TEAMS_PYTHON" in result["output"]

    def test_nothing_is_added_to_a_check_that_failed_for_its_own_reason(self):
        failed = self.run("python -c \"import sys; print('No module named something'); sys.exit(3)\"")
        assert failed["exit_code"] == 3 and "[agent-teams]" in failed["output"]
        other = self.run("python -c \"import sys; print('assert 1 == 2'); sys.exit(1)\"")
        assert other["output"] == "assert 1 == 2"
        passed = self.run("python -c \"print('No module named something')\"")
        assert passed["passed"] is True and "[agent-teams]" not in passed["output"]

    def test_the_words_of_every_shell_are_understood(self):
        # The same failure, as each shell words it: dash (the sh of Ubuntu
        # and Debian; CI found this one), cmd.exe, bash, zsh.
        for raw in ("/bin/sh: 1: no-such-tool-zz: not found",
                    "sh: no-such-tool-zz: not found",
                    "'NO-SUCH-TOOL' is not recognized as an internal or external command",
                    "/bin/sh: line 1: no-such-tool-zz: command not found",
                    "zsh: command not found: no-such-tool-zz"):
            assert "[agent-teams]" in quality._cut_with_hint(raw), raw
        # A failure of the check itself is not read as a missing tool.
        for raw in ("assert 1 == 2", "Error: file not found in the archive: notes.txt",
                    "HTTPError: 404 Client Error: Not Found"):
            assert quality._cut_with_hint(raw) == raw, raw

    def test_the_hint_survives_a_long_output(self):
        result = self.run("python -c \"print('x' * 5000); import no_such_module_zz\"")
        kept, hint = result["output"].split("\n[agent-teams]")
        assert len(kept) == 2000 and "$AGENT_TEAMS_PYTHON" in hint

    def test_a_check_that_passed_is_kept_as_a_fact(self, git_project):
        """Seen on a live team: a merge with no check command and one with
        a check that passed left the same record, so the board could say
        nothing about either."""
        from agent_teams import dashboard_data
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a")
        pass_ok(git_project, "t", "a", lead)

        def story() -> str:
            return dashboard_data.snapshot(git_project, "t", lang="ru")["integration"]["story"]

        plain = engine.op_integrate(git_project, "t", lead)
        assert plain["ok"] is True and plain["check"] is None
        assert story() == ("Отдельные результаты объединены в один. "
                           "Осталось подтвердить применение изменений к проекту.")
        # The integration that stands now decides: this one had a check.
        checked = engine.op_integrate(git_project, "t", lead,
                                      check_command="python -c \"print('66 passed')\"")
        assert checked["ok"] is True
        assert checked["check"] == {"exit_code": 0, "output": "66 passed\n"}
        assert story() == ("Отдельные результаты объединены в один и прошли итоговую проверку. "
                           "Осталось подтвердить применение изменений к проекту.")

    def test_the_integration_check_runs_in_the_same_environment(self, git_project):
        created = init_team(git_project, [checked_task("a", "exit 0")])
        lead = created["lead_token"]
        complete(git_project, "a", "w1")
        pass_ok(git_project, "t", "a", lead)
        # The check says what it saw and fails on purpose: only a failed
        # check hands its output back.
        result = engine.op_integrate(git_project, "t", lead,
                                     check_command="python -c \"import os, sys; "
                                                   "print('interpreter=' + os.environ['AGENT_TEAMS_PYTHON']); "
                                                   "sys.exit(5)\"")
        assert result["ok"] is False and result["check"]["exit_code"] == 5
        assert result["check"]["output"].splitlines() == [f"interpreter={sys.executable}"]


class TestAnEmptyResult:
    """A submission that changes no file is not a result (spec 9).

    Found while running a real team: a criterion that existed before
    the task passed on a hand-over pinned to the base with no work in
    it, and the lead accepted the stage by decision.
    """

    def empty_hand_over(self, project, tid="a", **task_kw):
        created = init_team(project, [task(tid, **task_kw)])
        claim = engine.op_claim(project, "t", tid, "w1")
        git(Path(claim["workspace"]), "commit", "-q", "--allow-empty", "-m", "nothing")
        handed = engine.op_submit(project, "t", tid, "w1", claim["execution_token"])
        return created["lead_token"], claim, handed

    def test_the_hand_over_says_it_and_the_gate_refuses_the_pass(self, git_project, tmp_path):
        marker = tmp_path / "the-criterion-ran"
        lead, claim, handed = self.empty_hand_over(
            git_project, acceptance=[
                {"id": "AC-1", "description": "machine check", "type": "test",
                 "verification": "python -c \"import pathlib; pathlib.Path(r'" + str(marker)
                                 + "').touch()\""}])
        assert handed["status"] == "awaiting_verification"
        assert handed["empty"] is True and handed["changed_files"] == 0
        assert handed["warning"].startswith("the result is empty: the submission changes no file")
        assert "out/a.md" in handed["warning"]
        outcome = pass_ok(git_project, "t", "a", lead)
        assert outcome["status"] == "in_progress"
        notes = engine.op_read(git_project, "t", "w1")
        assert "the result is empty" in notes[0]["text"]
        # The criteria were not run: on an unchanged base they would pass.
        assert not marker.exists()
        report = engine.op_inspect(git_project, "t", "a")
        assert report["attempts"][0]["verdict"] == "fail"
        with sqlite3.connect(git_project / ".agent-teams" / "t" / "state.db") as conn:
            stored = json.loads(conn.execute(
                "SELECT report_json FROM verification_attempts").fetchone()[0])
        assert stored["machine"] == []
        assert stored["forced_failures"] == ["the result is empty: the submission changes "
                                             "no file, the task promised out/a.md"]
        assert engine.op_status(git_project, "t")["tasks"][0]["status"] == "in_progress"

    def test_the_board_says_it_in_its_simple_level_too(self, git_project):
        from agent_teams import dashboard_data
        lead, claim, handed = self.empty_hand_over(git_project)
        assert handed["empty"] is True
        snap = dashboard_data.snapshot(git_project, "t", lang="ru")
        [line] = [e for e in snap["events"] if e["type"] == "task_submitted"]
        assert line["detail"] == "результат пуст: ни один файл не изменён"

    def test_work_delivered_later_clears_it(self, git_project):
        lead, claim, handed = self.empty_hand_over(git_project)
        assert handed["empty"] is True
        assert pass_ok(git_project, "t", "a", lead)["status"] == "in_progress"
        (Path(claim["workspace"]) / "out" / "a.md").write_text("the work\n", encoding="utf-8")
        git(Path(claim["workspace"]), "add", "-A")
        git(Path(claim["workspace"]), "commit", "-qm", "work")
        again = engine.op_submit(git_project, "t", "a", "w1", claim["execution_token"])
        assert "empty" not in again and "warning" not in again
        assert again["changed_files"] == 1
        assert pass_ok(git_project, "t", "a", lead)["status"] == "completed"

    def test_a_task_that_promises_no_file_is_not_judged_so(self, git_project):
        lead, _claim, handed = self.empty_hand_over(git_project, files_write=[])
        assert "empty" not in handed
        assert pass_ok(git_project, "t", "a", lead)["status"] == "completed"

    def test_shared_mode_has_no_snapshot_to_be_empty(self, tmp_path):
        (tmp_path / "out").mkdir()
        spec = tmp_path / "spec.json"
        spec.write_text(json.dumps({"config": {"workspace": "shared"},
                                    "tasks": [task("a")]}), encoding="utf-8")
        lead = engine.op_init(tmp_path, "t", spec)["lead_token"]
        claim = engine.op_claim(tmp_path, "t", "a", "w1")
        handed = engine.op_submit(tmp_path, "t", "a", "w1", claim["execution_token"])
        assert "empty" not in handed and "commit_sha" not in handed
        assert pass_ok(tmp_path, "t", "a", lead)["status"] == "completed"

    def test_the_feed_line_says_it(self, git_project):
        from agent_teams import i18n, viewmodel
        self.empty_hand_over(git_project)
        with sqlite3.connect(git_project / ".agent-teams" / "t" / "state.db") as conn:
            conn.row_factory = sqlite3.Row
            event = dict(conn.execute("SELECT * FROM events WHERE event_type = 'task_submitted'"
                                      " ORDER BY seq DESC LIMIT 1").fetchone())
        event["metadata"] = json.loads(event["metadata_json"])
        with i18n.use("ru"):
            line = viewmodel.event_view(event)
        assert line["detail"] == "результат пуст: ни один файл не изменён"
        assert engine.op_status(git_project, "t")["tasks"][0]["status"] == "awaiting_verification"


def task(tid, **kw):
    base = {"id": tid, "title": f"title {tid}", "assignee": "w1",
            "files_read": [], "files_write": [f"out/{tid}.md"],
            "acceptance": ["done"], "deps": []}
    base.update(kw)
    return base
