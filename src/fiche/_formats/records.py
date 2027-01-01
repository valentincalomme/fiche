"""How raw records look between the text of a file and a model."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias

if TYPE_CHECKING:
    from datetime import date

Value: TypeAlias = "str | float | bool | date | Sequence[Value] | Mapping[str, Value] | None"
"""What a parser makes of a part of a file."""

RawRecord: TypeAlias = Mapping[str, Any]
"""The values of a record by the names of its fields, before the model checks them."""

Additions: TypeAlias = Sequence[RawRecord]
"""The new fields of each record in a file, which can be none."""


class Found(NamedTuple):
    """A raw record in a file, and where it starts."""

    position: str  # "line 3" or "record 2"
    line: int | None  # only for formats whose parser tells it
    raw: Any  # a Value, which the code after this treats as what its model says


class RewriteError(ValueError):
    """The file can't be rewritten safely, so it is left alone."""


class First(dict[str, Any]):
    """Additions of which one, the record's ID, belongs at the top of the record."""

    key: str | None = None
