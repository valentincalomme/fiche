"""A store: named collections whose records can refer to each other."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import (
    TYPE_CHECKING,
    Any,
    TypedDict,
    TypeVar,
    Unpack,
    overload,
)

from pydantic import BaseModel

from fiche._collection import Collection, CollectionError, Records, records_of
from fiche._entry import Entry, Problem, problem_at
from fiche._markers import complete
from fiche._reader import Reader
from fiche._refs import Links, check_refs, closest, is_model, target_name
from fiche._remotes.base import Remote
from fiche._snapshot import Snapshot
from fiche._tidy import find_untidy

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import (
        Callable,
        Container,
        ItemsView,
        Mapping,
        Sequence,
    )

    from fiche._generate import Generator

M = TypeVar("M", bound=BaseModel)

WILDCARD = re.compile(r"[*?\[]")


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

    root: str | Path | Remote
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

    def collection(self, root: Path | Remote) -> Collection[Any]:
        settings: Settings = {"root": root, **self.settings}
        return Collection(self.model, self.pattern, **settings)


class Store:
    """Named collections, checked together.

    Give it the folder with the data, and register models with files in that folder:

    store = Store("data")

    @store.collection("skills.csv", sort="name")
    class Skill(Record): ...

    `store.at("other/folder")` is a store with the same collections and other files. Both take
    Git(...) for a folder in another repository, of which the files are only read. To read a single
    collection from somewhere else, give it a `root`.

    Or give it collections that have a folder of their own: Store(links=LINKS).
    """

    def __init__(self, path: str | Path | Remote = ".", /, **collections: Collection[Any]) -> None:
        if not isinstance(path, (str, Path, Remote)):
            raise TypeError(f"a Store takes a folder, not {path!r}. Register models on it.")
        self._root = path if isinstance(path, Remote) else Path(path)
        self._given = collections
        self._registered: dict[str, _Registration] = {}
        self._collections = dict(self._given)
        check_refs(self._collections)

    @property
    def collections(self) -> Mapping[str, Collection[Any]]:
        """Every collection by its name."""
        # Not made while registering, because a class can refer to one that is defined later,
        # and because stores from at() share what is registered after they were made.
        new = {n: r for n, r in self._registered.items() if n not in self._collections}
        if new:
            made = {n: r.collection(self._root) for n, r in new.items()}
            check_refs(self._collections | made)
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
        if not is_model(model):
            raise TypeError(f"{model!r} is not a Pydantic model")
        name = name or _name_of(pattern, model)
        if name in self._given or name in self._registered:
            raise TypeError(f"two collections are called {name!r}, give one of them a name=")
        registration = _Registration(model, pattern, settings)
        if _is_defined(model):
            # So that a wrong setting is an error on the line that has it
            registration.collection(self._root)
        self._registered[name] = registration

    def at(self, path: str | Path | Remote) -> Store:
        """A store with the same collections, also those registered later, in another folder."""
        if self._given:
            names = ", ".join(self._given)
            raise TypeError(f"can't move {names}: only what is registered on a store can move")
        other = Store(path)
        other._registered = self._registered
        return other

    @property
    def path(self) -> Path:
        """The folder with the data. One from somewhere else is downloaded first."""
        return self._root.path if isinstance(self._root, Remote) else self._root

    @property
    def is_remote(self) -> bool:
        """Whether all files come from somewhere else, and can only be read."""
        found = self.collections.values()
        return bool(found) and all(collection.is_remote for collection in found)

    def load(self) -> StoreData:
        """Read and check every collection. Raises CollectionError if anything is wrong."""
        entries, problems = self._read()
        if problems:
            raise CollectionError(problems)
        return StoreData(self, {n: records_of(c, entries[n]) for n, c in self.collections.items()})

    def check(self) -> list[Problem]:
        """Return every problem, or an empty list if the data is valid.

        This includes files that aren't sorted or populated as asked, which load() accepts.
        """
        return self._check()[0]

    def _check(self, files: Container[Path] | None = None) -> tuple[list[Problem], int]:
        """Every problem, and how many records there are, or only those in the resolved `files`."""
        entries, problems = self._read()
        for name, collection in self.collections.items():
            if not collection.is_remote:  # that is up to others
                problems += find_untidy(collection, entries[name])
        records = [entry for group in entries.values() for entry in group]
        if files is not None:
            problems = [p for p in problems if p.path.resolve() in files]
            records = [e for e in records if e.source.path.resolve() in files]
        return problems, len(records)

    def _read(
        self, files: Snapshot | None = None, *, unused: bool = True
    ) -> tuple[dict[str, list[Entry[Any]]], list[Problem]]:
        files = files or Snapshot()
        entries: dict[str, list[Entry[Any]]] = {}
        problems: list[Problem] = []
        unread: set[str] = set()  # has files whose records are unknown
        for name, collection in self.collections.items():
            entries[name], found = Reader(collection).read(files)
            problems += found
            if any(not p.where for p in found):
                unread.add(name)

        links = Links(self.collections, entries)
        for place, link in links.broken():
            if link.target not in unread:
                message = f"{link.dotted}: {str(link.value)!r} is not in {link.target}"
                hint = closest(link.value, links.keys(link.target))
                problems.append(replace(problem_at(links.entry(place).source, message), hint=hint))

        # Don't call a record unused when some of the records that might use it are unknown.
        sure = not unread and all(e.record is not None for es in entries.values() for e in es)
        if unused and sure:
            for place in links.unused():
                entry, key = links.entry(place), self.collections[place[0]].key
                message = (
                    f"{key}: {str(getattr(entry.record, str(key)))!r} is not used by any record"
                )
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


def _is_defined(model: type[BaseModel]) -> bool:
    """Whether every type that a model uses exists already."""
    try:
        complete(model)
    except TypeError:
        return False
    return True
