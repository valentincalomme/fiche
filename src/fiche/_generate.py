"""Ways to fill in a missing ID."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid as _uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence


class Generator(Protocol):
    """Makes an ID from the values of some fields."""

    @property
    def fields(self) -> tuple[str, ...]: ...

    @property
    def numbered(self) -> bool:
        """Whether a taken ID gets a number added, or is reported as a duplicate."""
        ...

    def make(self, values: Sequence[Any]) -> str: ...


@dataclass(frozen=True)
class _Slug:
    fields: tuple[str, ...]
    numbered: bool = True

    def make(self, values: Sequence[Any]) -> str:
        text = unicodedata.normalize("NFKD", " ".join(map(str, values)))
        text = "".join(c for c in text if not unicodedata.combining(c)).lower()
        return re.sub(r"[\W_]+", "-", text).strip("-")


@dataclass(frozen=True)
class _ContentHash:
    fields: tuple[str, ...]
    length: int
    numbered: bool = False

    def make(self, values: Sequence[Any]) -> str:
        content = json.dumps([str(v) for v in values], ensure_ascii=False)
        return hashlib.sha256(content.encode()).hexdigest()[: self.length]


@dataclass(frozen=True)
class _Uuid:
    fields: tuple[str, ...] = ()
    numbered: bool = False

    # Others make it from the values
    # ruff: ignore[unused-method-parameter]
    def make(self, values: Sequence[Any]) -> str:
        return str(_uuid.uuid4())


def slug(*fields: str) -> Generator:
    """An ID such as "recipe-site", from readable fields. A taken one becomes "recipe-site-2"."""
    return _Slug(_some(fields))


def content_hash(*fields: str, length: int = 12) -> Generator:
    """The same ID for the same content. Records with equal fields count as duplicates."""
    return _ContentHash(_some(fields), length)


def uuid() -> Generator:
    """A random ID."""
    return _Uuid()


def _some(fields: Collection[str]) -> tuple[str, ...]:
    if not fields:
        raise TypeError("name at least one field")
    return tuple(fields)
