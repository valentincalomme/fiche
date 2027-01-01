"""What every file format has to do, and what several of them share."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date, datetime, time
from typing import Any, ClassVar, Literal, NamedTuple, TypeVar

Record = Mapping[str, Any]
Additions = Sequence[Record]


class Found(NamedTuple):
    """A raw record in a file, and where it starts."""

    position: str  # "line 3" or "record 2"
    line: int | None  # only for formats whose parser tells it
    raw: Any


class RewriteError(ValueError):
    """The file can't be rewritten safely, so it is left alone."""


class First(dict[str, Any]):
    """Additions of which one, the record's ID, belongs at the top of the record."""

    key: str | None = None


class Format(ABC):
    """Reads and changes the text of files in one format.

    The rest of fiche only uses what is here, and never looks at the extension of a file. So a
    new format is a class with `@register`, and nothing else has to know it. It can be in this
    folder, or in the code of someone who uses fiche: `fiche.formats` has all of this too.

    This class has what every format can do. The ones below it have what only some can, so that
    no format has to pretend: `ListFormat`, `FieldFormat` and `CommentFormat`.

    The text comes without the mark of Excel, and with a plain line break after each line. Text
    that can't be read is a ValueError, or one of `errors`. A change that can't be made safely is
    a RewriteError.
    """

    errors: ClassVar[tuple[type[Exception], ...]] = ()
    """What its parser raises, apart from ValueError."""

    typed: ClassVar[bool] = True
    """False if every value is text, such as in CSV."""

    named: ClassVar[bool] = True
    """False if a record is one value, for the only field of its model."""

    blanks: ClassVar[tuple[Any, ...]] = ()
    """Values that look the same in a file as a field that was left out."""

    schemas: ClassVar[Literal["json", "yaml", "toml"] | None] = None
    """The kind of editor support that checks these files with a JSON Schema, if there is any."""

    def __init__(self, at: str | None, body: str | None, strict: bool) -> None:
        self.at = at  # the top-level entry that holds the records, or None if they are at the top
        self.body = body  # the field for text that has no name in the file
        self.strict = strict  # refuse what is probably a mistake, such as a field written twice

    @abstractmethod
    def parse(self, text: str) -> Iterator[Found]:
        """Yield every raw record, with its place."""

    @abstractmethod
    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        """Replace records, given by their number. They have no fields that they didn't have."""

    @abstractmethod
    def dump_one(self, record: Record) -> str:
        """The text of a new file with a single record."""


FORMATS: dict[str, type[Format]] = {}
"""Every format, by the extensions of its files. `register` fills it."""

F = TypeVar("F", bound=Format)


def register(*suffixes: str) -> Callable[[type[F]], type[F]]:
    """Use the class below this for files with these extensions, such as ".csv"."""

    def add(kind: type[F]) -> type[F]:
        if missing := sorted(getattr(kind, "__abstractmethods__", ())):
            raise TypeError(f"the format {kind.__name__} still needs {', '.join(missing)}")
        for suffix in suffixes:
            if not re.fullmatch(r"\.[^.A-Z]+", suffix):
                raise TypeError(f"write the extension {suffix!r} in lowercase, with one dot")
            # A module can be loaded again, as in a notebook
            if (old := FORMATS.get(suffix)) and _full_name(old) != _full_name(kind):
                raise TypeError(f"{suffix} files already have the format {old.__name__}")
            FORMATS[suffix] = kind
        return kind

    return add


def _full_name(kind: type[Format]) -> str:
    return f"{kind.__module__}.{kind.__qualname__}"


class ListFormat(Format):
    """A format whose files can hold a list of records."""

    @abstractmethod
    def dump_list(self, records: Sequence[Record]) -> str:
        """The text of a new file with a list."""

    @abstractmethod
    def append(self, text: str, records: Sequence[Record]) -> str:
        """Add records at the end."""

    @abstractmethod
    def arrange(self, text: str, order: Sequence[int]) -> str:
        """Put the records in this order, and remove those that are not in it."""


class FieldFormat(Format):
    """A format in which a record can get more fields, such as an ID that was missing."""

    @abstractmethod
    def add_fields(self, text: str, additions: Additions) -> str:
        """Add fields to records. There is an item for each record, which can be empty."""


class CommentFormat(Format):
    """A format that can have comments."""

    @abstractmethod
    def has_comments(self, text: str) -> bool:
        """Whether there are any, which another format could lose."""


