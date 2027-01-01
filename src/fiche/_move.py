"""Add records to a collection, and convert its files to another format or layout."""

from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime
from itertools import starmap
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

import yaml

from fiche._collection import (
    Collection,
    Problem,
    Source,
    _Entry,
    by_file,
    file_name,
    freeze,
    problem_at,
)
from fiche._files import (
    SUFFIXES,
    append,
    dump,
    has_comments,
    holds_list,
    matches,
    other_entries,
    parse,
    read_text,
    rewrite,
)
from fiche._fix import Change

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Mapping, Sequence

    from fiche._store import Store


class MoveError(Exception):
    pass


@dataclass(frozen=True)
class Addition:
    changes: list[Change]
    added: list[tuple[Path, dict[str, Any]]]  # each record, and the file it goes to
    skipped: int = 0
    ignored: tuple[str, ...] = ()  # fields that the model doesn't have


@dataclass(frozen=True)
class Conversion:
    changes: list[Change]
    records: int
    new_pattern: str | None  # None if the collection's own pattern still fits


def plan_import(
    store: Store,
    name: str,
    path: Path,
    *,
    at: str | None = None,
    names: Mapping[str, str] | None = None,
    skip_duplicates: bool = False,
    file: str | None = None,
) -> Addition:
    """Plan to add the records of any supported file. `names` maps its fields to the model's.

    A field that is mapped to "" is left out.
    """
    collection = store.collections[name]
    names = names or {}
    model = collection.model
    body = collection.body if path.suffix.lower() in (".md", ".markdown") else None
    if path.suffix.lower() == ".txt":
        # The lines have no name of their own, so `names` can use this one
        body = "value" if len(model.model_fields) != 1 else collection._text_field(path)
    try:
        found = list(parse(path, read_text(path), at, body))
    except (ValueError, OSError, csv.Error, yaml.YAMLError) as error:
        raise MoveError(f"{path.as_posix()}: {error}") from error

    known = {file_name(model, f) for f in model.model_fields}
    ignored: dict[str, None] = {}
    raws = []
    for where, line, theirs in found:
        ours = theirs
        if isinstance(theirs, dict):
            ours = {names.get(k, k): v for k, v in theirs.items() if names.get(k, k)}
            if model.model_config.get("extra", "ignore") == "ignore":
                ignored |= dict.fromkeys(k for k in ours if k not in known)
                ours = {k: v for k, v in ours.items() if k in known}
        raws.append((ours, Source(path, where, line)))
    typed = path.suffix.lower() not in (".csv", ".tsv", ".txt")
    addition = plan_add(store, name, raws, typed=typed, skip_duplicates=skip_duplicates, file=file)
    return replace(addition, ignored=tuple(ignored))


def plan_add(
    store: Store,
    name: str,
    raws: Sequence[tuple[Any, Source]],
    *,
    typed: bool,
    skip_duplicates: bool = False,
    file: str | None = None,
) -> Addition:
    """Plan to add records. Raises MoveError if any of them is invalid.

    typed: False if every value is still text, as in a CSV file.
    """
    collection = store.collections[name]
    existing: list[_Entry[Any]] = []
    if collection._paths():
        existing, problems = collection._read()
        _refuse(problems, f"fix {name} first")

    entries = list(starmap(collection._entry, raws))
    if collection.generate is not None and collection.key is not None:
        taken = {freeze(e.value(collection.model, collection.key)) for e in existing + entries}
        entries = [
            collection._with_key(e, collection.generate, collection.key, taken) for e in entries
        ]
    problems = [problem_at(e.source, m) for e in entries if e.record is None for m in e.errors]

    seen: dict[Hashable, Source] = {}
    for entry in existing:
        for identity in collection._identities(entry.record):
            seen.setdefault(identity, entry.source)
    wanted = []
    skipped = 0
    for entry in entries:
        if entry.record is None:
            continue
        identities = list(collection._identities(entry.record))
        first = next((i for i in identities if i in seen), None)
        if first is None:
            seen |= dict.fromkeys(identities, entry.source)
            wanted.append(entry)
        elif skip_duplicates:
            skipped += 1
        else:
            message = f"{first[0]} is already used in {seen[first]}"
            problems.append(problem_at(entry.source, message))
    _refuse(problems, "nothing was added")

    added = []
    for entry in wanted:
        path = _home(collection, entry, file)
        added.append((path, _values(collection, entry, path, typed)))
    planned = _with_added(collection, added, one_each="{" in (file or collection.new_records or ""))
    changes = [Change(p, read_text(p) if p.exists() else None, text) for p, text in planned.items()]

    # Unused records are fine here, or two records that need each other could never be added.
    before = {(p.path, p.message) for p in store._read(unused=False)[1]}
    after, problems = store._read(planned, unused=False)
    _refuse([p for p in problems if (p.path, p.message) not in before], "nothing was added")
    _compare([*existing, *wanted], after[name])
    return Addition(changes, added, skipped)


