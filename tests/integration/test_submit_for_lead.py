"""The lead hands a result over for a specialist (spec 6, 2.1.0a6).

A specialist commits its work and dies: the agent crashed, or the
provider refused it. Its execution token was printed once by claim and
is gone with it. Before, the task stayed in work until recovery
requeued it, and the committed work was archived as a lost attempt.

The rules under test:

- the lead sends the committed work to the gate under the lead's own
  authority, with a reason that is written into the journal;
- the result is the specialist's: the event says for whom it was handed
  over, the gate and the integration work on it as on any other;
- the same refusals hold as for the specialist's own submit (a dirty
  worktree, a write outside the zone);
- nothing else moved: the lead cannot hand over a task that is not in
  work, cannot do it without a reason, and the lost token stays lost.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from agent_teams import engine, i18n, viewmodel
from agent_teams.errors import (NotFoundError, PermissionDenied,
                                StateRejected, UsageError)

SCRIPTS = Path(__file__).resolve().parents[2] / \
    "plugins/agent-teams/skills/agent-teams/scripts"
TEAM = SCRIPTS / "team.py"


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


@pytest.fixture
def team(tmp_path):
    """A git-backed team: an attempt gets a worktree of its own."""
    (tmp_path / "out").mkdir()
    (tmp_path / ".gitignore").write_text(".agent-teams/\nspec.json\n", encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@e.i")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "out" / ".gitkeep").write_text("", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    spec = {"tasks": [
        {"id": "a", "title": "Собрать отчёт", "assignee": "w1", "files_write": ["out/a.md"],
         "acceptance": ["готово"], "deps": []},
        {"id": "b", "title": "Проверить отчёт", "assignee": "w2", "files_write": ["out/b.md"],
         "acceptance": ["проверено"], "deps": []}]}
    (tmp_path / "spec.json").write_text(json.dumps(spec, ensure_ascii=False),
                                        encoding="utf-8")
    created = engine.op_init(tmp_path, "t", tmp_path / "spec.json")
    return {"root": tmp_path, "lead": created["lead_token"],
            "db": tmp_path / ".agent-teams" / "t" / "state.db"}


def commit_work(claim: dict, name: str, text: str) -> str:
    """The specialist writes inside its zone, commits, and is not seen again."""
    workspace = Path(claim["workspace"])
    (workspace / "out" / name).write_text(text, encoding="utf-8")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-qm", "work")
    return git(workspace, "rev-parse", "HEAD").strip()


def lost_specialist(team: dict, task_id: str = "a", by: str = "w1") -> str:
    claim = engine.op_claim(team["root"], "t", task_id, by)
    return commit_work(claim, f"{task_id}.md", f"{task_id}\n")


def task_row(team: dict, task_id: str) -> dict:
    with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT status, owner, execution_token_hash, head_commit,"
                                 " attempt FROM tasks WHERE id = ?", (task_id,)).fetchone())


def submitted_events(team: dict) -> list[dict]:
    with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT actor_id, metadata_json FROM events"
                            " WHERE event_type = 'task_submitted' ORDER BY seq").fetchall()
    return [{"actor_id": row["actor_id"], **json.loads(row["metadata_json"])}
            for row in rows]


class TestTheLeadHandsOver:
    def test_the_committed_work_goes_to_the_gate_under_the_lead_s_name(self, team):
        head = lost_specialist(team)
        result = engine.op_submit_for(team["root"], "t", "a", team["lead"],
                                      "the agent crashed after its commit")
        assert result["status"] == "awaiting_verification"
        assert result["by"] == "lead" and result["on_behalf_of"] == "w1"
        assert result["commit_sha"] == head
        assert result["changed_files"] == 1 and result["write_set_violations"] == []
        # The task is the specialist's still: only the hand-over is the lead's.
        row = task_row(team, "a")
        assert row["status"] == "awaiting_verification" and row["owner"] == "w1"
        assert row["head_commit"] == head and row["attempt"] == 1
        event, = submitted_events(team)
        assert event == {"actor_id": "lead", "submission_id": result["submission_id"],
                         "on_behalf_of": "w1", "reason": "the agent crashed after its commit",
                         "from": "in_progress", "to": "awaiting_verification",
                         "initiator": "lead"}

    def test_then_the_gate_and_the_merge_work_as_on_any_other_result(self, team):
        head = lost_specialist(team)
        engine.op_submit_for(team["root"], "t", "a", team["lead"], "agent lost")
        outcome = engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"],
                                   override_reason="read by the lead")
        assert outcome["status"] == "completed"
        for task_id, by in (("b", "w2"),):
            claim = engine.op_claim(team["root"], "t", task_id, by)
            commit_work(claim, f"{task_id}.md", "b\n")
            engine.op_submit(team["root"], "t", task_id, by, claim["execution_token"])
            engine.op_verify(team["root"], "t", task_id, "pass", "", team["lead"],
                             override_reason="read by the lead")
        merged = engine.op_integrate(team["root"], "t", team["lead"], apply=True)
        assert merged["ok"] and merged["applied"] is True
        assert (team["root"] / "out" / "a.md").read_text(encoding="utf-8") == "a\n"
        assert git(team["root"], "rev-parse", "HEAD").strip() != head
        assert git(team["root"], "merge-base", "--is-ancestor", head, "HEAD") == ""

    def test_the_lost_token_stays_lost(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "a.md", "a\n")
        engine.op_submit_for(team["root"], "t", "a", team["lead"], "agent lost")
        # The specialist's way is closed by the state, whoever holds the token.
        with pytest.raises(StateRejected):
            engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        # And the lead cannot hand the same task over twice.
        with pytest.raises(StateRejected, match="not in the hands"):
            engine.op_submit_for(team["root"], "t", "a", team["lead"], "again")
        assert len(submitted_events(team)) == 1

    def test_a_write_outside_the_zone_is_recorded_for_the_lead_too(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "elsewhere.md", "not mine\n")
        result = engine.op_submit_for(team["root"], "t", "a", team["lead"], "agent lost")
        assert result["write_set_violations"] == ["out/elsewhere.md"]
        # The gate does not let it through, whatever the verdict says.
        outcome = engine.op_verify(team["root"], "t", "a", "pass", "", team["lead"],
                                   override_reason="read by the lead")
        assert outcome["status"] != "completed"
        assert task_row(team, "a")["status"] == "in_progress"


class TestWhatTheLeadMayNot:
    def test_a_reason_is_written_into_the_journal(self, team):
        lost_specialist(team)
        with pytest.raises(UsageError, match="reason"):
            engine.op_submit_for(team["root"], "t", "a", team["lead"])
        with pytest.raises(UsageError, match="reason"):
            engine.op_submit_for(team["root"], "t", "a", team["lead"], "   ")
        assert submitted_events(team) == []
        assert task_row(team, "a")["status"] == "in_progress"

    def test_it_takes_the_lead_s_token(self, team):
        lost_specialist(team)
        with pytest.raises(PermissionDenied):
            engine.op_submit_for(team["root"], "t", "a", "not-the-token", "why not")
        with pytest.raises(PermissionDenied):
            engine.op_submit_for(team["root"], "t", "a", None, "why not")
        assert task_row(team, "a")["status"] == "in_progress"

    def test_only_a_task_in_work_has_something_to_hand_over(self, team):
        with pytest.raises(StateRejected, match="not in the hands"):
            engine.op_submit_for(team["root"], "t", "b", team["lead"], "nothing yet")
        with pytest.raises(NotFoundError):
            engine.op_submit_for(team["root"], "t", "nope", team["lead"], "nothing")
        engine.op_cancel(team["root"], "t", "b", team["lead"])
        with pytest.raises(StateRejected, match="task b was cancelled by the lead") as late:
            engine.op_submit_for(team["root"], "t", "b", team["lead"], "too late")
        assert "team was stopped" not in str(late.value)
        assert submitted_events(team) == []

    def test_a_dirty_worktree_is_refused_as_for_the_specialist(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "a.md", "a\n")
        (Path(claim["workspace"]) / "out" / "a.md").write_text("uncommitted\n", encoding="utf-8")
        with pytest.raises(StateRejected, match="DIRTY_WORKTREE") as refused:
            engine.op_submit_for(team["root"], "t", "a", team["lead"], "agent lost")
        # Said to the lead, the one who reads it here: the specialist is
        # gone, nobody will "commit your work first" (seen on a live
        # team). What can be done is named, and where the files are.
        text = str(refused.value)
        assert "the specialist left 1 uncommitted file(s)" in text
        assert "commit your work" not in text.lower()
        assert "team.py recover --task a" in text and "quarantine" in text
        assert claim["workspace"] in text and "\n  out/a.md" in text
        assert refused.value.detail == {"code": "SUBMIT_REJECTED_DIRTY_WORKTREE",
                                        "files": ["out/a.md"]}
        assert task_row(team, "a")["status"] == "in_progress"
        assert submitted_events(team) == []


class TestItIsSaidInTheFeed:
    def last_submission_event(self, team: dict) -> dict:
        """The journal row the way the board hands it to the view model."""
        with sqlite3.connect(f"file:{team['db']}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            event = dict(conn.execute("SELECT * FROM events WHERE event_type = 'task_submitted'"
                                      " ORDER BY seq DESC LIMIT 1").fetchone())
        event["metadata"] = json.loads(event.pop("metadata_json"))
        return event

    def test_the_line_names_the_specialist_and_the_reason(self, team):
        lost_specialist(team)
        engine.op_submit_for(team["root"], "t", "a", team["lead"], "агент упал после коммита")
        raw = self.last_submission_event(team)
        roles = {("w1", "a"): "Аналитик", ("w1", None): "Аналитик"}
        with i18n.use("ru"):
            ru = viewmodel.event_view(raw, roles=roles)
        with i18n.use("en"):
            en = viewmodel.event_view(raw, roles=roles)
        assert ru["detail"] == "от имени: Аналитик; причина: агент упал после коммита"
        assert en["detail"] == "on behalf of Аналитик; reason: агент упал после коммита"

    def test_the_board_says_it_in_its_simple_level_too(self, team):
        """Seen on a live team: the simple level of the board strips what
        an event holds down to a list of keys, and the two the line of a
        hand-over is made of were not on it: the line said nothing."""
        from agent_teams import dashboard_data
        lost_specialist(team)
        engine.op_submit_for(team["root"], "t", "a", team["lead"], "агент упал после коммита")
        snap = dashboard_data.snapshot(team["root"], "t", lang="ru")
        [line] = [e for e in snap["events"] if e["type"] == "task_submitted"]
        assert line["detail"] == "от имени: AI-специалист 1; причина: агент упал после коммита"

    def test_the_specialist_s_own_submit_says_nothing_about_a_hand_over(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "a.md", "a\n")
        engine.op_submit(team["root"], "t", "a", "w1", claim["execution_token"])
        raw = self.last_submission_event(team)
        with i18n.use("en"):
            item = viewmodel.event_view(raw, roles={("w1", "a"): "Analyst", ("w1", None): "Analyst"})
        # No line of a hand-over on the specialist's own submit: the reader
        # would look for a decision that nobody made.
        assert "detail" not in item
        assert item["specialist"] == "Analyst"


class TestTheCommand:
    def run(self, *args: str, root: Path):
        return subprocess.run(
            [sys.executable, str(TEAM), *args, "--project-root", str(root), "--json"],
            capture_output=True, text=True, timeout=60)

    def test_the_lead_s_way_needs_the_token_and_the_reason(self, team):
        lost_specialist(team)
        proc = self.run("submit", "--team", "t", "--task", "a",
                        "--lead-token", team["lead"], root=team["root"])
        assert proc.returncode != 0 and "reason" in proc.stderr
        proc = self.run("submit", "--team", "t", "--task", "a",
                        "--lead-token", team["lead"], "--reason", "agent crashed",
                        root=team["root"])
        assert proc.returncode == 0, proc.stderr
        payload = json.loads(proc.stdout)
        assert payload["on_behalf_of"] == "w1" and payload["by"] == "lead"
        proc = self.run("submit", "--team", "t", "--task", "a",
                        "--lead-token", "wrong", "--reason", "x", root=team["root"])
        assert proc.returncode != 0 and "lead" in proc.stderr.lower()

    def test_the_specialist_s_way_needs_both_the_name_and_the_token(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "a.md", "a\n")
        proc = self.run("submit", "--team", "t", "--task", "a", "--by", "w1", root=team["root"])
        assert proc.returncode != 0 and "--token" in proc.stderr
        proc = self.run("submit", "--team", "t", "--task", "a", "--by", "w1",
                        "--token", claim["execution_token"], root=team["root"])
        assert proc.returncode == 0, proc.stderr
        assert "on_behalf_of" not in proc.stdout

    def test_the_two_ways_are_not_mixed(self, team):
        claim = engine.op_claim(team["root"], "t", "a", "w1")
        commit_work(claim, "a.md", "a\n")
        proc = self.run("submit", "--team", "t", "--task", "a", "--by", "w1",
                        "--token", claim["execution_token"],
                        "--lead-token", team["lead"], "--reason", "x", root=team["root"])
        assert proc.returncode != 0 and "one way" in proc.stderr
        assert task_row(team, "a")["status"] == "in_progress"
