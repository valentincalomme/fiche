"""Read records from files of any format, and rewrite those files with small edits.

`FORMATS` is the only place that connects the extension of a file to a format.

These functions do what is the same for every format, and leave the rest to its class.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from fiche._formats._csv import Csv, Tsv
from fiche._formats._json import Json, Jsonc, Jsonl
from fiche._formats._markdown import Markdown
from fiche._formats._text import Text
from fiche._formats._toml import Toml
from fiche._formats._yaml import Yaml

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
    from pathlib import Path, PurePath

    from fiche._formats._base import Format, Found

# All of these are plain text that Git can show line by line. Formats such as Excel
# workbooks or SQLite databases are left out on purpose, since their changes can't be read.
FORMATS: tuple[Format, ...] = (
    Yaml(),
    Toml(),
    Json(),
    Jsonc(),
    Jsonl(),
    Csv(),
    Tsv(),
    Text(),
    Markdown(),
)


def suffixes() -> list[str]:
    return [suffix for one in FORMATS for suffix in one.suffixes]


def find_format(path: PurePath) -> Format | None:
    """The format of a file, from its extension, or None if fiche can't read it."""
    suffix = path.suffix.lower()
    return next((one for one in FORMATS if suffix in one.suffixes), None)


def format_of(path: PurePath) -> Format:
    """The format of a file, or a ValueError that says which ones there are."""
    found = find_format(path)
    if found is None:
        suffix = path.suffix.lower()
        raise ValueError(f"unsupported file type {suffix!r}, use one of {', '.join(suffixes())}")
    return found


@contextmanager
def _format(path: PurePath) -> Generator[Format]:
    """The format of a file, of which every error is a ValueError."""
    found = format_of(path)
    try:
        yield found
    except found.errors as error:
        raise ValueError(str(error)) from error


def _keeping_line_ends(text: str, change: Callable[[str], str]) -> str:
    """Change a text, and keep its line endings and the mark that Excel adds."""
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    result = change(_normal(text))
    return mark + (result.replace("\n", "\r\n") if "\r\n" in text else result)


def read_text(path: Path) -> str:
    # Keeps line endings as they are. The mark that Excel adds to CSVs stays too, so that
    # rewriting preserves it, and parse() drops it.
    return decode(path.read_bytes())


def decode(data: bytes) -> str:
    """The text of a file, or a ValueError that says where it isn't text."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        raise ValueError(f"line {line} is not UTF-8 text, save the file as UTF-8") from None


def parse(
    path: Path, text: str, at: str | None, body: str | None, *, strict: bool = True
) -> Iterator[Found]:
    """Yield every raw record in a file's text, with its place.

    `body` is the field for the text below the front matter of a Markdown file, or for the
    lines of a text file.

    Unless `strict`, accept a field that is written twice, and use its last value. Also accept
    a CSV file that uses semicolons, which then has a single column.
    """
    with _format(path) as found:
        yield from found.parse(_normal(text), at, body, strict=strict)


def rewrite(
    path: Path,
    text: str,
    at: str | None,
    additions: Sequence[Mapping[str, Any]],
    order: Sequence[int],
) -> str:
    """Add missing fields to records, then put the records in the given order.

    `additions` has an entry per record in the file. Everything else in the text, such as
    comments, stays as it is. The caller must check the result by parsing it.
    """
    with _format(path) as found:
        return _keeping_line_ends(text, lambda t: found.rewrite(t, at, additions, order))


def edit(
    path: Path, text: str, at: str | None, body: str | None, records: Sequence[Any | None]
) -> str:
    """Change values that are in a file, or remove records, and leave the rest as it is.

    `records` has the new raw record for each one in the file, or None to remove it. Fields
    can't be added to a record, only to data inside one of its fields. The caller must check
    the result by parsing it.
    """
    old = [found.raw for found in parse(path, text, at, body)]
    with _format(path) as found:
        return _keeping_line_ends(text, lambda t: found.edit(t, at, body, old, records))


def dump(
    path: Path, records: Sequence[Mapping[str, Any]], at: str | None, body: str | None, many: bool
) -> str:
    """The text of a new file. Unless `many`, it holds a single record and not a list."""
    with _format(path) as found:
        return found.dump(records, at, body, many=many)


def append(path: Path, text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
    """Add records at the end of a file's list, and leave the rest of the text as it is."""
    with _format(path) as found:
        return _keeping_line_ends(text, lambda t: found.append(t, at, records))


def holds_list(path: Path, text: str, at: str | None) -> bool:
    with _format(path) as found:
        return found.holds_list(_normal(text), at)


def other_entries(path: Path, text: str, at: str | None) -> list[str]:
    """What a file holds next to the entry with its records."""
    with _format(path) as found:
        return found.other_entries(_normal(text), at)


def has_comments(path: Path, text: str) -> bool:
    with _format(path) as found:
        return found.has_comments(_normal(text))


def _normal(text: str) -> str:
    return text.removeprefix("\ufeff").replace("\r\n", "\n")
