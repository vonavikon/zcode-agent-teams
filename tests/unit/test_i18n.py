"""The dictionary of the product: one message, every language.

Every word a reader can meet is a message in ``agent_teams/messages/``.
These tests keep the dictionary whole (a message can be shown in every
language, with the same fields) and keep the code honest about it (a key
the code asks for is in the dictionary). They read the Russian words on
purpose: the specification was written in Russian, and its wording is
the reference the English is checked against.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from agent_teams import i18n

PACKAGE = Path(i18n.__file__).parent

pytestmark = pytest.mark.english          # these tests set their own language


class TestTheDictionary:
    def test_every_message_can_be_shown_in_every_language(self):
        assert i18n.problems() == []

    def test_a_fault_is_found_and_named(self, monkeypatch):
        broken = {"x.y.one": {"en": "{a} time", "ru": "{b} раз"},
                  "x.y.two": {"en": "only English"},
                  "x.y.three": {"en": {"one": "one"}, "ru": {"one": "раз"}},
                  "x.y.four": {"en": "a — b", "ru": "a — b"},
                  "x.y.five": {"en": "задача", "ru": "задача"},
                  "x.y.six": {"en": {"one": "no number", "other": "no number"},
                              "ru": {"one": "без числа", "other": "без числа"}},
                  "x.y.seven": {"en": "text", "ru": {"one": "раз", "other": "раз"}}}
        monkeypatch.setattr(i18n, "_messages", broken)
        before = repr(broken)
        faults = "\n".join(i18n.problems())
        for fault in ("no text in ru", "the languages do not fill the same fields",
                      "takes the forms one, other", "a long dash in en",
                      "a Cyrillic letter in en", "never says the number {n}",
                      "plural forms in one language and a plain text in another",
                      "no file messages/x.json holds it"):
            assert fault in faults, fault
        assert repr(broken) == before                       # a check changes nothing


class TestTheLanguageOfTheContext:
    def test_english_is_the_language_of_the_product_and_russian_is_spoken(self):
        assert i18n.LANGS == ("en", "ru") and i18n.current() == "en"
        with i18n.use("ru"):
            assert i18n.current() == "ru"
            with i18n.use(None):            # what is around keeps its language
                assert i18n.current() == "ru"
        assert i18n.current() == "en"

    def test_a_language_the_product_does_not_speak_is_refused(self):
        with pytest.raises(ValueError, match="unknown language 'fr'"):
            with i18n.use("fr"):
                pass
        assert i18n.current() == "en"

    def test_an_entry_point_sets_the_language_for_all_it_calls(self):
        @i18n.in_language
        def built(*, lang=None, name="мир"):
            return {"lang": i18n.current(), "name": name}

        assert built()["lang"] == "en"
        assert built(lang="ru")["lang"] == "ru"
        with i18n.use("ru"):
            assert built()["lang"] == "ru"            # no lang: the language around it
            assert built(lang="en")["lang"] == "en"  # and a lang of its own wins
        assert built(lang=None)["lang"] == "en"


class TestMessages:
    def test_fields_are_filled_and_a_missing_one_is_a_mistake(self, monkeypatch):
        monkeypatch.setattr(i18n, "_messages", {
            "t.greeting": {"en": "Hello, {name}", "ru": "Привет, {name}"}})
        with i18n.use("ru"):
            assert i18n.t("t.greeting", name="Иван") == "Привет, Иван"
        assert i18n.t("t.greeting", name="Ann") == "Hello, Ann"
        with pytest.raises(KeyError, match="no field 'name'"):
            i18n.t("t.greeting")

    def test_a_key_nobody_wrote_is_a_mistake_and_never_a_silent_blank(self, monkeypatch):
        monkeypatch.setattr(i18n, "_messages", {"t.there": {"ru": "тут"}})
        with pytest.raises(KeyError, match="no message 't.missing'"):
            i18n.t("t.missing")
        with pytest.raises(KeyError, match="no text in 'en'"):
            i18n.t("t.there")
        assert i18n.has("t.there") and not i18n.has("t.missing")

    @pytest.mark.parametrize("n, english, russian", [
        (0, "other", "other"), (1, "one", "one"), (2, "other", "few"), (3, "other", "few"),
        (4, "other", "few"), (5, "other", "other"), (11, "other", "other"), (14, "other", "other"),
        (21, "other", "one"), (22, "other", "few"), (101, "other", "one"), (111, "other", "other"),
        (-1, "other", "one"), (1.5, "other", "other"), (True, "other", "other")])
    def test_the_plural_form_of_a_number(self, n, english, russian):
        assert i18n.form("en", n) == english
        assert i18n.form("ru", n) == russian

    def test_a_message_that_counts_takes_its_form_from_the_number(self, monkeypatch):
        monkeypatch.setattr(i18n, "_messages", {"t.times": {
            "en": {"one": "{n} time", "other": "{n} times"},
            "ru": {"one": "{n} раз", "few": "{n} раза", "other": "{n} раз"}}})
        with i18n.use("ru"):
            assert [i18n.t("t.times", n=n) for n in (1, 2, 5, 21)] == ["1 раз", "2 раза", "5 раз", "21 раз"]
            with pytest.raises(KeyError, match="needs the number n"):
                i18n.t("t.times")                        # a count without its number is a mistake
            assert i18n.t("t.times", n=1.5) == "1.5 раз"  # what is not a whole number takes "other"
        assert [i18n.t("t.times", n=n) for n in (1, 2)] == ["1 time", "2 times"]


class TestNumbersAndTime:
    def test_a_sum_of_money(self):
        with i18n.use("ru"):
            assert i18n.money(None) == "не согласован"
        assert i18n.money(None) == "not agreed"
        assert i18n.money(0) == "$0.00" and i18n.money(0.03) == "$0.03"
        assert i18n.money(1234.5) == "$1,234.50" and i18n.money(0.0081) == "$0.008100"

    @pytest.mark.parametrize("seconds, english, russian", [
        (0, "0 s", "0 с"), (59, "59 s", "59 с"), (60, "1 min", "1 мин"), (720, "12 min", "12 мин"),
        (3600, "1 h", "1 ч"), (3900, "1 h 5 min", "1 ч 5 мин"), (86400, "1 d", "1 дн"),
        (90000, "1 d 1 h", "1 дн 1 ч"), (180000, "2 d 2 h", "2 дн 2 ч"), (-5, "0 s", "0 с")])
    def test_a_length_of_time(self, seconds, english, russian):
        assert i18n.duration(seconds) == english
        assert i18n.duration(seconds, "ru") == russian
        with i18n.use("ru"):
            assert i18n.duration(seconds) == russian

    def test_a_moment(self):
        moment = datetime(2026, 11, 25, 21, 29, 5, tzinfo=timezone.utc)
        assert i18n.when(moment, "ru") == "25.11.2026 21:29"
        assert i18n.when(moment, "en") == "Nov 25, 2026 21:29"
        assert i18n.when(moment, seconds=True) == "Nov 25, 2026 21:29:05"
        assert i18n.when(datetime(2027, 1, 1, 0, 0), "en") == "Jan 1, 2027 00:00"


class TestTheCodeAsksForMessagesThatExist:
    """A message asked for by a name the code writes out is in the
    dictionary; one asked for by a composed name has a family to come
    from. A test that never reaches a branch cannot vouch for it: this
    does, for every line of the package."""

    ASKED = re.compile(r"""\bt\(\s*(f?)["']([a-z0-9_.]+)""")

    def sources(self):
        return sorted(path for path in PACKAGE.glob("*.py") if path.name != "i18n.py")

    def test_every_message_asked_for_by_name_exists(self):
        missing = []
        for path in self.sources():
            for composed, name in self.ASKED.findall(path.read_text(encoding="utf-8")):
                if not composed and not i18n.has(name):
                    missing.append(f"{path.name}: {name}")
        assert missing == []

    def test_every_family_a_composed_name_comes_from_has_messages(self):
        families = set()
        for path in self.sources():
            for composed, name in self.ASKED.findall(path.read_text(encoding="utf-8")):
                if composed:
                    # "report.section.sec_{key}" names the family
                    # report.section.sec; the braces and what follows are
                    # the composed part.
                    families.add(name.split("{")[0].rstrip("_"))
        # A composed key names a family: every key of the dictionary that
        # starts with it says its members exist.
        known = {key.rsplit(".", 1)[0] for key in i18n._messages}
        members = lambda family: any(k.startswith(family + ".") for k in i18n._messages)
        missing = sorted(f for f in families
                         if not any(k.startswith(f) for k in i18n._messages))
        assert missing == [], missing


def test_the_catalog_of_the_page_holds_the_messages_of_the_page_only(monkeypatch):
    monkeypatch.setattr(i18n, "_messages", {
        "page.title": {"en": "My AI team", "ru": "Моя AI-команда"},
        "page.card.plan": {"en": "Work plan", "ru": "План работы"},
        "viewmodel.state.free": {"en": "Free", "ru": "Свободен"}})
    assert list(i18n.catalog("page")) == ["page.card.plan", "page.title"]
    assert i18n.catalog("page")["page.title"]["ru"] == "Моя AI-команда"


# ------------------------------------------- no word written outside the dictionary

import ast


def russian_literals(path: Path) -> list[str]:
    """Every string a module writes that holds a Cyrillic letter, with
    its line: a word of the product that did not move into the
    dictionary. A docstring is for the one who reads the code, not a
    word the product says, and is not one."""
    found: list[str] = []

    class Words(ast.NodeVisitor):
        def visit_Expr(self, node: ast.Expr) -> None:      # a docstring
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                return
            self.generic_visit(node)

        def visit_Constant(self, node: ast.Constant) -> None:
            if isinstance(node.value, str) and re.search("[\\u0400-\\u04ff]", node.value):
                found.append(f"{path.name}:{node.lineno}: {node.value[:70]!r}")

    Words().visit(ast.parse(path.read_text(encoding="utf-8")))
    return found


@pytest.mark.parametrize("path", sorted(PACKAGE.glob("*.py")), ids=lambda path: path.stem)
def test_no_word_of_the_product_is_written_outside_the_dictionary(path):
    assert russian_literals(path) == []
