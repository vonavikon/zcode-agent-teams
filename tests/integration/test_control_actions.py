"""Control from the board (v2.1 spec 17): the owner asks, the engine does.

The rules under test:

- the lead token lives in the memory of the board's process: it is in
  no response and in no page;
- without it the board stays read-only, and a POST is refused like any
  other write method;
- a request from another origin is refused;
- every action goes through the engine, under its lock and with its
  checks: a pause stops new starts and nothing else; a stage cancelled
  in work is fenced; an action with consequences needs a confirmation.
"""
from __future__ import annotations

import http.client
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from agent_teams import engine
from agent_teams.dashboard_server import serve
from agent_teams.errors import PermissionDenied, StateRejected, UsageError

SCRIPTS = Path(__file__).resolve().parents[2] / \
    "plugins/agent-teams/skills/agent-teams/scripts"
TEAM = SCRIPTS / "team.py"


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def spec_file(root: Path) -> Path:
    spec = {"tasks": [
        {"id": "a", "title": "Собрать отчёт", "assignee": "w1", "files_write": ["out/a.md"],
         "acceptance": ["готово"], "deps": []},
        {"id": "b", "title": "Проверить отчёт", "assignee": "w2", "files_write": ["out/b.md"],
         "acceptance": ["проверено"], "deps": []},
        {"id": "c", "title": "Оценить риски", "assignee": "w1", "files_write": ["out/c.md"],
         "acceptance": ["риски"], "deps": []}]}
    path = root / "spec.json"
    path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def team(tmp_path):
    """A git-backed team: an attempt gets a worktree that can be fenced."""
    (tmp_path / "out").mkdir()
    # The spec and the team's directory are not part of the project: apply
    # refuses a project with uncommitted changes.
    (tmp_path / ".gitignore").write_text(".agent-teams/\nspec.json\n", encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@e.i")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "out" / ".gitkeep").write_text("", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    created = engine.op_init(tmp_path, "t", spec_file(tmp_path))
    return {"root": tmp_path, "lead": created["lead_token"],
            "db": tmp_path / ".agent-teams" / "t" / "state.db"}


def deliver(team: dict, claim: dict, task_id: str, text: str) -> None:
    workspace = Path(claim["workspace"])
    (workspace / "out" / f"{task_id}.md").write_text(text, encoding="utf-8")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-qm", "work")


def task_row(team: dict, task_id: str) -> dict:
    with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT status, owner, execution_token_hash, workspace_path,"
                                 " attempt, metadata_json FROM tasks WHERE id = ?",
                                 (task_id,)).fetchone())


def events(team: dict, kind: str) -> list[dict]:
    with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT metadata_json FROM events WHERE event_type = ? ORDER BY seq",
                            (kind,)).fetchall()
    return [json.loads(row[0]) for row in rows]


def run_row(team: dict) -> dict:
    with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT status, metadata_json FROM runs ORDER BY number DESC"
                                 " LIMIT 1").fetchone())


