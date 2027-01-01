"""The files of a store at one moment, each read only once."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fiche._files import read_text
from fiche._paths import matches

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from fiche._collection import Collection, Entry


class Snapshot:
    """Files as they are, or as they would be after some changes.

    A change is checked by reading every file again. Most of them stay the same, so a snapshot
    remembers their text and the records in it.
    """

    def __init__(self) -> None:
        self._texts: dict[Path, str] = {}
        self._planned: Mapping[Path, str | None] = {}
        self._records: dict[tuple[Collection[Any], Path, str], list[Entry[Any]]] = {}

    def after(self, planned: Mapping[Path, str | None]) -> Snapshot:
        """The same files with these new texts. None is for a file that is removed."""
        other = Snapshot()
        other._texts = self._texts
        other._records = self._records
        other._planned = planned
        return other

    def text(self, path: Path) -> str:
        planned = self._planned.get(path)
        if planned is not None:
            return planned
        if path not in self._texts:
            self._texts[path] = read_text(path)
        return self._texts[path]

    def records(self, collection: Collection[Any], path: Path) -> list[Entry[Any]]:
        """The records in a file. Raises ValueError or OSError if it can't be read."""
        text = self.text(path)
        place = (collection, path, text)
        if place not in self._records:
            self._records[place] = collection._parse(path, text)
        return self._records[place]

    def paths(self, root: Path, pattern: str) -> list[Path]:
        """The files below `root` that match a pattern."""
        paths = {p for p in root.glob(pattern) if p.is_file()}
        for path, text in self._planned.items():
            if text is None:
                paths.discard(path)
            elif path.is_relative_to(root) and matches(pattern, path.relative_to(root).as_posix()):
                paths.add(path)
        return sorted(paths)
