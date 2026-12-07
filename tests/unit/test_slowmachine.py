"""The slow machine (`tests/slowmachine.py`) is loaded on purpose only,
and when it is, it slows what it says and nothing else."""
import importlib
import pickle
import sys
import time
import types
from pathlib import Path

from agent_teams import locking

ROOT = Path(__file__).resolve().parents[2]


def load(monkeypatch):
    """The plugin under the name it is loaded with on the command line
    (``-p tests.slowmachine``), so that what it pickles by name can be
    unpickled too."""
    if str(ROOT) not in sys.path:
        monkeypatch.syspath_prepend(str(ROOT))
    return importlib.import_module("tests.slowmachine")


def test_without_the_variable_it_changes_nothing(monkeypatch):
    monkeypatch.delenv("SLOW", raising=False)
    monkeypatch.setenv("SLOW_ENTER", "3.5")
    before = locking.StateLock.__enter__
    load(monkeypatch).pytest_collection_modifyitems(None, None, [])
    assert locking.StateLock.__enter__ is before


def test_a_child_of_the_test_modules_starts_late_and_travels_by_name(monkeypatch):
    monkeypatch.setenv("SLOW", "1")
    monkeypatch.setenv("SLOW_ENTER", "0")
    monkeypatch.setenv("SLOW_CHILD", "7")
    module = load(monkeypatch)

    def holder():
        pass

    def unrelated():
        pass

    test_module = types.SimpleNamespace(__name__="imaginary", _holder=holder,
                                        _unrelated=unrelated)
    module.pytest_collection_modifyitems(None, None, [types.SimpleNamespace(module=test_module)])
    slowed = test_module._holder
    assert isinstance(slowed, module.Slowed)
    assert (slowed.module_name, slowed.qualname, slowed.seconds) == ("imaginary", "_holder", 7.0)
    assert test_module._unrelated is unrelated     # not a child a test starts
    # What reaches the child is the name of the function, not the function.
    again = pickle.loads(pickle.dumps(slowed))
    assert (again.module_name, again.qualname, again.seconds) == ("imaginary", "_holder", 7.0)


def test_the_lock_of_the_state_begins_after_the_stall(monkeypatch, tmp_path):
    monkeypatch.setenv("SLOW", "1")
    monkeypatch.setenv("SLOW_ENTER", "3.5")
    monkeypatch.delenv("SLOW_CHILD", raising=False)
    slept = []
    monkeypatch.setattr(time, "sleep", lambda seconds: slept.append(seconds))
    before = locking.StateLock.__enter__
    try:
        load(monkeypatch).pytest_collection_modifyitems(None, None, [])
        with locking.StateLock(tmp_path, "lead", "op"):
            pass
    finally:
        locking.StateLock.__enter__ = before
    assert slept == [3.5]
