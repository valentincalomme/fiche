"""Plan and make the changes that `check --fix`, `sort` and `populate` offer.

None of them deletes a record or changes a value that is in a file.
"""

from __future__ import annotations

import difflib
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._entry import Entry, by_file, file_name
from fiche._errors import FicheError
from fiche._files import parse, read_text, rewrite
from fiche._formats.records import First
from fiche._reader import Reader
from fiche._tidy import Defaults, Order

if TYPE_CHECKING:
    from collections.abc import Collection as Container
    from collections.abc import Mapping, Sequence

    from fiche._collection import Collection


class FixError(FicheError):
    pass


@dataclass(frozen=True)
class Change:
    path: Path
    old: str | None  # None if the file is new
    new: str | None  # None if the file is removed

    def diff(self) -> str:
        lines = difflib.unified_diff(
            (self.old or "").splitlines(),
            (self.new or "").splitlines(),
            "/dev/null" if self.old is None else self.path.as_posix(),
            "/dev/null" if self.new is None else self.path.as_posix(),
            lineterm="",
        )
        return "\n".join(lines)


def plan(
    collections: Mapping[str, Collection[Any]],
    what: Container[str],
    files: Container[Path] | None = None,
) -> list[Change]:
    """Work out the new text of every file that needs a change.

    what: "keys" adds missing keys, "sort" orders records, "defaults" writes defaults where
    the collection asks for it, and "populate" writes them all. Raises FixError, before
    anything is written, if a file can't be changed safely.
    files: the resolved paths of the files that may change, or None for all. The others are
    still read, because a new key must not exist in any of them.
    """
    old: dict[Path, str] = {}
    new: dict[Path, str] = {}
    for collection in collections.values():
        if collection.is_remote:
            continue
        for path, entries in by_file(Reader(collection).read()[0]).items():
            if files is not None and path.resolve() not in files:
                continue
            additions = [_additions(collection, e, what) for e in entries]
            records = [e.record for e in entries if e.record is not None]
            order = list(range(len(entries)))
            if "sort" in what and len(records) == len(entries):
                order = Order(collection.sort).positions(records)
            if not any(additions) and order == sorted(order):
                continue
            text = new.get(path) or read_text(path)
            old.setdefault(path, text)
            try:
                new[path] = rewrite(path, text, collection.at, additions, order)
                result = list(
                    parse(path, new[path], collection.at, Reader(collection).text_field(path))
                )
            except ValueError as error:
                raise FixError(
                    f"{path.as_posix()}: can't be fixed automatically: {error}"
                ) from error
            _verify(collection, path, [entries[i] for i in order], [found.raw for found in result])
    return [Change(path, old[path], text) for path, text in new.items()]


def write(changes: Sequence[Change]) -> None:
    # Remove files last, so that a failure never loses records.
    for change in sorted(changes, key=lambda c: c.new is None):
        path = change.path.resolve()  # keep symbolic links
        if change.new is None:
            change.path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if change.old is None:
            with path.open("xb") as new:  # fails if it has appeared meanwhile
                new.write(change.new.encode())
            continue
        # Replace the file in one step, so that a crash can't leave half of it.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            file.write(change.new.encode())
        shutil.copymode(path, file.name)
        Path(file.name).replace(path)


def _additions(collection: Collection[Any], entry: Entry[Any], what: Container[str]) -> First:
    additions = First()
    if entry.generated is not None and collection.key is not None:
        if "keys" not in what:
            return additions
        additions.key = file_name(collection.model, collection.key)
        additions[additions.key] = entry.generated
    if "defaults" in what or "populate" in what:
        additions.update(Defaults(collection).missing(entry, everything="populate" in what))
    return additions


def _verify(
    collection: Collection[Any], path: Path, expected: Sequence[Entry[Any]], result: Sequence[Any]
) -> None:
    """Make sure that the new text holds exactly the records it should."""
    same = len(expected) == len(result)
    for entry, raw in zip(expected, result, strict=False):
        if entry.record is None:
            same = same and raw == entry.raw
            continue
        filled = file_name(collection.model, collection.key) if collection.key else None
        kept = isinstance(raw, dict) and all(
            raw.get(k) == v or (k == filled and entry.generated) for k, v in entry.raw.items()
        )
        same = same and kept and Reader(collection).entry(raw, entry.source).record == entry.record
    if not same:
        raise FixError(f"{path.as_posix()}: can't be fixed automatically without changing its data")
