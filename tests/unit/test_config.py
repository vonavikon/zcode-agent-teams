"""The annotations of the engine's config can be read at run time.

Before 2.1.0a9 ``Mapping`` was named in an annotation and never
imported: the module imported because annotations are strings, and
``typing.get_type_hints`` raised ``NameError``.
"""
import typing

from agent_teams import config


def test_the_annotations_of_merge_config_resolve():
    hints = typing.get_type_hints(config.merge_config)
    assert set(hints) == {"overrides", "return"}
