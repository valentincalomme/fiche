"""CSV, with commas or with tabs."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias

from fiche._formats.base import Format, Lists, Settings, register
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
class Delimited:
    """A table as text, with a header. Its formats differ in what separates the cells."""

    delimiter: str
    strict: bool

    def read_table(self, text: str) -> Table:
        lines = io.StringIO(text, newline="").readlines()
        reader = csv.reader(lines, delimiter=self.delimiter, strict=True)
        rows = []
        done = 0
        for cells in reader:
            own = "".join(lines[done : reader.line_num])
            done = reader.line_num
            if cells:
                rows.append(Row(reader.line_num, cells, own.strip("\n") + "\n"))
        if not rows:
            return Table([], "", [])
        header = rows[0].cells
        if self.strict and self.delimiter == "," and len(header) == 1 and ";" in header[0]:
            raise ValueError("the columns are separated by semicolons, save it with commas")
        return Table(header, rows[0].text, rows[1:])

    def write_row(self, cells: Iterable[str]) -> str:
        out = io.StringIO(newline="")
        csv.writer(out, delimiter=self.delimiter, lineterminator="\n").writerow(cells)
        return out.getvalue()

    def parse(self, text: str) -> Iterator[Found]:
        header, _, rows = self.read_table(text)
        if self.strict:
            refuse_repeated([name for name in header if name])
        for row in rows:
            if len(row.cells) > len(header):
                raise ValueError(f"line {row.line} has more cells than the header")
            # CSV can't tell empty from missing, so model defaults apply to both.
            fields = {k: v for k, v in zip(header, row.cells, strict=False) if v}
            yield Found(f"line {row.line}", row.line, fields)

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        header, top, rows = self.read_table(text)
        lines = [row.text for row in rows]
        # Most changes are of a few records. A comprehension would look up every row instead.
        for i, record in changed.items():
            lines[i] = self._write_record(header, record)
        return top + "".join(lines)

    def add_fields(self, text: str, additions: Additions) -> str:
        header, top, rows = self.read_table(text)
        columns = _new_columns(header, additions)
        front = [c for c in columns if any(goes_first(c, new) for new in additions)]
        names = front + header + [c for c in columns if c not in front]
        result = [self.write_row(names) if columns else top]
        for row, new in zip(rows, additions, strict=True):
            if new or columns:
                old = dict(zip(header, row.cells, strict=False))
                result.append(self._write_record(names, {**old, **new}))
            else:
                result.append(row.text)
        return "".join(result)

    def arrange(self, text: str, order: Iterable[int]) -> str:
        _, top, rows = self.read_table(text)
        return top + "".join(rows[i].text for i in order)

    def append(self, text: str, records: Collection[RawRecord]) -> str:
        header, _, rows = self.read_table(text)
        columns = _new_columns(header, records)
        names = header + columns
        if columns:
            blank = dict.fromkeys(columns, "")
            text = self.add_fields(text, [blank] * len(rows)) if rows else self.write_row(names)
        return ended(text) + "".join(self._write_record(names, record) for record in records)

    def _write_record(self, names: Iterable[str], record: RawRecord) -> str:
        cells = {name: write_cell(name, value) for name, value in record.items()}
        return self.write_row([cells.get(name, "") for name in names])


def delimited(delimiter: str) -> Callable[[Settings], Format]:
    """A format for tables with a header, and this character between the cells."""

    def build(settings: Settings) -> Format:
        table = Delimited(delimiter, settings.strict)
        return Format(
            parse=table.parse,
            change=table.change,
            dump_one=lambda record: table.append("", [record]),
            lists=Lists(dump=partial(table.append, ""), append=table.append, arrange=table.arrange),
            add_fields=table.add_fields,
            errors=(csv.Error,),
            typed=False,
            blanks=(None, ""),
        )

    return build


def _new_columns(header: Container[str], records: Iterable[RawRecord]) -> list[str]:
    return list(dict.fromkeys(name for new in records for name in new if name not in header))


def write_cell(name: str, value: Any) -> str:
    if isinstance(value, (list, dict)):
        raise RewriteError(f"{name}: a CSV cell can't hold a list or nested data")
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(plain(value))


register(".csv", delimited(","))
register(".tsv", delimited("\t"))
