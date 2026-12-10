"""The slow machine (`tests/slowmachine.py`) is loaded on purpose only,
and when it is, it slows what it says and nothing else."""
import importlib
import multiprocessing
import multiprocessing.process
import pickle
import sys
import time
import types
from pathlib import Path

from agent_teams import locking

ROOT = Path(__file__).resolve().parents[2]


def load(monkeypatch, **env):
    """The plugin under the name it is loaded with on the command line
    (``-p tests.slowmachine``), so that what it pickles by name can be
    unpickled too. Its counters start empty for the test: a run of the
    whole suite with the plugin loaded for real is not told about the
    children of these tests."""
    for name in ("SLOW", "SLOW_ENTER", "SLOW_CHILD"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    if str(ROOT) not in sys.path:
        monkeypatch.syspath_prepend(str(ROOT))
    module = importlib.import_module("tests.slowmachine")
    monkeypatch.setattr(module, "_SLOWED", [0])
    monkeypatch.setattr(module, "_CHILD_SECONDS", [0.0])
    monkeypatch.setattr(module, "_NOT_SLOWED", [])
    return module


def no_process_really_starts(monkeypatch):
    """What ``start()`` does is replaced: these tests look at what the
    plugin does to a process before it starts, and start none."""
    started = []
    monkeypatch.setattr(multiprocessing.process.BaseProcess, "start",
                        lambda self: started.append(self))
    return started


def test_without_the_variable_it_changes_nothing(monkeypatch):
    module = load(monkeypatch, SLOW_ENTER="3.5", SLOW_CHILD="12")
    started = no_process_really_starts(monkeypatch)
    enter, start = locking.StateLock.__enter__, multiprocessing.process.BaseProcess.start
    module.pytest_collection_modifyitems(None, None, [])
    assert locking.StateLock.__enter__ is enter
    assert multiprocessing.process.BaseProcess.start is start
    assert started == []


def _writes(path):  # pragma: no cover - never started in these tests
    Path(path).write_text("late", encoding="utf-8")


def test_every_child_a_test_starts_is_slowed_whatever_function_it_runs(monkeypatch):
    module = load(monkeypatch, SLOW="1", SLOW_ENTER="0", SLOW_CHILD="7")
    started = no_process_really_starts(monkeypatch)
    module.pytest_collection_modifyitems(None, None, [])

    ctx = multiprocessing.get_context("spawn")
    for path in ("out", "out-again"):
        ctx.Process(target=_writes, args=(path,)).start()

    slowed = [process._target for process in started]
    assert len(slowed) == 2
    assert all(isinstance(target, module.Slowed) for target in slowed)
    name = (_writes.__module__, "_writes")
    assert [(target.module_name, target.qualname, target.seconds)
            for target in slowed] == [name + (7.0,)] * 2
    # What reaches the child is the name of the function, not the function.
    again = pickle.loads(pickle.dumps(slowed[0]))
    assert (again.module_name, again.qualname, again.seconds) == name + (7.0,)

    lines = []
    module.pytest_terminal_summary(types.SimpleNamespace(
        write_line=lambda text, **markup: lines.append(text)))
    assert lines == ["slow machine: 2 children started 7 seconds late"]
    session = types.SimpleNamespace(exitstatus=0)
    module.pytest_sessionfinish(session, 0)
    assert session.exitstatus == 0


def test_a_child_the_plugin_cannot_slow_is_named_and_fails_the_run(monkeypatch):
    module = load(monkeypatch, SLOW="1", SLOW_ENTER="0", SLOW_CHILD="7")
    started = no_process_really_starts(monkeypatch)
    module.pytest_collection_modifyitems(None, None, [])

    def nested():
        pass

    ctx = multiprocessing.get_context("spawn")
    process = ctx.Process(target=nested)
    process.start()
    assert process._target is nested     # left as it is: it cannot travel by name
    assert len(module._NOT_SLOWED) == 1
    assert "<locals>.nested" in module._NOT_SLOWED[0]

    lines = []
    module.pytest_terminal_summary(types.SimpleNamespace(
        write_line=lambda text, **markup: lines.append(text)))
    assert len(lines) == 2 and "0 children started 7 seconds late" in lines[0]
    assert "could not slow" in lines[1] and "<locals>.nested" in lines[1]
    assert "the run counts as failed" in lines[1]
    session = types.SimpleNamespace(exitstatus=0)
    module.pytest_sessionfinish(session, 0)
    assert session.exitstatus == 1


def test_the_lock_of_the_state_begins_after_the_stall(monkeypatch, tmp_path):
    slept = []
    monkeypatch.setattr(time, "sleep", lambda seconds: slept.append(seconds))
    module = load(monkeypatch, SLOW="1", SLOW_ENTER="3.5")
    before = locking.StateLock.__enter__
    try:
        module.pytest_collection_modifyitems(None, None, [])
        with locking.StateLock(tmp_path, "lead", "op"):
            pass
    finally:
        locking.StateLock.__enter__ = before
    assert slept[:1] == [3.5]
