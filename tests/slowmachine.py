"""Make this machine act slow, for the length of one run of the tests.

Loaded on purpose, never by the suite itself:

    SLOW=1 SLOW_ENTER=3.5 python -m pytest -p tests.slowmachine tests/unit/test_locking.py
    SLOW=1 SLOW_CHILD=12 python -m pytest -p tests.slowmachine tests/concurrency

Two stalls, as many seconds as the environment says:

- ``SLOW_ENTER``: before the lock of the state is taken in the process
  that runs the tests (a process set aside by a loaded machine);
- ``SLOW_CHILD``: before a process a test starts does anything (the
  slow start of a child).

They exist to show which tests wait for the machine instead of for the
engine. A test that fails with the stall and passes without it depends
on the clock. On 2026-12-07, with a stall of 3.5 seconds before every
lock, three tests of the suite as it was failed, and a slow start of
twelve seconds failed five more and kept the whole run from ending
(a holder that nobody killed went on living). With the tests as they
are now, both runs pass.

The plugin changes nothing on its own: without ``SLOW`` in the
environment it goes away at once.
"""
import os
import time

_CHILD_FUNCTIONS = ("_child_hold", "_holder", "_crasher")


class Slowed:
    """A function of a test module that starts ``seconds`` late.

    It travels into the child as a name (the class is defined here, at
    the top level, for that), and the function it wraps travels as a
    name too: in the parent the module no longer holds that function
    under its name, so a function pickled by reference would be
    refused; in the child the module is imported afresh, with nothing
    slowed in it.
    """

    def __init__(self, module_name, qualname, seconds):
        self.module_name, self.qualname, self.seconds = module_name, qualname, seconds

    def __call__(self, *args, **kwargs):
        import importlib

        time.sleep(self.seconds)
        return getattr(importlib.import_module(self.module_name), self.qualname)(
            *args, **kwargs)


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

    seen = set()
    for item in items:
        module = getattr(item, "module", None)
        if module is None or id(module) in seen:
            continue
        seen.add(id(module))
        for name in _CHILD_FUNCTIONS:
            fn = getattr(module, name, None)
            if fn is not None and not isinstance(fn, Slowed):
                setattr(module, name, Slowed(module.__name__, name, child))
