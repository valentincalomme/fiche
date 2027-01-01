"""What a command takes: an object for each word or option, which commands can share."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, TypeAlias

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Collection

    Kind: TypeAlias = Callable[[str], object]
    """What turns the text of an argument into its value."""


class Argument(ABC):
    """Something that a command takes."""

    @abstractmethod
    def add_to(self, parser: argparse._ActionsContainer) -> None:
        """Let a parser accept it."""


class Word(Argument):
    """A single word that is required."""

    def __init__(self, name: str, about: str | None = None, *, kind: Kind = str) -> None:
        self.name = name
        self.about = about
        self.kind = kind

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        parser.add_argument(self.name, type=self.kind, help=self.about)


class Words(Argument):
    """Any number of words. A command can have this once."""

    def __init__(
        self,
        name: str,
        about: str | None = None,
        *,
        kind: Kind = str,
        shown_as: str | None = None,
        required: bool = False,
    ) -> None:
        self.name = name
        self.about = about
        self.kind = kind
        self.shown_as = shown_as
        self.required = required

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        parser.add_argument(
            self.name,
            nargs="+" if self.required else "*",
            type=self.kind,
            metavar=self.shown_as,
            help=self.about,
        )

    def extend(self, args: argparse.Namespace, rest: Collection[str]) -> None:
        """Add the words that come after an option."""
        getattr(args, self.name).extend(map(self.kind, rest))


class Flag(Argument):
    """An option that is on or off."""

    def __init__(self, name: str, about: str) -> None:
        self.name = name
        self.about = about

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        parser.add_argument(self.name, action="store_true", help=self.about)


class Option(Argument):
    """An option with a value."""

    def __init__(
        self,
        *names: str,
        about: str | None = None,
        kind: Kind = str,
        shown_as: str | None = None,
        default: object = None,
        choices: Collection[str] | None = None,
    ) -> None:
        self.names = names
        self.about = about
        self.kind = kind
        self.shown_as = shown_as
        self.default = default
        self.choices = choices

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        parser.add_argument(
            *self.names,
            type=self.kind,
            metavar=self.shown_as,
            default=self.default,
            choices=self.choices,
            help=self.about,
        )


class Repeated(Argument):
    """An option with a value that can be used several times."""

    def __init__(self, name: str, about: str, *, shown_as: str) -> None:
        self.name = name
        self.about = about
        self.shown_as = shown_as

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        parser.add_argument(
            self.name, action="append", default=[], metavar=self.shown_as, help=self.about
        )


class OneOf(Argument):
    """Options of which exactly one is required."""

    def __init__(self, *options: Argument) -> None:
        self.options = options

    def add_to(self, parser: argparse._ActionsContainer) -> None:
        group = parser.add_mutually_exclusive_group(required=True)
        for option in self.options:
            option.add_to(group)


STORE = Option(
    "--store",
    shown_as="FILE[:NAME]",
    about="Python file that defines the collections, and which store to use if it has "
    "several, such as data.py:dev (default: store in [tool.fiche] of ./pyproject.toml)",
)
COLLECTION = Word("name", "collection")
FILE = Option("--file", about="where to add to (default: the only file)")
DRY_RUN = Flag("--dry-run", "show the changes without writing them")
YES = Flag("--yes", "don't ask first")
