"""What several file formats need to read records and to change text."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import date, datetime, time
from typing import Any

from fiche._formats.records import First, Found, Value


def holder_of(data: Value, at: str | None) -> Value:
    """The part of a whole file's value that holds the records."""
    if at is None:
        return data
    if not isinstance(data, dict) or at not in data:
        raise ValueError(f"no top-level entry {at!r}")
    return data[at]


def records_in(data: Value, lines: Sequence[int] | None = None) -> Iterator[Found]:
    """The records in a list, or a single one, which start on these lines."""
    if isinstance(data, list):
        for number, item in enumerate(data, start=1):
            yield Found(f"record {number}", lines[number - 1] if lines else None, item)
    elif isinstance(data, dict):
        yield Found("record 1", lines[0] if lines else None, data)
    else:
        # Every problem with a file is a ValueError
        # ruff: ignore[type-check-without-type-error]
        raise ValueError(f"expected a list or a mapping, found {type(data).__name__}")


def refuse_repeated(names: Sequence[str]) -> None:
    for name in names:
        if names.count(name) > 1:
            raise ValueError(f"{name!r} is written twice")


def ended(text: str) -> str:
    return text if not text or text.endswith("\n") else text + "\n"


def goes_first(name: str, new: Mapping[str, Any]) -> bool:
    return isinstance(new, First) and new.key == name


def plain(value: Any) -> Value:
    """Dates as text, and mappings as plain dictionaries."""
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def move_blocks(
    lines: Sequence[str], starts: Sequence[int], end: int, order: Iterable[int], empty: str = ""
) -> str:
    """Reorder blocks of lines. A block owns the comment lines directly above it.

    Blocks that are not in `order` are removed. If none is left, `empty` takes their place.

    The blank lines between blocks stay where they are.
    """
    tops = []
    for start in starts:
        top = start
        while top > 0 and lines[top - 1].lstrip().startswith("#"):
            top -= 1
        tops.append(top)
    blocks = []
    for top, stop in zip(tops, [*tops[1:], end], strict=True):
        filled = stop
        while filled > top and not lines[filled - 1].strip():
            filled -= 1
        blocks.append((lines[top:filled], lines[filled:stop]))
    moved = [*lines[: tops[0]]]
    for position, index in enumerate(order):
        moved += [*blocks[index][0], *blocks[position][1]]
    if empty:
        moved.append(empty)
    return "\n".join([*moved, *lines[end:]])
