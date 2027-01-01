"""Plain text, where each line is a record with a single value."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fiche._formats._base import Additions, Found, Record, RewriteError, Rows, _ended
from fiche._formats._csv import _cell

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence


class Text(Rows):
    suffixes = (".txt",)
    typed = False
    named = False

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        assert body is not None
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                yield Found(f"line {number}", number, {body: line.strip()})

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        # A line is a whole record, so there is never anything to add to one
        lines = [line for line in text.split("\n") if line.strip()]
        return "".join(lines[i] + "\n" for i in order)

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        return _edit_lines(text, new, old)

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        return _ended(text) + "".join(_line(r) for r in records)


def _edit_lines(text: str, records: Sequence[Any | None], old: Sequence[Any]) -> str:
    pairs = iter(zip(old, records, strict=True))
    result = ""
    for line in _ended(text).split("\n")[:-1]:
        before, record = next(pairs) if line.strip() else (None, None)
        if record == before:
            result += line + "\n"
        elif record is not None:
            result += _line(record)
    return result


def _line(record: Mapping[str, Any]) -> str:
    for name, value in record.items():
        text = "" if isinstance(value, (list, dict)) else _cell(name, value)
        if not text or text != text.strip() or len(text.splitlines()) > 1:
            raise RewriteError(f"{name}: {value!r} doesn't fit on a line of a text file")
        return text + "\n"
    raise RewriteError("a record without a value doesn't fit in a text file")
