"""What to ask for each field of a record. The terminal and the web page both use this."""

from __future__ import annotations

import enum
import types
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Literal, Union, get_args, get_origin

import yaml
from pydantic import ValidationError

from fiche._entry import file_name
from fiche._headings import Headings
from fiche._markers import unalias
from fiche._reader import Reader
from fiche._refs import field_ref, target_name

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from fiche._collection import Collection
    from fiche._store import Store


@dataclass(frozen=True)
class Question:
    field: str  # in the model
    name: str  # in the files
    description: str
    many: bool  # whether the answer is a list
    choices: list[str]  # empty if any answer can be right
    target: str | None  # the collection that a link points to, whose keys are the choices
    required: bool


def question(store: Store, collection: Collection[Any], field: str) -> Question:
    """What to ask for a field, with the choices that there are now."""
    info = collection.model.model_fields[field]
    choices = _choices(info.annotation)
    points_to = None
    reference = field_ref(info.annotation, info.metadata)
    if reference is not None:
        points_to = target_name(store.collections, reference[0].collection)
        target = store.collections[points_to]
        assert target.key is not None
        choices = []
        if Reader(target).paths():
            keys = (e.value(target.model, target.key) for e in Reader(target).read()[0])
            choices = [str(k) for k in keys if k is not None]
    return Question(
        field,
        file_name(collection.model, field),
        info.description or "",
        is_list(info.annotation),
        choices,
        points_to,
        info.is_required() and not is_generated(collection, field),
    )


def first_text(collection: Collection[Any], field: str) -> str:
    """What the text of a new Markdown file starts with: the headings that it must have."""
    rules = collection.model.model_fields[field].metadata
    # "# *" is a heading of which the text is free.
    headings = [
        heading.removesuffix("*")
        for rule in rules
        if isinstance(rule, Headings)
        for heading in rule.expected
        if heading != "*"
    ]
    return "\n\n".join(headings) + "\n" if headings else ""


def is_generated(collection: Collection[Any], field: str) -> bool:
    return collection.generate is not None and field == collection.key


def read_answer(collection: Collection[Any], field: str, text: str) -> tuple[Any, str | None]:
    """The value that a text stands for, or what is wrong with it."""
    if field == collection.body and text and not text.endswith("\n"):
        text += "\n"  # as an editor does at the end of a file
    written = file_name(collection.model, field)
    options: list[Callable[[], Any]] = [lambda: text, lambda: yaml.safe_load(text)]
    if is_list(collection.model.model_fields[field].annotation) and not text.startswith("["):
        options = [lambda: [p.strip() for p in text.split(",") if p.strip()]]
    first_error = None
    for option in options:
        try:
            value = option()
        except yaml.YAMLError:
            continue
        errors = [m for loc, m in find_errors(collection, {written: value}) if loc == written]
        if not errors:
            return value, None
        first_error = first_error or errors[0]
    return None, first_error


def find_errors(collection: Collection[Any], record: Mapping[str, Any]) -> list[tuple[str, str]]:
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


def bare(annotation: Any) -> Any:
    """A type without Annotated and without None."""
    annotation = unalias(annotation)
    if get_origin(annotation) is Annotated:
        return bare(get_args(annotation)[0])
    if get_origin(annotation) in (Union, types.UnionType):
        options = [a for a in get_args(annotation) if a is not type(None)]
        if len(options) == 1:
            return bare(options[0])
    return annotation


def is_list(annotation: Any) -> bool:
    kind = bare(annotation)
    return (get_origin(kind) or kind) in (list, set, frozenset, tuple)


def _choices(annotation: Any) -> list[str]:
    kind = bare(annotation)
    if is_list(kind) and get_args(kind):
        kind = bare(get_args(kind)[0])
    if get_origin(kind) is Literal:
        return [str(a) for a in get_args(kind)]
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return [str(member.value) for member in kind]
    return ["yes", "no"] if kind is bool else []
