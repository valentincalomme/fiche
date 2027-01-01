"""Plain text, where each line is a record with a single value."""

from __future__ import annotations

from dataclasses import dataclass, replace

from fiche._formats.base import Format, Settings, register
from fiche._formats.csv import write_cell
from fiche._formats.lines import Line, lines
from fiche._formats.records import RawRecord, RewriteError


@dataclass(frozen=True)
class TextLine(Line):
    field: str | None

    def read(self, line: str) -> dict[str, str]:
        assert self.field is not None
        return {self.field: line.strip()}

    def write(self, record: RawRecord) -> str:
        for name, value in record.items():
            text = "" if isinstance(value, (list, dict)) else write_cell(name, value)
            if not text or text != text.strip() or len(text.splitlines()) > 1:
                raise RewriteError(f"{name}: {value!r} doesn't fit on a line of a text file")
            return text
        raise RewriteError("a record without a value doesn't fit in a text file")


def text_format(settings: Settings) -> Format:
    return replace(lines(TextLine(settings.body), typed=False), named=False)


register(".txt", text_format)
