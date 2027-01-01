"""What identifies a record: its key, and everything else that can't repeat."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic

from fiche._entry import Entry, M, Problem, Source, file_name, freeze, problem_at, validated

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Iterator, MutableSet, Sequence

    from fiche._collection import Collection
    from fiche._generate import Generator


@dataclass(frozen=True)
class Keys(Generic[M]):
    """Makes the keys that are missing, and finds what is there twice."""

    collection: Collection[M]

    def fill(self, entries: Sequence[Entry[M]], others: Iterable[Entry[M]] = ()) -> list[Entry[M]]:
        """Give each record without a key one that neither these nor the others have."""
        model, generate, key = self.collection.model, self.collection.generate, self.collection.key
        if generate is None or key is None:
            return list(entries)
        taken = {freeze(e.value(model, key)) for e in (*others, *entries)}
        return [self._with_key(e, generate, key, taken) for e in entries]

    def repeated(self, entries: Iterable[Entry[M]]) -> Iterator[list[Problem]]:
        """Yield for each record what an earlier one has too."""
        seen: dict[tuple[str, Hashable], Source] = {}
        for entry in entries:
            problems = []
            for what, identity in self.identities(entry.record) if entry.record is not None else ():
                first = seen.setdefault((what, identity), entry.source)
                if first is not entry.source:
                    message = f"{what} is already used in {first}"
                    problems.append(problem_at(entry.source, message))
            yield problems

    def identities(self, record: M) -> Iterator[tuple[str, Hashable]]:
        """Yield everything that must be unique about a record, with words to describe it."""
        if self.collection.key is not None:
            value = getattr(record, self.collection.key)
            yield f"{self.collection.key}: {_show(value)}", freeze(value)
        for fields in self.collection.unique:
            values = [getattr(record, f) for f in fields]
            if None not in values:
                shown = ", ".join(map(_show, values))
                yield f"{', '.join(fields)}: {shown}", freeze(values)
        if self.collection.unique_record:
            yield "the same record", freeze(record)

    def _with_key(
        self, entry: Entry[M], generate: Generator, key: str, taken: MutableSet[Hashable]
    ) -> Entry[M]:
        """The entry with a generated key, if it has none and one can be made."""
        name = file_name(self.collection.model, key)
        if not isinstance(entry.raw, dict) or entry.raw.get(name) not in (None, ""):
            return entry
        values = [entry.value(self.collection.model, f) for f in generate.fields]
        made = "" if None in values else generate.make(values)
        if not made:
            message = f"{key}: missing, and can't be made without {', '.join(generate.fields)}"
            return Entry(entry.raw, None, entry.source, (*entry.errors, message))
        value, number = made, 1
        while generate.numbered and freeze(value) in taken:
            number += 1
            value = f"{made}-{number}"
        filled = validated(self.collection.model, {**entry.raw, name: value}, entry.source)
        if filled.record is None:
            return filled
        taken.add(freeze(getattr(filled.record, key)))
        return Entry(entry.raw, filled.record, entry.source, (f"{key}: missing",), value)


def _show(value: Any) -> str:
    return repr(value) if isinstance(value, (str, int, float)) else repr(str(value))