def _with_added(
    collection: Collection[Any], added: Iterable[tuple[Path, Mapping[str, Any]]], one_each: bool
) -> dict[Path, str | None]:
    """The new text of each file that gets records, sorted if the collection asks for it."""
    planned: dict[Path, str | None] = {}
    groups: dict[Path, list[Mapping[str, Any]]] = {}
    for path, values in added:
        groups.setdefault(path, []).append(values)
    for path, records in groups.items():
        try:
            body = collection._text_field(path)
            if one_each or path.suffix.lower() in (".md", ".markdown"):
                if path.exists() or len(records) > 1:
                    raise MoveError(f"{path.as_posix()} would hold more than one record")
                planned[path] = dump(path, records, collection.at, body, many=False)
                continue
            if path.exists():
                text = append(path, read_text(path), collection.at, records)
            else:
                text = dump(path, records, collection.at, body, many=True)
            planned[path] = _sorted(collection, path, text)
        except (ValueError, csv.Error, yaml.YAMLError) as error:
            raise MoveError(f"{path.as_posix()}: {error}") from error
    return planned


def _sorted(collection: Collection[Any], path: Path, text: str) -> str:
    """A file's text with its records in the order that the collection asks for, if any."""
    raws = [found.raw for found in parse(path, text, collection.at, collection._text_field(path))]
    models = [collection._entry(raw, Source(path, "")).record for raw in raws]
    order = collection._order([m for m in models if m is not None])
    if None in models or order == sorted(order):
        return text
    return rewrite(path, text, collection.at, [{} for _ in order], order)


def open_places(collection: Collection[Any]) -> list[str] | None:
    """The files that a new record can go to, or None if that is not open."""
    if collection.new_records or not re.search(r"[*?\[]", collection.pattern):
        return None
    paths = [
        path.relative_to(collection.root).as_posix()
        for path in collection._paths()
        if path.suffix.lower() not in (".md", ".markdown")
    ]
    return None if len(paths) == 1 else paths


def _home(collection: Collection[Any], entry: _Entry[Any], file: str | None) -> Path:
    """The file that a new record goes to."""
    place = _from_root(collection, file) if file else collection.new_records
    if place is None and not re.search(r"[*?\[]", collection.pattern):
        place = collection.pattern
    if place is None:
        paths = collection._paths()
        if len(paths) == 1 and paths[0].suffix.lower() not in (".md", ".markdown"):
            return paths[0]
        raise MoveError(
            "say which file new records go to: set new_records= on the collection, or pass --file"
        )
    values = entry.record.model_dump(mode="json") if entry.record is not None else {}

    def fill(match: re.Match[str]) -> str:
        return _as_file_name(match.group(1), values.get(match.group(1)))

    place = re.sub(r"\{(.*?)\}", fill, place)
    if not matches(collection.pattern, place):
        raise MoveError(f"{place} doesn't fit the pattern {collection.pattern!r}")
    return collection.root / place


def _as_file_name(field: str, value: Any) -> str:
    text = "" if value is None else str(value)
    if not text or text.startswith(".") or re.search(r'[/\\:*?"<>|\n]', text):
        raise MoveError(f"{field}: {text!r} can't be used in a file name")
    return text


def _from_root(collection: Collection[Any], place: str) -> str:
    """A path as seen from the collection's root. It may also be given from this folder."""
    if matches(collection.pattern, re.sub(r"\{.*?\}", "x", place)):
        return place
    full, root = Path(place).resolve(), collection.root.resolve()
    return full.relative_to(root).as_posix() if full.is_relative_to(root) else place


def _values(
    collection: Collection[Any], entry: _Entry[Any], path: Path, typed: bool
) -> dict[str, Any]:
    """The fields to write for a record: what was given, and what has to be filled in."""
    result: dict[str, Any] = {}
    if entry.generated is not None and collection.key is not None:
        result[file_name(collection.model, collection.key)] = entry.generated
    for name, value in _portable(collection, entry, typed).items():
        result.setdefault(name, value)
    at_home = replace(entry, source=Source(path, ""))
    everything = collection.populate_defaults
    return result | collection._missing_defaults(at_home, everything=everything)


