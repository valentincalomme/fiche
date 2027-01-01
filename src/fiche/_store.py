"""A store: named collections whose records can refer to each other."""

from __future__ import annotations

import difflib
import re
import types
import warnings
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    Literal,
    TypedDict,
    TypeVar,
    Union,
    Unpack,
    get_args,
    get_origin,
    overload,
)

from pydantic import BaseModel

from fiche._collection import (
    Collection,
    CollectionError,
    Entry,
    Problem,
    Records,
    file_name,
    freeze,
    problem_at,
)
from fiche._markers import complete, unalias
from fiche._snapshot import Snapshot

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import (
        Callable,
        Container,
        Hashable,
        ItemsView,
        Iterable,
        Iterator,
        Mapping,
        MutableSet,
        Sequence,
    )

    from fiche._generate import Generator

M = TypeVar("M", bound=BaseModel)

WILDCARD = re.compile(r"[*?\[]")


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
        if not isinstance(target, str) and not _is_model(target):
            raise TypeError(f"Ref() takes a model or the name of a collection, not {target!r}")
        if self.on_delete not in ("restrict", "cascade", "clear"):
            raise ValueError(f"on_delete can't be {self.on_delete!r}")


def _is_model(value: Any) -> bool:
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


class StoreData:
    """Every collection's records.

    Look them up by name, or by collection or model to keep the type.
    """

    def __init__(self, store: Store, records: Mapping[str, Records[Any]]) -> None:
        self._store = store
        self._records = records

    @overload
    def __getitem__(self, collection: Collection[M]) -> Records[M]: ...
    @overload
    def __getitem__(self, collection: type[M]) -> Records[M]: ...
    @overload
    def __getitem__(self, collection: str) -> Records[Any]: ...
    def __getitem__(self, collection: str | Collection[Any] | type[BaseModel]) -> Records[Any]:
        if isinstance(collection, str):
            return self._records[collection]
        if not isinstance(collection, Collection):
            try:
                return self._records[target_name(self._store.collections, collection)]
            except TypeError as error:
                raise KeyError(str(error)) from None
        for name, candidate in self._store.collections.items():
            if candidate is collection:
                return self._records[name]
        raise KeyError("this collection is not in the store")

    def items(self) -> ItemsView[str, Records[Any]]:
        return self._records.items()

    def to_sqlite(
        self,
        database: str | Path | sqlite3.Connection,
        *,
        with_source: bool = False,
        with_history: bool = False,
    ) -> None:
        """Write a table per collection to a SQLite database.

        A path is a file to make, or to replace if it was made here earlier. To an open
        connection, the tables are added.

        with_history adds a table such as projects_history for each collection with a key. It has
        every version of its records in Git, and since when and until when each was there.
        """
        # That module needs this one
        # ruff: ignore[import-outside-top-level]
        from fiche._sqlite import add_tables, write_database

        if isinstance(database, (str, Path)):
            notes = write_database(
                self._store.collections, self._records, Path(database), with_source, with_history
            )
        else:
            notes = add_tables(
                self._store.collections, self._records, database, with_source, with_history
            )
        for note in notes:
            warnings.warn(note, stacklevel=2)


class Settings(TypedDict, total=False):
    """What a store can be told about a collection. Collection explains each of them."""

    key: str
    unique: bool | str | Sequence[str]
    at: str
    body: str
    must_be_referenced: bool
    new_records: str
    generate: Generator
    sort: str | Sequence[str]
    populate_defaults: bool


@dataclass(frozen=True)
class _Registration:
    model: type[BaseModel]
    pattern: str
    settings: Settings

    def collection(self, root: Path) -> Collection[Any]:
        return Collection(self.model, self.pattern, root=root, **self.settings)


