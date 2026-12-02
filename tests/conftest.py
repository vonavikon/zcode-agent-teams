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


@pytest.fixture
def spawn_ctx():
    return mp.get_context("spawn")
