"""Change or remove records, and keep the links between them right."""

from __future__ import annotations

import copy
import csv
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

import yaml

from fiche._changes import _label
from fiche._collection import Collection, Problem, _Entry, by_file, file_name, freeze
from fiche._files import edit, holds_list, other_entries, read_text, rewrite
from fiche._fix import Change
from fiche._move import (
    MoveError,
    _as_file_name,
    _compare,
    _home,
    _portable,
    _refuse,
    _sorted,
)

if TYPE_CHECKING:
    from collections.abc import (
        Callable,
        Hashable,
        Iterable,
        Iterator,
        Mapping,
        MutableMapping,
        Sequence,
    )
    from pathlib import Path

    from fiche._store import Loc, Store

Entries = dict[str, list[_Entry[Any]]]
Place = tuple[str, int]  # a collection, and the position of a record in it
GONE = object()


@dataclass(frozen=True)
class Effect:
    """What happens to a record, and why."""

    name: str  # of the collection
    label: str
    path: Path
    reason: str = ""


@dataclass(frozen=True)
class Renaming:
    changes: list[Change]
    linked: list[Effect]


@dataclass(frozen=True)
class Setting:
    changes: list[Change]
    unused: list[str]  # problems with records that nothing refers to after this


@dataclass(frozen=True)
class Deletion:
    changes: list[Change]
    deleted: list[Effect]
    cleared: list[Effect]
    left: list[Effect] = field(default_factory=list)  # broken links that only a person can solve
    unused: list[str] = field(default_factory=list)


def plan_rename(store: Store, name: str, old: str, new: str) -> Renaming:
    """Plan to change a record's key, every link to it, and its file name if that is the key."""
    collection = store.collections[name]
    entries = _read_valid(store)
    place = _find(store, entries, name, old)
    entry = entries[name][place[1]]
    assert collection.key is not None
    assert entry.record is not None
    written = file_name(collection.model, collection.key)

    renamed = collection._entry({**entry.raw, written: new}, entry.source)
    if renamed.record is None:
        raise MoveError(f"{new!r} can't be used: {'; '.join(renamed.errors)}")
    old_key, new_key = (getattr(r, collection.key) for r in (entry.record, renamed.record))
    if freeze(old_key) == freeze(new_key):
        raise MoveError(f"{old!r} is already called that")
    if any(freeze(getattr(e.record, collection.key)) == freeze(new_key) for e in entries[name]):
        raise MoveError(f"{name} already has a record {new!r}")
    value = new_key
    if type(value) not in (date, datetime):
        value = renamed.record.model_dump(mode="json")[collection.key]

    raws: dict[Place, Any] = {place: {**entry.raw, written: value}}
    linked = []
    for other in _places(entries):
        fields = []
        for loc, to, _, key in store._refs_in(_at(entries, other).record):
            if to == name and freeze(key) == freeze(old_key):
                raw = raws.setdefault(other, copy.deepcopy(_at(entries, other).raw))
                _replace(raw, loc, key, value)
                fields.append(loc)
        if fields and other != place:
            linked.append(_effect(store, entries, other, f"{_dotted(fields[0])} -> {new}"))

    planned = _planned(store, entries, raws)
    path, text = entry.source.path, planned[entry.source.path]
    target = _renamed_file(collection, entry, renamed, old_key, new_key)
    if target is not None:
        if target.exists():
            raise MoveError(f"{target} already exists")
        planned |= {path: None, target: text}
    _check(store, entries, raws, planned)
    return Renaming(_changes(planned), linked)


