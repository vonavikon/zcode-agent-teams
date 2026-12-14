"""The restart limit of a recovery reaches the v0.2 mirror of the journal.

Found before 2.1.0a9: when an executor timed out once more than the
config allows, the stage was blocked and the journal had the event, but
``events.jsonl`` did not: that branch skipped the mirror.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from agent_teams import engine
from agent_teams.storage import open_store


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
    git(tmp_path, "config", "user.email", "t@e.i")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("base\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_the_blocked_event_of_the_restart_limit_reaches_the_mirror(git_project):
    spec = {"config": {"max_agent_restarts": 0}, "tasks": [
        {"id": "a", "title": "a", "assignee": "w1", "files_write": ["out/a.md"],
         "acceptance": ["done"], "deps": []}]}
    spec_file = git_project / "spec.json"
    spec_file.write_text(json.dumps(spec), encoding="utf-8")
    lead = engine.op_init(git_project, "t", spec_file)["lead_token"]
    git(git_project, "add", "-A")
    git(git_project, "commit", "-qm", "spec")
    engine.op_claim(git_project, "t", "a", "w1")
    stale = (datetime.now(timezone.utc) - timedelta(seconds=1)
             ).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with open_store(git_project / ".agent-teams" / "t") as store:
        with store.transaction():
            store.update_task("t", "a", lease_expires_at=stale)

    result = engine.op_recover(git_project, "t", lead)

    assert result["recovered"] == [{"task": "a", "action": "blocked"}]
    mirror = git_project / ".agent-teams" / "t" / "events.jsonl"
    types = [json.loads(line)["type"] for line in
             mirror.read_text(encoding="utf-8").splitlines()]
    assert types[-1] == "task_blocked"
