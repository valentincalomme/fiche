"""What a file format is made of, and the parts that several formats share."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any, Literal, TypeAlias

from fiche._formats.records import Additions, Found, RawRecord, Value
from fiche._formats.tools import ended, holder_of, records_in


@dataclass(frozen=True)
class Settings:
    """What a collection says about its files, for the formats that need it."""

    at: str | None = None
    """The top-level entry that holds the records, or None if they are at the top."""

    body: str | None = None
    """The field for text that has no name in the file."""

    strict: bool = True
    """Refuse what is probably a mistake, such as a field that is written twice."""


DEFAULTS = Settings()


@dataclass(frozen=True, kw_only=True)
class Lists:
    """What a format can do if its files can hold a list of records."""

    dump: Callable[[Collection[RawRecord]], str]
    """The text of a new file with a list."""

    append: Callable[[str, Collection[RawRecord]], str]
    """Add records at the end."""

    arrange: Callable[[str, Collection[int]], str]
    """Put the records in this order, and remove those that are not in it."""


@dataclass(frozen=True, kw_only=True)
class Format:
    """How to read and change the text of files, put together from functions.

    The rest of fiche only uses what is here, and never looks at the extension of a file. So a
    new format only has to be registered. That can be in this folder, or in the code of someone
    who uses fiche: `fiche.formats` has all of this too.

    What only some formats can do is None for the others, so that no format has to pretend.

    The text comes without the mark of Excel, and with a plain line break after each line. Text
    that can't be read is a ValueError, or one of `errors`. A change that can't be made safely is
    a RewriteError.
    """

    parse: Callable[[str], Iterator[Found]]
    """Yield every raw record, with its place."""

    change: Callable[[str, Mapping[int, Any]], str]
    """Replace records, given by their number. They have no fields that they didn't have."""

    dump_one: Callable[[RawRecord], str]
    """The text of a new file with a single record."""

    lists: Lists | None = None
    """None if a file always holds one record."""

    holds_list: Callable[[str], bool] | None = None
    """Whether this file holds a list, if only some files do."""

    other_entries: Callable[[str], list[str]] | None = None
    """What a file holds next to the entry with its records."""

    add_fields: Callable[[str, Additions], str] | None = None
    """Add fields to records, such as an ID that was missing. There is an item for each record."""

    has_comments: Callable[[str], bool] | None = None
    """Whether there are any comments, which another format could lose."""

    errors: tuple[type[Exception], ...] = ()
    """What its parser raises, apart from ValueError."""

    typed: bool = True
    """False if every value is text, such as in CSV."""

    named: bool = True
    """False if a record is one value, for the only field of its model."""

    blanks: tuple[Any, ...] = ()
    """Values that look the same in a file as a field that was left out."""

    schemas: Literal["json", "yaml", "toml"] | None = None
    """The kind of editor support that checks these files with a JSON Schema, if there is any."""


Builder: TypeAlias = Callable[[Settings], Format]

FORMATS: dict[str, Format | Builder] = {}
"""Every format, by the extension of its files. `register` fills it."""

SUFFIX = re.compile(r"\.[^.A-Z]+")


def register(suffix: str, one: Format | Builder) -> None:
    """Use a format for files with this extension, such as ".csv".

    A format that depends on the settings of a collection is a function that takes them.
    """
    if not SUFFIX.fullmatch(suffix):
        raise TypeError(f"write the extension {suffix!r} in lowercase, with one dot")
    FORMATS[suffix] = one


@dataclass(frozen=True)
class Lines:
    """Text with a record on each line. Empty lines mean nothing."""

    read: Callable[[str], Value]
    write: Callable[[RawRecord], str]

    def parse(self, text: str) -> Iterator[Found]:
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    yield Found(f"line {number}", number, self.read(line))
                except ValueError as error:
                    raise ValueError(f"line {number}: {error}") from error

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        lines, places = _lines(text)
        for i, record in changed.items():
            lines[places[i]] = self.write(record) + "\n"
        return "".join(lines)

    def arrange(self, text: str, order: Collection[int]) -> str:
        lines, places = _lines(text)
        if list(order) != sorted(order):
            # The groups that empty lines make mean nothing any more after sorting
            return "".join(lines[places[i]] for i in order)
        gone = set(places) - {places[i] for i in order}
        return "".join(line for place, line in enumerate(lines) if place not in gone)

    def append(self, text: str, records: Collection[RawRecord]) -> str:
        return ended(text) + "".join(self.write(record) + "\n" for record in records)


def lines(
    read: Callable[[str], Value], write: Callable[[RawRecord], str], *, typed: bool = True
) -> Format:
    """A format with a record on each line, from how to read and write one line."""
    text = Lines(read, write)
    return Format(
        parse=text.parse,
        change=text.change,
        dump_one=lambda record: text.append("", [record]),
        lists=Lists(dump=partial(text.append, ""), append=text.append, arrange=text.arrange),
        typed=typed,
    )


@dataclass(frozen=True)
class Document:
    """A file that is one value, with the records at the top or in the entry `at`."""

    load: Callable[[str], Value]
    at: str | None

    def parse(self, text: str) -> Iterator[Found]:
        return records_in(holder_of(self.load(text), self.at))

    def holds_list(self, text: str) -> bool:
        return isinstance(holder_of(self.load(text), self.at), list)

    def other_entries(self, text: str) -> list[str]:
        data = None if self.at is None else self.load(text)
        return [str(name) for name in data if name != self.at] if isinstance(data, dict) else []


def _lines(text: str) -> tuple[list[str], list[int]]:
    """Every line, and the places of those that hold a record."""
    lines = [line + "\n" for line in ended(text).split("\n")[:-1]]
    return lines, [place for place, line in enumerate(lines) if line.strip()]