def plan_set(
    store: Store, name: str, key: str, values: Mapping[str, Any], removed: Sequence[str] = ()
) -> Setting:
    """Plan to change fields of one record, by their names in the file, and remove others.

    Works on a record that is invalid too, if it's valid after this.
    """
    collection = store.collections[name]
    fields = {file_name(collection.model, f): f for f in collection.model.model_fields}
    for written in [*values, *removed]:
        if written not in fields:
            raise MoveError(f"{name} has no field {written!r}, only {', '.join(fields)}")
        if fields[written] == collection.key:
            raise MoveError(f"{written} is the key, change it with `fiche rename {name} {key} NEW`")
    entries, before = store._read()
    place = _find(store, entries, name, key)
    entry = entries[name][place[1]]
    if entry.generated is not None:
        raise MoveError(f"{key!r} is not in its file yet, add it with `fiche check --fix`")

    raw = {n: v for n, v in entry.raw.items() if n not in removed}
    if collection.body in removed and entry.source.path.suffix.lower() in (".md", ".markdown"):
        raw[collection.body] = ""  # a Markdown file always has this field
    changed = collection._entry({**raw, **values}, entry.source)
    if changed.record is None:
        raise MoveError("nothing was changed:\n" + "\n".join(f"  {e}" for e in changed.errors))
    typed = _portable(collection, changed, typed=False)
    for written in values:
        new, old = (getattr(e.record, fields[written], None) for e in (changed, entry))
        if entry.record is None or written not in raw or new != old:
            raw[written] = typed[written]
    # Without this, `check` would ask to write the default of a field that was just removed
    defaults = collection._missing_defaults(changed, everything=collection.populate_defaults)
    raw |= {n: v for n, v in defaults.items() if n in removed}
    if raw == entry.raw:
        return Setting([], [])

    path = entry.source.path
    planned: dict[Path, str | None] = {path: _with_fields(collection, entries[name], entry, raw)}
    changed = collection._entry(raw, entry.source)
    target = _renamed_file(collection, entry, changed, key, key) if entry.record else None
    if target not in (None, path):
        if target.exists():
            raise MoveError(f"{target.as_posix()} already exists")
        planned = {path: None, target: planned[path]}

    after, problems = store._read(planned, unused=False)
    _refuse(_new_ones(problems, before), "nothing was changed")
    _compare([changed if e is entry else e for e in entries[name]], after[name])
    unused = [p.message for p in _new_ones(store._read(planned)[1], before)]
    return Setting(_changes(planned), unused)


def _new_ones(problems: Iterable[Problem], before: Iterable[Problem]) -> list[Problem]:
    """The problems that weren't there before, also if the file has another name now."""
    known = Counter(p.message for p in before)
    result = []
    for problem in problems:
        if known[problem.message]:
            known[problem.message] -= 1
        else:
            result.append(problem)
    return result


def _with_fields(
    collection: Collection[Any], entries: Sequence[_Entry[Any]], entry: _Entry[Any], raw: Any
) -> str:
    """The text of a record's file after its fields became those of `raw`."""
    path = entry.source.path
    group = by_file(entries)[path]
    number = next(i for i, other in enumerate(group) if other is entry)
    raws = [other.raw for other in group]
    text = read_text(path)
    body = collection._text_field(path)
    try:
        # In steps, because one edit can't change, remove and add fields of the same record
        for step in (
            {n: raw.get(n, v) for n, v in entry.raw.items()},
            {n: raw[n] for n in entry.raw if n in raw},
        ):
            raws[number] = step
            text = edit(path, text, collection.at, body, raws)
        added: list[dict[str, Any]] = [{} for _ in group]
        added[number] = {n: v for n, v in raw.items() if n not in entry.raw}
        text = rewrite(path, text, collection.at, added, range(len(group)))
        return _sorted(collection, path, text)
    except (ValueError, csv.Error, yaml.YAMLError) as error:
        raise MoveError(f"{path.as_posix()}: can't be changed automatically: {error}") from error


def plan_delete(store: Store, name: str, keys: Sequence[str]) -> Deletion:
    """Plan to delete records, and to do what `on_delete` says with those that refer to them."""
    entries = _read_valid(store)
    doomed = {_find(store, entries, name, key): "" for key in keys}

    def broken(target: str, key: Hashable) -> bool:
        return any(place[0] == target and _key(store, entries, place) == key for place in doomed)

    changes = _follow(store, entries, doomed, broken)
    if changes.left:
        raise MoveError(
            "nothing was deleted, because these records still refer to it:\n"
            + "\n".join(
                f"  {e.name} {e.label} ({e.path.as_posix()}): {e.reason}" for e in changes.left
            )
        )
    return changes


