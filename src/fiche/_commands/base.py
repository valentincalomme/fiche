"""What a command is made of."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from fiche._commands.arguments import COLLECTION, STORE, Argument, Words
from fiche._load import which

if TYPE_CHECKING:
    import argparse
    from collections.abc import Collection, Mapping
    from pathlib import Path

    from fiche._store import Store


class UsageError(Exception):
    """The command was called in a wrong way."""


@dataclass(frozen=True)
class Call:
    """One use of a command."""

    args: argparse.Namespace
    stores: Mapping[str, Store]
    store_path: Path  # the Python file that defines them

    @property
    def store(self) -> Store:
        """The only store, for commands that don't take several."""
        return next(iter(self.stores.values()))


class Action(ABC):
    """What a command does."""

    @abstractmethod
    def run(self, call: Call) -> int:
        """Do it, and return 0 if all is well or 1 for problems."""


class Command:
    """A command of `fiche`: a name, an action, and the arguments that it takes.

    `fiche.__main__` finds the stores and shows errors. An error for the person to solve is a
    `FicheError`, and one about the call is a `UsageError`.

    Set `every_store` if it is about all data, so that a hook can't miss any. The others change
    or copy one store, and guessing between prod and dev could change the wrong one.

    Set `only_reads` if it also works on files from somewhere else.
    """

    def __init__(
        self,
        name: str,
        about: str,
        action: Action,
        *arguments: Argument,
        every_store: bool = False,
        only_reads: bool = False,
    ) -> None:
        self.name = name
        self.about = about
        self.action = action
        self.arguments = arguments
        self.every_store = every_store
        self.only_reads = only_reads

    def add_to(self, commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
        """Let the parser of `fiche` accept this command."""
        parser = commands.add_parser(self.name, help=self.about)
        for argument in (STORE, *self.arguments):
            argument.add_to(parser)

    def take_rest(self, args: argparse.Namespace, rest: Collection[str]) -> None:
        """Use the words that argparse left.

        It doesn't accept positional arguments on both sides of an option, and before Python 3.12
        an option can also end them before the first one.
        """
        words = next((a for a in self.arguments if isinstance(a, Words)), None)
        if words is None or any(word.startswith("-") for word in rest):
            raise UsageError(f"unrecognized arguments: {' '.join(rest)}")
        words.extend(args, rest)

    def run(self, call: Call) -> int:
        if not self.only_reads:
            own = {name: store for name, store in call.stores.items() if not store.is_remote}
            if not own:
                raise UsageError(
                    f"`fiche {self.name}` needs files of your own, and those of "
                    f"{' and '.join(call.stores)} come from somewhere else"
                )
            call = replace(call, stores=own)
        if len(call.stores) > 1 and not self.every_store:
            raise UsageError(which(call.store_path, call.stores))
        names = call.store.collections
        if COLLECTION in self.arguments and call.args.name not in names:
            raise UsageError(f"no collection called {call.args.name}, only {', '.join(names)}")
        return self.action.run(call)
