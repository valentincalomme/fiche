"""The parts of formats with a record on each line. Empty lines mean nothing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fiche._formats.base import Format
from fiche._formats.parts import Editor, FieldAdder, ListEditor, Parser, Writer
from fiche._formats.records import Found, RawRecord, Value
from fiche._formats.tools import ended

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator, Mapping


class Line(ABC):
    """Reads and writes a single line. This is what differs between the formats."""

    @abstractmethod
    def read(self, line: str) -> Value:
        """The raw record on a line."""

    @abstractmethod
    def write(self, record: RawRecord) -> str:
        """A record as a line, without a line break."""


@dataclass(frozen=True)
class LineParser(Parser):
    line: Line

    def parse(self, text: str) -> Iterator[Found]:
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    yield Found(f"line {number}", number, self.line.read(line))
                except ValueError as error:
                    raise ValueError(f"line {number}: {error}") from error


@dataclass(frozen=True)
class LineEditor(Editor):
    line: Line

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        lines, places = _split(text)
        for i, record in changed.items():
            lines[places[i]] = self.line.write(record) + "\n"
        return "".join(lines)


@dataclass(frozen=True)
class LineList(ListEditor):
    line: Line

    def write(self, records: Iterable[RawRecord]) -> str:
        return "".join(self.line.write(record) + "\n" for record in records)

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        return ended(text) + self.write(records)

    def arrange(self, text: str, order: Collection[int]) -> str:
        lines, places = _split(text)
        if list(order) != sorted(order):
            # The groups that empty lines make mean nothing any more after sorting
            return "".join(lines[places[i]] for i in order)
        gone = set(places) - {places[i] for i in order}
        return "".join(line for place, line in enumerate(lines) if place not in gone)


@dataclass(frozen=True)
class ListOfOne(Writer):
    """Writes one record as a list, for formats that only have lists."""

    lists: ListEditor

    def write(self, record: RawRecord) -> str:
        return self.lists.write([record])


def lines(
    line: Line, *, fields: FieldAdder | None = None, typed: bool = True, named: bool = True
) -> Format:
    """A format with a record on each line."""
    lists = LineList(line)
    return Format(
        parser=LineParser(line),
        editor=LineEditor(line),
        writer=ListOfOne(lists),
        lists=lists,
        fields=fields,
        typed=typed,
        named=named,
    )


def _split(text: str) -> tuple[list[str], list[int]]:
    """Every line, and the places of those that hold a record."""
    lines = [line + "\n" for line in ended(text).split("\n")[:-1]]
    return lines, [place for place, line in enumerate(lines) if line.strip()]
