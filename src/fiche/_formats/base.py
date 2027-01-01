"""How a file format is put together and registered."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, TypeAlias

if TYPE_CHECKING:
    from fiche._formats.parts import (
        CommentFinder,
        Editor,
        FieldAdder,
        Layout,
        ListEditor,
        Parser,
        Writer,
    )


@dataclass(frozen=True)
class Settings:
    """What a collection says about its files, for the formats that need it."""

    at: str | None = None
    """The top-level entry that holds the records, or None if they are at the top."""

    body: str | None = None
    """The field for text that has no name in the file."""

    strict: bool = True
    """Refuse what is probably a mistake, such as a field that is written twice."""


DEFAULTS = Settings()


@dataclass(frozen=True, kw_only=True)
class Format:
    """How fiche reads and changes files of one kind: an object for each thing it has to do.

    What a format does follows from the objects it holds. The rest of fiche only uses what is
    here, and never looks at the extension of a file. So a new format only has to be registered,
    in this folder or in the code of someone who uses fiche: `fiche.formats` has all of this too.

    What only some formats can do is None for the others, so that no format has to pretend.
    """

    parser: Parser
    editor: Editor
    writer: Writer

    lists: ListEditor | None = None
    """None if a file always holds one record."""

    layout: Layout | None = None
    """None if all files are alike, and hold nothing but records."""

    fields: FieldAdder | None = None
    """None if a record can't get more fields."""

    comments: CommentFinder | None = None
    """None if there can't be any comments."""

    errors: tuple[type[Exception], ...] = ()
    """What its parser raises, apart from ValueError."""

    typed: bool = True
    """False if every value is text, such as in CSV."""

    named: bool = True
    """False if a record is one value, for the only field of its model."""

    blanks: tuple[Any, ...] = ()
    """Values that look the same in a file as a field that was left out."""

    schemas: Literal["json", "yaml", "toml"] | None = None
    """The kind of editor support that checks these files with a JSON Schema, if there is any."""


Builder: TypeAlias = Callable[[Settings], Format]

FORMATS: dict[str, Format | Builder] = {}
"""Every format, by the extension of its files. `register` fills it."""

SUFFIX = re.compile(r"\.[^.A-Z]+")


def register(suffix: str, one: Format | Builder) -> None:
    """Use a format for files with this extension, such as ".csv".

    A format that depends on the settings of a collection is a function that takes them.
    """
    if not SUFFIX.fullmatch(suffix):
        raise TypeError(f"write the extension {suffix!r} in lowercase, with one dot")
    FORMATS[suffix] = one