class Rows(ListFormat):
    """A format whose files are always a list, with one record after the other."""

    def dump_one(self, record: Record) -> str:
        return self.append("", [record])

    def dump_list(self, records: Sequence[Record]) -> str:
        return self.append("", records)


class Lines(Rows):
    """A format with a record on each line. Empty lines mean nothing."""

    @abstractmethod
    def read_line(self, line: str) -> Any:
        """The raw record on a line."""

    @abstractmethod
    def write_line(self, record: Record) -> str:
        """A record as a line, with its line break."""

    def parse(self, text: str) -> Iterator[Found]:
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    yield Found(f"line {number}", number, self.read_line(line))
                except ValueError as error:
                    raise ValueError(f"line {number}: {error}") from error

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        lines, places = _lines(text)
        for i, record in changed.items():
            lines[places[i]] = self.write_line(record)
        return "".join(lines)

    def arrange(self, text: str, order: Sequence[int]) -> str:
        lines, places = _lines(text)
        if list(order) != sorted(order):
            # The groups that empty lines make mean nothing any more after sorting
            return "".join(lines[places[i]] for i in order)
        gone = {place for i, place in enumerate(places) if i not in order}
        return "".join(line for place, line in enumerate(lines) if place not in gone)

    def append(self, text: str, records: Sequence[Record]) -> str:
        return _ended(text) + "".join(map(self.write_line, records))


class Document(ListFormat, FieldFormat):
    """A format whose files are one value, with the records at the top or in the entry `at`."""

    @abstractmethod
    def load(self, text: str) -> Any:
        """The value of the whole file."""

    def parse(self, text: str) -> Iterator[Found]:
        return records_in(holder_of(self.load(text), self.at))

    def holds_list(self, text: str) -> bool:
        """Whether this file holds a list, and not a single record."""
        return isinstance(holder_of(self.load(text), self.at), list)

    def other_entries(self, text: str) -> list[str]:
        """What a file holds next to the entry with its records."""
        if self.at is None:
            return []
        return [str(name) for name in self.load(text) or () if name != self.at]


def holder_of(data: Any, at: str | None) -> Any:
    """The part of a whole file's value that holds the records."""
    if at is None:
        return data
    if not isinstance(data, dict) or at not in data:
        raise ValueError(f"no top-level entry {at!r}")
    return data[at]


def records_in(data: Any, lines: Sequence[int] | None = None) -> Iterator[Found]:
    """The records in a list, or a single one, which start on these lines."""
    if isinstance(data, list):
        for number, item in enumerate(data, start=1):
            yield Found(f"record {number}", lines[number - 1] if lines else None, item)
    elif isinstance(data, dict):
        yield Found("record 1", lines[0] if lines else None, data)
    else:
        # Every problem with a file is a ValueError
        # ruff: ignore[type-check-without-type-error]
        raise ValueError(f"expected a list or a mapping, found {type(data).__name__}")


def _lines(text: str) -> tuple[list[str], list[int]]:
    """Every line, and the places of those that hold a record."""
    lines = [line + "\n" for line in _ended(text).split("\n")[:-1]]
    return lines, [place for place, line in enumerate(lines) if line.strip()]


def _refuse_repeated(names: Sequence[str]) -> None:
    for name in names:
        if names.count(name) > 1:
            raise ValueError(f"{name!r} is written twice")


def _ended(text: str) -> str:
    return text if not text or text.endswith("\n") else text + "\n"


def _goes_first(name: str, new: Mapping[str, Any]) -> bool:
    return isinstance(new, First) and new.key == name


def _plain(value: Any) -> Any:
    """Dates as text, and mappings as plain dictionaries."""
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _move(
    lines: Sequence[str], starts: Sequence[int], end: int, order: Sequence[int], empty: str = ""
) -> str:
    """Reorder blocks of lines. A block owns the comment lines directly above it.

    Blocks that are not in `order` are removed. If none is left, `empty` takes their place.

    The blank lines between blocks stay where they are.
    """
    tops = []
    for start in starts:
        top = start
        while top > 0 and lines[top - 1].lstrip().startswith("#"):
            top -= 1
        tops.append(top)
    blocks = []
    for top, stop in zip(tops, [*tops[1:], end], strict=True):
        filled = stop
        while filled > top and not lines[filled - 1].strip():
            filled -= 1
        blocks.append((lines[top:filled], lines[filled:stop]))
    moved = [*lines[: tops[0]]]
    for position, index in enumerate(order):
        moved += [*blocks[index][0], *blocks[position][1]]
    if empty:
        moved.append(empty)
    return "\n".join([*moved, *lines[end:]])
