"""Rules that a model sets on its own fields: the key, and what can't repeat."""

from __future__ import annotations

import types
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Union, get_args, get_origin

from pydantic.errors import PydanticUndefinedAnnotation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic import BaseModel

    from fiche._generate import Generator


@dataclass(frozen=True)
class Key:
    """Marks the field that identifies a record. Its values can't repeat, in any file.

    Use it as Annotated[str, Key()], or as Annotated[str, Key(slug("title"))] to make a key
    for records that have none.
    """

    generate: Generator | None = None

    def __post_init__(self) -> None:
        if self.generate is not None and not hasattr(self.generate, "make"):
            raise TypeError(f'Key() takes a generator such as slug("name"), not {self.generate!r}')


@dataclass(frozen=True)
class Unique:
    """Marks a field whose values can't repeat, as Annotated[HttpUrl, Unique()].

    As in SQL, empty values are never duplicates.
    """


def marked(model: type[BaseModel]) -> tuple[str | None, Generator | None, list[str]]:
    """The key of a model, how to make a missing one, and the fields that are unique."""
    complete(model)
    keys: list[tuple[str, Key]] = []
    unique = []
    for name, field in model.model_fields.items():
        try:
            markers = _markers(field.annotation, field.metadata)
        except TypeError as error:
            raise TypeError(f"{model.__name__}.{name}: {error}") from None
        keys += [(name, m) for m in markers if isinstance(m, Key)]
        if any(isinstance(m, Unique) for m in markers):
            unique.append(name)
    if len(keys) > 1:
        names = ", ".join(name for name, _ in keys)
        raise TypeError(f"{model.__name__} has more than one Key: {names}")
    if not keys:
        return None, None, unique
    name, key = keys[0]
    return name, key.generate, unique


def _markers(annotation: Any, metadata: Sequence[Any]) -> list[Key | Unique]:
    """The markers of a field, also when they are on the type in `X | None`."""
    annotation = unalias(annotation)
    if get_origin(annotation) is Annotated:
        return _markers(get_args(annotation)[0], [*metadata, *annotation.__metadata__])
    for marker in metadata:
        if marker is Key or marker is Unique:
            raise TypeError(f"write {marker.__name__}(), with parentheses")
    found = [m for m in metadata if isinstance(m, (Key, Unique))]
    arguments = [a for a in get_args(annotation) if a is not type(None)]
    if get_origin(annotation) in (Union, types.UnionType) and len(arguments) == 1:
        return found + _markers(arguments[0], ())
    for argument in arguments:
        if inner := _markers(argument, ()):
            raise TypeError(f"{type(inner[0]).__name__}() has to be on the whole field")
    return found


def complete(model: type[BaseModel]) -> None:
    """Look up types that weren't defined yet when the model was, as their markers are unknown."""
    try:
        model.model_rebuild()
    except PydanticUndefinedAnnotation as error:
        raise TypeError(f"{model.__name__} uses {error.name}, which isn't defined yet") from None


def unalias(annotation: Any) -> Any:
    """See through `type X = ...` aliases, which exist from Python 3.12."""
    while hasattr(annotation, "__value__"):
        annotation = annotation.__value__
    return annotation
