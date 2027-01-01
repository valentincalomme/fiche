"""Plain text, where each line is a record with a single value."""

from __future__ import annotations

from fiche._formats._base import Lines, Record, RewriteError, register
from fiche._formats._csv import _cell


@register(".txt")
class Text(Lines):
    typed = False
    named = False

    def read_line(self, line: str) -> dict[str, str]:
        assert self.body is not None
        return {self.body: line.strip()}

    def write_line(self, record: Record) -> str:
        for name, value in record.items():
            text = "" if isinstance(value, (list, dict)) else _cell(name, value)
            if not text or text != text.strip() or len(text.splitlines()) > 1:
                raise RewriteError(f"{name}: {value!r} doesn't fit on a line of a text file")
            return text + "\n"
        raise RewriteError("a record without a value doesn't fit in a text file")
