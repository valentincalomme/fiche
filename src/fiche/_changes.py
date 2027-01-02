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

from fiche._collection import Collection, elsewhere
from fiche._entry import Entry, freeze
from fiche._errors import FicheError
from fiche._files import find_format, is_single
from fiche._reader import Reader

if TYPE_CHECKING:
    from collections.abc import Collection as AbstractCollection
    from collections.abc import Hashable, Mapping, Sequence

    from pydantic import BaseModel

    from fiche._store import Store

LONGEST = 60  # letters of a value in a commit message


class ChangesError(FicheError):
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
    encrypted: Mapping[str, int]  # how many more in files that Git encrypts, such as {"added": 2}

    def __bool__(self) -> bool:
        return any(self.counts().values())

    def counts(self) -> dict[str, int]:
        """How many records had each kind of change, also those in encrypted files."""
        shown = {
            "renamed": self.renamed,
            "added": self.added,
            "removed": self.removed,
            "changed": self.changed,
        }
        return {verb: len(found) + self.encrypted.get(verb, 0) for verb, found in shown.items()}


def find_changes(store: Store, since: str = "HEAD") -> list[Changes]:
    """Compare the working files with a Git revision. The working files must be valid."""
    problems = store._read()[1]  # untidy files are fine
    if problems:
        raise ChangesError("fix the data first\n" + "\n".join(f"  {p}" for p in problems))

    result = []
    with tempfile.TemporaryDirectory() as temporary:
        own = {n: c for n, c in store.collections.items() if not c.is_remote}
        for number, (name, new) in enumerate(own.items()):
            top = Path(run_git(new.root, "rev-parse", "--show-toplevel").strip())
            old_top = Path(temporary) / str(number)
            old_top.mkdir()
            _extract(top, since, old_top)
            relative = new.root.resolve().relative_to(top.resolve())
            old = elsewhere(new, root=old_top / relative)
            result.append(_compare(name, old, new, old_top, top.resolve()))
    return result


def commit(store: Store, note: str | None = None) -> str:
    """Commit the collections' files, and nothing else, with a generated message."""
    changes = find_changes(store)
    files = sorted({str(f) for c in changes for f in c.files})
    if not files:
        raise ChangesError("no data files changed")
    roots = {c.root for c in store.collections.values() if not c.is_remote}
    tops = {run_git(root, "rev-parse", "--show-toplevel").strip() for root in roots}
    if len(tops) > 1:
        raise ChangesError("the collections are in different Git repositories")
    top = Path(tops.pop())
    message = describe(changes, note)
    # Paths are literal: a file called "*.yaml" must not match its neighbours.
    present = [f for f in files if (top / f).exists()]
    if present:
        run_git(top, "--literal-pathspecs", "add", "--", *present)
    run_git(top, "--literal-pathspecs", "commit", "--quiet", "-m", message, "--only", "--", *files)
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
            lines += [f"    {f.name}: {show_value(f.old)} -> {show_value(f.new)}" for f in fields]
        if any(c.encrypted.values()):
            lines.append(f"{_counts(c.encrypted)} in encrypted files")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _subject(real: Sequence[Changes], everything: Sequence[Changes]) -> str:
    if not real:
        names = ", ".join(c.name for c in everything if c.files)
        return f"Tidy {names} files, same records" if names else "No data changes"
    if len(real) == 1:
        (c,) = real
        # A record in an encrypted file has no name to show, so only its count is given below
        if sum(c.counts().values()) == 1 and not any(c.encrypted.values()):
            if c.renamed:
                return f"Rename {c.renamed[0][0]} to {c.renamed[0][1]} in {c.name}"
            if c.added:
                return f"Add {c.added[0]} to {c.name}"
            if c.removed:
                return f"Remove {c.removed[0]} from {c.name}"
            ((label, fields),) = c.changed.items()
            return f"Update {label} in {c.name} ({', '.join(f.name for f in fields)})"
    return "Update " + "; ".join(f"{c.name}: {_counts(c.counts())}" for c in real)


