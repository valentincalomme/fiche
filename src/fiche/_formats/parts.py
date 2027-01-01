"""The objects that a file format is made of. Each has one job.

Every text comes without the mark of Excel, and with a plain line break after each line. Text that
can't be read is a ValueError, or one of the `errors` of the format. A change that can't be made
safely is a RewriteError.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping

    from fiche._formats.records import Additions, Found, RawRecord


class Parser(ABC):
    """Finds the records in a text."""

    @abstractmethod
    def parse(self, text: str) -> Iterator[Found]:
        """Yield every raw record, with its place."""


class Editor(ABC):
    """Changes records, and leaves the rest of the text as it is."""

    @abstractmethod
    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        """Replace records, given by their number. They have no fields that they didn't have."""


class Writer(ABC):
    """Makes new files with one record."""

    @abstractmethod
    def write(self, record: RawRecord) -> str:
        """The text of a new file."""


class ListEditor(ABC):
    """Makes and changes files that hold a list of records."""

    @abstractmethod
    def write(self, records: Collection[RawRecord]) -> str:
        """The text of a new file."""

    @abstractmethod
    def append(self, text: str, records: Collection[RawRecord]) -> str:
        """Add records at the end."""

    @abstractmethod
    def arrange(self, text: str, order: Collection[int]) -> str:
        """Put the records in this order, and remove those that are not in it."""


class FieldAdder(ABC):
    """Gives records more fields, such as an ID that was missing."""

    @abstractmethod
    def add(self, text: str, additions: Additions) -> str:
        """Add fields. There is an item for each record, which can be empty."""


class CommentFinder(ABC):
    """Looks for comments, which another format could lose."""

    @abstractmethod
    def has_comments(self, text: str) -> bool:
        """Whether there are any."""


class Layout(ABC):
    """Knows how a file is built up, for a format whose files can differ in that."""

    @abstractmethod
    def holds_list(self, text: str) -> bool:
        """Whether this file holds a list, and not a single record."""

    @abstractmethod
    def other_entries(self, text: str) -> list[str]:
        """What is in the file next to the entry with its records."""
