"""Links between records: how a model declares them, and which ones there are."""

from __future__ import annotations

import difflib
import types
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Literal, TypeAlias, Union, get_args, get_origin

from pydantic import BaseModel

from fiche._entry import Entry, file_name, freeze
from fiche._markers import complete, unalias

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Iterator, Mapping, MutableSet, Sequence

    from fiche._collection import Collection

Loc: TypeAlias = tuple[Any, ...]
"""The names, positions and mapping keys that lead to a value."""

Place: TypeAlias = tuple[str, int]
"""A collection, and the position of a record in it."""


@dataclass(frozen=True)
class Ref:
    """Marks a field as holding the key of a record in another collection.

    Use it as Annotated[str, Ref(Project)]. On a list or set, every item is a key.

    Give the name of the collection instead, as in Ref("projects"), if the model isn't defined
    yet, if a record can refer to others of its own kind, or if several collections share it.

    on_delete says what `fiche delete` does with a record that refers to a deleted one:
    "restrict" refuses to delete, "cascade" deletes this record too, and "clear" empties
    the field, or takes the key out of the list.
    """

    collection: str | type[BaseModel]
    on_delete: Literal["restrict", "cascade", "clear"] = "restrict"

    def __post_init__(self) -> None:
        target = self.collection
        if not isinstance(target, str) and not is_model(target):
            raise TypeError(f"Ref() takes a model or the name of a collection, not {target!r}")
        if self.on_delete not in ("restrict", "cascade", "clear"):
            raise ValueError(f"on_delete can't be {self.on_delete!r}")


def is_model(value: Any) -> bool:
    return isinstance(value, type) and issubclass(value, BaseModel)


def target_name(collections: Mapping[str, Collection[Any]], target: str | type[BaseModel]) -> str:
    """The name of the collection that a Ref points to."""
    if isinstance(target, str):
        if target not in collections:
            raise TypeError(f"{target!r}, not in this store")
        return target
    names = [name for name, collection in collections.items() if collection.model is target]
    if not names:
        raise TypeError(f"{target.__name__}, but no collection in this store has that model")
    if len(names) > 1:
        raise TypeError(f"{target.__name__}, used by {' and '.join(names)}: name one of them")
    return names[0]


def check_refs(collections: Mapping[str, Collection[Any]]) -> None:
    for name, collection in collections.items():
        for ref in _declared_refs(collection.model, set()):
            try:
                target = target_name(collections, ref.collection)
            except TypeError as error:
                raise TypeError(f"{name} refers to {error}") from None
            if collections[target].key is None:
                raise TypeError(f"{name} refers to {target!r}, which has no key")


def closest(key: Any, known: Iterable[Hashable]) -> str:
    """A question whether another key was meant, if one looks like it."""
    names = sorted(str(k) for k in known if k is not None)
    found = difflib.get_close_matches(str(key), names, n=1, cutoff=0.75)
    return f"did you mean {found[0]!r}?" if found else ""


@dataclass(frozen=True)
class Link:
    """A record that refers to another."""

    loc: Loc  # where it is in the record
    target: str  # the collection of the other record
    on_delete: str
    value: Any  # the key of the other record
    key: Hashable  # the same, to compare it

    @property
    def dotted(self) -> str:
        return ".".join(map(str, self.loc))


class Links:
    """Every link between the records of a store, and what is left of them without some records."""

    def __init__(
        self,
        collections: Mapping[str, Collection[Any]],
        entries: Mapping[str, Sequence[Entry[Any]]],
    ) -> None:
        self._collections = collections
        self._entries = entries
        self._keys: dict[Place, Hashable] = {}  # also of invalid records
        self._links: dict[Place, list[Link]] = {}
        # Counted, so that what follows from removing a record is known without a search
        self._holders: Counter[tuple[str, Hashable]] = Counter()
        self._users: Counter[tuple[str, Hashable]] = Counter()
        for name, collection in collections.items():
            for number, entry in enumerate(entries[name]):
                place = (name, number)
                if collection.key is not None:
                    self._keys[place] = freeze(entry.value(collection.model, collection.key))
                self._links[place] = [] if entry.record is None else self._find(entry.record)
                self._count(place, 1)

    def _find(self, record: BaseModel) -> list[Link]:
        return [
            Link(
                loc, target_name(self._collections, ref.collection), ref.on_delete, key, freeze(key)
            )
            for loc, ref, key in _refs_in(record)
        ]

    def _count(self, place: Place, number: int) -> None:
        own = (place[0], self._keys.get(place))
        if place in self._keys:
            self._holders[own] += number
        for link in self._links[place]:
            # A record that refers to itself doesn't count as being used.
            if (link.target, link.key) != own:
                self._users[link.target, link.key] += number

    def remove(self, place: Place) -> None:
        """Go on as if this record wasn't there."""
        self._count(place, -1)
        del self._links[place]

    def entry(self, place: Place) -> Entry[Any]:
        return self._entries[place[0]][place[1]]

    def keys(self, name: str) -> list[Hashable]:
        """The keys in a collection."""
        return [key for (owner, _), key in self._keys.items() if owner == name]

    def items(self) -> Iterator[tuple[Place, Link]]:
        for place, links in self._links.items():
            for link in links:
                yield place, link

    def is_broken(self, link: Link) -> bool:
        return not self._holders[link.target, link.key]

    def broken(self) -> list[tuple[Place, Link]]:
        """The links to a record that isn't there."""
        return [(place, link) for place, link in self.items() if self.is_broken(link)]

    def unused(self) -> list[Place]:
        """The records that nothing refers to, in collections where that is a problem."""
        return [
            place
            for place in self._links
            if self._collections[place[0]].must_be_referenced
            and not self._users[place[0], self._keys[place]]
        ]