class Store:
    """Named collections, checked together.

    Give it the folder with the data, and register models with files in that folder:

    store = Store("data")

    @store.collection("skills.csv", sort="name")
    class Skill(Record): ...

    `store.at("other/folder")` is a store with the same collections and other files.

    Or give it collections that have a folder of their own: Store(links=LINKS).
    """

    def __init__(self, path: str | Path = ".", /, **collections: Collection[Any]) -> None:
        if not isinstance(path, (str, Path)):
            raise TypeError(f"a Store takes a folder, not {path!r}. Register models on it.")
        self.path = Path(path)
        self._given = collections
        self._registered: dict[str, _Registration] = {}
        self._collections = dict(self._given)
        _check_refs(self._collections)

    @property
    def collections(self) -> Mapping[str, Collection[Any]]:
        """Every collection by its name."""
        # Not made while registering, because a class can refer to one that is defined later,
        # and because stores from at() share what is registered after they were made.
        new = {n: r for n, r in self._registered.items() if n not in self._collections}
        if new:
            made = {n: r.collection(self.path) for n, r in new.items()}
            _check_refs(self._collections | made)
            self._collections |= made
        return self._collections

    def collection(
        self, pattern: str, *, name: str | None = None, **settings: Unpack[Settings]
    ) -> Callable[[type[M]], type[M]]:
        """Register the class below this, whose records are in the files that match `pattern`.

        The class stays as it is. Without `name`, the collection is called after its file or folder:
        "links" for links.yaml and for links/*.yaml.
        """

        def register(model: type[M]) -> type[M]:
            self.add(model, pattern, name=name, **settings)
            return model

        return register

    def add(
        self,
        model: type[BaseModel],
        pattern: str,
        *,
        name: str | None = None,
        **settings: Unpack[Settings],
    ) -> None:
        """Do what `collection` does, for a model that is defined elsewhere."""
        if not _is_model(model):
            raise TypeError(f"{model!r} is not a Pydantic model")
        name = name or _name_of(pattern, model)
        if name in self._given or name in self._registered:
            raise TypeError(f"two collections are called {name!r}, give one of them a name=")
        registration = _Registration(model, pattern, settings)
        if _is_defined(model):
            # So that a wrong setting is an error on the line that has it
            registration.collection(self.path)
        self._registered[name] = registration

    def at(self, path: str | Path) -> Store:
        """A store with the same collections, also those registered later, in another folder."""
        if self._given:
            names = ", ".join(self._given)
            raise TypeError(f"can't move {names}: only what is registered on a store can move")
        other = Store(path)
        other._registered = self._registered
        return other

    def load(self) -> StoreData:
        """Read and check every collection. Raises CollectionError if anything is wrong."""
        entries, problems = self._read()
        if problems:
            raise CollectionError(problems)
        return StoreData(self, {n: c._records(entries[n]) for n, c in self.collections.items()})

    def check(self) -> list[Problem]:
        """Return every problem, or an empty list if the data is valid.

        This includes files that aren't sorted or populated as asked, which load() accepts.
        """
        return self._check()[0]

    def _check(self, files: Container[Path] | None = None) -> tuple[list[Problem], int]:
        """Every problem, and how many records there are, or only those in the resolved `files`."""
        entries, problems = self._read()
        for name, collection in self.collections.items():
            problems += collection._untidy(entries[name])
        records = [entry for group in entries.values() for entry in group]
        if files is not None:
            problems = [p for p in problems if p.path.resolve() in files]
            records = [e for e in records if e.source.path.resolve() in files]
        return problems, len(records)

    def _refs_in(self, record: BaseModel) -> Iterator[tuple[Loc, str, str, Any]]:
        """Every link of a record: where it is, its collection, on_delete, and the key."""
        for loc, ref, key in _refs_in(record):
            yield loc, target_name(self.collections, ref.collection), ref.on_delete, key

    def _read(
        self, files: Snapshot | None = None, *, unused: bool = True
    ) -> tuple[dict[str, list[Entry[Any]]], list[Problem]]:
        files = files or Snapshot()
        entries: dict[str, list[Entry[Any]]] = {}
        problems: list[Problem] = []
        unread: set[str] = set()  # has files whose records are unknown
        for name, collection in self.collections.items():
            entries[name], found = collection._read(files)
            problems += found
            if any(not p.where for p in found):
                unread.add(name)

        # Including those of invalid records, which are reported on their own.
        keys = {
            n: {freeze(e.value(c.model, c.key)) for e in entries[n]}
            for n, c in self.collections.items()
            if c.key is not None
        }
        used: dict[str, set[Hashable]] = {n: set() for n in self.collections}
        for name in self.collections:
            for entry in entries[name]:
                if entry.record is None:
                    continue
                for loc, target, _, value in self._refs_in(entry.record):
                    frozen = freeze(value)
                    # A record that refers to itself doesn't count as being used.
                    own_key = self.collections[name].key
                    to_itself = (
                        name == target
                        and own_key is not None
                        and frozen == freeze(getattr(entry.record, own_key))
                    )
                    if not to_itself:
                        used[target].add(frozen)
                    if frozen not in keys[target] and target not in unread:
                        message = f"{'.'.join(map(str, loc))}: {str(value)!r} is not in {target}"
                        problem = problem_at(entry.source, message)
                        problems.append(replace(problem, hint=_closest(value, keys[target])))

        # Don't call a record unused when some of the records that might use it are unknown.
        sure = (
            unused
            and not unread
            and all(e.record is not None for es in entries.values() for e in es)
        )
        for name, collection in self.collections.items():
            if collection.must_be_referenced and collection.key is not None and sure:
                for entry in entries[name]:
                    value = getattr(entry.record, collection.key)
                    if freeze(value) not in used[name]:
                        message = f"{collection.key}: {str(value)!r} is not used by any record"
                        problems.append(problem_at(entry.source, message))
        return entries, problems


def _name_of(pattern: str, model: type[BaseModel]) -> str:
    """What a collection without a name is called.

    That is the name of its file, or of the folder if there can be several: "links" for both
    links.yaml and links/*.yaml. A pattern such as *.yaml has neither, so the class names it.
    """
    *folders, file = PurePosixPath(pattern).parts
    fixed = [part for part in folders if not WILDCARD.search(part)]
    if not WILDCARD.search(file):
        fixed.append(PurePosixPath(file).stem)
    if fixed:
        # Templates and SQL can use such a name without quotes
        return re.sub(r"\W+", "_", fixed[-1])
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", model.__name__).lower()


def _check_refs(collections: Mapping[str, Collection[Any]]) -> None:
    for name, collection in collections.items():
        for ref in _declared_refs(collection.model, set()):
            try:
                target = target_name(collections, ref.collection)
            except TypeError as error:
                raise TypeError(f"{name} refers to {error}") from None
            if collections[target].key is None:
                raise TypeError(f"{name} refers to {target!r}, which has no key")


def _is_defined(model: type[BaseModel]) -> bool:
    """Whether every type that a model uses exists already."""
    try:
        complete(model)
    except TypeError:
        return False
    return True


def _closest(key: Any, known: Iterable[Hashable]) -> str:
    """A question whether another key was meant, if one looks like it."""
    names = sorted(str(k) for k in known if k is not None)
    found = difflib.get_close_matches(str(key), names, n=1, cutoff=0.75)
    return f"did you mean {found[0]!r}?" if found else ""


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


Loc = tuple[Any, ...]  # the names, positions and mapping keys that lead to a value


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
