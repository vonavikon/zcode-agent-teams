"""The words of the product, in every language it speaks.

One dictionary: every sentence a reader can meet is a message with a
key, and a message has its text in each language (``messages/*.json``,
one file per module that speaks). Nothing else in the package holds a
word of the product: a function that builds a sentence asks ``t()``.

The language is a fact of the request and lives in a context variable,
so a function never carries it through its signature. An entry point
(the snapshot of the board, the report, the review of a brief) takes
``lang`` and sets it for everything it calls (``in_language``). Without
that the language is the one already in the context, and without one
too it is the primary language of the product, English. A thread starts
with the default: a server thread sets the language of its request.

A message is a text with ``{fields}``, or a table of plural forms::

    "viewmodel.times": {
        "en": {"one": "{n} time", "other": "{n} times"},
        "ru": {"one": "{n} раз", "few": "{n} раза", "other": "{n} раз"}}

Russian takes ``one``, ``few`` and ``other``; English takes ``one`` and
``other``. A text never holds a long dash (the owner does not want
them), and the English text never holds a Cyrillic letter. A test keeps
the dictionary whole: the same languages and the same fields on every
key, and every key the code asks for present in the dictionary.
"""
from __future__ import annotations

import calendar
import functools
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

LANGS = ("en", "ru")
DEFAULT_LANG = "en"
FORMS = {"en": ("one", "other"), "ru": ("one", "few", "other")}
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
CYRILLIC = re.compile(r"[\u0400-\u04ff]")
KEY = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")
FIELD = re.compile(r"\{([a-z][a-z0-9_]*)\}")

_messages_dir = Path(__file__).with_name("messages")
_messages: dict[str, dict] = {}
_current: ContextVar[str] = ContextVar("agent_teams_lang", default=DEFAULT_LANG)


def load() -> dict[str, dict]:
    """Every message of every file of the dictionary, by key and then by
    language. A key defined twice is a mistake of two files and fails
    here, at import, rather than in one language on one page."""
    table: dict[str, dict] = {}
    for path in sorted(_messages_dir.glob("*.json")):
        for key, texts in json.loads(path.read_text(encoding="utf-8")).items():
            if key in table:
                raise RuntimeError(f"the message {key!r} is defined twice")
            table[key] = texts
    return table


def normalise(lang: str | None) -> str | None:
    """A language of the product, or None when the caller leaves the
    choice to the context. Anything else is a mistake of the caller."""
    if lang is None:
        return None
    if lang not in LANGS:
        raise ValueError(f"unknown language {lang!r}: the product speaks {', '.join(LANGS)}")
    return lang


def current() -> str:
    """The language of what is being built right now."""
    return _current.get()


@contextmanager
def use(lang: str | None):
    """The language of everything built inside the block. ``None`` keeps
    the language of the context around it."""
    chosen = normalise(lang)
    if chosen is None:
        yield
        return
    token = _current.set(chosen)
    try:
        yield
    finally:
        _current.reset(token)


def in_language(build):
    """For an entry point that takes ``lang`` (a keyword): the language
    is set for the whole call, and a call without it keeps the context."""
    @functools.wraps(build)
    def wrapped(*args, **kwargs):
        with use(kwargs.get("lang")):
            return build(*args, **kwargs)
    wrapped.__doc__ = (build.__doc__ or "") + \
        "\n\n    ``lang`` is the language of every word it builds (``en`` or\n    ``ru``); without it, the language of the context, else English."
    return wrapped


def form(lang: str, n) -> str:
    """The plural form a number takes in a language."""
    if isinstance(n, bool) or not isinstance(n, int):
        return "other"
    if lang == "ru":
        last, tenth = abs(n) % 10, abs(n) % 100
        if last == 1 and tenth != 11:
            return "one"
        if 2 <= last <= 4 and not 12 <= tenth <= 14:
            return "few"
        return "other"
    return "one" if n == 1 else "other"


class _Fields(dict):
    """The fields of a message; a field the caller did not give is a
    mistake of the caller and is said so, never shown as a name."""
    def __missing__(self, name: str) -> str:
        raise KeyError(f"the message has no field {name!r}")


def t(key: str, _form: str | None = None, **fields) -> str:
    """A message in the language of the context, its fields filled. A
    message of plural forms needs the number as ``n``: without one it is
    a mistake of the caller, never a "None" shown to a reader. ``_form``
    overrides the form the number would choose (a fraction is a "few"
    in Russian, which no number says by itself)."""
    try:
        texts = _messages[key]
    except KeyError:
        raise KeyError(f"no message {key!r} in the dictionary") from None
    lang = current()
    text = texts.get(lang)
    if not isinstance(text, (str, dict)):
        raise KeyError(f"the message {key!r} has no text in {lang!r}")
    if isinstance(text, dict):
        if "n" not in fields:
            raise KeyError(f"the message {key!r} counts and needs the number n")
        text = text.get(_form or form(lang, fields["n"]), text.get("other"))
    return text.format_map(_Fields(fields))