def _declared_refs(annotation: Any, seen: MutableSet[Any]) -> Iterator[Ref]:
    """Every Ref in a type, however deeply nested."""
    annotation = unalias(annotation)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation not in seen:
            seen.add(annotation)
            complete(annotation)
            for field in annotation.model_fields.values():
                yield from (m for m in field.metadata if isinstance(m, Ref))
                yield from _declared_refs(field.annotation, seen)
        return
    if get_origin(annotation) is Annotated:
        yield from (m for m in annotation.__metadata__ if isinstance(m, Ref))
    for argument in get_args(annotation):
        yield from _declared_refs(argument, seen)


def _refs_in(record: BaseModel, loc: Loc = ()) -> Iterator[tuple[Loc, Ref, Any]]:
    """Every reference a record makes, as (where it is in the file, Ref, key)."""
    for name, field in type(record).model_fields.items():
        value = getattr(record, name)
        here = (*loc, file_name(type(record), name))
        for ref in field.metadata:
            if isinstance(ref, Ref):
                yield from _targets(here, ref, value)
        yield from _walk(field.annotation, value, here)


def _targets(loc: Loc, ref: Ref, value: Any) -> Iterator[tuple[Loc, Ref, Any]]:
    if isinstance(value, (list, tuple, set, frozenset)):
        for number, item in enumerate(value):
            yield (*loc, number), ref, item
    elif value is not None:
        yield loc, ref, value


def _walk(annotation: Any, value: Any, loc: Loc) -> Iterator[tuple[Loc, Ref, Any]]:
    """Follow a type and a value side by side, to find references inside either."""
    if value is None:
        return
    if isinstance(value, BaseModel):
        yield from _refs_in(value, loc)
        return
    annotation = unalias(annotation)
    origin, arguments = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        for ref in annotation.__metadata__:
            if isinstance(ref, Ref):
                yield from _targets(loc, ref, value)
        yield from _walk(arguments[0], value, loc)
    elif origin in (Union, types.UnionType):
        for option in arguments:
            if _may_be(option, value):
                yield from _walk(option, value, loc)
    elif isinstance(value, dict):
        match arguments:
            case (key_type, value_type):
                pass
            case _:
                key_type = value_type = Any
        for key, item in value.items():
            yield from _walk(key_type, key, (*loc, key))
            yield from _walk(value_type, item, (*loc, key))
    elif isinstance(value, (list, tuple, set, frozenset)):
        fixed = isinstance(value, tuple) and len(arguments) == len(value) and ... not in arguments
        for number, item in enumerate(value):
            kind = arguments[number if fixed else 0] if arguments else Any
            yield from _walk(kind, item, (*loc, number))


def _may_be(option: Any, value: Any) -> bool:
    """Whether a value can come from this member of a union."""
    option = unalias(option)
    if get_origin(option) is Annotated:
        option = get_args(option)[0]
    option = get_origin(option) or option
    return not isinstance(option, type) or isinstance(value, option)


def field_ref(annotation: Any, metadata: Sequence[Any]) -> tuple[Ref, bool] | None:
    """The reference a field makes, and whether it is a list of them."""
    annotation = unalias(annotation)
    if get_origin(annotation) in (Union, types.UnionType):
        options = [a for a in get_args(annotation) if a is not type(None)]
        if len(options) != 1:
            return None
        annotation = unalias(options[0])
    if get_origin(annotation) is Annotated:
        metadata = [*metadata, *annotation.__metadata__]
        annotation = get_args(annotation)[0]
    many = get_origin(annotation) in (list, set, frozenset, tuple)
    ref = next((m for m in metadata if isinstance(m, Ref)), None)
    if ref is None and many:
        inner = field_ref(get_args(annotation)[0], ())
        return (inner[0], True) if inner and not inner[1] else None
    return (ref, many) if ref else None
