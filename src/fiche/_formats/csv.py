"""CSV, with commas or with tabs."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias

from fiche._formats.base import Format, Settings, register
from fiche._formats.lines import ListOfOne
from fiche._formats.parts import Editor, FieldAdder, ListEditor, Parser
from fiche._formats.records import Additions, Found, RawRecord, RewriteError
from fiche._formats.tools import ended, goes_first, plain, refuse_repeated

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Container, Iterable, Iterator, Mapping

Cells: TypeAlias = list[str]


class Row(NamedTuple):
    line: int  # the last one, if a cell has line breaks
    cells: Cells
    text: str  # as it is in the file


class Table(NamedTuple):
    header: Cells
    top: str  # the header as it is in the file
    rows: list[Row]


@dataclass(frozen=True)
class TableReader:
    """Splits a text into rows and cells, and writes rows. This is what differs in each format."""

    delimiter: str
    strict: bool

    def read(self, text: str) -> Table:
        lines = io.StringIO(text, newline="").readlines()
        reader = csv.reader(lines, delimiter=self.delimiter, strict=True)
        rows = []
        done = 0
        for cells in reader:
            own = "".join(lines[done : reader.line_num])
            done = reader.line_num
            if cells:
                rows.append(Row(reader.line_num, cells, own.strip("\n") + "\n"))
        return Table(rows[0].cells, rows[0].text, rows[1:]) if rows else Table([], "", [])

    def write_row(self, cells: Iterable[str]) -> str:
        out = io.StringIO(newline="")
        csv.writer(out, delimiter=self.delimiter, lineterminator="\n").writerow(cells)
        return out.getvalue()

    def write_record(self, names: Iterable[str], record: RawRecord) -> str:
        cells = {name: write_cell(name, value) for name, value in record.items()}
        return self.write_row([cells.get(name, "") for name in names])


class CommaReader(TableReader):
    """Notices a file from Excel that has semicolons instead."""

    def read(self, text: str) -> Table:
        table = super().read(text)
        if self.strict and len(table.header) == 1 and ";" in table.header[0]:
            raise ValueError("the columns are separated by semicolons, save it with commas")
        return table


@dataclass(frozen=True)
class TableParser(Parser):
    table: TableReader

    def parse(self, text: str) -> Iterator[Found]:
        header, _, rows = self.table.read(text)
        if self.table.strict:
            refuse_repeated([name for name in header if name])
        for row in rows:
            if len(row.cells) > len(header):
                raise ValueError(f"line {row.line} has more cells than the header")
            # CSV can't tell empty from missing, so model defaults apply to both.
            fields = {k: v for k, v in zip(header, row.cells, strict=False) if v}
            yield Found(f"line {row.line}", row.line, fields)


@dataclass(frozen=True)
class TableEditor(Editor):
    table: TableReader

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        header, top, rows = self.table.read(text)
        lines = [row.text for row in rows]
        # Most changes are of a few records. A comprehension would look up every row instead.
        for i, record in changed.items():
            lines[i] = self.table.write_record(header, record)
        return top + "".join(lines)


@dataclass(frozen=True)
class ColumnAdder(FieldAdder):
    table: TableReader

    def add(self, text: str, additions: Additions) -> str:
        header, top, rows = self.table.read(text)
        columns = _new_columns(header, additions)
        front = [c for c in columns if any(goes_first(c, new) for new in additions)]
        names = front + header + [c for c in columns if c not in front]
        result = [self.table.write_row(names) if columns else top]
        for row, new in zip(rows, additions, strict=True):
            if new or columns:
                old = dict(zip(header, row.cells, strict=False))
                result.append(self.table.write_record(names, {**old, **new}))
            else:
                result.append(row.text)
        return "".join(result)


@dataclass(frozen=True)
class TableList(ListEditor):
    table: TableReader
    columns: ColumnAdder

    def write(self, records: Collection[RawRecord]) -> str:
        return self.append("", records)

    def append(self, text: str, records: Collection[RawRecord]) -> str:
        header, _, rows = self.table.read(text)
        new = _new_columns(header, records)
        names = header + new
        if new:
            blank = dict.fromkeys(new, "")
            text = (
                self.columns.add(text, [blank] * len(rows)) if rows else self.table.write_row(names)
            )
        return ended(text) + "".join(self.table.write_record(names, r) for r in records)

    def arrange(self, text: str, order: Iterable[int]) -> str:
        _, top, rows = self.table.read(text)
        return top + "".join(rows[i].text for i in order)


def delimited(delimiter: str) -> Callable[[Settings], Format]:
    """A format for tables with a header, and this character between the cells."""
    return lambda settings: table_format(TableReader(delimiter, settings.strict))


def csv_format(settings: Settings) -> Format:
    return table_format(CommaReader(",", settings.strict))


def table_format(table: TableReader) -> Format:
    columns = ColumnAdder(table)
    lists = TableList(table, columns)
    return Format(
        parser=TableParser(table),
        editor=TableEditor(table),
        writer=ListOfOne(lists),
        lists=lists,
        fields=columns,
        errors=(csv.Error,),
        typed=False,
        blanks=(None, ""),
    )


def _new_columns(header: Container[str], records: Iterable[RawRecord]) -> list[str]:
    return list(dict.fromkeys(name for new in records for name in new if name not in header))


def write_cell(name: str, value: Any) -> str:
    if isinstance(value, (list, dict)):
        raise RewriteError(f"{name}: a CSV cell can't hold a list or nested data")
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(plain(value))


register(".csv", csv_format)
register(".tsv", delimited("\t"))
