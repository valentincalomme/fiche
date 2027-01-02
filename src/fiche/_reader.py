"""Read the files of a collection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic

from fiche._entry import Entry, M, Problem, Source, file_name, problem_at, validated
from fiche._files import format_of, parse
from fiche._keys import Keys
from fiche._snapshot import Snapshot

if TYPE_CHECKING:
    from pathlib import Path

    from fiche._collection import Collection


@dataclass(frozen=True)
class Reader(Generic[M]):
    """Turns files into records.

    Unless `strict`, a field that is written twice has its last value. Old versions of files can
    have such mistakes, and a commit that solves one must not be refused.
    """

    collection: Collection[M]
    strict: bool = True

    def paths(self, files: Snapshot | None = None) -> list[Path]:
        """The files of the collection, as they are on disk or in a snapshot."""
        return (files or Snapshot()).paths(self.collection.root, self.collection.pattern)

    def read(self, files: Snapshot | None = None) -> tuple[list[Entry[M]], list[Problem]]:
        """Read every file, as it is on disk or in a snapshot."""
        files = files or Snapshot()
        entries: list[Entry[M]] = []
        problems: list[Problem] = []

        paths = self.paths(files)
        if not paths:
            place = self.collection.root / self.collection.pattern
            problems.append(Problem(place, "", "no files match"))

        for path in paths:
            try:
                entries += files.records(self, path)
            except (ValueError, OSError) as error:
                problems.append(Problem(path, "", str(error)))

        keys = Keys(self.collection)
        entries = keys.fill(entries)
        for entry, repeated in zip(entries, keys.repeated(entries), strict=True):
            problems.extend(
                problem_at(
                    entry.source,
                    message,
                    fixable=bool(entry.generated) and not self.collection.is_remote,
                )
                for message in entry.errors
            )
            problems += repeated
        problems.sort(key=lambda p: p.path)  # one file's problems together
        return entries, problems

    def parse(self, path: Path, text: str) -> list[Entry[M]]:
        """The records in the text of a file, without what depends on other files."""
        at, body = self.collection.at, self.text_field(path)
        found = list(parse(path, text, at, body, strict=self.strict))
        return [self.entry(f.raw, Source(path, f.position, f.line)) for f in found]

    def entry(self, raw: Any, source: Source) -> Entry[M]:
        return validated(self.collection.model, raw, source)

    def text_field(self, path: Path) -> str | None:
        """The field for text that has no name in the file, if this file can have any."""
        if format_of(path).named:
            return self.collection.body
        model = self.collection.model
        fields = [file_name(model, f) for f in model.model_fields]
        if len(fields) != 1:
            raise ValueError(
                "each line of a text file is one value, so its class needs exactly one field, "
                f"and {model.__name__} has {len(fields)}"
            )
        return fields[0]
