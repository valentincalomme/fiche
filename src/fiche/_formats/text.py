"""Plain text, where each line is a record with a single value."""

from __future__ import annotations

from dataclasses import replace

from fiche._formats.base import Format, Settings, lines, register
from fiche._formats.csv import write_cell
from fiche._formats.records import RawRecord, RewriteError


def text(settings: Settings) -> Format:
    def read(line: str) -> dict[str, str]:
        assert settings.body is not None
        return {settings.body: line.strip()}

    return replace(lines(read, _write, typed=False), named=False)


def _write(record: RawRecord) -> str:
    for name, value in record.items():
        written = "" if isinstance(value, (list, dict)) else write_cell(name, value)
        if not written or written != written.strip() or len(written.splitlines()) > 1:
            raise RewriteError(f"{name}: {value!r} doesn't fit on a line of a text file")
        return written
    raise RewriteError("a record without a value doesn't fit in a text file")


register(".txt", text)
