"""A record as it is in a file, and what can be wrong with it."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Generic, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError

from fiche._paths import shown

if TYPE_CHECKING:
    from pathlib import Path

M = TypeVar("M", bound=BaseModel)


@dataclass(frozen=True)
class Source:
    """Where a record was read from."""

    path: Path
    position: str  # "line 3" or "record 2"
    line: int | None = None  # where the record starts, if the format makes that known

    @property
    def place(self) -> tuple[Path, str]:
        return self.path, self.position

    def __str__(self) -> str:
        return f"{shown(self.path)}, {self.position}"


@dataclass(frozen=True)
class Problem:
    """One thing wrong with the data, and where it is."""

    path: Path
    where: str  # "line 3", "record 2", or "" for the whole file
    message: str
    fixable: bool = False  # by `check --fix`
    hint: str = ""  # apart from the message, since it depends on the other records
    line: int | None = None  # None for the whole file, or if the format doesn't make it known

    @property
    def _place(self) -> str:
        """The place in the file in words, with its line: "record 2 (line 7)"."""
        if self.line is None or self.where == f"line {self.line}":
            return self.where
        return f"{self.where} (line {self.line})"

    def __str__(self) -> str:
        text = ": ".join(p for p in (shown(self.path), self._place, self.message) if p)
        text += f", {self.hint}" if self.hint else ""
        return f"{text} (fixable)" if self.fixable else text


def problem_at(source: Source, message: str, *, fixable: bool = False) -> Problem:
    """A problem with the record from this source."""
    return Problem(source.path, source.position, message, fixable, line=source.line)


@dataclass(frozen=True)
class Entry(Generic[M]):
    raw: Any
    record: M | None  # None if raw doesn't fit the model
    source: Source
    errors: tuple[str, ...] = ()
    generated: str | None = None  # a key that isn't in the file yet

    def value(self, model: type[M], field: str) -> Any:
        """A field's value. Without a valid record, the raw one, converted if possible."""
        if self.record is not None:
            return getattr(self.record, field)
        value = self.raw.get(file_name(model, field)) if isinstance(self.raw, dict) else None
        try:
            return field_adapter(model, field).validate_python(value)
        except ValidationError:
            return value


def validated(model: type[M], raw: Any, source: Source) -> Entry[M]:
    """Check a raw record against the model."""
    try:
        return Entry(raw, model.model_validate(raw), source)
    except ValidationError as error:
        errors = []
        for e in error.errors():
            field = ".".join(map(str, e["loc"]))
            errors.append(f"{field}: {e['msg']}" if field else e["msg"])
        return Entry(raw, None, source, tuple(errors))


def by_file(entries: Iterable[Entry[M]]) -> dict[Path, list[Entry[M]]]:
    files: dict[Path, list[Entry[M]]] = {}
    for entry in entries:
        files.setdefault(entry.source.path, []).append(entry)
    return files


def field_adapter(model: type[BaseModel], field: str) -> TypeAdapter[Any]:
    """Validates the value of one field, without the rest of the record."""
    info = model.model_fields[field]
    # The type is only known while this runs
    # ty: ignore[invalid-type-form]
    return TypeAdapter(Annotated[info.annotation, info])


def file_name(model: type[BaseModel], field: str) -> str:
    """What a field is called in the files."""
    info = model.model_fields[field]
    alias = info.validation_alias
    return alias if isinstance(alias, str) else info.alias or field


def freeze(value: Any) -> Hashable:
    """A hashable stand-in: two values are equal if their stand-ins are."""
    if isinstance(value, BaseModel):
        return type(value), freeze({f: getattr(value, f) for f in type(value).model_fields})
    if isinstance(value, dict):
        return frozenset((freeze(k), freeze(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(map(freeze, value))
    if isinstance(value, (set, frozenset)):
        return frozenset(map(freeze, value))
    return value if isinstance(value, Hashable) else repr(value)
