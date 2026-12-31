"""Describe how records changed since a Git revision, and commit them."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from glob import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._collection import Collection, _Entry, freeze
from fiche._files import SUFFIXES
from fiche._move import _with_pattern

if TYPE_CHECKING:
    from collections.abc import Hashable, Mapping, Sequence

    from pydantic import BaseModel

    from fiche._store import Store

LONGEST = 60  # letters of a value in a commit message


class ChangesError(Exception):
    pass


@dataclass(frozen=True)
class FieldChange:
    name: str
    old: Any
    new: Any


@dataclass(frozen=True)
class Changes:
    """What happened to one collection's records."""

    name: str
    added: list[str]
    removed: list[str]
    changed: dict[str, list[FieldChange]]
    renamed: list[tuple[str, str]]  # the old and the new key of a record
    files: list[Path]  # relative to the repository, whether or not records changed

    def __bool__(self) -> bool:
        return bool(self.added or self.removed or self.changed or self.renamed)


def find_changes(store: Store, since: str = "HEAD") -> list[Changes]:
    """Compare the working files with a Git revision. The working files must be valid."""
    problems = store._read()[1]  # untidy files are fine
    if problems:
        raise ChangesError("fix the data first\n" + "\n".join(f"  {p}" for p in problems))

    result = []
    with tempfile.TemporaryDirectory() as temporary:
        for number, (name, new) in enumerate(store.collections.items()):
            top = Path(_git(new.root, "rev-parse", "--show-toplevel").strip())
            old_top = Path(temporary) / str(number)
            old_top.mkdir()
            _extract(top, since, old_top)
            relative = new.root.resolve().relative_to(top.resolve())
            old = new._with_root(old_top / relative)
            old._strict = False  # or a commit that solves such a problem would be refused
            result.append(_compare(name, old, new, old_top, top.resolve()))
    return result


def commit(store: Store, note: str | None = None) -> str:
    """Commit the collections' files, and nothing else, with a generated message."""
    changes = find_changes(store)
    files = sorted({str(f) for c in changes for f in c.files})
    if not files:
        raise ChangesError("no data files changed")
    roots = {c.root for c in store.collections.values()}
    tops = {_git(root, "rev-parse", "--show-toplevel").strip() for root in roots}
    if len(tops) > 1:
        raise ChangesError("the collections are in different Git repositories")
    top = Path(tops.pop())
    message = describe(changes, note)
    # Paths are literal: a file called "*.yaml" must not match its neighbours.
    present = [f for f in files if (top / f).exists()]
    if present:
        _git(top, "--literal-pathspecs", "add", "--", *present)
    _git(top, "--literal-pathspecs", "commit", "--quiet", "-m", message, "--only", "--", *files)
    return message


def describe(changes: Sequence[Changes], note: str | None = None) -> str:
    """A commit message: one summary line, an optional note, then every change."""
    real = [c for c in changes if c]
    parts = [_subject(real, changes)]
    if note:
        parts.append(note)
    for c in real:
        lines = [f"{c.name}:"]
        lines += [f"{old} -> {new}" for old, new in c.renamed]
        lines += [f"+ {label}" for label in c.added]
        lines += [f"- {label}" for label in c.removed]
        for label, fields in c.changed.items():
            lines.append(f"~ {label}")
            lines += [f"    {f.name}: {_show(f.old)} -> {_show(f.new)}" for f in fields]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _subject(real: Sequence[Changes], everything: Sequence[Changes]) -> str:
    if not real:
        names = ", ".join(c.name for c in everything if c.files)
        return f"Tidy {names} files, same records" if names else "No data changes"
    if len(real) == 1:
        (c,) = real
        if len(c.renamed) == 1 and not (c.added or c.removed or c.changed):
            return f"Rename {c.renamed[0][0]} to {c.renamed[0][1]} in {c.name}"
        if len(c.added) + len(c.removed) + len(c.changed) == 1:
            if c.added:
                return f"Add {c.added[0]} to {c.name}"
            if c.removed:
                return f"Remove {c.removed[0]} from {c.name}"
            ((label, fields),) = c.changed.items()
            return f"Update {label} in {c.name} ({', '.join(f.name for f in fields)})"
    return "Update " + "; ".join(f"{c.name}: {_counts(c)}" for c in real)


