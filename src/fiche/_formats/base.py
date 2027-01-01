"""How a file format is put together and registered."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from pathlib import PurePath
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


class Format:
    """How fiche reads and changes files of one kind: an object for each thing it has to do.

    What a format does follows from the objects it holds. The rest of fiche only uses what is
    here, and never looks at the extension of a file. So a new format only has to be registered,
    in this folder or in the code of someone who uses fiche: `fiche.formats` has all of this too.

    What only some formats can do is None for the others, so that no format has to pretend.
    """

    def __init__(
        self,
        *,
        parser: Parser,
        editor: Editor,
        writer: Writer,
        lists: ListEditor | None = None,
        layout: Layout | None = None,
        fields: FieldAdder | None = None,
        comments: CommentFinder | None = None,
        errors: Iterable[type[Exception]] = (),
        typed: bool = True,
        named: bool = True,
        blanks: Collection[Any] = (),
        schemas: Literal["json", "yaml", "toml"] | None = None,
    ) -> None:
        self.parser = parser
        self.editor = editor
        self.writer = writer
        self.lists = lists  # None if a file always holds one record
        self.layout = layout  # None if all files are alike, and hold nothing but records
        self.fields = fields  # None if a record can't get more fields
        self.comments = comments  # None if there can't be any comments
        self.errors = tuple(errors)  # what the parser raises, apart from ValueError
        self.typed = typed  # False if every value is text, such as in CSV
        self.named = named  # False if a record is one value, for the only field of its model
        self.blanks = blanks  # values that look the same as a field that was left out
        self.schemas = schemas  # what VS Code can check these files as, with a JSON Schema

    def holds_list(self, text: str) -> bool:
        """Whether this file holds a list, and not a single record."""
        return self.layout.holds_list(text) if self.layout else self.lists is not None

    def other_entries(self, text: str) -> list[str]:
        """What is in the file next to the entry with its records."""
        return self.layout.other_entries(text) if self.layout else []

    def has_comments(self, text: str) -> bool:
        """Whether there are comments, which another format could lose."""
        return self.comments is not None and self.comments.has_comments(text)


Builder: TypeAlias = Callable[[Settings], Format]

FORMATS: dict[str, Format | Builder] = {}
"""Every format, by the extension of its files. `register` fills it."""


def register(suffix: str, one: Format | Builder) -> None:
    """Use a format for files with this extension, such as ".csv".

    A format that depends on the settings of a collection is a function that takes them.
    """
    # Files are found by their suffix in lowercase, so any other one would never match
    if not suffix or PurePath(f"file{suffix}").suffix.lower() != suffix:
        raise TypeError(f"write the extension {suffix!r} in lowercase, with one dot")
    FORMATS[suffix] = one
