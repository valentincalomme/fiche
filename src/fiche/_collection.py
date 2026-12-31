"""Collections: a model, the files that follow it, and the records they hold."""

from __future__ import annotations

import copy
import csv
import json
import re
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, MutableSet, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Generic, TypeVar

import yaml
from pydantic import BaseModel, Secret, SecretBytes, SecretStr, TypeAdapter, ValidationError

from fiche._files import matches, parse, read_text
from fiche._markers import marked

if TYPE_CHECKING:
    from fiche._generate import Generator

M = TypeVar("M", bound=BaseModel)

# The new text of files, or None for those that will be removed.
Planned = Mapping[Path, str | None]
NOTHING: Planned = {}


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
        return f"{self.path.as_posix()}, {self.position}"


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
        text = ": ".join(p for p in (self.path.as_posix(), self._place, self.message) if p)
        text += f", {self.hint}" if self.hint else ""
        return f"{text} (fixable)" if self.fixable else text


def problem_at(source: Source, message: str, *, fixable: bool = False) -> Problem:
    """A problem with the record from this source."""
    return Problem(source.path, source.position, message, fixable, line=source.line)


class CollectionError(ValueError):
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
        if path.suffix == ".json":
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        elif path.suffix == ".jsonl":
            text = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in data)
        else:
            raise ValueError(f"can only export to .json or .jsonl, not {path.name!r}")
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
        root: str | Path = ".",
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
        self.root = Path(root)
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
        self._strict = True

    def load(self) -> Records[M]:
        """Read and validate every file. Raises CollectionError if anything is wrong."""
        entries, problems = self._read()
        if problems:
            raise CollectionError(problems)
        return self._records(entries)

    def check(self) -> list[Problem]:
        """Return every problem, or an empty list if the data is valid.

        This includes files that aren't sorted or populated as asked, which load() accepts.
        """
        entries, problems = self._read()
        return problems + self._untidy(entries)

    def _read(self, planned: Planned = NOTHING) -> tuple[list[_Entry[M]], list[Problem]]:
        """Read every file, as if the planned changes were made. None means a removed file."""
        entries: list[_Entry[M]] = []
        problems: list[Problem] = []
        seen: dict[Hashable, Source] = {}

        paths = self._paths(planned)
        if not paths:
            problems.append(Problem(self.root / self.pattern, "", "no files match"))

        for path in paths:
            try:
                text = planned.get(path)
                if text is None:
                    text = read_text(path)
                body = self._text_field(path)
                found = list(parse(path, text, self.at, body, strict=self._strict))
            except (ValueError, OSError, csv.Error, yaml.YAMLError) as error:
                problems.append(Problem(path, "", str(error)))
                continue
            entries += [self._entry(f.raw, Source(path, f.position, f.line)) for f in found]

        if self.generate is not None and self.key is not None:
            taken = {freeze(e.value(self.model, self.key)) for e in entries}
            entries = [self._with_key(e, self.generate, self.key, taken) for e in entries]

        for entry in entries:
            source = entry.source
            problems.extend(
                problem_at(source, message, fixable=bool(entry.generated))
                for message in entry.errors
            )
            if entry.record is None:
                continue
            for what, identity in self._identities(entry.record):
                first = seen.setdefault((what, identity), source)
                if first is not source:
                    problems.append(problem_at(source, f"{what} is already used in {first}"))

        problems.sort(key=lambda p: p.path)  # one file's problems together
        return entries, problems

    def _entry(self, raw: Any, source: Source) -> _Entry[M]:
        try:
            return _Entry(raw, self.model.model_validate(raw), source)
        except ValidationError as error:
            errors = []
            for e in error.errors():
                field = ".".join(map(str, e["loc"]))
                errors.append(f"{field}: {e['msg']}" if field else e["msg"])
            return _Entry(raw, None, source, tuple(errors))

    def _with_key(
        self, entry: _Entry[M], generate: Generator, key: str, taken: MutableSet[Hashable]
    ) -> _Entry[M]:
        """The entry with a generated key, if it has none and one can be made."""
        name = file_name(self.model, key)
        if not isinstance(entry.raw, dict) or entry.raw.get(name) not in (None, ""):
            return entry
        values = [entry.value(self.model, f) for f in generate.fields]
        made = "" if None in values else generate.make(values)
        if not made:
            message = f"{key}: missing, and can't be made without {', '.join(generate.fields)}"
            return _Entry(entry.raw, None, entry.source, (*entry.errors, message))
        value, number = made, 1
        while generate.numbered and freeze(value) in taken:
            number += 1
            value = f"{made}-{number}"
        filled = self._entry({**entry.raw, name: value}, entry.source)
        if filled.record is None:
            return filled
        taken.add(freeze(getattr(filled.record, key)))
        return _Entry(entry.raw, filled.record, entry.source, (f"{key}: missing",), value)

    def _untidy(self, entries: Sequence[_Entry[M]]) -> list[Problem]:
        """What `check --fix` would change, apart from missing keys."""
        problems = []
        for path, group in by_file(entries).items():
            records = [e.record for e in group if e.record is not None]
            if len(records) == len(group) and self._order(records) != list(range(len(records))):
                problems.append(Problem(path, "", f"not sorted by {', '.join(self.sort)}", True))
            for entry in group:
                missing = self._missing_defaults(entry, everything=self.populate_defaults)
                if missing:
                    message = f"{', '.join(missing)}: default not written out"
                    problems.append(problem_at(entry.source, message, fixable=True))
        return problems

    def _order(self, records: Sequence[M]) -> list[int]:
        """The positions of the records, in the order they should have. None goes last."""
        order = list(range(len(records)))
        # Python's sort keeps the order of equal items, so the first field is sorted last.
        for name in reversed(self.sort):
            field = name.removeprefix("-")
            down = name != field
            values = [_sortable(getattr(r, field)) for r in records]
            order.sort(
                key=lambda i, v=values, d=down: ((v[i] is None) != d, v[i] or ()),
                reverse=down,
            )
        return order

    def _text_field(self, path: Path) -> str | None:
        """The field for text that has no name in the file, if this file can have any."""
        if path.suffix.lower() != ".txt":
            return self.body
        fields = [file_name(self.model, f) for f in self.model.model_fields]
        if len(fields) != 1:
            raise ValueError(
                "each line of a text file is one value, so its class needs exactly one field, "
                f"and {self.model.__name__} has {len(fields)}"
            )
        return fields[0]

    def _missing_defaults(self, entry: _Entry[M], *, everything: bool) -> dict[str, Any]:
        """Fields whose default isn't written in the file, with the value to write.

        Without `everything`, only those that may differ on each load, such as a random ID.
        """
        if entry.record is None:
            return {}
        json_values = entry.record.model_dump(mode="json")
        result = {}
        for field, info in self.model.model_fields.items():
            name = file_name(self.model, field)
            if name in entry.raw or field in (self.key if entry.generated else None, self.body):
                continue
            value = getattr(entry.record, field)
            changing = info.default_factory is not None and value not in ([], {}, set(), ())
            # CSV can't show an empty value, and TOML has none.
            suffix = entry.source.path.suffix.lower()
            if (suffix in (".csv", ".tsv") and value in (None, "")) or (
                suffix == ".toml" and value is None
            ):
                continue
            if everything or changing:
                result[name] = value if type(value) in (date, datetime) else json_values[field]
        return result

    def _identities(self, record: M) -> Iterator[tuple[str, Hashable]]:
        """Yield everything that must be unique about a record, with words to describe it."""
        if self.key is not None:
            value = getattr(record, self.key)
            yield f"{self.key}: {_show(value)}", freeze(value)
        for fields in self.unique:
            values = [getattr(record, f) for f in fields]
            if None not in values:
                shown = ", ".join(map(_show, values))
                yield f"{', '.join(fields)}: {shown}", freeze(values)
        if self.unique_record:
            yield "the same record", freeze(record)

    def _records(self, entries: Iterable[_Entry[M]]) -> Records[M]:
        return Records(((e.record, e.source) for e in entries if e.record is not None), self)

    def _with_root(self, root: Path) -> Collection[M]:
        other = copy.copy(self)
        other.root = root
        return other

    def _paths(self, planned: Planned = NOTHING) -> list[Path]:
        paths = {p for p in self.root.glob(self.pattern) if p.is_file()}
        for path, text in planned.items():
            if text is None:
                paths.discard(path)
            elif path.is_relative_to(self.root) and matches(
                self.pattern, path.relative_to(self.root).as_posix()
            ):
                paths.add(path)
        return sorted(paths)


@dataclass(frozen=True)
class _Entry(Generic[M]):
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


def by_file(entries: Iterable[_Entry[M]]) -> dict[Path, list[_Entry[M]]]:
    files: dict[Path, list[_Entry[M]]] = {}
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


def _sortable(value: Any) -> Any:
    """Numbers and dates as they are, and anything else as text, ignoring case."""
    if value is None or isinstance(value, (int, float, Decimal, date, time, timedelta)):
        return value if value is None else (value,)
    value = value.value if isinstance(value, Enum) else value
    return (str(value).casefold(), str(value))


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


def _show(value: Any) -> str:
    return repr(value) if isinstance(value, (str, int, float)) else repr(str(value))


def _check_fields(model: type[BaseModel], names: Iterable[str]) -> None:
    for name in names:
        if name not in model.model_fields:
            raise TypeError(f"{model.__name__} has no field {name!r}")