def _counts(c: Changes) -> str:
    counts = (
        ("renamed", c.renamed),
        ("added", c.added),
        ("removed", c.removed),
        ("changed", c.changed),
    )
    return ", ".join(f"{len(items)} {verb}" for verb, items in counts if items)


def _compare(
    name: str, old: Collection[Any], new: Collection[Any], old_top: Path, top: Path
) -> Changes:
    old_entries: list[_Entry[Any]] = []
    old_paths = old._paths()
    if old_paths:
        old_entries, problems = old._read()
        unreadable = [p for p in problems if not p.where]
        if unreadable:
            raise ChangesError(f"can't read the earlier version of {name}: {unreadable[0].message}")
    else:
        old_paths, old_entries = _before_conversion(old, old_top, top)
    before = {p.relative_to(old_top): p.read_bytes() for p in old_paths}
    after = {p.resolve().relative_to(top): p.read_bytes() for p in new._paths()}
    files = sorted(f for f in before.keys() | after.keys() if before.get(f) != after.get(f))

    old_by_id = _by_identity(old_entries, new)
    new_by_id = _by_identity(new._read()[0], new)

    changed = {}
    for identity, entry in new_by_id.items():
        if identity in old_by_id and (fields := _field_changes(old_by_id[identity], entry)):
            changed[_label(entry, new)] = fields
    added = [e for i, e in new_by_id.items() if i not in old_by_id]
    removed = [e for i, e in old_by_id.items() if i not in new_by_id]
    for before_entry, entry in _same_page(removed, added, old, new):
        changed[_label(entry, new)] = _field_changes(before_entry, entry)
        removed.remove(before_entry)
        added.remove(entry)
    renamed = _renames(removed, added, new)
    moved = {id(e) for pair in renamed for e in pair}
    return Changes(
        name=name,
        added=[_label(e, new) for e in added if id(e) not in moved],
        removed=[_label(e, new) for e in removed if id(e) not in moved],
        changed=changed,
        renamed=[(_label(a, new), _label(b, new)) for a, b in renamed],
        files=files,
    )


def _same_page(
    removed: Sequence[_Entry[Any]],
    added: Sequence[_Entry[Any]],
    old: Collection[Any],
    new: Collection[Any],
) -> list[tuple[_Entry[Any], _Entry[Any]]]:
    """Pairs of records without a key that come from the same Markdown file."""
    if new.key is not None or new.unique:
        return []
    pages = {
        e.source.path.relative_to(old.root): e
        for e in removed
        if e.source.path.suffix.lower() in (".md", ".markdown")
    }
    found = ((pages.get(e.source.path.relative_to(new.root)), e) for e in added)
    return [(before, after) for before, after in found if before is not None]


def _renames(
    removed: Sequence[_Entry[Any]], added: Sequence[_Entry[Any]], collection: Collection[Any]
) -> list[tuple[_Entry[Any], _Entry[Any]]]:
    """Pairs of records that are equal apart from their key, if there is no doubt."""

    def content(entries: Sequence[_Entry[Any]]) -> dict[Hashable, list[_Entry[Any]]]:
        result: dict[Hashable, list[_Entry[Any]]] = {}
        for entry in entries:
            if entry.record is not None:
                fields = entry.record.model_dump(exclude={str(collection.key)})
                if fields:
                    result.setdefault(freeze(fields), []).append(entry)
        return result

    if collection.key is None:
        return []
    before, after = content(removed), content(added)
    pairs = [(before[c], after[c]) for c in before if c in after]
    return [(old[0], new[0]) for old, new in pairs if len(old) == len(new) == 1]


