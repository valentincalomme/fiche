"""Plan a change of some files, and check what it does before anything is written."""

from __future__ import annotations

import re
from collections import Counter
from contextlib import contextmanager
from functools import cached_property
from typing import TYPE_CHECKING, Any

from fiche._entry import freeze
from fiche._errors import FicheError
from fiche._fix import Change
from fiche._paths import is_download, shown
from fiche._snapshot import Snapshot

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Hashable, Iterable, Mapping, Sequence
    from pathlib import Path

    from fiche._entry import Entry, Problem
    from fiche._store import Store

# The number in "skills.0: 'python' is not in skills"
LIST_POSITION = re.compile(r"(?<=\.)\d+(?=[.:])")


class MoveError(FicheError):
    """A change that was refused. The files are as they were."""


class Draft:
    """New texts for files of a store.

    Every command that changes records takes the same steps: it looks at the files as they are
    `now`, gives some of them a new text, and has the result checked.
    """

    def __init__(self, store: Store) -> None:
        self.store = store
        self.now = Snapshot()
        self.texts: dict[Path, str | None] = {}  # None for a file that will be removed

    @property
    def after(self) -> Snapshot:
        return self.now.after(self.texts)

    @cached_property
    def _before(self) -> tuple[dict[str, list[Entry[Any]]], list[Problem]]:
        return self.store._read(self.now, unused=False)

    @property
    def entries(self) -> dict[str, list[Entry[Any]]]:
        """The records of every collection as they are now."""
        return self._before[0]

    @property
    def problems(self) -> list[Problem]:
        """What is wrong now, apart from records that nothing refers to."""
        return self._before[1]

    def text(self, path: Path) -> str:
        """The new text of a file, or the one it has now."""
        # Two collections can share a file, and then the second one goes on with the new text
        text = self.texts.get(path)
        return self.now.text(path) if text is None else text

    def move(self, path: Path, target: Path) -> None:
        """Give a file another name, with the text that it has in this draft."""
        if target.exists():
            raise MoveError(f"{target.as_posix()} already exists")
        self.texts |= {path: None, target: self.text(path)}

    def check(self, expected: Mapping[str, Sequence[Entry[Any]]], reason: str) -> None:
        """Refuse a new problem, or other records than expected in these collections."""
        # Unused records are fine, or two records that need each other could never be added
        entries, problems = self.store._read(self.after, unused=False)
        refuse(new_problems(problems, self.problems), reason)
        for name, records in expected.items():
            compare(records, entries[name])

    def newly_unused(self) -> list[Problem]:
        """The records that nothing refers to any more after this."""
        if not any(c.must_be_referenced for c in self.store.collections.values()):
            return []  # without reading everything twice
        before, after = (self.store._read(files)[1] for files in (self.now, self.after))
        return new_problems(after, before)

    def changes(self) -> list[Change]:
        """The new texts. Raises MoveError if one is for a file from somewhere else."""
        for path in filter(is_download, self.texts):
            raise MoveError(f"{shown(path)} comes from somewhere else, so it can only be read")
        return [
            Change(path, self.now.text(path) if path.exists() else None, text)
            for path, text in self.texts.items()
        ]


@contextmanager
def explained(path: Path, what: str = "") -> Generator[None]:
    """Say which file could not be written in the way that was asked."""
    try:
        yield
    except ValueError as error:
        raise MoveError(f"{shown(path)}: {what}{error}") from error


def new_problems(after: Iterable[Problem], before: Iterable[Problem]) -> list[Problem]:
    """The problems that weren't there before.

    They are counted, because the same mistake can be made twice. But one that only moved isn't
    new: a file can have another name now, and a list can have fewer items before this one.
    """
    after, before = list(after), list(before)
    added = _without(after, before, lambda p: (p.path, p.message))
    gone = _without(before, after, lambda p: (p.path, p.message))
    return _without(added, gone, lambda p: LIST_POSITION.sub("", p.message))


def _without(
    problems: Iterable[Problem], others: Iterable[Problem], same: Callable[[Problem], Hashable]
) -> list[Problem]:
    """The problems without one for each of the others."""
    left = Counter(map(same, others))
    result = []
    for problem in problems:
        if left[same(problem)]:
            left[same(problem)] -= 1
        else:
            result.append(problem)
    return result


def refuse(problems: Sequence[Problem], reason: str) -> None:
    if problems:
        raise MoveError(f"{reason}:\n" + "\n".join(f"  {p}" for p in problems))


def compare(expected: Iterable[Entry[Any]], result: Iterable[Entry[Any]]) -> None:
    """Make sure that no record is lost or changed."""
    # An invalid record has nothing but its raw data
    before, after = (
        Counter(freeze(e.raw if e.record is None else e.record) for e in entries)
        for entries in (expected, result)
    )
    if before != after:
        raise MoveError("the new files would not hold the same data, so nothing was changed")
