"""Collections: a model, the files that follow it, and the records they hold."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Generic

from pydantic import BaseModel, Secret, SecretBytes, SecretStr

from fiche._entry import Entry, M, Problem, Source
from fiche._errors import FicheError
from fiche._files import dump
from fiche._markers import marked
from fiche._paths import matches
from fiche._reader import Reader
from fiche._remotes.base import Remote
from fiche._tidy import find_untidy

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from fiche._generate import Generator


class CollectionError(FicheError, ValueError):
    """Raised by Collection.load(), with every problem found in every file."""

    def __init__(self, problems: Sequence[Problem]) -> None:
        self.problems = list(problems)
        super().__init__(
            f"{len(problems)} problem{'' if len(problems) == 1 else 's'} found\n"
            + "\n".join(f"  {p}" for p in problems)
        )


class Records(list[M]):
    """A list of model instances with basic lookups."""

    def __init__(self, entries: Iterable[tuple[M, Source]], collection: Collection[M]) -> None:
        entries = list(entries)
        super().__init__(record for record, _ in entries)
        self._collection = collection
        # By identity, since equal records can come from different places. Holding on to
        # the record keeps its id() from being reused.
        self._sources = {id(record): (record, source) for record, source in entries}

    def where(self, predicate: Callable[[M], bool] | None = None, /, **equals: Any) -> Records[M]:
        """Keep records whose fields equal the given values and that pass the predicate."""
        _check_fields(self._collection.model, equals)
        return Records(
            (
                (r, self.source(r))
                for r in self
                if all(getattr(r, f) == v for f, v in equals.items())
                and (predicate is None or predicate(r))
            ),
            self._collection,
        )

    def source(self, record: M) -> Source:
        """Return the file and position a record was read from."""
        known, source = self._sources.get(id(record), (None, None))
        if known is not record or source is None:
            raise KeyError("this record was not loaded from a file")
        return source

    def get(self, key: Any) -> M:
        """Return the record with this key, or raise KeyError."""
        key_field = self._collection.key
        if key_field is None:
            raise TypeError("get() needs a collection with a key")
        for record in self:
            if getattr(record, key_field) == key:
                return record
        raise KeyError(key)

    def _hidden(self) -> list[str]:
        """The fields with a secret value that an export replaces by asterisks."""
        found = set()
        for record in self:
            for field in self._collection.model.model_fields.keys() - found:
                shown = [s for s in _secrets(getattr(record, field)) if s]
                # A model can have a serializer that writes the real value after all
                if shown and any(s in str(record.model_dump(mode="json")[field]) for s in shown):
                    found.add(field)
        return [field for field in self._collection.model.model_fields if field in found]

    def export(self, path: str | Path, *, with_source: bool = False) -> None:
        """Write the records to a .json file (one list) or a .jsonl file (one per line).

        with_source adds a "_source" entry to each, with its file relative to the root.
        """
        path = Path(path)
        data = [record.model_dump(mode="json") for record in self]
        if with_source:
            for row, record in zip(data, self, strict=True):
                source = self.source(record)
                file = source.path.relative_to(self._collection.root).as_posix()
                row["_source"] = {"file": file, "position": source.position}
        if path.suffix not in (".json", ".jsonl"):
            raise ValueError(f"can only export to .json or .jsonl, not {path.name!r}")
        text = dump(path, data, None, None, many=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class Collection(Generic[M]):
    """Files matching `pattern`, under `root`, whose records all follow `model`.

    A model can mark its own Key and Unique fields. Use key, generate and unique for a model
    that you can't change, or for rules that only hold in this collection. They add to what the
    model says, and can't contradict it.

    key:    the field that identifies a record. Its values can't repeat, in any file.
    unique: fields whose combined values can't repeat, or True for the whole record.
            As in SQL, records where one of the fields is None are never duplicates.
    at:     for JSON, YAML and TOML, the top-level entry that holds the records.
    body:   for Markdown, the field that holds the text below the front matter.
    must_be_referenced: in a Store, every record needs another record that refers to it.

    root is a folder, or one from somewhere else, such as Git(...) or File(...), which is only read.

    These describe how the files should be written. check() reports files that differ, and
    `check --fix` corrects them.

    new_records: the file that new records are added to, such as "links/inbox.yaml". For a
              file per record, use its fields: "projects/{id}.yaml".
    generate: how to fill in a missing key: slug("title"), content_hash("url") or uuid().
    sort:     fields to order each file's records by. "-started" puts the latest first.
    populate_defaults: write default values out, so that changing one doesn't alter old records.
    """

    def __init__(
        self,
        model: type[M],
        pattern: str,
        *,
        root: str | Path | Remote = ".",
        key: str | None = None,
        unique: bool | str | Sequence[str] = (),
        at: str | None = None,
        body: str | None = None,
        must_be_referenced: bool = False,
        new_records: str | None = None,
        generate: Generator | None = None,
        sort: str | Sequence[str] = (),
        populate_defaults: bool = False,
    ) -> None:
        own_key, own_generate, own_unique = marked(model)
        if key is not None:
            _check_fields(model, [key])
            if own_key not in (None, key):
                raise TypeError(f"key is {key!r}, but the Key of {model.__name__} is {own_key!r}")
        key = key or own_key
        if generate is not None and own_generate not in (None, generate):
            raise TypeError(f"{model.__name__} already says how to generate {key!r}")
        generate = generate or own_generate
        self.unique_record = unique is True
        # Each of these is a combination of fields that can't repeat.
        combinations: list[tuple[str, ...]] = []
        if isinstance(unique, str):
            combinations.append((unique,))
        elif not isinstance(unique, bool) and unique:
            combinations.append(tuple(unique))
        combinations += [(field,) for field in own_unique]
        for fields in combinations:
            _check_fields(model, fields)
        self.unique = tuple(dict.fromkeys(c for c in combinations if c != (key,)))
        if must_be_referenced and key is None:
            raise TypeError("must_be_referenced needs a key")
        self.model = model
        self.pattern = pattern
        self._root = root if isinstance(root, Remote) else Path(root)
        self.key = key
        self.at = at
        self.must_be_referenced = must_be_referenced
        if body is not None:
            _check_fields(model, [body])
        self.body = body
        if new_records is not None:
            _check_fields(model, re.findall(r"\{(.*?)\}", new_records))
            if not matches(pattern, re.sub(r"\{.*?\}", "x", new_records)):
                raise ValueError(f"new_records {new_records!r} doesn't fit the pattern {pattern!r}")
        self.new_records = new_records
        if generate is not None:
            if key is None:
                raise TypeError("generate needs a key")
            _check_fields(model, generate.fields)
        self.generate = generate
        self.sort = (sort,) if isinstance(sort, str) else tuple(sort)
        _check_fields(model, [name.removeprefix("-") for name in self.sort])
        self.populate_defaults = populate_defaults

    @property
    def root(self) -> Path:
        """The folder with the files. Those from somewhere else are downloaded first."""
        return self._root.path if isinstance(self._root, Remote) else self._root

    @property
    def is_remote(self) -> bool:
        """Whether the files come from somewhere else, and can only be read."""
        return isinstance(self._root, Remote)

    def load(self) -> Records[M]:
        """Read and validate every file. Raises CollectionError if anything is wrong."""
        entries, problems = Reader(self).read()
        if problems:
            raise CollectionError(problems)
        return records_of(self, entries)

    def check(self) -> list[Problem]:
        """Return every problem, or an empty list if the data is valid.

        This includes files that aren't sorted or populated as asked, which load() accepts.
        """
        entries, problems = Reader(self).read()
        return problems if self.is_remote else problems + find_untidy(self, entries)


def records_of(collection: Collection[M], entries: Iterable[Entry[M]]) -> Records[M]:
    """The valid records, as users get them."""
    return Records(((e.record, e.source) for e in entries if e.record is not None), collection)


def elsewhere(
    collection: Collection[M], *, root: Path | None = None, pattern: str | None = None
) -> Collection[M]:
    """The same collection with its files in another place."""
    other = copy.copy(collection)
    other._root = root or collection._root
    other.pattern = pattern or collection.pattern
    return other


def _secrets(value: Any) -> Iterator[str]:
    """How Pydantic shows each secret in a value, which is empty for an empty secret."""
    if isinstance(value, (Secret, SecretStr, SecretBytes)):
        yield str(value)
    elif isinstance(value, BaseModel):
        for field in type(value).model_fields:
            yield from _secrets(getattr(value, field))
    elif isinstance(value, dict):
        yield from _secrets([*value.values()])
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _secrets(item)


def _check_fields(model: type[BaseModel], names: Iterable[str]) -> None:
    for name in names:
        if name not in model.model_fields:
            raise TypeError(f"{model.__name__} has no field {name!r}")