def _before_conversion(
    old: Collection[Any], old_top: Path, top: Path
) -> tuple[list[Path], list[_Entry[Any]]]:
    """The files of a collection that had another pattern, as after `fiche convert`.

    Those are the files that are gone now and that hold only valid records.
    """
    paths: list[Path] = []
    entries: list[_Entry[Any]] = []
    for path in sorted(p for p in old.root.rglob("*") if p.suffix.lower() in SUFFIXES):
        if not path.is_file() or (top / path.relative_to(old_top)).exists():
            continue
        found, _ = _with_pattern(old, escape(path.relative_to(old.root).as_posix()))._read()
        if found and all(e.record is not None for e in found):
            paths.append(path)
            entries += found
    return paths, entries


def _by_identity(
    entries: Sequence[_Entry[Any]], collection: Collection[Any]
) -> dict[Hashable, _Entry[Any]]:
    """Index entries by key, else by unique fields, else by their whole content."""
    result: dict[Hashable, _Entry[Any]] = {}
    for entry in entries:
        values = _identifiers(entry, collection)
        identity: Hashable = freeze(values)
        if not values or None in values:
            content = json.dumps(_json(entry), sort_keys=True, default=str)
            copies = 0
            while (content, copies) in result:
                copies += 1
            identity = (content, copies)
        result[identity] = entry
    return result


def _identifiers(entry: _Entry[Any], collection: Collection[Any]) -> list[Any]:
    """The values that identify a record, or an empty list if only its content does."""
    if collection.key is not None:
        fields: tuple[str, ...] = (collection.key,)
    else:
        fields = collection.unique[0] if collection.unique else ()
    return [entry.value(collection.model, f) for f in fields]


def _field_changes(old: _Entry[Any], new: _Entry[Any]) -> list[FieldChange]:
    if old.record is not None and new.record is not None:
        # Compare Python values, so that 5 and "5", or two orders of a set, are equal.
        names = [
            n
            for n in type(new.record).model_fields
            if getattr(old.record, n) != getattr(new.record, n)
        ]
        before, after = _json(old), _json(new)
    else:
        before, after = dict(old.raw), dict(new.raw)
        names = [n for n in {**before, **after} if before.get(n) != after.get(n)]
    return [FieldChange(n, before.get(n), after.get(n)) for n in names]


def _label(entry: _Entry[Any], collection: Collection[Any]) -> str:
    values = _identifiers(entry, collection)
    if values and None not in values:
        return ", ".join(_show(v if isinstance(v, (str, int, float)) else str(v)) for v in values)
    content = _json(entry)
    first = next(iter(content.values()), None) if isinstance(content, dict) else content
    return _show(first)


def _json(entry: _Entry[Any]) -> Any:
    record: BaseModel | None = entry.record
    return entry.raw if record is None else record.model_dump(mode="json")


def _show(value: Any) -> str:
    if value is None:
        return "(none)"
    text = json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, str) and text == f'"{value}"' and value.strip():
        text = value
    return text if len(text) <= LONGEST else text[: LONGEST - 3] + "..."


def _extract(top: Path, revision: str, target: Path) -> None:
    """Write a revision's files into `target` without touching the real index."""
    index = {"GIT_INDEX_FILE": str(target.parent / f"{target.name}.index")}
    _git(top, "read-tree", revision, env=index)
    _git(top, "checkout-index", "--all", f"--prefix={target}/", env=index)


def _git(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    # Git writes paths in UTF-8, also on Windows
    return _git_bytes(cwd, *args, env=env).decode("utf-8", errors="replace")


def _git_bytes(
    cwd: Path, *args: str, env: Mapping[str, str] | None = None, stdin: bytes = b""
) -> bytes:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=os.environ | (env or {}),
        input=stdin,
        capture_output=True,
        check=False,
    )
    if done.returncode:
        message = (done.stderr or done.stdout).decode("utf-8", errors="replace")
        raise ChangesError(f"git {args[0]}: {message.strip()}")
    return done.stdout