def plan_prune(store: Store) -> Deletion:
    """Plan to clean up after records that were removed by hand.

    Records with a broken link are treated as `on_delete` says. Unused records of a collection
    with must_be_referenced are deleted.
    """
    entries = _read_valid(store, need_files=True)
    doomed: dict[Place, str] = {}

    def broken(target: str, key: Hashable) -> bool:
        return not any(
            place not in doomed and _key(store, entries, place) == key
            for place in _places(entries, target)
        )

    return _follow(store, entries, doomed, broken, unused=True)


def _follow(
    store: Store,
    entries: Entries,
    doomed: MutableMapping[Place, str],
    broken: Callable[[str, Hashable], bool],
    *,
    unused: bool = False,
) -> Deletion:
    """Work out everything that follows from deleting the doomed records."""
    links = {
        p: [(*link, freeze(link[-1])) for link in store._refs_in(_at(entries, p).record)]
        for p in _places(entries)
    }
    size = -1
    while size != len(doomed):  # one deletion can lead to another
        size = len(doomed)
        for place, refs in links.items():
            for loc, target, on_delete, _, key in refs:
                if place not in doomed and on_delete == "cascade" and broken(target, key):
                    doomed[place] = f"{_dotted(loc)} refers to {_text(key)}"
        if unused:
            for place in _unused(store, entries, links, doomed):
                doomed[place] = "not used by any record"

    raws: dict[Place, Any] = dict.fromkeys(doomed)
    cleared, left = [], []
    for place, refs in links.items():
        if place in doomed:
            continue
        lost = [(loc, then, value) for loc, to, then, value, key in refs if broken(to, key)]
        for loc, on_delete, value in lost:
            effect = _effect(store, entries, place, f"{_dotted(loc)} refers to {_text(value)}")
            if on_delete == "restrict":
                left.append(effect)
                continue
            raw = raws.setdefault(place, copy.deepcopy(_at(entries, place).raw))
            _replace(raw, loc, value, GONE)
            cleared.append(effect)

    planned = _planned(store, entries, raws)
    if not left or unused:
        _check(store, entries, raws, planned)
    after = {p: links[p] for p in links if p not in doomed}
    before = set(_unused(store, entries, links, {}))
    newly = [p for p in _unused(store, entries, after, doomed) if p not in before]
    return Deletion(
        _changes(planned),
        [_effect(store, entries, p, reason) for p, reason in doomed.items()],
        cleared,
        left,
        [f"{p[0]} {_effect(store, entries, p).label}" for p in newly],
    )


def _unused(
    store: Store,
    entries: Entries,
    links: Mapping[Place, Sequence[tuple[Loc, str, str, Any, Hashable]]],
    doomed: Mapping[Place, str],
) -> Iterator[Place]:
    """The records that nothing refers to, in collections where that is a problem."""
    used = {
        (target, key)
        for place, refs in links.items()
        if place not in doomed
        for _, target, _, _, key in refs
        # A record that refers to itself doesn't count as being used.
        if (target, key) != (place[0], _key(store, entries, place))
    }
    for name, collection in store.collections.items():
        if collection.must_be_referenced:
            for place in _places(entries, name):
                if place not in doomed and (name, _key(store, entries, place)) not in used:
                    yield place


def _read_valid(store: Store, *, need_files: bool = False) -> Entries:
    entries, problems = store._read(unused=False)
    # A link can't be judged while records are unknown. Broken links are fine.
    empty = {c.root / c.pattern for c in store.collections.values() if not c._paths()}
    unknown = [p for p in problems if not p.where and (need_files or p.path not in empty)]
    for group in entries.values():
        for entry in group:
            if entry.record is None or entry.generated is not None:
                unknown += [p for p in problems if (p.path, p.where) == entry.source.place]
    _refuse(list(dict.fromkeys(unknown)), "fix these first")
    return entries


def _find(store: Store, entries: Entries, name: str, key: str) -> Place:
    model, field = store.collections[name].model, store.collections[name].key
    if field is None:
        raise MoveError(f"{name} has no key to find a record by")
    found = [p for p in _places(entries, name) if _text(_at(entries, p).value(model, field)) == key]
    if len(found) != 1:
        raise MoveError(f"{name} has {'several records' if found else 'no record'} {key!r}")
    return found[0]


def _places(entries: Entries, name: str | None = None) -> Iterator[Place]:
    for collection in entries if name is None else [name]:
        for number in range(len(entries[collection])):
            yield collection, number