def _portable(collection: Collection[Any], entry: _Entry[Any], typed: bool) -> dict[str, Any]:
    """A record's written values, for any format. Values are not normalised, only typed."""
    result = dict(entry.raw)
    assert entry.record is not None
    json_values = entry.record.model_dump(mode="json", exclude_unset=True)
    for field in collection.model.model_fields:
        name = file_name(collection.model, field)
        if name in result:
            value = getattr(entry.record, field)
            if type(value) in (date, datetime):
                result[name] = value
            elif not typed and not isinstance(json_values.get(field, ""), str):
                result[name] = json_values[field]
    return result


def plan_convert(
    store: Store,
    name: str,
    *,
    to: str | None = None,
    into: str | None = None,
    drop_comments: bool = False,
) -> Conversion:
    """Plan to change a collection's format or layout.

    to:   a format such as "yaml". Every file keeps its name.
    into: a file for all records, or one for each, such as "projects/{id}.yaml".
    """
    collection = store.collections[name]
    entries, problems = collection._read()
    _refuse(problems, f"fix {name} first")
    groups = by_file(entries)
    old = {path: read_text(path) for path in collection._paths()}

    targets: dict[Path, list[_Entry[Any]]] = {}
    many: dict[Path, bool] = {}
    if to is not None:
        suffix = "." + to.lower().removeprefix(".")
        suffix = {".markdown": ".md"}.get(suffix, suffix)
        if suffix not in SUFFIXES:
            raise MoveError(f"unknown format {to!r}, use one of {', '.join(SUFFIXES)}")
        for path, text in old.items():
            target = path.with_suffix(suffix)
            if target in targets:
                raise MoveError(f"several files would become {target}")
            targets[target] = groups.get(path, [])
            many[target] = path.suffix.lower() not in (".md", ".markdown") and holds_list(
                path, text, collection.at
            )
        targets = {p: es for p, es in targets.items() if p not in old}
        pattern = _with_suffix(collection.pattern, suffix)
    else:
        assert into is not None
        into = _from_root(collection, into)
        pattern = re.sub(r"\{.*?\}", "*", into)
        placed = _with_pattern(collection, pattern)
        for entry in entries:
            target = _home(placed, entry, into)
            targets.setdefault(target, []).append(entry)
            many[target] = "{" not in into
            if not many[target] and len(targets[target]) > 1:
                raise MoveError(f"several records would go to {target}")
        if len(targets) == 1 and into == pattern:
            (target,) = targets
            order = collection._order([e.record for e in entries])
            targets[target] = [entries[i] for i in order]
    if not targets or set(targets) == set(old):
        raise MoveError(f"{name} is already stored that way")

    moved = [p for p in old if to is None or p.with_suffix(suffix) in targets]
    for path in moved:
        others = other_entries(path, old[path], collection.at)
        if others:
            raise MoveError(
                f"{path.as_posix()} also holds {', '.join(others)}, which would be lost"
            )
        if has_comments(path, old[path]) and not drop_comments:
            raise MoveError(
                f"{path.as_posix()} has comments, which would be lost. Pass --drop-comments"
            )

    planned: dict[Path, str | None] = dict.fromkeys(moved)
    for path, group in targets.items():
        if path.exists() and path not in moved:
            raise MoveError(f"{path.as_posix()} already exists")
        records = [
            _portable(collection, e, e.source.path.suffix.lower() not in (".csv", ".tsv", ".txt"))
            for e in group
        ]
        try:
            body = collection._text_field(path)
            planned[path] = dump(path, records, collection.at, body, many[path])
        except ValueError as error:
            raise MoveError(f"{path.as_posix()}: {error}") from error

    fits = all(
        matches(collection.pattern, p.relative_to(collection.root).as_posix()) for p in targets
    )
    result, problems = (collection if fits else _with_pattern(collection, pattern))._read(planned)
    _refuse(problems, "nothing was converted")
    _compare(entries, result)
    changes = [Change(p, old.get(p), text) for p, text in planned.items()]
    return Conversion(changes, len(entries), None if fits else pattern)


def _with_pattern(collection: Collection[Any], pattern: str) -> Collection[Any]:
    other = collection._with_root(collection.root)
    other.pattern = pattern
    return other


def _with_suffix(pattern: str, suffix: str) -> str:
    return str(PurePosixPath(pattern).with_suffix(suffix)) if "." in pattern else pattern


def _refuse(problems: Sequence[Problem], reason: str) -> None:
    if problems:
        raise MoveError(f"{reason}:\n" + "\n".join(f"  {p}" for p in problems))


def _compare(expected: Sequence[_Entry[Any]], result: Sequence[_Entry[Any]]) -> None:
    """Make sure that no record is lost or changed."""
    # An invalid record has nothing but its raw data
    before, after = (
        Counter(freeze(e.raw if e.record is None else e.record) for e in entries)
        for entries in (expected, result)
    )
    if before != after:
        raise MoveError("the new files would not hold the same data, so nothing was changed")
