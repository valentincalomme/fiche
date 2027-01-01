"""Ask for a record's fields one by one."""

from __future__ import annotations

import enum
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._collection import Collection, Source, file_name
from fiche._files import find_format
from fiche._formats._base import ListFormat
from fiche._formats._yaml import _yaml_field
from fiche._headings import Headings
from fiche._move import Addition, MoveError, plan_add
from fiche._paths import matches
from fiche._questions import Question, find_errors, is_generated, question, read_answer

if TYPE_CHECKING:
    from collections.abc import Mapping, MutableMapping, Sequence

    from fiche._store import Store

SHOWN = 20  # choices to list before it gets too long


def read_fields(store: Store, name: str, given: Sequence[str]) -> dict[str, Any]:
    """Turn "field=value" arguments into values that the model accepts."""
    collection = store.collections[name]
    fields = {file_name(collection.model, f): f for f in collection.model.model_fields}
    result: dict[str, Any] = {}
    for argument in given:
        field, equals, text = argument.partition("=")
        if not equals:
            raise MoveError(f"{argument!r} should look like field=value")
        if field not in fields:
            raise MoveError(f"{name} has no field {field!r}, only {', '.join(fields)}")
        value, error = read_answer(collection, fields[field], text)
        if error:
            raise MoveError(f"{field}: {error}")
        result[field] = value
    return result


def add(
    store: Store, name: str, values: Mapping[str, Any], file: str | None, *, ask: bool
) -> Addition:
    """Plan to add a record, after asking for the fields that `values` doesn't have."""
    collection = store.collections[name]
    source = Source(Path("new record"), "")
    if not ask:
        return plan_add(store, name, [(dict(values), source)], typed=False, file=file)

    file = file or _ask_file(collection)
    record = dict(values)
    fields = {file_name(collection.model, f): f for f in collection.model.model_fields}
    todo = [n for n in fields if n not in values]
    while True:
        for written in todo:
            _ask(store, collection, fields[written], written, record)
        errors = find_errors(collection, record)
        try:
            if not errors:
                return plan_add(store, name, [(record, source)], typed=False, file=file)
        except MoveError as error:
            print(f"\n{error}\nPress Enter to keep a value.")
            todo = list(fields)
            continue
        print()
        for loc, message in errors:
            print(f"{loc}: {message}" if loc else message)
        todo = [n for n in fields if n in {loc for loc, _ in errors}] or list(fields)


def show(record: Mapping[str, Any]) -> str:
    return "".join(_yaml_field(k, v, 0) for k, v in record.items())


def _ask(
    store: Store,
    collection: Collection[Any],
    field: str,
    written: str,
    record: MutableMapping[str, Any],
) -> None:
    """Ask for one field until the answer fits, and put it in the record."""
    asked = question(store, collection, field)
    choices = asked.choices
    if asked.description:
        print(f"  {asked.description}")
    if choices and len(choices) <= SHOWN:
        print("  " + "  ".join(f"{i}) {c}" for i, c in enumerate(choices, 1)))
    elif asked.target is not None:
        print(f"  One of the {len(choices)} keys of {asked.target}")

    if field == collection.body:
        _ask_body(collection, field, written, record)
        return
    prompt = f"{written}{_hint(collection, asked, record.get(written))}: "
    while True:
        answer = input(prompt).strip()
        if not answer:
            if written in record or not asked.required:
                return
            print("  This field is required.")
            continue
        if choices:
            parts = [p.strip() for p in answer.split(",")] if asked.many else [answer]
            parts = [
                choices[int(p) - 1]
                if p not in choices and p.isdecimal() and 0 < int(p) <= len(choices)
                else p
                for p in parts
            ]
            wrong = [p for p in parts if p not in choices]
            if wrong and asked.target is not None:
                print(f"  {', '.join(wrong)} is not in {asked.target}.")
                continue
            answer = ",".join(parts)
        value, error = read_answer(collection, field, answer)
        if error is None:
            record[written] = value
            return
        print(f"  {error}")


def _hint(collection: Collection[Any], asked: Question, current: Any) -> str:
    info = collection.model.model_fields[asked.field]
    hints = ["separate with commas"] if asked.many else []
    if current is not None:
        hints.append(f"now {current}")
    elif is_generated(collection, asked.field):
        hints.append("Enter to generate")
    elif not info.is_required():
        default = info.get_default()
        shown = default.value if isinstance(default, enum.Enum) else default
        hints.append("optional" if shown in (None, "") or asked.many else f"Enter for {shown}")
    return f" ({', '.join(hints)})" if hints else ""


def _ask_body(
    collection: Collection[Any], field: str, written: str, record: MutableMapping[str, Any]
) -> None:
    """Write the text of a Markdown file in the user's own editor."""
    info = collection.model.model_fields[field]
    rules = [m for m in info.metadata if isinstance(m, Headings)]
    text = record.get(written)
    if text is None:
        # "# *" is a heading of which the text is free.
        headings = [h.removesuffix("*") for r in rules for h in r.expected if h != "*"]
        text = "\n\n".join(headings) + "\n" if headings else ""
    while True:
        input(f"{written}: press Enter to write it in your editor ")
        text = _edit(text)
        value, error = read_answer(collection, field, text)
        if error is None:
            record[written] = value
            return
        print(f"  {error}")


def _edit(text: str) -> str:
    standard = "notepad" if os.name == "nt" else "vi"
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or standard
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "text.md"
        path.write_text(text, encoding="utf-8")
        # On Windows, a backslash is part of a path, and the quotes around one stay on
        words = [w.strip('"') for w in shlex.split(editor, posix=os.name != "nt")]
        # `code` is a .cmd file there, which only runs with its full path
        command = [shutil.which(words[0]) or words[0], *words[1:]]
        try:
            subprocess.run([*command, str(path)], check=True)
        except (OSError, subprocess.CalledProcessError) as error:
            raise MoveError(f"the editor {editor!r} failed, set EDITOR to another") from error
        return path.read_text(encoding="utf-8")


def _ask_file(collection: Collection[Any]) -> str | None:
    """Ask where the record goes, if the collection leaves that open."""
    if collection.new_records or not any(c in collection.pattern for c in "*?["):
        return None
    paths = [
        p.relative_to(collection.root).as_posix()
        for p in collection._paths()
        if (found := find_format(p)) is None or issubclass(found, ListFormat)
    ]
    if len(paths) == 1:
        return None
    if paths and len(paths) <= SHOWN:
        print("  " + "  ".join(f"{i}) {p}" for i, p in enumerate(paths, 1)))
    while True:
        answer = input(f"file, new or existing ({collection.pattern}): ").strip()
        if answer.isdecimal() and 0 < int(answer) <= len(paths):
            return paths[int(answer) - 1]
        if matches(collection.pattern, answer):
            return answer
        print(f"  That doesn't fit {collection.pattern}")