def _at(entries: Entries, place: Place) -> Any:
    return entries[place[0]][place[1]]


def _key(store: Store, entries: Entries, place: Place) -> Hashable:
    field = store.collections[place[0]].key
    return None if field is None else freeze(getattr(_at(entries, place).record, field))


def _effect(store: Store, entries: Entries, place: Place, reason: str = "") -> Effect:
    entry = _at(entries, place)
    label = _label(entry, store.collections[place[0]])
    return Effect(place[0], label, entry.source.path, reason)


def _dotted(loc: Loc) -> str:
    return ".".join(map(str, loc))


def _text(value: Any) -> str:
    return str(getattr(value, "value", value))  # an enum as it is written


def _replace(raw: Any, loc: Loc, old: Any, new: Any) -> None:
    """Put another key where a raw record refers to `old`, or take it out.

    If it isn't there as expected, nothing happens, and checking the result reveals that.
    """
    for part in loc[:-1]:
        try:
            raw = raw[part]
        except (KeyError, IndexError, TypeError):
            return
    last = loc[-1]
    if isinstance(raw, dict) and last in raw and _text(raw[last]) == _text(old):
        if new is GONE:
            del raw[last]
        else:
            raw[last] = new
    elif isinstance(raw, list):
        # A set has another order than the list it was read from.
        found = [i for i, item in enumerate(raw) if _text(item) == _text(old)]
        if found:
            index = last if last in found else found[0]
            raw[index : index + 1] = [] if new is GONE else [new]


def _renamed_file(
    collection: Collection[Any], entry: _Entry[Any], renamed: _Entry[Any], old: Any, new: Any
) -> Path | None:
    """Where the record's file should go, if it is named after the record."""
    path = entry.source.path
    if holds_list(path, read_text(path), collection.at):
        return None
    if "{" in (collection.new_records or "") and _home(collection, entry, None) == path:
        target = _home(collection, renamed, None)
        return target if target != path else None
    if path.stem == _text(old):
        return path.with_name(_as_file_name(str(collection.key), _text(new)) + path.suffix)
    return None


def _planned(store: Store, entries: Entries, raws: Mapping[Place, Any]) -> dict[Path, str | None]:
    """The new text of every file, given the new raw records. None removes a record."""
    planned: dict[Path, str | None] = {}
    for name, collection in store.collections.items():
        numbers = {id(entry): number for number, entry in enumerate(entries[name])}
        for path, group in by_file(entries[name]).items():
            places = [(name, numbers[id(entry)]) for entry in group]
            if not any(place in raws for place in places):
                continue
            records = [raws.get(p, e.raw) for p, e in zip(places, group, strict=True)]
            text = planned.get(path) or read_text(path)  # two collections can share a file
            try:
                if records == [None] and not holds_list(path, text, collection.at):
                    if others := other_entries(path, text, collection.at):
                        raise MoveError(f"{path.as_posix()} also holds {', '.join(others)}")
                    planned[path] = None
                    continue
                text = edit(path, text, collection.at, collection._text_field(path), records)
                planned[path] = _sorted(collection, path, text)
            except (ValueError, csv.Error, yaml.YAMLError) as error:
                raise MoveError(
                    f"{path.as_posix()}: can't be changed automatically: {error}"
                ) from error
    return planned


def _check(
    store: Store, entries: Entries, raws: Mapping[Place, Any], planned: Mapping[Path, str | None]
) -> None:
    """Make sure that only the intended records change, and that no problem is added."""
    before = {(p.path, p.message) for p in store._read(unused=False)[1]}
    after, problems = store._read(planned, unused=False)
    _refuse([p for p in problems if (p.path, p.message) not in before], "nothing was changed")
    for name, collection in store.collections.items():
        expected = []
        for number, entry in enumerate(entries[name]):
            raw = raws.get((name, number), entry.raw)
            if (name, number) not in raws:
                expected.append(entry)
            elif raw is not None:
                expected.append(collection._entry(raw, entry.source))
        _compare(expected, after[name])


def _changes(planned: Mapping[Path, str | None]) -> list[Change]:
    return [Change(p, read_text(p) if p.exists() else None, text) for p, text in planned.items()]
