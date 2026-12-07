"""Shared fixtures of the suite.

The tests read the Russian words of the product: the specification was
written in Russian, and its wording is the reference the English is
checked against. So every test runs in Russian, and a test of the
English words opts out with the marker ``english``, or sets
``i18n.use("en")`` inside itself.

A process or a thread a test starts begins in English (it is the
language of the product): a test that goes through the command line asks
``--lang ru``, and one that calls the board server asks ``&lang=ru``.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import time
from pathlib import Path

import pytest

from agent_teams import i18n


@pytest.fixture(autouse=True)
def _the_russian_words(request, monkeypatch):
    """Every test runs in Russian, the reference wording; a test marked
    ``english`` runs in the language of the product. The page of the board
    is drawn by a Node process of its own: it learns the language of the
    test from the environment."""
    if request.node.get_closest_marker("english") is not None:
        monkeypatch.setenv("AT_LANG", "en")
        yield
        return
    monkeypatch.setenv("AT_LANG", "ru")
    with i18n.use("ru"):
        yield


def wait_until(condition, timeout_s: float = 90.0, step_s: float = 0.05) -> bool:
    """True as soon as ``condition`` holds; False after ``timeout_s``.

    A process a test starts announces itself when it is ready (a file,
    a queue). How long that takes belongs to the machine, not to the
    test: on a loaded one a Python process with the engine imported can
    take longer than the few seconds the tests once allowed, and the
    suite failed there while nothing was wrong with the engine. The
    wait ends the moment the condition holds, so a quick machine pays
    nothing for the longer bound.
    """
    deadline = time.monotonic() + timeout_s
    while True:
        if condition():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(step_s)


@pytest.fixture(autouse=True)
def _no_child_left_behind():
    """A process a test started and did not end is ended here, whatever
    the test did. Seen with a slow start of a child injected into the
    suite: the test that waited for it gave up, the child came up all
    the same and went on holding a lock, and the whole run never ended
    (the interpreter waits for the processes it started)."""
    yield
    for proc in mp.active_children():
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=30)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=30)


@pytest.fixture
def spawn_ctx():
    return mp.get_context("spawn")