def _counts(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{number} {verb}" for verb, number in counts.items() if number)


def _compare(
    name: str, old: Collection[Any], new: Collection[Any], old_top: Path, top: Path
) -> Changes:
    old_entries: list[Entry[Any]] = []
    old_paths = Reader(old).paths()
    if old_paths:
        old_entries, problems = Reader(old, strict=False).read()
        unreadable = [p for p in problems if not p.where]
        if unreadable:
            raise ChangesError(f"can't read the earlier version of {name}: {unreadable[0].message}")
    else:
        old_paths, old_entries = _before_conversion(old, old_top, top)
    before = {p.relative_to(old_top): p.read_bytes() for p in old_paths}
    after = {p.resolve().relative_to(top): p.read_bytes() for p in Reader(new).paths()}
    files = sorted(f for f in before.keys() | after.keys() if before.get(f) != after.get(f))

    new_entries = Reader(new).read()[0]
    old_by_id = _by_identity(old_entries, new)
    new_by_id = _by_identity(new_entries, new)

    both = [(old_by_id[i], e) for i, e in new_by_id.items() if i in old_by_id]
    changed = [pair for pair in both if field_changes(*pair)]
    added = [e for i, e in new_by_id.items() if i not in old_by_id]
    removed = [e for i, e in old_by_id.items() if i not in new_by_id]
    for before_entry, entry in _same_page(removed, added, old, new):
        changed.append((before_entry, entry))
        removed.remove(before_entry)
        added.remove(entry)
    renamed = find_renames(removed, added, new)
    moved = {id(e) for pair in renamed for e in pair}

    # If a file is encrypted in only one of the two versions, both count as private
    private = _encrypted(top, old_top, before.keys()) | _encrypted(top, top, after.keys())
    secret = {id(e) for e in old_entries if e.source.path.relative_to(old_top) in private}
    secret |= {id(e) for e in new_entries if e.source.path.resolve().relative_to(top) in private}
    everything: dict[str, list[tuple[Entry[Any], ...]]] = {
        "renamed": [*renamed],
        "added": [(e,) for e in added if id(e) not in moved],
        "removed": [(e,) for e in removed if id(e) not in moved],
        "changed": [*changed],
    }
    shown = {
        verb: [entries for entries in found if secret.isdisjoint(map(id, entries))]
        for verb, found in everything.items()
    }
    return Changes(
        name=name,
        added=[entry_label(e, new) for (e,) in shown["added"]],
        removed=[entry_label(e, new) for (e,) in shown["removed"]],
        changed={entry_label(b, new): field_changes(a, b) for a, b in shown["changed"]},
        renamed=[(entry_label(a, new), entry_label(b, new)) for a, b in shown["renamed"]],
        files=files,
        encrypted={verb: len(everything[verb]) - len(shown[verb]) for verb in everything},
    )


def _encrypted(top: Path, folder: Path, files: AbstractCollection[Path]) -> set[Path]:
    """The files that Git encrypts, by the .gitattributes in this folder.

    Git only knows that a filter changes a file when it is committed, and not what for. A wrong
    guess hides too much instead of too little. LFS is known to do something else.
    """
    if not files:
        return set()
    names = "".join(f"{f.as_posix()}\0" for f in files)
    command = ("check-attr", "-z", "--stdin", "filter")
    found = run_git(folder, *_work_tree(top, folder), *command, text=names).split("\0")
    # Three items for each file: its name, "filter" and the filter
    pairs = zip(found[::3], found[2::3], strict=False)
    return {Path(name) for name, value in pairs if value not in ("unspecified", "unset", "lfs")}


def _same_page(
    removed: Sequence[Entry[Any]],
    added: Sequence[Entry[Any]],
    old: Collection[Any],
    new: Collection[Any],
) -> list[tuple[Entry[Any], Entry[Any]]]:
    """Pairs of records without a key that come from the same file, if it holds only one."""
    if new.key is not None or new.unique:
        return []
    pages = {e.source.path.relative_to(old.root): e for e in removed if is_single(e.source.path)}
    found = ((pages.get(e.source.path.relative_to(new.root)), e) for e in added)
    return [(before, after) for before, after in found if before is not None]


def find_renames(
    removed: Sequence[Entry[Any]], added: Sequence[Entry[Any]], collection: Collection[Any]
) -> list[tuple[Entry[Any], Entry[Any]]]:
    """Pairs of records that are equal apart from their key, if there is no doubt."""

    def content(entries: Sequence[Entry[Any]]) -> dict[Hashable, list[Entry[Any]]]:
        result: dict[Hashable, list[Entry[Any]]] = {}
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
) -> tuple[list[Path], list[Entry[Any]]]:
    """The files of a collection that had another pattern, as after `fiche convert`.

    Those are the files that are gone now and that hold only valid records.
    """
    paths: list[Path] = []
    entries: list[Entry[Any]] = []
    for path in sorted(p for p in old.root.rglob("*") if find_format(p)):
        if not path.is_file() or (top / path.relative_to(old_top)).exists():
            continue
        pattern = escape(path.relative_to(old.root).as_posix())
        found, _ = Reader(elsewhere(old, pattern=pattern), strict=False).read()
        if found and all(e.record is not None for e in found):
            paths.append(path)
            entries += found
    return paths, entries


