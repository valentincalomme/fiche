"""What every file format has to do, and what several of them share."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from datetime import date, datetime, time
from typing import Any, ClassVar, Literal, NamedTuple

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
    """Reads and writes the files of one format.

    The rest of fiche only uses what is here, and never looks at the extension of a file. So a
    new format is a class in this folder, and a place in `fiche._files.FORMATS`.

    A format has no state, and doesn't read or write files. It gets their text without the mark
    of Excel, and with a plain line break after each line. Text that it can't read is a
    ValueError, or one of `errors`. A change that it can't make safely is a RewriteError.

    Every method gets what any format may need, so a format can ignore some of it:

    at:   the top-level entry that holds the records, or None if they are at the top.
    body: the field for text that has no name in the file.
    """

    suffixes: ClassVar[tuple[str, ...]]
    """The extensions of its files, in lowercase."""

    errors: ClassVar[tuple[type[Exception], ...]] = ()
    """What its parser raises, apart from ValueError."""

    typed: ClassVar[bool] = True
    """False if every value is text, such as in CSV."""

    named: ClassVar[bool] = True
    """False if a record is one value, without the name of its field."""

    single: ClassVar[bool] = False
    """Whether a file always holds one record, and never a list."""

    schemas: ClassVar[Literal["json", "yaml", "toml"] | None] = None
    """The kind of editor support that checks these files with a JSON Schema, if there is any."""

    def shows(self, value: Any) -> bool:
        """Whether a field with this value differs from one that was left out."""
        return True

    @abstractmethod
    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        """Yield every raw record, with its place. See `fiche._files.parse`."""

    @abstractmethod
    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        """Add missing fields, then reorder. See `fiche._files.rewrite`."""

    @abstractmethod
    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        """Turn the old records into the new ones. None removes one. See `fiche._files.edit`."""

    @abstractmethod
    def dump(
        self, records: Sequence[Record], at: str | None, body: str | None, *, many: bool
    ) -> str:
        """The text of a new file. See `fiche._files.dump`."""

    @abstractmethod
    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        """Add records at the end of a file's list. See `fiche._files.append`."""

    @abstractmethod
    def holds_list(self, text: str, at: str | None) -> bool:
        """Whether a file holds a list of records, and not a single one."""

    def other_entries(self, text: str, at: str | None) -> list[str]:
        """What a file holds next to the entry with its records."""
        return []

    def has_comments(self, text: str) -> bool:
        return False


class Rows(Format):
    """A format whose files are always a list, with one record after the other."""

    def dump(
        self, records: Sequence[Record], at: str | None, body: str | None, *, many: bool
    ) -> str:
        return self.append("", at, records)

    def holds_list(self, text: str, at: str | None) -> bool:
        return True


class Document(Format):
    """A format whose files are one value, with the records at the top or in the entry `at`."""

    @abstractmethod
    def load(self, text: str, *, strict: bool = True) -> Any:
        """The value of the whole file."""

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        return records_in(holder_of(self.load(text, strict=strict), at))

    def holds_list(self, text: str, at: str | None) -> bool:
        return isinstance(holder_of(self.load(text), at), list)

    def other_entries(self, text: str, at: str | None) -> list[str]:
        return [] if at is None else [str(name) for name in self.load(text) or () if name != at]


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
