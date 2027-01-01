"""CSV, with commas or with tabs."""

from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING, Any, ClassVar

from fiche._formats._base import (
    Additions,
    Found,
    Record,
    RewriteError,
    Rows,
    _ended,
    _goes_first,
    _plain,
    _refuse_repeated,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence


class Csv(Rows):
    suffixes = (".csv",)
    errors = (csv.Error,)
    typed = False
    delimiter: ClassVar[str] = ","

    def shows(self, value: Any) -> bool:
        return value not in (None, "")

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        header, _, rows = _csv_rows(text, self.delimiter)
        if strict:
            if self.delimiter == "," and len(header) == 1 and ";" in header[0]:
                raise ValueError("the columns are separated by semicolons, save it with commas")
            _refuse_repeated([name for name in header if name])
        for number, cells, _ in rows:
            if len(cells) > len(header):
                raise ValueError(f"line {number} has more cells than the header")
            # CSV can't tell empty from missing, so model defaults apply to both.
            fields = {k: v for k, v in zip(header, cells, strict=False) if v}
            yield Found(f"line {number}", number, fields)

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        return _rewrite_csv(text, additions, order, self.delimiter)

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        return _edit_csv(text, new, old, self.delimiter)

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        return _append_csv(text, records, self.delimiter)


class Tsv(Csv):
    suffixes = (".tsv",)
    delimiter = "\t"


def _csv_rows(text: str, delimiter: str) -> tuple[list[str], str, list[tuple[int, list[str], str]]]:
    """The header and its own text, then each row's last line number, cells and own text."""
    lines = io.StringIO(text, newline="").readlines()
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    rows = []
    done = 0
    for cells in reader:
        own = "".join(lines[done : reader.line_num])
        done = reader.line_num
        if cells:
            rows.append((reader.line_num, cells, own.lstrip("\n").rstrip("\n") + "\n"))
    if not rows:
        return [], "", []
    return rows[0][1], rows[0][2], rows[1:]


def _csv_line(cells: Sequence[str], delimiter: str) -> str:
    out = io.StringIO(newline="")
    csv.writer(out, delimiter=delimiter, lineterminator="\n").writerow(cells)
    return out.getvalue()


def _rewrite_csv(text: str, additions: Additions, order: Sequence[int], delimiter: str) -> str:
    header, own_header, rows = _csv_rows(text, delimiter)
    columns = list(dict.fromkeys(name for new in additions for name in new if name not in header))
    front = [c for c in columns if any(_goes_first(c, new) for new in additions)]
    names = front + header + [c for c in columns if c not in front]
    head = _csv_line(names, delimiter) if columns else own_header
    result = []
    for (_, cells, own), new in zip(rows, additions, strict=True):
        if new or columns:
            values = {**dict(zip(header, cells, strict=False)), **_cells(new)}
            result.append(_csv_line([values.get(name, "") for name in names], delimiter))
        else:
            result.append(own)
    return head + "".join(result[i] for i in order)


def _edit_csv(text: str, records: Sequence[Any | None], old: Sequence[Any], delimiter: str) -> str:
    header, top, rows = _csv_rows(text, delimiter)
    result = _ended(top)
    for (_, _, line), before, record in zip(rows, old, records, strict=True):
        if record == before:
            result += _ended(line)
        elif record is not None:
            cells = _cells(record)
            result += _csv_line([cells.get(name, "") for name in header], delimiter)
    return result


def _append_csv(text: str, records: Sequence[Mapping[str, Any]], delimiter: str) -> str:
    header, _, rows = _csv_rows(text, delimiter)
    columns = list(dict.fromkeys(n for r in records for n in r if n not in header))
    names = header + columns
    if columns:
        blank: list[dict[str, Any]] = [dict.fromkeys(columns, "") for _ in rows]
        kept = _rewrite_csv(text, blank, range(len(rows)), delimiter) if rows else ""
        text = kept or _csv_line(names, delimiter)
    lines = [_cells(r) for r in records]
    return _ended(text) + "".join(
        _csv_line([line.get(name, "") for name in names], delimiter) for line in lines
    )


def _cells(new: Mapping[str, Any]) -> dict[str, str]:
    return {name: _cell(name, value) for name, value in new.items()}


def _cell(name: str, value: Any) -> str:
    if isinstance(value, (list, dict)):
        raise RewriteError(f"{name}: a CSV cell can't hold a list or nested data")
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(_plain(value))
