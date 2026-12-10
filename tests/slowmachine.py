"""Make this machine act slow, for the length of one run of the tests.

Loaded on purpose, never by the suite itself:

    SLOW=1 SLOW_ENTER=3.5 python -m pytest -p tests.slowmachine tests/unit/test_locking.py
    SLOW=1 SLOW_CHILD=12 python -m pytest -p tests.slowmachine tests/concurrency

Two stalls, as many seconds as the environment says:

- ``SLOW_ENTER``: before the lock of the state is taken in the process
  that runs the tests (a process set aside by a loaded machine);
- ``SLOW_CHILD``: before a child process a test starts does anything (the
  slow start of a child). Every child started with ``multiprocessing``
  is slowed, whatever function it was given.

They exist to show which tests wait for the machine instead of for the
engine. A test that fails with the stall and passes without it depends
on the clock. On 2026-12-07, with a stall of 3.5 seconds before every
lock, three tests of the suite as it was failed, and a slow start of
twelve seconds failed five more and kept the whole run from ending
(a holder that nobody killed went on living). With the tests as they
are now, both runs pass.

A child the plugin cannot slow is named at the end of the run, and the
run ends as failed. Its target is then a lambda or a function nested in
another one, which travels into the child as a copy, not as a name. A
late start that quietly skipped a child would let the run say more than
it saw. A process started through the command line is not slowed at
all.

The plugin changes nothing on its own: without ``SLOW`` in the
environment it goes away at once.
"""
import multiprocessing.process
import os
import time
import types

_SLOWED = [0]
_CHILD_SECONDS = [0.0]
_NOT_SLOWED: list[str] = []


class Slowed:
    """A function a child process was to run first, started ``seconds``
    late.

    It travels into the child as a name (the class is defined here, at
    the top level, for that), and the function it wraps travels as a
    name too: in the child the module is imported afresh, and the
    function is looked up there by its name.
    """

    def __init__(self, module_name, qualname, seconds):
        self.module_name, self.qualname, self.seconds = module_name, qualname, seconds

    def __call__(self, *args, **kwargs):
        import importlib

        time.sleep(self.seconds)
        return getattr(importlib.import_module(self.module_name), self.qualname)(
            *args, **kwargs)


def _name_of(target):
    """Where a function can be looked up in a child, or ``None`` when it
    cannot: a lambda, a function nested in another one, a method and a
    function of the main script do not travel by name."""
    if not isinstance(target, types.FunctionType):
        return None
    qualname = target.__qualname__
    if target.__module__ == "__main__" or "<" in qualname or "." in qualname:
        return None
    return target.__module__, qualname


def _described(target):
    """The function, or the class of a callable object, by name."""
    owner = target if isinstance(target, types.FunctionType) else type(target)
    return "%s.%s" % (getattr(owner, "__module__", "?"),
                      getattr(owner, "__qualname__", repr(owner)))


def pytest_collection_modifyitems(session, config, items):
    if not os.environ.get("SLOW"):
        return
    enter = float(os.environ.get("SLOW_ENTER", "0"))
    child = float(os.environ.get("SLOW_CHILD", "0"))
    if not enter and not child:
        return

    from agent_teams import locking

    if enter:
        original = locking.StateLock.__enter__

        def stalled(self):
            time.sleep(enter)
            return original(self)

        locking.StateLock.__enter__ = stalled

    if child:
        _CHILD_SECONDS[0] = child
        start = multiprocessing.process.BaseProcess.start

        def late(self, *args, **kwargs):
            target = getattr(self, "_target", None)
            if target is not None and not isinstance(target, Slowed):
                name = _name_of(target)
                if name is None:
                    _NOT_SLOWED.append(_described(target))
                else:
                    self._target = Slowed(*name, child)
                    _SLOWED[0] += 1
            return start(self, *args, **kwargs)

        multiprocessing.process.BaseProcess.start = late


def pytest_terminal_summary(terminalreporter):
    if not _SLOWED[0] and not _NOT_SLOWED:
        return
    children = "child" if _SLOWED[0] == 1 else "children"
    terminalreporter.write_line(
        f"slow machine: {_SLOWED[0]} {children} started {_CHILD_SECONDS[0]:g} seconds late",
        red=bool(_NOT_SLOWED))
    for name in _NOT_SLOWED:
        terminalreporter.write_line(
            f"slow machine: could not slow {name}, so the run counts as failed", red=True)


def pytest_sessionfinish(session, exitstatus):
    if _NOT_SLOWED:
        session.exitstatus = 1
