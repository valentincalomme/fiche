"""Read from Git how the records of a collection changed over time.

Nothing is stored, so Git stays the only history. Only commits count, and not what changed in the
files since the last one.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from pydantic import ValidationError

from fiche._changes import (
    ChangesError,
    field_changes,
    find_renames,
    run_git,
    run_git_bytes,
    show_value,
)
from fiche._entry import Entry, Source, field_adapter, file_name
from fiche._files import decode, find_format, parse
from fiche._paths import matches
from fiche._reader import Reader

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping

    from fiche._collection import Collection

SHALLOW = (
    "this copy of the repository only has its latest commits. Get the others with "
    "`git fetch --unshallow`, or with `fetch-depth: 0` if actions/checkout made it"
)


class _Blob(NamedTuple):
    """One version of a file."""

    id: str
    path: str  # from the top of the repository


@dataclass(frozen=True)
class _FileChange:
    old: _Blob
    new: _Blob | None  # None if the file was removed
    path: str  # from the folder of the collection


@dataclass(frozen=True)
class Commit:
    """What one commit did to the records of a collection, as they were written then."""

    id: str
    short: str  # as Git shows it to people
    date: datetime
    before: dict[str, Any]  # only those that it changed or removed, by key
    after: dict[str, Any]  # only those that it changed or added
    left: list[_Blob]  # files it removed that could have held records, under another pattern


@dataclass(frozen=True)
class History:
    commits: list[Commit]  # the oldest first
    unread: list[str]  # versions of files, with what is wrong with them

    def notes(self) -> list[str]:
        if not self.unread:
            return []
        first, *others = self.unread
        more = f" (and {len(others)} more like it)" if others else ""
        return [f"left out a version of a file that can't be read: {first}{more}"]


@dataclass
class Version:
    """A record as it was from one commit until another."""

    key: str
    start: datetime
    end: datetime | None  # None if it's the current one
    commit: str
    data: str  # JSON


@dataclass(frozen=True)
class Log:
    lines: list[str]
    notes: list[str]  # what the reader should know about what isn't in there


def log(collection: Collection[Any], name: str, key: str) -> Log:
    """The commits in which a record changed, the latest first."""
    history = read_history(collection, name)
    wanted = _key_reader(collection)(key)
    # The key can be written in another way, such as "1" for 1, and still be the same
    own = (collection.key, file_name(collection.model, str(collection.key)))
    lines: list[str] = []
    notes: list[str] = []
    for commit in reversed(history.commits):
        before, after = _entries(collection, commit.before), _entries(collection, commit.after)
        if wanted in before and wanted in after:
            fields = field_changes(before[wanted], after[wanted])
            what = [
                f"{f.name}: {show_value(f.old)} -> {show_value(f.new)}"
                for f in fields
                if f.name not in own
            ]
        elif wanted in before or wanted in after:
            renamed = _renamed(before, after, collection)
            old = next((old for old, new in renamed.items() if new == wanted), None)
            if wanted in before:
                what = [f"renamed to {renamed[wanted]}" if wanted in renamed else "removed"]
            elif old is not None:
                what = [f"renamed from {old}"]
                wanted = old
            else:
                what = ["added"]
                notes = _earlier_files(collection, commit, wanted)
        else:
            continue
        start = f"{commit.date:%Y-%m-%d}  {commit.short}  "
        # A default that was written out, for example, is not a change of the record
        lines += [(" " * len(start) if n else start) + text for n, text in enumerate(what)]
    notes += history.notes()
    if not lines:
        raise ChangesError("\n".join([f"no commit has a record {key!r} in {name}", *notes]))
    return Log(lines, notes)


def versions(collection: Collection[Any], history: History) -> list[Version]:
    """Every version of every record, in the order in which they were made."""
    result: list[Version] = []
    current: dict[str, Version] = {}
    date = datetime.min.replace(tzinfo=UTC)
    for commit in history.commits:
        # The clock of another computer can be behind. A version must not end before it starts,
        # or no version would be there for the time between.
        date = max(date, commit.date)
        data = {k: _as_json(collection, e) for k, e in _entries(collection, commit.after).items()}
        for key in {**commit.before, **commit.after}:
            old = current.get(key)
            if old is not None:
                if old.data == data.get(key):  # only written in another way
                    continue
                old.end = date
                del current[key]
            if key in data:
                current[key] = Version(key, date, None, commit.id, data[key])
                result.append(current[key])
    return result


def _as_json(collection: Collection[Any], entry: Entry[Any]) -> str:
    """The fields that were written, with the names and values that the other tables have."""
    if entry.record is not None:
        data = entry.record.model_dump(mode="json", exclude_unset=True)
    else:
        # The model was different then, but most of its fields were probably the same
        fields = {file_name(collection.model, f): f for f in collection.model.model_fields}
        data = {
            fields.get(name, name): _field_as_json(collection, fields[name], value)
            if name in fields
            else value
            for name, value in entry.raw.items()
        }
    return json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)


def _field_as_json(collection: Collection[Any], field: str, value: Any) -> Any:
    adapter = field_adapter(collection.model, field)
    try:
        return adapter.dump_python(adapter.validate_python(value), mode="json", exclude_unset=True)
    except ValidationError:
        # Pydantic hides secrets, so an old one that isn't valid any more has to stay hidden too
        secret = '"format": "password"' in json.dumps(adapter.json_schema())
        return "**********" if secret else value


def read_history(collection: Collection[Any], name: str) -> History:
    """Every commit that changed records, on the current branch.

    A merged branch counts as one change, made by the merge. The branch's own commits happened
    next to those of this one, so one after the other they would show records going back and forth.
    """
    if collection.key is None:
        raise ChangesError(f"{name} has no key, so its records can't be followed")
    if collection.is_remote:
        raise ChangesError(f"{name} has no history here, its files come from somewhere else")
    if run_git(collection.root, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise ChangesError(SHALLOW)
    found = list(_file_changes(collection.root))
    ours = [c.new for *_, changes in found for c in changes if c.new and _fits(collection, c)]
    contents = _contents(collection.root, ours)
    key_of = _key_reader(collection)

    commits: list[Commit] = []
    unread: list[str] = []
    files: dict[str, dict[str, Any]] = {}
    before: dict[str, Any] = {}
    for commit, short, date, changes in found:
        left = []
        for change in changes:
            if not _fits(collection, change):
                if change.new is None and find_format(Path(change.path)):
                    left.append(change.old)
            elif change.new is None:
                files.pop(change.path, None)
            else:
                try:
                    files[change.path] = _records(collection, change.new, contents, key_of)
                except ValueError as error:
                    # Its records were not removed. So they stay as they were until a version
                    # that can be read.
                    reason = str(error).partition("\n")[0]
                    unread.append(f"{change.new.path} in {short}: {reason}")
        after = {key: raw for records in files.values() for key, raw in records.items()}
        # Most records are the same object as before, which is quicker to see than equal fields
        changed = {
            key
            for key in before.keys() | after.keys()
            if before.get(key) is not after.get(key) and before.get(key) != after.get(key)
        }
        commits.append(
            Commit(
                commit,
                short,
                date,
                {key: raw for key, raw in before.items() if key in changed},
                {key: raw for key, raw in after.items() if key in changed},
                left,
            )
        )
        before = after
    return History(commits, unread)


def _file_changes(root: Path) -> Iterator[tuple[str, str, datetime, list[_FileChange]]]:
    """Each commit, the oldest first, with the files it changed in this folder."""
    prefix = run_git(root, "rev-parse", "--show-prefix").rstrip("\n")
    # Most options are there because the user's own settings could say something else
    text = run_git(
        root,
        "log",
        "--reverse",
        "--first-parent",
        "--diff-merges=first-parent",
        "--root",
        "--raw",
        "-z",
        "--format=%x01%H %h %cI",
        "--no-color",
        "--no-follow",
        "--no-relative",
        "--no-renames",
        "--no-show-signature",
        "--",
        ".",
    )
    for part in text.split("\x01")[1:]:
        header, *fields = part.split("\0")
        commit, short, date = header.split(" ")
        changes = []
        # ":100644 100644 OLD NEW M" and then the path
        for modes, path in zip(fields[::2], fields[1::2], strict=False):
            _, mode, old, new, _ = modes.split(" ")
            # A link to a file is a small file with a path in it, and holds no records
            blob = _Blob(new, path) if mode.startswith("100") else None
            changes.append(_FileChange(_Blob(old, path), blob, path.removeprefix(prefix)))
        yield commit, short, datetime.fromisoformat(date), changes


def _contents(root: Path, blobs: Iterable[_Blob]) -> dict[_Blob, bytes]:
    """The contents of many versions of files, from a single run of Git."""
    unique = list(dict.fromkeys(blobs))
    # The size that Git can print is the one before filters, so something else has to show where
    # each file starts. Filters matter for encrypted files, which are only readable after them.
    mark = secrets.token_hex(16)
    output = run_git_bytes(
        root,
        "cat-file",
        "--filters",
        f"--batch={mark}",
        stdin="".join(f"{blob.id} {blob.path}\n" for blob in unique).encode(),
    )
    parts = output.split(f"{mark}\n".encode())[1:]
    return {blob: part.removesuffix(b"\n") for blob, part in zip(unique, parts, strict=True)}


def _fits(collection: Collection[Any], change: _FileChange) -> bool:
    return matches(collection.pattern, change.path)


def _records(
    collection: Collection[Any],
    blob: _Blob,
    contents: Mapping[_Blob, bytes],
    key_of: Callable[[Any], str | None],
) -> dict[str, Any]:
    """The records in a file by their key, as they are written. Without one, they are left out."""
    path = Path(blob.path)
    body = Reader(collection).text_field(path)
    text = decode(contents[blob])
    name = file_name(collection.model, str(collection.key))
    result = {}
    for found in parse(path, text, collection.at, body, strict=False):
        key = key_of(found.raw.get(name)) if isinstance(found.raw, dict) else None
        if key is not None:
            result[key] = found.raw
    return result


def _key_reader(collection: Collection[Any]) -> Callable[[Any], str | None]:
    """A function that turns a written key into the text that export and SQLite have for it."""
    # Making it takes much longer than using it, so it is made once
    adapter = field_adapter(collection.model, str(collection.key))

    def read(value: Any) -> str | None:
        if value in (None, ""):
            return None
        try:
            return str(adapter.dump_python(adapter.validate_python(value), mode="json"))
        except ValidationError:  # the model was different then
            return str(value)

    return read


def _entries(collection: Collection[Any], records: Mapping[str, Any]) -> dict[str, Entry[Any]]:
    nowhere = Source(Path(), "")
    return {key: Reader(collection).entry(raw, nowhere) for key, raw in records.items()}


def _renamed(
    before: Mapping[str, Entry[Any]], after: Mapping[str, Entry[Any]], collection: Collection[Any]
) -> dict[str, str]:
    """The old and new keys of records of which only the key changed."""
    removed = {id(entry): key for key, entry in before.items() if key not in after}
    added = {id(entry): key for key, entry in after.items() if key not in before}
    pairs = find_renames(
        [before[key] for key in removed.values()],
        [after[key] for key in added.values()],
        collection,
    )
    return {removed[id(old)]: added[id(new)] for old, new in pairs}


def _earlier_files(collection: Collection[Any], commit: Commit, key: str) -> list[str]:
    """Where a record came from, if its file had a name or format that doesn't fit any more."""
    contents = _contents(collection.root, commit.left)
    key_of = _key_reader(collection)
    notes = []
    for blob in commit.left:
        try:
            found = key in _records(collection, blob, contents, key_of)
        except ValueError:
            continue  # it never held these records
        if found:
            where = f"`git log -- {blob.path}`"
            notes.append(f"before that commit, it was in {blob.path}. See {where}")
    return notes
