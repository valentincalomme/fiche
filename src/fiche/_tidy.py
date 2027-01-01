"""How records should be written: in which order, and with which defaults."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Any

from fiche._entry import Entry, Problem, by_file, file_name, problem_at
from fiche._files import format_of

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from pydantic import BaseModel

    from fiche._collection import Collection


@dataclass(frozen=True)
class Order:
    """Sorts records by some fields. One with a minus sign goes from high to low."""

    fields: tuple[str, ...]

    def positions(self, records: Sequence[BaseModel]) -> list[int]:
        """The positions of the records, in the order they should have. None goes last."""
        order = list(range(len(records)))
        # Python's sort keeps the order of equal items, so the first field is sorted last.
        for name in reversed(self.fields):
            field = name.removeprefix("-")
            down = name != field
            values = [_sortable(getattr(r, field)) for r in records]
            order.sort(
                key=lambda i, v=values, d=down: ((v[i] is None) != d, v[i] or ()),
                reverse=down,
            )
        return order


@dataclass(frozen=True)
class Defaults:
    """Knows which default values should be in a file."""

    collection: Collection[Any]

    def missing(self, entry: Entry[Any], *, everything: bool = False) -> dict[str, Any]:
        """Fields whose default isn't written in the file, with the value to write.

        Without `everything`, or `populate_defaults` of the collection, only those that may differ
        on each load, such as a random ID.
        """
        if entry.record is None:
            return {}
        json_values = entry.record.model_dump(mode="json")
        blanks = format_of(entry.source.path).blanks
        everything = everything or self.collection.populate_defaults
        result = {}
        elsewhere = (self.collection.key if entry.generated else None, self.collection.body)
        for field, info in self.collection.model.model_fields.items():
            name = file_name(self.collection.model, field)
            if name in entry.raw or field in elsewhere:
                continue
            value = getattr(entry.record, field)
            changing = info.default_factory is not None and value not in ([], {}, set(), ())
            if (everything or changing) and value not in blanks:
                result[name] = value if type(value) in (date, datetime) else json_values[field]
        return result


def find_untidy(collection: Collection[Any], entries: Iterable[Entry[Any]]) -> list[Problem]:
    """What `check --fix` would change, apart from missing keys."""
    order, defaults = Order(collection.sort), Defaults(collection)
    problems = []
    for path, group in by_file(entries).items():
        records = [e.record for e in group if e.record is not None]
        if len(records) == len(group) and order.positions(records) != list(range(len(records))):
            problems.append(Problem(path, "", f"not sorted by {', '.join(order.fields)}", True))
        for entry in group:
            missing = defaults.missing(entry)
            if missing:
                message = f"{', '.join(missing)}: default not written out"
                problems.append(problem_at(entry.source, message, fixable=True))
    return problems


def _sortable(value: Any) -> Any:
    """Numbers and dates as they are, and anything else as text, ignoring case."""
    if value is None or isinstance(value, (int, float, Decimal, date, time, timedelta)):
        return value if value is None else (value,)
    value = value.value if isinstance(value, Enum) else value
    return (str(value).casefold(), str(value))
