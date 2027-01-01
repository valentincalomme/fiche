"""Read records from files of any format, and rewrite those files with small edits.

These functions do what is the same for every format, and leave the rest to its class.
"""

from __future__ import annotations

from contextlib import contextmanager
from importlib import import_module
from pkgutil import iter_modules
from typing import TYPE_CHECKING, Any

from fiche import _formats
from fiche._formats.base import DEFAULTS, FORMATS, Format, Settings
from fiche._formats.records import RewriteError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
    from pathlib import Path, PurePath

    from fiche._formats.records import Found

# Each module in the folder registers its formats, so that there is no list to keep up to date.
# All of them are plain text that Git can show line by line. Formats such as Excel workbooks or
# SQLite databases are left out on purpose, since their changes can't be read.
for _module in iter_modules(_formats.__path__):
    import_module(f"{_formats.__name__}.{_module.name}")


def find_format(path: PurePath, settings: Settings = DEFAULTS) -> Format | None:
    """The format of a file, from its extension, or None if fiche can't read it."""
    found = FORMATS.get(path.suffix.lower())
    return found if found is None or isinstance(found, Format) else found(settings)


def is_single(path: PurePath) -> bool:
    """Whether a file like this always holds one record, and never a list."""
    return format_of(path).lists is None


def format_of(path: PurePath, settings: Settings = DEFAULTS) -> Format:
    """The format of a file, or a ValueError that says which ones there are."""
    found = find_format(path, settings)
    if found is None:
        suffix = path.suffix.lower()
        raise ValueError(f"unsupported file type {suffix!r}, use one of {', '.join(FORMATS)}")
    return found


@contextmanager
def _format(
    path: PurePath, at: str | None = None, body: str | None = None, *, strict: bool = True
) -> Generator[Format]:
    """The format of a file, of which every error is a ValueError."""
    found = format_of(path, Settings(at, body, strict))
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
    with _format(path, at, body, strict=strict) as found:
        yield from found.parser.parse(_normal(text))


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
    with _format(path, at) as found:

        def change(text: str) -> str:
            if any(additions):
                if found.fields is None:
                    names = ", ".join(dict.fromkeys(name for new in additions for name in new))
                    raise RewriteError(f"there is no place for {names} in this format")
                text = found.fields.add(text, additions)
            return text if list(order) == sorted(order) else _arrange(found, text, order)

        return _keeping_line_ends(text, change)


def edit(
    path: Path, text: str, at: str | None, body: str | None, records: Sequence[Any | None]
) -> str:
    """Change values that are in a file, or remove records, and leave the rest as it is.

    `records` has the new raw record for each one in the file, or None to remove it. Fields
    can't be added to a record, only to data inside one of its fields. The caller must check
    the result by parsing it.
    """
    old = [found.raw for found in parse(path, text, at, body)]
    pairs = list(enumerate(zip(old, records, strict=True)))
    changed = {i: new for i, (before, new) in pairs if new is not None and new != before}
    kept = [i for i, (_, new) in pairs if new is not None]
    with _format(path, at, body) as found:

        def change(text: str) -> str:
            if changed:
                text = found.editor.change(text, changed)
            return text if len(kept) == len(records) else _arrange(found, text, kept)

        return _keeping_line_ends(text, change)


def _arrange(found: Format, text: str, order: Sequence[int]) -> str:
    assert found.lists is not None  # a single record can't be moved, and goes with its file
    return found.lists.arrange(text, order)


def dump(
    path: Path, records: Sequence[Mapping[str, Any]], at: str | None, body: str | None, many: bool
) -> str:
    """The text of a new file. Unless `many`, it holds a single record and not a list."""
    with _format(path, at, body) as found:
        if not many:
            (record,) = records
            return found.writer.write(record)
        if found.lists is None:
            raise RewriteError(f"a {path.suffix} file holds a single record")
        return found.lists.write(records)


def append(path: Path, text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
    """Add records at the end of a file's list, and leave the rest of the text as it is."""
    with _format(path, at) as found:
        lists = found.lists
        if lists is None:
            raise RewriteError("this file holds a single record, not a list")
        return _keeping_line_ends(text, lambda t: lists.append(t, records))


def holds_list(path: Path, text: str, at: str | None) -> bool:
    with _format(path, at) as found:
        if found.layout is None:
            return found.lists is not None
        return found.layout.holds_list(_normal(text))


def other_entries(path: Path, text: str, at: str | None) -> list[str]:
    """What a file holds next to the entry with its records."""
    with _format(path, at) as found:
        return found.layout.other_entries(_normal(text)) if found.layout else []


def has_comments(path: Path, text: str) -> bool:
    with _format(path) as found:
        return found.comments is not None and found.comments.has_comments(_normal(text))


def _normal(text: str) -> str:
    return text.removeprefix("\ufeff").replace("\r\n", "\n")
