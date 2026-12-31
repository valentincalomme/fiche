"""Ask for a record's fields one by one."""

from __future__ import annotations

import enum
import os
import shlex
import shutil
import subprocess
import tempfile
import types
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, Union, get_args, get_origin

import yaml
from pydantic import ValidationError

from fiche._collection import Collection, Source, file_name
from fiche._files import _yaml_field, matches
from fiche._headings import Headings
from fiche._markers import unalias
from fiche._move import Addition, MoveError, plan_add
from fiche._store import Store, field_ref, target_name

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, MutableMapping, Sequence

    from pydantic.fields import FieldInfo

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
        value, error = _read(collection, fields[field], text)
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
        errors = _errors(collection, record)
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
    info = collection.model.model_fields[field]
    reference = field_ref(info.annotation, info.metadata)
    many = _is_list(info.annotation)
    choices = _choices(info.annotation)
    if reference is not None:
        points_to = target_name(store.collections, reference[0].collection)
        target = store.collections[points_to]
        assert target.key is not None
        choices = []
        if target._paths():
            keys = (e.value(target.model, target.key) for e in target._read()[0])
            choices = [str(k) for k in keys if k is not None]

    if info.description:
        print(f"  {info.description}")
    if choices and len(choices) <= SHOWN:
        print("  " + "  ".join(f"{i}) {c}" for i, c in enumerate(choices, 1)))
    elif reference is not None:
        print(f"  One of the {len(choices)} keys of {points_to}")

    if field == collection.body:
        _ask_body(collection, field, written, record)
        return
    prompt = f"{written}{_hint(collection, field, info, many, record.get(written))}: "
    while True:
        answer = input(prompt).strip()
        if not answer:
            if written in record or not info.is_required() or _generated(collection, field):
                return
            print("  This field is required.")
            continue
        if choices:
            parts = [p.strip() for p in answer.split(",")] if many else [answer]
            parts = [
                choices[int(p) - 1]
                if p not in choices and p.isdecimal() and 0 < int(p) <= len(choices)
                else p
                for p in parts
            ]
            wrong = [p for p in parts if p not in choices]
            if wrong and reference is not None:
                print(f"  {', '.join(wrong)} is not in {points_to}.")
                continue
            answer = ",".join(parts)
        value, error = _read(collection, field, answer)
        if error is None:
            record[written] = value
            return
        print(f"  {error}")


def _hint(
    collection: Collection[Any], field: str, info: FieldInfo, many: bool, current: Any
) -> str:
    hints = ["separate with commas"] if many else []
    if current is not None:
        hints.append(f"now {current}")
    elif _generated(collection, field):
        hints.append("Enter to generate")
    elif not info.is_required():
        default = info.get_default()
        shown = default.value if isinstance(default, enum.Enum) else default
        hints.append("optional" if shown in (None, "") or many else f"Enter for {shown}")
    return f" ({', '.join(hints)})" if hints else ""


def _generated(collection: Collection[Any], field: str) -> bool:
    return collection.generate is not None and field == collection.key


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
        value, error = _read(collection, field, text)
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
        if p.suffix.lower() not in (".md", ".markdown")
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


def _read(collection: Collection[Any], field: str, text: str) -> tuple[Any, str | None]:
    """The value that a text stands for, or what is wrong with it."""
    written = file_name(collection.model, field)
    options: list[Callable[[], Any]] = [lambda: text, lambda: yaml.safe_load(text)]
    if _is_list(collection.model.model_fields[field].annotation) and not text.startswith("["):
        options = [lambda: [p.strip() for p in text.split(",") if p.strip()]]
    first_error = None
    for option in options:
        try:
            value = option()
        except yaml.YAMLError:
            continue
        errors = [m for loc, m in _errors(collection, {written: value}) if loc == written]
        if not errors:
            return value, None
        first_error = first_error or errors[0]
    return None, first_error


def _errors(collection: Collection[Any], record: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Each problem and the field it is in, without one for a key that will be generated."""
    try:
        collection.model.model_validate(record)
    except ValidationError as error:
        found = [(str(e["loc"][0]) if e["loc"] else "", e["msg"]) for e in error.errors()]
        made = file_name(collection.model, collection.key) if collection.key else ""
        if collection.generate is not None and made not in record:
            found = [(loc, message) for loc, message in found if loc != made]
        return found
    return []


def _bare(annotation: Any) -> Any:
    """A type without Annotated and without None."""
    annotation = unalias(annotation)
    if get_origin(annotation) is Annotated:
        return _bare(get_args(annotation)[0])
    if get_origin(annotation) in (Union, types.UnionType):
        options = [a for a in get_args(annotation) if a is not type(None)]
        if len(options) == 1:
            return _bare(options[0])
    return annotation


def _is_list(annotation: Any) -> bool:
    bare = _bare(annotation)
    return (get_origin(bare) or bare) in (list, set, frozenset, tuple)


def _choices(annotation: Any) -> list[str]:
    bare = _bare(annotation)
    if _is_list(bare) and get_args(bare):
        bare = _bare(get_args(bare)[0])
    if get_origin(bare) is Literal:
        return [str(a) for a in get_args(bare)]
    if isinstance(bare, type) and issubclass(bare, enum.Enum):
        return [str(member.value) for member in bare]
    return ["yes", "no"] if bare is bool else []