def has(key: str) -> bool:
    return key in _messages


def catalog(prefix: str) -> dict[str, dict]:
    """The messages of one module (by the first part of their key), for
    the page of the board, which reads the same dictionary."""
    start = prefix + "."
    return {key: texts for key, texts in sorted(_messages.items()) if key.startswith(start)}


# ------------------------------------------------------- numbers and time

def money(value: float | None) -> str:
    """A sum in US dollars as every part of the product writes it. A sum
    under a cent keeps its six signs rather than becoming a zero; a
    budget that was not agreed is said in words, never as a zero."""
    if value is None:
        return t("i18n.money.unset")
    return f"${value:,.2f}" if value >= 0.01 or value == 0 else f"${value:.6f}"


def duration(seconds, lang: str | None = None) -> str:
    """A length of time in words: under a minute in seconds, under an
    hour in minutes, then hours and minutes, and days once there are
    any (45 s, 12 min, 1 h 5 min, 1 d 1 h)."""
    total = max(0, int(seconds))
    with use(lang):
        def unit(name: str) -> str:
            return t(f"i18n.duration.{name}")
        if total < 60:
            return f"{total} {unit('second')}"
        minutes = total // 60
        if total < 3600:
            return f"{minutes} {unit('minute')}"
        hours, minutes = divmod(minutes, 60)
        if hours < 24:
            return f"{hours} {unit('hour')}" + (f" {minutes} {unit('minute')}" if minutes else "")
        days, hours = divmod(hours, 24)
        return f"{days} {unit('day')}" + (f" {hours} {unit('hour')}" if hours else "")


def when(moment, lang: str | None = None, *, seconds: bool = False) -> str:
    """A moment in words: 25.11.2026 21:29 in Russian, Nov 25, 2026 21:29
    in English. The zone is the one of the moment it is given in."""
    with use(lang):
        if _current.get() == "ru":
            text = moment.strftime("%d.%m.%Y %H:%M")
        else:
            text = f"{calendar.month_abbr[moment.month]} {moment.day}, {moment.year} {moment:%H:%M}"
        return text + (f":{moment:%S}" if seconds else "")


# ----------------------------------------------------------- the dictionary

def problems() -> list[str]:
    """What is wrong with the dictionary, one line per fault. Empty when
    every message can be shown in every language. The tests call it, and
    so does anyone who adds a message."""
    faults: list[str] = []
    for key, texts in sorted(_messages.items()):
        say = lambda fault: faults.append(f"{key!r}: {fault}")
        if not isinstance(texts, dict):
            say("a message is a text by language")
            continue
        if not KEY.fullmatch(key):
            say("a key is lower case words and digits joined by dots")
            continue
        if not (_messages_dir / f"{key.split('.')[0]}.json").is_file():
            say(f"no file messages/{key.split('.')[0]}.json holds it")
        missing = [lang for lang in LANGS if lang not in texts]
        if missing:
            say(f"no text in {', '.join(missing)}")
            continue
        if len({isinstance(texts[lang], dict) for lang in LANGS}) != 1:
            say("plural forms in one language and a plain text in another")
            continue
        fields: dict[str, set[str]] = {}
        for lang in LANGS:
            text = texts[lang]
            pieces = list(text.values()) if isinstance(text, dict) else [text]
            if not all(isinstance(piece, str) for piece in pieces):
                say(f"not text in {lang}")
                continue
            if isinstance(text, dict):
                if not set(text) <= set(FORMS[lang]) or "other" not in text:
                    say(f"{lang} takes the forms {', '.join(FORMS[lang])} and always 'other'")
            fields[lang] = {name for piece in pieces for name in FIELD.findall(piece)}
            if any(not piece.strip() for piece in pieces):
                say(f"an empty text in {lang}")
            if isinstance(text, dict) and "n" not in fields[lang]:
                say(f"{lang} counts plurals and never says the number {{n}}")
            if any(dash in piece for piece in pieces for dash in DASHES):
                say(f"a long dash in {lang}")
            if lang != "ru" and CYRILLIC.search("".join(pieces)):
                say(f"a Cyrillic letter in {lang}")
        if len(fields) == len(LANGS) and any(fields[lang] != fields[LANGS[0]] for lang in LANGS):
            say("the languages do not fill the same fields")
    return faults


_messages = load()
