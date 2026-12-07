"""The lock file is never unlinked and a timing-out waiter clears nothing."""
from __future__ import annotations

import json
import sys
import time

from conftest import wait_until


# pragma: no cover - subprocess
def _holder(team_dir: str, ready_path: str, stop_path: str) -> None:
    """Hold the lock until the stop file appears. The waiter decides how
    long its own wait lasts, and the holder outlasts it on any machine:
    a holder that let go after a fixed span could be gone before a slow
    machine got around to waiting, and then nothing timed out."""
    from pathlib import Path

    from agent_teams.locking import StateLock

    with StateLock(Path(team_dir), "holder-a", "hold"):
        Path(ready_path).write_text("ok", encoding="utf-8")
        while not Path(stop_path).exists():
            time.sleep(0.05)


def test_lock_file_persists_across_processes(tmp_path, spawn_ctx):
    from agent_teams.errors import LockTimeoutError
    from agent_teams.locking import LOCK_RELPATH, StateLock

    ready, stop = tmp_path / "ready", tmp_path / "stop"
    p = spawn_ctx.Process(target=_holder, args=(str(tmp_path), str(ready), str(stop)))
    p.start()
    record_while_held = None
    try:
        assert wait_until(ready.exists)

        try:
            with StateLock(tmp_path, "waiter-b", "wait", timeout_s=0.3):
                pass
            raise AssertionError("expected a timeout")
        except LockTimeoutError as exc:
            # The waiter cleared nothing. On Windows the holder record is
            # unreadable through separate handles while the lock is held.
            if sys.platform != "win32":
                assert exc.detail["holder"]["owner"] == "holder-a"

        if sys.platform != "win32":
            record_while_held = json.loads(
                (tmp_path / LOCK_RELPATH).read_text(encoding="utf-8"))
    finally:
        stop.write_text("stop", encoding="utf-8")
        p.join(timeout=90)
    # The holder ended by itself, the normal way.
    assert p.exitcode == 0

    # After A finishes normally the file still exists, A's own record is
    # cleared (empty content), and nothing was unlinked at any point.
    assert (tmp_path / LOCK_RELPATH).exists()
    assert (tmp_path / LOCK_RELPATH).read_text(encoding="utf-8").strip() == ""
    if record_while_held is not None:
        assert record_while_held["owner"] == "holder-a"