def _by_identity(
    entries: Sequence[Entry[Any]], collection: Collection[Any]
) -> dict[Hashable, Entry[Any]]:
    """Index entries by key, else by unique fields, else by their whole content."""
    result: dict[Hashable, Entry[Any]] = {}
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


def _identifiers(entry: Entry[Any], collection: Collection[Any]) -> list[Any]:
    """The values that identify a record, or an empty list if only its content does."""
    if collection.key is not None:
        fields: tuple[str, ...] = (collection.key,)
    else:
        fields = collection.unique[0] if collection.unique else ()
    return [entry.value(collection.model, f) for f in fields]


def field_changes(old: Entry[Any], new: Entry[Any]) -> list[FieldChange]:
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


def entry_label(entry: Entry[Any], collection: Collection[Any]) -> str:
    values = _identifiers(entry, collection)
    if values and None not in values:
        return ", ".join(
            show_value(v if isinstance(v, (str, int, float)) else str(v)) for v in values
        )
    content = _json(entry)
    first = next(iter(content.values()), None) if isinstance(content, dict) else content
    return show_value(first)


def _json(entry: Entry[Any]) -> Any:
    record: BaseModel | None = entry.record
    return entry.raw if record is None else record.model_dump(mode="json")


def show_value(value: Any) -> str:
    if value is None:
        return "(none)"
    text = json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, str) and text == f'"{value}"' and value.strip():
        text = value
    return text if len(text) <= LONGEST else text[: LONGEST - 3] + "..."


def _extract(top: Path, revision: str, target: Path) -> None:
    """Write a revision's files into `target` without touching the real index."""
    index = {"GIT_INDEX_FILE": str(target.parent / f"{target.name}.index")}
    run_git(top, "read-tree", revision, env=index)
    # In a working tree of its own, so that Git decrypts with the .gitattributes of that revision
    run_git(target, *_work_tree(top, target), "checkout-index", "--all", env=index)


def _work_tree(top: Path, folder: Path) -> tuple[str, str]:
    """Options for Git to use this folder as the files of the repository."""
    git_dir = run_git(top, "rev-parse", "--absolute-git-dir").strip()
    return f"--git-dir={git_dir}", f"--work-tree={folder}"


def run_git(
    cwd: Path, *args: str, env: Mapping[str, str] | None = None, text: str | None = None
) -> str:
    # Git writes paths in UTF-8, also on Windows
    stdin = None if text is None else text.encode()
    return run_git_bytes(cwd, *args, env=env, stdin=stdin).decode("utf-8", errors="replace")


def run_git_bytes(
    cwd: Path, *args: str, env: Mapping[str, str] | None = None, stdin: bytes | None = None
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
        command = next(a for a in args if not a.startswith("--"))
        message = (done.stderr or done.stdout).decode("utf-8", errors="replace")
        raise ChangesError(f"git {command}: {message.strip()}")
    return done.stdout