class TestPause:
    def test_a_pause_stops_new_starts_and_nothing_else(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        result = engine.op_pause(team["root"], "t", team["lead"])
        assert result == {"team": "t", "paused": True, "already": False,
                          "paused_at": result["paused_at"]}
        assert json.loads(run_row(team)["metadata_json"])["paused_at"] == result["paused_at"]
        # A new start is refused before anything is made for it.
        with pytest.raises(StateRejected, match="PAUSED"):
            engine.op_claim(team["root"], "t", "b", "w2")
        assert task_row(team, "b")["status"] == "pending"
        assert not (team["root"] / ".agent-teams" / "t" / "tasks" / "b").exists()
        # The attempt that was already running is not stopped.
        engine.op_heartbeat(team["root"], "t", "w1", claim["execution_token"])
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        assert task_row(team, "a")["status"] == "awaiting_verification"
        # The lead resumes, and the new start goes.
        assert engine.op_resume(team["root"], "t", team["lead"]) == {
            "team": "t", "paused": False, "already": False, "paused_at": result["paused_at"]}
        assert "paused_at" not in json.loads(run_row(team)["metadata_json"])
        engine.op_claim(team["root"], "t", "b", "w2")
        assert task_row(team, "b")["status"] == "in_progress"

    def test_it_is_idempotent_and_in_the_journal(self, team):
        first = engine.op_pause(team["root"], "t", team["lead"])
        again = engine.op_pause(team["root"], "t", team["lead"])
        assert again["already"] is True and len(events(team, "run_paused")) == 1
        assert events(team, "run_paused")[0]["reason"] == "paused by the lead"
        engine.op_pause(team["root"], "t", team["lead"], "owner asked")
        assert len(events(team, "run_paused")) == 1      # a paused team is not paused twice
        assert first["paused_at"] == json.loads(run_row(team)["metadata_json"])["paused_at"]
        assert engine.op_resume(team["root"], "t", team["lead"])["already"] is False
        assert engine.op_resume(team["root"], "t", team["lead"]) == {
            "team": "t", "paused": False, "already": True, "paused_at": None}
        assert len(events(team, "run_resumed")) == 1
        assert events(team, "run_resumed")[0]["paused_at"] == first["paused_at"]

    def test_only_the_lead_pauses_and_only_a_team_in_work(self, team):
        with pytest.raises(PermissionDenied):
            engine.op_pause(team["root"], "t", "not-the-token")
        with pytest.raises(PermissionDenied):
            engine.op_resume(team["root"], "t", None)
        # A finished run has nothing to pause.
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        for task_id, by in (("b", "w2"), ("c", "w1")):
            engine.op_cancel(team["root"], "t", task_id, team["lead"])
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"], override_reason="demo")
        # The two cancelled stages are not in the way of what was accepted.
        engine.op_integrate(team["root"], "t", team["lead"], apply=True)
        assert run_row(team)["status"] == "finished"
        with pytest.raises(StateRejected, match="nothing to pause"):
            engine.op_pause(team["root"], "t", team["lead"])

    def test_the_command_line_refuses_a_claim_with_exit_code_2(self, team):
        engine.op_pause(team["root"], "t", team["lead"])
        proc = subprocess.run(
            [sys.executable, str(TEAM), "claim", "--team", "t", "--task", "a", "--by", "w1",
             "--project-root", str(team["root"])],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert proc.returncode == 2
        assert "PAUSED" in proc.stderr
        resumed = subprocess.run(
            [sys.executable, str(TEAM), "resume", "--team", "t", "--lead-token", team["lead"],
             "--project-root", str(team["root"]), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert resumed.returncode == 0 and json.loads(resumed.stdout)["paused"] is False
        plain = subprocess.run(
            [sys.executable, str(TEAM), "resume", "--team", "t", "--lead-token", team["lead"],
             "--project-root", str(team["root"])],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert plain.returncode == 0 and plain.stdout.strip() == "OK team t is not paused"


class TestCancel:
    def test_a_stage_in_work_is_cancelled_and_its_attempt_fenced(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        workspace = Path(claim["workspace"])
        assert workspace.exists()
        result = engine.op_cancel(team["root"], "t", "a", team["lead"], "owner asked")
        assert result["status"] == "cancelled" and result["fenced"] is True
        assert Path(result["quarantine"]).exists()
        row = task_row(team, "a")
        assert row["status"] == "cancelled" and row["execution_token_hash"] is None
        assert row["workspace_path"] is None
        assert json.loads(row["metadata_json"])["quarantine_dir"] == result["quarantine"]
        # The attempt is dead: its token submits nothing any more.
        with pytest.raises(Exception, match="token"):
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        # The specialist is free.
        with sqlite3.connect(team["db"]) as conn:
            agent = conn.execute("SELECT status, current_task FROM agents WHERE id = 'w1'").fetchone()
        assert tuple(agent) == ("idle", None)
        cancelled = events(team, "task_cancelled")[-1]
        assert cancelled["from"] == "in_progress" and cancelled["initiator"] == "lead"
        assert cancelled["reason"] == "owner asked"
        # The attempt's whole workspace was moved aside, as it was: this
        # one had written nothing yet.
        assert list((Path(result["quarantine"]) / "workspace").iterdir())        # moved, not deleted
        assert not (Path(result["quarantine"]) / "workspace" / "out" / "a.md").exists()
        assert not workspace.exists()

    def test_a_stage_on_check_can_be_cancelled_too(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        result = engine.op_cancel(team["root"], "t", "a", team["lead"])
        assert result["fenced"] is True
        # What the attempt wrote is kept for salvage, and only there.
        kept = Path(result["quarantine"]) / "workspace" / "out" / "a.md"
        assert kept.read_text(encoding="utf-8") == "отчёт\n"

    def test_a_pending_stage_is_closed_as_before(self, team):
        result = engine.op_cancel(team["root"], "t", "b", team["lead"])
        assert result == {"task": "b", "status": "cancelled", "fenced": False, "quarantine": None}
        assert task_row(team, "b")["status"] == "cancelled"

    def test_only_the_lead_cancels_and_never_a_closed_stage(self, team):
        with pytest.raises(PermissionDenied):
            engine.op_cancel(team["root"], "t", "b", "")
        engine.op_cancel(team["root"], "t", "b", team["lead"])
        with pytest.raises(StateRejected):
            engine.op_cancel(team["root"], "t", "b", team["lead"])
        with pytest.raises(Exception, match="not found"):
            engine.op_cancel(team["root"], "t", "nobody", team["lead"])


class TestAbort:
    def two_in_work_and_one_pending(self, team: dict) -> dict:
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        other = engine.op_claim(team["root"], "t", "b", "w2")
        deliver(team, other, "b", "проверка\n")
        engine.op_submit(team["root"], "t", "b", "w2", other["execution_token"])
        return {"a": claim, "b": other}

    def test_every_stage_not_finished_is_cancelled_and_the_run_is_closed(self, team):
        claims = self.two_in_work_and_one_pending(team)
        before = run_row(team)
        assert before["status"] == "active"
        result = engine.op_abort(team["root"], "t", team["lead"], "the owner changed their mind")
        assert result["status"] == "aborted" and result["reason"] == "the owner changed their mind"
        assert sorted(result["cancelled"]) == ["a", "b", "c"]
        assert sorted(result["fenced"]) == ["a", "b"]
        assert sorted(result["quarantine"]) == ["a", "b"]
        for task_id in ("a", "b", "c"):
            row = task_row(team, task_id)
            assert row["status"] == "cancelled", task_id
            assert row["execution_token_hash"] is None, task_id
            assert row["workspace_path"] is None, task_id
        # What the attempt on check had written is kept for salvage, and only there.
        kept = Path(result["quarantine"]["b"]) / "workspace" / "out" / "b.md"
        assert kept.read_text(encoding="utf-8") == "проверка\n"
        assert not Path(claims["a"]["workspace"]).exists()
        with sqlite3.connect(team["db"]) as conn:
            agents = conn.execute("SELECT id, status, current_task FROM agents ORDER BY id").fetchall()
        assert [tuple(a) for a in agents] == [("w1", "idle", None), ("w2", "idle", None)]
        # The run is closed, and nothing starts in it any more.
        after = run_row(team)
        assert after["status"] == "aborted"
        with sqlite3.connect(team["db"]) as conn:
            finished_at = conn.execute(
                "SELECT finished_at FROM runs ORDER BY number DESC LIMIT 1").fetchone()[0]
        assert finished_at
        cancelled = events(team, "task_cancelled")
        assert len(cancelled) == 3
        assert {e["from"] for e in cancelled} == {"in_progress", "awaiting_verification", "pending"}
        assert {e["reason"] for e in cancelled} == {"the owner changed their mind"}
        stopped, = events(team, "team_aborted")
        assert stopped == {"reason": "the owner changed their mind",
                           "cancelled": stopped["cancelled"]}
        assert sorted(stopped["cancelled"]) == ["a", "b", "c"]
        with pytest.raises(StateRejected, match="not in work"):
            engine.op_pause(team["root"], "t", team["lead"])
        with pytest.raises(StateRejected, match="not in work"):
            engine.op_abort(team["root"], "t", team["lead"], "again")
        with pytest.raises(Exception):
            engine.op_claim(team["root"], "t", "c", "w1")
        with pytest.raises(Exception):
            engine.op_verify(team["root"], "t", "b", "pass", "", team["lead"],
                             override_reason="late")
        with pytest.raises(Exception, match="token"):
            engine.op_submit(team["root"], "t", "b", "w2", claims["b"]["execution_token"])
        # The mirrors say the same as the database.
        mirror = json.loads((team["root"] / ".agent-teams" / "t" / "tasks.json")
                            .read_text(encoding="utf-8"))
        assert [t["status"] for t in mirror["tasks"]] == ["cancelled"] * 3

    def test_nothing_new_starts_between_the_decision_and_the_fencing(self, team):
        """A specialist that hands its result in a moment after the stop is
        refused by the state, not by a lock it never took."""
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_abort(team["root"], "t", team["lead"])
        with pytest.raises(Exception, match="token"):
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        assert task_row(team, "a")["status"] == "cancelled"

    def test_what_was_accepted_stays_and_can_still_be_merged(self, team):
        from agent_teams import viewmodel
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"], override_reason="read")
        engine.op_claim(team["root"], "t", "b", "w2")
        result = engine.op_abort(team["root"], "t", team["lead"])
        assert sorted(result["cancelled"]) == ["b", "c"] and result["fenced"] == ["b"]
        assert task_row(team, "a")["status"] == "completed"
        from agent_teams import dashboard_data
        snap = dashboard_data.snapshot(team["root"], "t", lang="ru")
        # The board counts the cancelled stages and says what can be assembled.
        assert snap["progress"] == {"done": 1, "active": 0, "needs_attention": 0,
                                    "cancelled": 2, "stopped": True, "total": 3, "percent": 33}
        assert snap["integration"]["story"] == ("Команда остановлена. Принятые результаты "
                                                 "(1 из 3 этапов) можно собрать в один; "
                                                 "отменённые этапы в него не войдут.")
        tasks = engine.op_status(team["root"], "t")["tasks"]
        offered = viewmodel.actions_view(tasks, run={"status": "aborted"})
        assert [(a["key"], a["task"]) for a in offered] == [("integrate", None)]
        assert "stopped" in offered[0]["confirm"].lower() or "Команда остановлена" in offered[0]["confirm"]
        merged = engine.op_integrate(team["root"], "t", team["lead"], apply=True)
        assert merged["ok"] is True and merged["applied"] is True
        assert (team["root"] / "out" / "a.md").read_text(encoding="utf-8") == "отчёт\n"
        assert not (team["root"] / "out" / "b.md").exists()
        assert run_row(team)["status"] == "finished"

    def test_an_executor_of_a_stopped_team_is_told_why(self, team):
        """Seen on a live team: stopped from the board, the executor read
        "invalid or stale execution token", went looking for a better one
        and kept writing into a workspace that had been moved away."""
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_abort(team["root"], "t", team["lead"])
        why = "task a was cancelled by the lead and the team was stopped"
        with pytest.raises(StateRejected, match=why) as handed:
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        assert handed.value.detail["code"] == "TASK_CANCELLED"
        with pytest.raises(StateRejected, match=why) as pulse:
            engine.op_heartbeat(team["root"], "t", "w1", claim["execution_token"])
        assert pulse.value.detail["code"] == "TASK_CANCELLED"
        with pytest.raises(StateRejected, match=why):
            engine.op_submit_for(team["root"], "t", "a", team["lead"], "it is silent")
        # A stage of a stopped team is not "not allowed now": the team
        # is not resumed, and the answer says so before anything else.
        with pytest.raises(StateRejected, match="STOPPED: the lead stopped team t") as again:
            engine.op_claim(team["root"], "t", "c", "w1")
        assert again.value.detail["code"] == "TEAM_STOPPED"
        assert task_row(team, "a")["status"] == task_row(team, "c")["status"] == "cancelled"

    def test_a_stage_cancelled_while_the_team_goes_on_is_told_apart(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_cancel(team["root"], "t", "a", team["lead"], "owner asked")
        with pytest.raises(StateRejected, match="task a was cancelled by the lead:") as handed:
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        assert "team was stopped" not in str(handed.value)
        with pytest.raises(StateRejected, match="cancelled by the lead:") as pulse:
            engine.op_heartbeat(team["root"], "t", "w1", claim["execution_token"])
        assert pulse.value.detail == {"code": "TASK_CANCELLED", "tasks": ["a"]}
        # A claim of the cancelled stage says the same; it used to answer
        # with the bare sentence of the state machine.
        with pytest.raises(StateRejected, match="task a was cancelled by the lead") as again:
            engine.op_claim(team["root"], "t", "a", "w2")
        assert again.value.detail == {"code": "TASK_CANCELLED", "tasks": ["a"]}
        # The team goes on: the same specialist takes the next stage.
        engine.op_claim(team["root"], "t", "b", "w1")
        assert task_row(team, "b")["status"] == "in_progress"

    def test_a_pulse_reaches_the_task_its_token_belongs_to(self, team):
        """Seen on a live team: one executor with two stages in its hands.
        Its row named only the last one, and the pulse of the first was
        refused as a stale token."""
        first = engine.op_claim(team["root"], "t", "a", "w1")
        second = engine.op_claim(team["root"], "t", "b", "w1")
        with pytest.raises(PermissionDenied,
                           match="belongs to no task in work of w1: a, b"):
            engine.op_heartbeat(team["root"], "t", "w1", "a-token-of-nobody")
        assert engine.op_heartbeat(team["root"], "t", "w1",
                                   first["execution_token"])["task"] == "a"
        assert engine.op_heartbeat(team["root"], "t", "w1",
                                   second["execution_token"])["task"] == "b"

    def test_the_stop_is_not_forgotten_once_the_accepted_part_is_applied(self, team):
        """Seen on a live team: with the accepted part applied, the run was
        "finished", and the board and the report read as if the whole plan
        were done."""
        from agent_teams import dashboard_data
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"],
                         override_reason="read")
        other = engine.op_claim(team["root"], "t", "b", "w2")
        engine.op_abort(team["root"], "t", team["lead"])
        # The cards of the specialists keep their cancelled stages and
        # say the team is stopped, not "ready for the next stage".
        halted = dashboard_data.snapshot(team["root"], "t", lang="ru")
        no_next = "команда остановлена, следующей задачи не будет"
        assert sorted((a["completed"], a["total"], a["state_hint"]) for a in halted["agents"]) == [
            (0, 0, no_next), (0, 1, no_next), (1, 2, no_next)]
        # What was accepted waits for a decision of the owner: the card
        # says so, with what happens if nothing is done.
        [waiting] = halted["attention"]
        assert (waiting["kind"], waiting["title"], waiting["if_nothing"]) == (
            "stopped", "Команда остановлена, принятое ещё не собрано в один",
            "Принятые результаты останутся сохранёнными по отдельности и не попадут в проект.")
        engine.op_integrate(team["root"], "t", team["lead"])
        assert run_row(team)["status"] == "apply_pending"
        ready = dashboard_data.snapshot(team["root"], "t", lang="ru")
        assert ready["run"]["state"] == "Готово к применению"
        assert ready["run"]["stopped"] is True
        assert ready["run"]["hint"] == ("команда была остановлена; принятое до остановки "
                                        "собрано в один, изменения ещё не внесены в проект")
        assert ready["integration"]["story"] == (
            "Команда остановлена. Принятые до остановки результаты объединены в один. "
            "Осталось подтвердить применение изменений к проекту; "
            "отменённые этапы в них не вошли.")
        part = {"done": 1, "active": 0, "needs_attention": 0, "cancelled": 2,
                "stopped": True, "total": 3, "percent": 33}
        assert ready["progress"] == part
        # The card of attention says the same: the team was stopped, not
        # "finished the work".
        assert [(a["kind"], a["what"]) for a in ready["attention"]] == [
            ("apply", "Команда была остановлена. Принятое до остановки собрано в один.")]
        engine.op_apply(team["root"], "t", team["lead"])
        assert run_row(team)["status"] == "finished"
        done = dashboard_data.snapshot(team["root"], "t", lang="ru")
        assert done["run"]["state"] == "Завершено" and done["run"]["stopped"] is True
        assert done["run"]["hint"] == ("команда была остановлена; принятое до остановки "
                                       "применено к проекту")
        assert done["progress"] == part
        assert done["integration"]["story"] == (
            "Команда была остановлена. Принятое до остановки применено к проекту; "
            "отменённые этапы в него не вошли.")
        page = engine.op_report(team["root"], "t", team["root"].parent / "report.html",
                                lang="ru")
        html = Path(page["report"]).read_text(encoding="utf-8")
        assert "Руководитель команды остановил её: из 3 этапов принято 1, снято 2." in html
        assert "Этапов в плане: 3. Завершено: 1, выполняется: 0, требует внимания: 0." in html
        assert "Результаты приняты" in html and "1 из 3" in html and "1 из 1" not in html
        # And the engine says the same: the run is "finished", and for
        # whoever asks the team is stopped, the cancelled stage too.
        why = "task b was cancelled by the lead and the team was stopped"
        with pytest.raises(StateRejected, match=why):
            engine.op_heartbeat(team["root"], "t", "w2", other["execution_token"])
        with pytest.raises(StateRejected, match="STOPPED: the lead stopped team t"):
            engine.op_claim(team["root"], "t", "c", "w1")

    def test_the_stop_is_read_from_the_journal_of_an_older_run(self, team):
        """A run stopped before 2.1.0a7 keeps no stop on its record. The
        journal of the team does."""
        from agent_teams import dashboard_data
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"],
                         override_reason="read")
        engine.op_abort(team["root"], "t", team["lead"])
        engine.op_integrate(team["root"], "t", team["lead"], apply=True)
        with sqlite3.connect(team["db"]) as conn:
            conn.execute("UPDATE runs SET metadata_json = '{}'")
        snap = dashboard_data.snapshot(team["root"], "t", lang="ru")
        assert snap["run"]["stopped"] is True
        assert snap["run"]["hint"].startswith("команда была остановлена")

    def test_a_workspace_moved_aside_is_not_left_registered(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        assert Path(claim["workspace"]).exists()
        listed = git(team["root"], "worktree", "list", "--porcelain")
        assert listed.count("worktree ") == 2
        engine.op_cancel(team["root"], "t", "a", team["lead"])
        # Git forgets a worktree whose folder is gone only when somebody
        # asks it to; until then every command lists it as prunable.
        listed = git(team["root"], "worktree", "list", "--porcelain")
        assert listed.count("worktree ") == 1 and "prunable" not in listed

    def test_with_nothing_accepted_there_is_nothing_to_merge(self, team):
        from agent_teams import viewmodel
        engine.op_claim(team["root"], "t", "a", "w1")
        engine.op_abort(team["root"], "t", team["lead"])
        tasks = engine.op_status(team["root"], "t")["tasks"]
        assert viewmodel.actions_view(tasks, run={"status": "aborted"}) == []
        from agent_teams import dashboard_data
        assert dashboard_data.snapshot(team["root"], "t", lang="ru")["attention"] == []

    def test_a_paused_team_is_stopped_not_left_paused(self, team):
        engine.op_pause(team["root"], "t", team["lead"])
        result = engine.op_abort(team["root"], "t", team["lead"])
        metadata = json.loads(run_row(team)["metadata_json"])
        # The pause is gone, there is nothing to resume; what stays on
        # the run is the stop, with the moment of it.
        assert "paused_at" not in metadata
        assert metadata == {"stopped_at": result["stopped_at"]}
        assert run_row(team)["status"] == "aborted"

    def test_only_the_lead_stops_and_only_a_team_with_something_to_stop(self, team):
        with pytest.raises(PermissionDenied):
            engine.op_abort(team["root"], "t", "not-the-token")
        with pytest.raises(PermissionDenied):
            engine.op_abort(team["root"], "t", None)
        assert run_row(team)["status"] == "active"
        # Everything finished: the work is done, there is nothing to stop.
        for task_id, by in (("a", "w1"), ("b", "w2"), ("c", "w1")):
            claim = engine.op_claim(team["root"], "t", task_id, by)
            deliver(team, claim, task_id, f"{task_id}\n")
            engine.op_submit(team["root"], "t", task_id, by, claim["execution_token"])
            engine.op_verify(team["root"], "t", task_id, "pass", "", team["lead"],
                             override_reason="read")
        with pytest.raises(StateRejected, match="nothing to stop"):
            engine.op_abort(team["root"], "t", team["lead"])
        assert run_row(team)["status"] == "active"
        engine.op_integrate(team["root"], "t", team["lead"], apply=True)
        with pytest.raises(StateRejected, match="nothing to stop"):
            engine.op_abort(team["root"], "t", team["lead"])
        assert run_row(team)["status"] == "finished"

    def test_the_reason_is_optional_and_defaults_in_the_journal(self, team):
        engine.op_claim(team["root"], "t", "a", "w1")
        result = engine.op_abort(team["root"], "t", team["lead"])
        assert result["reason"] == "stopped by the lead"
        stopped, = events(team, "team_aborted")
        assert stopped["reason"] == ""           # the lead said nothing: the feed tells nothing
        assert {e["reason"] for e in events(team, "task_cancelled")} == {"stopped by the lead"}

    def test_the_command_line_stops_the_team(self, team):
        proc = subprocess.run(
            [sys.executable, str(TEAM), "abort", "--team", "t", "--project-root", str(team["root"]),
             "--lead-token", team["lead"], "--reason", "enough for today", "--json"],
            capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        payload = json.loads(proc.stdout)
        assert payload["status"] == "aborted" and payload["reason"] == "enough for today"
        assert sorted(payload["cancelled"]) == ["a", "b", "c"]
        proc = subprocess.run(
            [sys.executable, str(TEAM), "abort", "--team", "t", "--project-root", str(team["root"]),
             "--lead-token", "wrong", "--json"],
            capture_output=True, text=True, timeout=60)
        assert proc.returncode != 0


class TestOneDoorForTheBoard:
    def test_an_action_with_consequences_needs_a_confirmation(self, team):
        with pytest.raises(UsageError, match="needs a confirmation"):
            engine.op_action(team["root"], "t", "pause", team["lead"])
        with pytest.raises(UsageError, match="needs a confirmation"):
            engine.op_action(team["root"], "t", "cancel", team["lead"], task_id="b")
        with pytest.raises(UsageError, match="needs a confirmation"):
            engine.op_action(team["root"], "t", "abort", team["lead"])
        assert run_row(team)["metadata_json"] in ("{}", None)
        done = engine.op_action(team["root"], "t", "pause", team["lead"], confirm=True)
        assert done["action"] == "pause" and done["paused"] is True
        engine.op_action(team["root"], "t", "resume", team["lead"])
        assert json.loads(run_row(team)["metadata_json"]) == {}
        stopped = engine.op_action(team["root"], "t", "abort", team["lead"], confirm=True,
                                   reason="enough")
        assert stopped["action"] == "abort" and stopped["status"] == "aborted"
        assert run_row(team)["status"] == "aborted"

    def test_what_is_refused_before_the_engine_is_asked(self, team):
        with pytest.raises(UsageError, match="unknown action"):
            engine.op_action(team["root"], "t", "explode", team["lead"], confirm=True)
        with pytest.raises(UsageError, match="needs a task"):
            engine.op_action(team["root"], "t", "retry", team["lead"])
        with pytest.raises(UsageError, match="needs usd"):
            engine.op_action(team["root"], "t", "budget", team["lead"], confirm=True)
        with pytest.raises(PermissionDenied):
            engine.op_action(team["root"], "t", "pause", "wrong", confirm=True)
        assert set(engine.DANGEROUS_ACTIONS) <= set(engine.ACTIONS)

    def test_the_board_runs_no_agent_it_asks_the_lead(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        deliver(team, claim, "a", "отчёт\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        engine.op_action(team["root"], "t", "request_check", team["lead"], task_id="a")
        inbox = engine.op_read(team["root"], "t", "lead")
        assert len(inbox) == 1 and inbox[0]["from"] == "owner"
        assert "verify task a" in inbox[0]["text"]
        assert task_row(team, "a")["status"] == "awaiting_verification"

    def test_retry_and_budget_go_through_their_own_operations(self, team):
        engine.op_cancel(team["root"], "t", "c", team["lead"])
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        # Two failed rounds in a row: after each one the executor hands the
        # result in again.
        for text in ("отчёт без оценок\n", "отчёт, всё ещё без оценок\n"):
            deliver(team, claim, "a", text)
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
            engine.op_verify(team["root"], "t", "a", "fail", "нет оценок", team["lead"])
        assert task_row(team, "a")["status"] == "blocked"
        released = engine.op_action(team["root"], "t", "retry", team["lead"], task_id="a")
        assert released["status"] == "pending" and released["execution_retries"] == 1
        raised = engine.op_action(team["root"], "t", "budget", team["lead"], usd=10, confirm=True)
        assert raised["budget_usd"] == 10


# ------------------------------------------------------------ the board itself

def post(port: int, body, *, origin: str | None, content_type="application/json",
         raw: bytes | None = None, path: str = "/api/actions?team=t") -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    data = raw if raw is not None else json.dumps(body).encode("utf-8")
    conn.putrequest("POST", path, skip_host=True, skip_accept_encoding=True)
    conn.putheader("Host", f"127.0.0.1:{port}")
    conn.putheader("Content-Type", content_type)
    conn.putheader("Content-Length", str(len(data)))
    if origin is not None:
        conn.putheader("Origin", origin)
    conn.endheaders(data)
    response = conn.getresponse()
    payload = response.read()
    status = response.status
    conn.close()
    return status, json.loads(payload)


class TestTheBoardActs:
    @pytest.fixture
    def board(self, team):
        server = serve(team["root"], "t", port=0, lead_token=team["lead"])
        assert server is not None
        yield {"port": server.server_address[1], **team}
        server.shutdown()
        server.server_close()

    def get(self, board, path, lang="ru"):
        """A GET in the language these tests read, unless the path names one."""
        if lang and "lang=" not in path:
            path += ("&" if "?" in path else "?") + "lang=" + lang
        conn = http.client.HTTPConnection("127.0.0.1", board["port"], timeout=60)
        conn.request("GET", path)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def test_without_the_lead_authority_the_board_stays_read_only(self, team):
        server = serve(team["root"], "t", port=0)
        assert server is not None
        try:
            status, payload = post(server.server_address[1], {"action": "pause", "confirm": True},
                                   origin=f"http://127.0.0.1:{server.server_address[1]}")
            assert status == 405 and "read-only" in payload["error"]
            status, data = self.get({"port": server.server_address[1]},
                                    "/api/status?team=t")
            assert json.loads(data)["control"] is False
            assert task_row(team, "a")["status"] == "pending"
        finally:
            server.shutdown()
            server.server_close()

    def test_the_owner_pauses_from_the_board_and_the_token_goes_nowhere(self, board):
        port, origin = board["port"], None
        origin = f"http://127.0.0.1:{port}"
        status, payload = post(port, {"action": "pause", "confirm": True}, origin=origin)
        assert status == 200 and payload["ok"] is True and payload["paused"] is True
        assert set(payload) == {"ok", "action", "team", "paused", "already", "paused_at"}
        with pytest.raises(StateRejected, match="PAUSED"):
            engine.op_claim(board["root"], "t", "a", "w1")
        for path in ("/api/status?team=t", "/api/snapshot?team=t&level=advanced",
                     "/api/events?team=t", "/api/report?team=t"):
            _status, data = self.get(board, path)
            assert board["lead"].encode() not in data, path
        _status, data = self.get(board, "/api/snapshot?team=t")
        snap = json.loads(data)
        assert snap["paused"] is True and snap["run"]["state"] == "Пауза"
        # English beside the Russian: one board, two languages.
        _status, data = self.get(board, "/api/snapshot?team=t", lang="en")
        assert json.loads(data)["run"]["state"] == "Paused"
        # A pause stops new starts only: the whole team can still be stopped.
        assert [a["key"] for a in snap["actions"] if a["task"] is None] == ["resume", "abort"]
        _status, data = self.get(board, "/?team=t")
        assert board["lead"].encode() not in data
        status, payload = post(port, {"action": "resume"}, origin=origin)
        assert status == 200 and payload["paused"] is False
        engine.op_claim(board["root"], "t", "a", "w1")

    def test_a_request_from_another_origin_is_refused(self, board):
        status, payload = post(board["port"], {"action": "pause", "confirm": True},
                               origin="http://evil.example")
        assert status == 403 and payload["kind"] == "origin"
        status, payload = post(board["port"], {"action": "pause", "confirm": True}, origin=None)
        assert status == 403
        assert json.loads(run_row(board)["metadata_json"] or "{}") == {}

    def test_bad_requests_are_refused_in_words(self, board):
        origin = f"http://127.0.0.1:{board['port']}"
        assert post(board["port"], {}, origin=origin, content_type="text/plain")[0] == 415
        assert post(board["port"], None, origin=origin, raw=b"{not json")[0] == 400
        assert post(board["port"], {"action": "explode"}, origin=origin)[0] == 400
        assert post(board["port"], {"action": "retry"}, origin=origin)[0] == 400
        assert post(board["port"], {"action": "cancel", "task": "../x"}, origin=origin)[0] == 400
        assert post(board["port"], {"action": "budget", "usd": "ten", "confirm": True},
                    origin=origin)[0] == 400
        assert post(board["port"], None, origin=origin, raw=b"x" * 20000)[0] == 413
        assert json.loads(run_row(board)["metadata_json"] or "{}") == {}

    def test_the_engine_decides_again_when_asked(self, board):
        origin = f"http://127.0.0.1:{board['port']}"
        # No confirmation: refused before anything happens.
        status, payload = post(board["port"], {"action": "pause"}, origin=origin)
        assert status == 400 and "confirmation" in payload["error"]
        # The state moved: a stage that is already closed cannot be cancelled.
        engine.op_cancel(board["root"], "t", "b", board["lead"])
        status, payload = post(board["port"], {"action": "cancel", "task": "b", "confirm": True},
                               origin=origin)
        assert status == 409 and payload["kind"] == "state" and payload["ok"] is False
        status, payload = post(board["port"], {"action": "cancel", "task": "nobody", "confirm": True},
                               origin=origin)
        assert status == 404
        status, payload = post(board["port"], {"action": "cancel", "task": "a", "confirm": True},
                               origin=origin)
        assert status == 200 and payload["status"] == "cancelled"
        assert task_row(board, "a")["status"] == "cancelled"

    def test_the_owner_stops_the_team_from_the_board(self, board):
        origin = f"http://127.0.0.1:{board['port']}"
        engine.op_claim(board["root"], "t", "a", "w1")
        _status, data = self.get(board, "/api/snapshot?team=t")
        snap = json.loads(data)
        offered = [a["key"] for a in snap["actions"] if a["task"] is None]
        assert offered == ["pause", "abort"]
        stop = [a for a in snap["actions"] if a["key"] == "abort"][0]
        assert stop["label"] == "Остановить команду"
        assert stop["confirm"].startswith("Все незавершённые этапы будут отменены.")
        # No confirmation: refused before anything happens.
        status, payload = post(board["port"], {"action": "abort"}, origin=origin)
        assert status == 400 and "confirmation" in payload["error"]
        assert run_row(board)["status"] == "active"
        status, payload = post(board["port"], {"action": "abort", "confirm": True,
                                               "reason": "enough for today"}, origin=origin)
        assert status == 200 and payload["ok"] is True and payload["status"] == "aborted"
        assert sorted(payload["cancelled"]) == ["a", "b", "c"]
        _status, data = self.get(board, "/api/snapshot?team=t")
        snap = json.loads(data)
        assert snap["run"]["state"] == "Остановлена" and snap["run"]["kind"] == "idle"
        assert snap["run"]["hint"] == "руководитель команды остановил её, ничего не выполняется"
        assert snap["actions"] == []            # nothing to ask of a stopped team
        # The stop is in the numbers too: not "all done" over what was left.
        assert snap["progress"] == {"done": 0, "active": 0, "needs_attention": 0,
                                    "cancelled": 3, "stopped": True, "total": 3, "percent": 0}
        assert {t["state"] for t in snap["tasks"]} == {"Отменена"}
        assert {t["state_key"] for t in snap["tasks"]} == {"cancelled"}
        # The assembling of the result is not said to be "all accepted" of a stopped team.
        assert snap["integration"]["story"] == ("Команда остановлена, ни один результат "
                                                 "не был принят. Собирать нечего.")
        _status, data = self.get(board, "/api/snapshot?team=t", lang="en")
        assert json.loads(data)["run"]["state"] == "Stopped"
        _status, data = self.get(board, "/api/events?team=t")
        lines = [e for e in json.loads(data)["events"] if e["title"] == "Команда остановлена"]
        assert len(lines) == 1 and lines[0]["detail"] == "enough for today"
        assert lines[0]["kind"] == "attention"
        for path in ("/api/status?team=t", "/api/events?team=t",
                     "/api/snapshot?team=t&level=advanced"):
            _status, data = self.get(board, path)
            assert board["lead"].encode() not in data, path
